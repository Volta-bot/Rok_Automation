"""Finite-state controller for searching and dispatching five resource armies."""

from __future__ import annotations

import os
import random
import sqlite3
import time
from collections import deque
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any, Callable
from uuid import uuid4

import cv2

from rok_automation.automation.alliance_help import run_alliance_help
from rok_automation.game.screen_retry import ACCOUNT_LOAD_TIMEOUT, MIN_SCREEN_SCANS, screen_scan_attempts
from rok_automation.automation.context import FarmContext
from rok_automation.automation.farming_history import GatheringDispatch, farming_history_path, record_dispatch
from rok_automation.automation.gathering_estimate import GatheringScreen, log_gathering_estimate
from rok_automation.automation.account_switcher import (
    AccountSwitcher,
    AccountTraversal,
)
from rok_automation.automation.city_tasks import (
    AUTO_FORGE_MATERIAL,
    COLLECT_CITY_RESOURCES,
    COLLECT_EVENT_PUMPKIN,
    CityTaskRunner,
    CityZoomResult,
    check_hospital_healing,
    prepare_city_zoom,
    run_event_pumpkin,
)
from rok_automation.automation.gmail_switcher import (
    DEFAULT_SIGNED_IN_ACCOUNTS_PATH,
    DEFAULT_GMAIL_STATE_PATH,
    GmailAccountRegistry,
    GmailIdentity,
    GmailRotation,
    GmailSwitcher,
    GMAIL_PROGRESS_UPDATED,
    first_character_gmail_state_path,
)
from rok_automation.automation.session_summary import (
    DEFAULT_SESSION_SUMMARY_PATH,
    FARMING_RUN_ID_ENV,
    CharacterFailure,
    RegularDispatch,
    SessionSummary,
    character_failure_lines,
    worker_summary_path,
)
from rok_automation.automation.states import FarmState
from rok_automation.automation.troop_healing import TroopHealer
from rok_automation.automation.vip_shop import BUY_VIP_MATERIAL_CHESTS, VipShopRunner
from rok_automation.game.adb import AdbError
from rok_automation.game.console import safe_print, format_log
from rok_automation.game.emulators import EmulatorError, EmulatorFamily, EmulatorInstance
from rok_automation.game.error_screenshots import ErrorScreenshots, error_screenshot_run, report_failure
from rok_automation.game.farmed_nodes import (
    load_recent_farmed_nodes,
    remember_farmed_node,
)
from rok_automation.game.flags import (
    DEFAULT_DAILY_REWARD_FLAG_PATH,
    auto_heal_enabled,
    city_resources_enabled,
    event_pumpkin_enabled,
    forge_material_to_produce,
    restart_rok_enabled,
    vip_shop_enabled,
    alliance_help_enabled,
    alliance_resource_enabled,
)
from rok_automation.game.interface import GameInterface
from rok_automation.game.popups import locate_view_toggle
from rok_automation.runtime import worker_state_file
from rok_automation.logic.resource_selector import (
    RESOURCE_LEVELS,
    Resource,
    SearchTarget,
    account_name_without_guild,
    calculate_farmed_resources,
    format_resource_amount,
    lowest_stockpile_resource,
    random_preferred_resource,
    resource_for_account,
    resource_node_yield,
    search_plan,
)
from rok_automation.performance import PerformanceStats, collect_performance, record_event
from rok_automation.settings import preference_enabled
from rok_automation.storage import write_json
from rok_automation.vision.gathering import locate_node_after_pan, reserve_blocked_by_marker
from rok_automation.vision.feature_pixels import feature_gray, pixel_difference
from rok_automation.vision.resource_bar import read_resource_bar
from rok_automation.vision.screen import (
    FARMING_SCREEN_STATES,
    VIEW_TOGGLE_MIN_CONFIDENCE,
    WORLD_SEARCH_MIN_CONFIDENCE,
    ScreenDetection,
    ScreenDetector,
    ScreenState,
    TemplateHit,
    load_color_frame,
    load_gray_frame,
)


class _SkipAccount(Exception):
    def __init__(self, kind: str) -> None:
        self.kind = kind


class FarmingError(RuntimeError):
    """Raised when the current screen cannot be handled safely."""


class UnconfirmedMarchError(RuntimeError):
    """A march was submitted; restarting the gather flow could duplicate it."""


class _MarchQueueFull(Exception):
    """The troop picker shows all five slots in use."""


def _can_resume_character_traversal(saved: dict | None) -> bool:
    return (
        saved is not None
        and isinstance(saved.get("index"), int)
        and saved.get("direction") in (-1, 1)
    )


def _saved_character_traversal(saved: dict) -> AccountTraversal:
    traversal = AccountTraversal()
    traversal.direction = saved.get("direction")
    traversal.current_index = saved.get("index")
    traversal.total_accounts = saved.get("total")
    traversal.skipped_index = saved.get("skipped_index")
    traversal.anchored_to_top = True
    return traversal


def _saved_character_target(saved: dict) -> tuple[AccountTraversal, Any]:
    traversal = _saved_character_traversal(saved)
    if saved.get("resume_ready"):
        target = saved.get("next_index")
    elif saved.get("skip_test") and isinstance(saved.get("selected_index"), int):
        target = saved["selected_index"]
    else:
        # Older progress stored only the last completed position.
        target = traversal.next_target_index()
    return traversal, target


def _has_pending_character_farming(rotation: GmailRotation, identity: GmailIdentity) -> bool:
    if rotation.is_farmed(identity):
        return False
    saved = rotation.get_character_progress(identity)
    if saved is None or not _can_resume_character_traversal(saved):
        return True
    _traversal, target = _saved_character_target(saved)
    return target is not None


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SEARCH_TEMPLATES = _PROJECT_ROOT / "templates/search"
_NAVIGATION_TEMPLATES = _PROJECT_ROOT / "templates/navigation"
# shortcut: a late result can outlast this window, use a verified no-result signal when available.
_SEARCH_SETTLE_SECONDS = 1.75
_RETRY_POLL_INTERVAL = 0.12
_FULL_SCAN_INTERVAL = 3
_SEARCH_MENU_READY_TIMEOUT = 2.5
_CONTROL_READY_TIMEOUT = 2.5
_LEVEL_SETTLE_DELAY = 0.12
_MAX_ACTION_ATTEMPTS = 5
_ACTION_RETRY_DELAY = 0.20
_NODE_PAN_SETTLE_DELAY = 0.40
_MAX_RESERVE_RECOVERIES = 2
_UNCHANGED_SEARCH_FRAMES = 3
_RESOURCE_BUTTONS = {
    Resource.GOLD: _SEARCH_TEMPLATES / "resource_gold.png",
    Resource.STONE: _SEARCH_TEMPLATES / "resource_stone.png",
    Resource.FOOD: _SEARCH_TEMPLATES / "resource_food.png",
    Resource.WOOD: _SEARCH_TEMPLATES / "resource_wood.png",
}
# Gather flow: each screen is recognised by its button, and the button that
# belongs to the recognised screen is the one pressed next.
_DISPATCH_TIMEOUT = 20.0
_STEP_CHANGE_TIMEOUT = 0.70
_STEP_SETTLE_DELAY = 0.05
_FALLBACK_CONFIRM_SECONDS = 0.45
_DISPATCH_BUTTONS = {
    ScreenState.RESOURCE_FOUND: "gather_button",
    ScreenState.NEW_TROOPS_PROMPT: "new_troops_button",
    ScreenState.TROOP_COMPOSITION: "march_button",
    ScreenState.RESOURCE_SEARCH: "submit_button",
}
_NEXT_DISPATCH_STATE: dict[ScreenState, ScreenState] = {
    ScreenState.RESOURCE_FOUND: ScreenState.NEW_TROOPS_PROMPT,
    ScreenState.NEW_TROOPS_PROMPT: ScreenState.TROOP_COMPOSITION,
    ScreenState.TROOP_COMPOSITION: ScreenState.WORLD_MAP,
}
# March confirmation must check for a lingering deployment panel even when
# the World Map HUD is visible behind it.
_MAP_TRANSITION_STATES = frozenset({
    ScreenState.CITY, ScreenState.WORLD_MAP, ScreenState.TROOP_COMPOSITION,
    ScreenState.CHAT, ScreenState.MAILBOX, ScreenState.NETWORK_DISCONNECTED,
})
# Recovery: how many failed steps / unreadable screens one army may hit
# before the run stops safely.
_MAX_RECOVERY_ATTEMPTS = 5
_MAX_UNKNOWN_READS = 8
_UNKNOWN_SCREEN_WAIT = 0.5
_MAX_ARMY_STEPS = 80
_SCREEN_READ_TIMEOUT = 3.0
_NETWORK_RECONNECT_DELAY = 3.0
_NETWORK_RECONNECT_TIMEOUT = 15.0
_MAX_NETWORK_RECONNECT_ATTEMPTS = 2
_CITY_TO_MAP_TIMEOUT = 6.0
_MARCH_LIST_SETTLE_DELAY = 0.60
_POST_REWARD_SETTLE_DELAY = 0.60
_STOCKPILE_CACHE_SECONDS = 30.0
_CURRENT_ACCOUNT_NAME = "current account"
_UNKNOWN_ROK_CHARACTER = "unknown RoK character"


class FarmingController:
    """Coordinate game input, screen recognition, and resource search policy."""

    def __init__(
        self,
        game: GameInterface,
        *,
        detector: ScreenDetector | None = None,
        max_armies: int = 5,
        rng: random.Random | None = None,
        log=safe_print,
        daily_rewards: bool = False,
        alliance_resource: bool = False,
        farm_resources: bool = True,
        resource_override: Resource | None = None,
        restart_game: Callable[[], None] | None = None,
        daily_rewards_flag_path: Path | None = DEFAULT_DAILY_REWARD_FLAG_PATH,
        switch_gmail: bool = True,
        switch_rok_accounts: bool = True,
        gmail_state_path: Path | None = DEFAULT_GMAIL_STATE_PATH,
        signed_in_accounts_path: Path | None = DEFAULT_SIGNED_IN_ACCOUNTS_PATH,
        session_summary_path: Path | None = DEFAULT_SESSION_SUMMARY_PATH,
    ) -> None:
        if not 1 <= max_armies <= 5:
            raise ValueError("max_armies must be between 1 and 5")
        self.game = game
        self.detector = detector or ScreenDetector()
        self.max_armies = max_armies
        self.rng = rng or random.Random()
        self.log = log
        self._log_lock = Lock()
        self._estimate_executor: ThreadPoolExecutor | None = None
        self._regular_dispatches: list[RegularDispatch] = []
        self._pending_returns: deque[tuple[RegularDispatch, Future[datetime | None]]] = deque()
        self._return_estimation_enabled = False
        self.daily_rewards = daily_rewards
        self.alliance_resource = alliance_resource
        self.farm_resources = farm_resources
        self.resource_override = resource_override if farm_resources else None
        self._restart_game = restart_game if farm_resources else None
        self.daily_rewards_flag_path = (
            worker_state_file(daily_rewards_flag_path)
            if daily_rewards_flag_path is DEFAULT_DAILY_REWARD_FLAG_PATH else daily_rewards_flag_path
        )
        self._daily_rewards_enabled_before = False
        self.switch_gmail = switch_gmail
        self.switch_rok_accounts = switch_rok_accounts
        self.gmail_state_path = gmail_state_path
        self.signed_in_accounts = GmailAccountRegistry(signed_in_accounts_path)
        self.session_summary_path = (
            worker_summary_path() if session_summary_path is DEFAULT_SESSION_SUMMARY_PATH or session_summary_path is None
            else session_summary_path
        )
        self.context = FarmContext()
        self._selected_resource: Resource | None = None
        self._resource_levels: dict[Resource, int] = {}
        self.session_targets: list[SearchTarget] = []
        self._report_run_id: str | None = None
        self._report_run_start = 0
        self._previous_run_targets: list[SearchTarget] = []
        self.session_performance: list[dict] = []
        self._next_world_screen: tuple[Path, ScreenDetection, float] | None = None
        self._stockpile_cache: tuple[float, dict[Resource, int | None]] | None = None
        self._current_gmail_for_progress: GmailIdentity | None = None
        self._progress_rotation: GmailRotation | None = None
        self._character_errors: ErrorScreenshots | None = None
        self._reported_exception: Exception | None = None
        self._character_failures: list[CharacterFailure] = []
        self._save_current_character_failure: Callable[[], None] | None = None

    # Screen-wait budgets scale with how slow a capture is, so a slower
    # frame still gets the same number of samples of a transition as a
    # fast one.
    def _budget(self, seconds: float) -> float:
        return self.game.timing.scaled(seconds)

    @error_screenshot_run()
    def run(self) -> FarmContext:
        """Run enabled actions for the RoK characters in the selected Gmail scope.

        Characters of the current Gmail are handled first, then the Gmail
        switcher logs into the bottom-most Gmail in the account popup and the
        cycle repeats until the rotation returns to the run's first Gmail.
        """

        self._reported_exception = None
        self._regular_dispatches.clear()
        self._return_estimation_enabled = self.farm_resources and preference_enabled("estimate_farming_time")
        try:
            return self._run_session()
        except Exception as exc:
            if self._reported_exception is not exc:
                report_failure(self.game, "progress", reason=str(exc), log=self._log)
            raise
        finally:
            self._collect_gathering_estimates(wait=True)
            self._reported_exception = None

    def _run_session(self) -> FarmContext:
        self._character_errors = None
        if self.farm_resources:
            saved_summary = SessionSummary.load(self.session_summary_path)
            self.session_targets = saved_summary.current_run_targets
            self._character_failures = saved_summary.current_run_failures
            self._report_run_id = os.environ.get(FARMING_RUN_ID_ENV) or uuid4().hex
            self._report_run_start = len(self.session_targets)
            self._previous_run_targets = saved_summary.dispatched_this_run
        first_new_target = len(self.session_targets)
        rotation: GmailRotation | None = None
        if self.switch_gmail:
            state_path = (
                self.gmail_state_path if self.switch_rok_accounts
                else first_character_gmail_state_path(self.gmail_state_path)
            )
            rotation = GmailRotation.load(state_path if self.farm_resources else None)
            if rotation.is_resumed:
                self._log(
                    f"[Gmail] Resuming Gmail run started from {rotation.first.label()}; "
                    f"already farmed: "
                    + ", ".join(identity.label() for identity in rotation.farmed)
                )
            else:
                self._log("[Gmail] Starting a new Gmail run")

        account_work = "farming" if self.farm_resources else "running enabled routines for"
        completed_gmail = "already marked as farmed" if self.farm_resources else "already handled"
        total_dispatched = 0
        total_characters = 0
        gmail_accounts = 0
        known_current = None
        failure_type = "gmail"
        visited_gmails = list(rotation.farmed) if rotation and rotation.is_resumed else []
        self._save_session_summary(status="running")
        try:
            progress = rotation
            if progress is None and self.switch_rok_accounts and self.farm_resources:
                progress = GmailRotation.load(self.gmail_state_path)
            if progress is not None:
                def has_pending_character_farming(identity: GmailIdentity) -> bool:
                    if not self.switch_rok_accounts:
                        return not progress.is_farmed(identity)
                    return _has_pending_character_farming(progress, identity)

                def keep_settings_open(identity: GmailIdentity) -> bool:
                    return (
                        has_pending_character_farming(identity)
                        and (
                            not self.switch_rok_accounts
                            or _can_resume_character_traversal(progress.get_character_progress(identity))
                        )
                    )

                def leave_open_for_switch(identity: GmailIdentity) -> bool:
                    return (
                        self.switch_gmail
                        and not has_pending_character_farming(identity)
                    )

                known_current = GmailSwitcher(
                    self.game, self.detector, log=self._log,
                    signed_in_accounts=self.signed_in_accounts,
                ).switch_to_next(
                    progress, observe_only=True, keep_settings_open=keep_settings_open,
                    leave_open_for_switch=leave_open_for_switch,
                ).identity
            while True:
                failure_type = "gmail"
                if known_current is not None:
                    position = next(
                        (i for i, identity in enumerate(visited_gmails)
                         if identity.matches(known_current)),
                        None,
                    )
                    if position is None:
                        position = len(visited_gmails)
                        visited_gmails.append(known_current)
                    try:
                        self.signed_in_accounts.place(known_current, position)
                        self._log(GMAIL_PROGRESS_UPDATED)
                    except OSError as exc:
                        self._log(f"[Gmail] Could not save the signed-in Gmail list: {exc}")
                        report_failure(self.game, "gmail", reason=str(exc), log=self._log)
                skip_current = (
                    progress is not None and known_current is not None
                    and progress.is_farmed(known_current)
                )
                if skip_current:
                    self._log(f"[Gmail] Skipping {known_current.label()}: {completed_gmail} this run")
                    context, characters, dispatched = self.context, 0, 0
                else:
                    self._current_gmail_for_progress = known_current
                    self._progress_rotation = progress
                    self._character_errors = None
                    failure_type = "rok switch"
                    context, characters, dispatched = self._farm_linked_characters()
                total_dispatched += dispatched
                total_characters += characters
                if context.last_error:
                    context.armies_dispatched = total_dispatched
                    context.dispatched_targets = self.session_targets[first_new_target:]
                    self._save_session_summary(status="error")
                    if self.farm_resources:
                        self._log_resource_summary(
                            total_characters=total_characters,
                            gmail_accounts=gmail_accounts or 1,
                            interrupted=True,
                        )
                    return context
                if not skip_current:
                    gmail_accounts += 1

                failure_type = "gmail"
                if rotation is None:
                    if self.switch_rok_accounts and self.farm_resources and not skip_current:
                        progress = GmailRotation.load(
                            self.gmail_state_path, include_completed=True
                        )
                        GmailSwitcher(
                            self.game, self.detector, log=self._log,
                            signed_in_accounts=self.signed_in_accounts,
                        ).switch_to_next(progress, record_only=True)
                    context.armies_dispatched = total_dispatched
                    context.dispatched_targets = self.session_targets[first_new_target:]
                    self._save_session_summary(status="complete")
                    self._transition(
                        FarmState.COMPLETE,
                        ("[Gmail] Gmail already marked as farmed; skipped" if skip_current else
                         f"[Account] Finished {characters} RoK account(s) linked to this Gmail account"),
                    )
                    if self.farm_resources:
                        self._log_resource_summary(
                            total_characters=total_characters,
                            gmail_accounts=1,
                        )
                    return context

                switcher = GmailSwitcher(
                    self.game, self.detector, log=self._log,
                    signed_in_accounts=self.signed_in_accounts,
                )
                if self.farm_resources and known_current is not None and not skip_current:
                    switcher._register_current(rotation, known_current)
                self._transition(
                    FarmState.SWITCH_GMAIL,
                    (f"[Gmail] Gmail {completed_gmail}; switching Gmail account" if skip_current else
                     f"[Gmail] Finished {characters} RoK account(s) in this Gmail; switching Gmail account"),
                )
                result = switcher.switch_to_next(rotation, visit_only=not self.farm_resources)
                known_current = result.identity
                self.signed_in_accounts.verify_many(rotation.farmed)
                if result.run_complete:
                    if not self.farm_resources:
                        context.armies_dispatched = total_dispatched
                        self._transition(
                            FarmState.COMPLETE,
                            f"[Gmail] Finished enabled routines for {total_characters} RoK account(s) "
                            f"across {len(rotation.farmed)} Gmail account(s)",
                        )
                        return context
                    try:
                        removed = self.signed_in_accounts.prune_unfarmed(rotation.farmed)
                    except OSError as exc:
                        self._log(f"[Warning] Could not clean up the signed-in Gmail list: {exc}")
                        report_failure(self.game, "gmail", reason=str(exc), log=self._log)
                    else:
                        if removed:
                            self._log(f"[Gmail] Removed {removed} unmatched OCR account(s) from the signed-in list")
                            self._log(GMAIL_PROGRESS_UPDATED)
                    context.armies_dispatched = total_dispatched
                    context.dispatched_targets = self.session_targets[first_new_target:]
                    context.last_error = None
                    self._save_session_summary(status="complete")
                    self._transition(
                        FarmState.COMPLETE,
                        f"[Gmail] Run complete: {len(rotation.farmed)} Gmail account(s) "
                        f"farmed in total; {total_characters} RoK account(s) and "
                        f"{total_dispatched} armies this session",
                    )
                    self._log_resource_summary(
                        total_characters=total_characters,
                        gmail_accounts=len(rotation.farmed),
                    )
                    try:
                        GmailRotation.reset_progress(rotation.path)
                    except OSError as exc:
                        self._log(f"[Warning] Run finished, but could not reset Gmail run progress: {exc}")
                        report_failure(self.game, "gmail progress", reason=str(exc), log=self._log)
                    else:
                        self._log("[Gmail] Run progress reset automatically; all accounts are pending for the next run")
                        self._log(GMAIL_PROGRESS_UPDATED)
                    return context
                if rotation.is_farmed(result.identity):
                    self._log(
                        f"[Gmail] Switched to {result.identity.label()}; {completed_gmail}, "
                        "switching to the next Gmail"
                    )
                else:
                    self._log(
                        f"[Gmail] Switched to {result.identity.label()}; "
                        f"{account_work} its RoK accounts ({gmail_accounts + 1} Gmail "
                        "account(s) this session)"
                    )
        except KeyboardInterrupt:
            self._log("[System] Force stop requested by user")
            self.context.dispatched_targets = self.session_targets[first_new_target:]
            self.context.armies_dispatched = len(self.context.dispatched_targets)
            self.context.last_error = "Force stopped by user"
            self._save_session_summary(status="stopped_by_user")
            if self.session_targets:
                self._log_resource_summary(
                    total_characters=total_characters,
                    gmail_accounts=gmail_accounts or 1,
                    stopped_early=True,
                )
            else:
                self._log("No resource armies were dispatched before force stop.")
            return self.context

        except Exception as exc:
            if self._reported_exception is not exc:
                errors = self._character_errors if failure_type == "rok switch" else None
                if errors is None:
                    errors = ErrorScreenshots(self.game, self._log)
                    errors.identify(
                        account=self.context.account_name if failure_type == "gmail" else None,
                        gmail=(known_current.email or known_current.label()) if known_current else None,
                    )
                errors.save(failure_type, reason=str(exc))
                self._reported_exception = exc
            self._save_session_summary(status="error")
            if self.farm_resources:
                self._log_resource_summary(
                    total_characters=total_characters,
                    gmail_accounts=gmail_accounts or 1,
                    interrupted=True,
                )
            raise
        finally:
            self._log_character_failures()
            self._current_gmail_for_progress = None
            self._progress_rotation = None

    def _log_character_failures(self) -> None:
        for line in character_failure_lines(self._character_failures):
            self._log(line)

    def _identify_single_character_failure(self, failure: CharacterFailure) -> None:
        """Read missing report details without logging into another character or Gmail."""
        traversal = AccountTraversal()
        try:
            AccountSwitcher(self.game, self.detector, log=self._log).switch_to_next(
                traversal, observe_only=True,
            )
            failure.index = traversal.current_index
            if failure.name == _UNKNOWN_ROK_CHARACTER and traversal.initial_account_name:
                failure.name = account_name_without_guild(traversal.initial_account_name)
        except (OSError, RuntimeError, ValueError) as exc:
            self._log(f"[Warning] Could not read the RoK position for the failure report: {exc}")
            report_failure(self.game, "rok position", reason=str(exc), log=self._log)

        if failure.gmail is None:
            try:
                observer = GmailSwitcher(self.game, self.detector, log=self._log)
                failure.gmail = observer.switch_to_next(GmailRotation(), observe_only=True).identity
            except (OSError, RuntimeError, ValueError) as exc:
                self._log(f"[Warning] Could not read the Gmail for the failure report: {exc}")
                report_failure(self.game, "gmail", reason=str(exc), log=self._log)
        if self._character_errors is not None:
            gmail = failure.gmail
            self._character_errors.identify(index=failure.index, gmail=(gmail.email or gmail.label()) if gmail else None)
        self._save_session_summary()

    def _check_skip_request(self) -> None:
        """Accept requests only between actions, when the game is navigable."""
        from rok_automation.game.skip import consume_skip
        kind = consume_skip()
        if kind == "rok" and not self.switch_rok_accounts:
            self._log("[Account] Cannot skip a RoK account when RoK switching is disabled")
        elif kind == "gmail" and not self.switch_gmail:
            self._log("[Gmail] Cannot skip Gmail when Gmail switching is disabled")
        elif kind:
            raise _SkipAccount(kind)

    def _run_account_with_skip(
        self, *, expected_account_name: str | None = None, index: int | None = None,
    ) -> tuple[FarmContext, str | None]:
        context = self.context
        failure = None
        errors = ErrorScreenshots(self.game, self._log)
        gmail = self._current_gmail_for_progress
        errors.identify(account=account_name_without_guild(expected_account_name or ""), index=index,
                        gmail=(gmail.email or gmail.label()) if gmail else None)
        self._character_errors = errors

        def save_failure() -> None:
            nonlocal failure
            if not context.failed_actions and not context.restart_count and not context.needs_healing:
                return
            name = context.account_name
            if not name or name == _CURRENT_ACCOUNT_NAME:
                name = account_name_without_guild(expected_account_name or "")
            updated = CharacterFailure(
                name=name or _UNKNOWN_ROK_CHARACTER,
                gmail=self._current_gmail_for_progress,
                index=index,
                actions=list(context.failed_actions),
                restart_count=context.restart_count,
                needs_healing=context.needs_healing,
                healing_result=context.healing_result,
            )
            if failure is None:
                failure = updated
                self._character_failures.append(failure)
            elif updated != failure:
                failure.name = updated.name
                failure.actions = updated.actions
                failure.restart_count = updated.restart_count
                failure.needs_healing = updated.needs_healing
                failure.healing_result = updated.healing_result
            else:
                return
            self._save_session_summary()

        self._save_current_character_failure = save_failure
        try:
            with errors.activate():
                self._check_skip_request()
                context = self._run_one_account(expected_account_name=expected_account_name)
                self._check_skip_request()
                return context, None
        except _SkipAccount as request:
            self.context.last_error = None
            tag = "Gmail" if request.kind == "gmail" else "Account"
            self._log(f"Skipping current {request.kind.upper()} account at user request", tag)
            return self.context, request.kind
        finally:
            self._save_current_character_failure = None
            if context.account_name not in (None, _CURRENT_ACCOUNT_NAME):
                errors.identify(account=context.account_name)
            save_failure()

    def _farm_linked_characters(self) -> tuple[FarmContext, int, int]:
        """Run the selected actions for each in-scope character in the current Gmail.

        Returns the last context, the number of characters farmed, and the
        number of armies dispatched.
        """

        completion = "Finished farming" if self.farm_resources else "Finished enabled routines for"
        if not self.switch_rok_accounts:
            self.context = FarmContext()
            expected_name = None
            index = None
            if self.switch_gmail:
                expected_name = AccountSwitcher(
                    self.game, self.detector, log=self._log,
                ).select_first_starred()
                index = 0
            context, skipped = self._run_account_with_skip(
                expected_account_name=expected_name, index=index,
            )
            if skipped == "gmail":
                return context, 0, context.armies_dispatched
            total_dispatched = context.armies_dispatched
            if context.last_error:
                return context, 0, total_dispatched
            if (context.failed_actions or context.restart_count or context.needs_healing) and index is None:
                self._identify_single_character_failure(self._character_failures[-1])
            scope = "first starred RoK account in this Gmail" if self.switch_gmail else "current RoK account only"
            self._log(f"[Account] {completion} {context.account_name}; {scope}")
            return context, 1, total_dispatched

        traversal = AccountTraversal()
        identity = self._current_gmail_for_progress
        rotation = self._progress_rotation
        saved = rotation.get_character_progress(identity) if identity is not None and rotation is not None else None
        previously_farmed = rotation.character_farmed_count(identity) if saved else 0
        farmed_accounts = 0

        def record_position(index, total, direction):
            if identity is not None and rotation is not None and index is not None and direction in (-1, 1):
                rotation.set_character_progress(identity, index, total, direction)
                entry = rotation.get_character_progress(identity)
                entry["farmed_count"] = previously_farmed + farmed_accounts
                entry["skipped_index"] = traversal.skipped_index
                if traversal.skipped_index == index and traversal.current_index == index:
                    entry["next_index"] = (0 if direction == 1 else total - 1) if total is not None else None
                else:
                    entry["next_index"] = traversal.next_target_index()
                entry["resume_ready"] = True
                rotation.save()
                self._log(GMAIL_PROGRESS_UPDATED)

        def record_initial_position(index, total, direction):
            if self._character_errors is not None:
                self._character_errors.identify(index=index)
            if context.failed_actions or context.restart_count or context.needs_healing:
                failure = self._character_failures[-1]
                failure.index = index
                if failure.name == _UNKNOWN_ROK_CHARACTER and traversal.initial_account_name:
                    failure.name = account_name_without_guild(traversal.initial_account_name)
                self._save_session_summary()
            record_position(index, total, direction)

        def record_selected_position():
            if identity is not None and rotation is not None:
                entry = rotation.get_character_progress(identity)
                if entry is not None:
                    entry["current_index"] = traversal.current_index
                    rotation.save()
                    self._log(GMAIL_PROGRESS_UPDATED)

        resumed_name = None
        if saved is not None and _can_resume_character_traversal(saved):
            traversal, target = _saved_character_target(saved)
            if target is None:
                self._log("[Account] Saved RoK traversal is complete")
                return self.context, 0, 0
            if not isinstance(target, int) or traversal.direction not in (-1, 1):
                raise RuntimeError("Saved RoK progress is invalid; reset progress to start over")
            self._log(f"[Account] Resuming saved RoK account position {target + 1}")
            resumed_name = AccountSwitcher(self.game, self.detector, log=self._log).switch_to_next(
                traversal, resume_target=target, completed_index=saved.get("index"))
            if resumed_name is None:
                # The visible list can invalidate an old saved target (e.g.
                # account 2 when this Gmail has only one starred character).
                # None means traversal is complete, not "farm the current
                # screen". GmailSwitcher closes the list before rotating.
                self._log("[Account] RoK character traversal complete; finishing this Gmail")
                self.context = FarmContext()
                return self.context, 0, 0
            record_selected_position()

        total_dispatched = 0
        expected_account_name: str | None = resumed_name
        while True:
            self.context = FarmContext()
            context, skipped = self._run_account_with_skip(
                expected_account_name=expected_account_name,
                index=traversal.current_index,
            )
            total_dispatched += context.armies_dispatched
            if skipped == "gmail":
                return context, farmed_accounts, total_dispatched
            if context.last_error:
                return context, farmed_accounts, total_dispatched

            farmed_accounts += 1
            self._log(
                f"[Account] {completion} {context.account_name}; "
                f"{farmed_accounts} account(s) handled this run"
            )

            if traversal.direction is not None:
                record_position(traversal.current_index, traversal.total_accounts, traversal.direction)

            if not traversal.has_more_accounts():
                context.last_error = None
                return context, farmed_accounts, total_dispatched

            next_name = AccountSwitcher(
                self.game,
                self.detector,
                log=self._log,
            ).switch_to_next(traversal, on_initialized=record_initial_position)
            if next_name is None:
                context.last_error = None
                return context, farmed_accounts, total_dispatched
            expected_account_name = next_name
            record_selected_position()

    def _open_world_map_directly(self) -> tuple[Path, ScreenDetection]:
        """Enter the world map only from a recognized city view."""
        return self._enter_world_map(*self._read_screen())

    def farm_current_alliance_node(self) -> int:
        """Attempt an alliance march outside the account rotation workflow."""
        _, detection = self._open_world_map_directly()
        if detection.state is not ScreenState.WORLD_MAP:
            raise FarmingError("Open City or World View before farming the alliance node")

        self.game.wait(_MARCH_LIST_SETTLE_DELAY)
        for attempt in range(_MAX_ACTION_ATTEMPTS):
            detection = self.detector.detect(
                self.game.screenshot(), read_account=False, read_armies=True,
                candidate_states=FARMING_SCREEN_STATES, resource_details=frozenset(),
            )
            if detection.state is ScreenState.WORLD_MAP and detection.armies_out is not None:
                armies_out = detection.armies_out
                if armies_out >= 5:
                    self._log("All 5 march slots are in use. Skipping the alliance node.", "Alliance")
                    return 0
                sent, _ = self._send_alliance_march(_CURRENT_ACCOUNT_NAME, armies_out)
                return sent
            if attempt < _MAX_ACTION_ATTEMPTS - 1:
                self.game.wait(_ACTION_RETRY_DELAY)
        raise FarmingError("Could not confirm the world-map march count")

    def _send_alliance_march(self, account_name: str, armies_out: int) -> tuple[int, bool]:
        from rok_automation.automation.alliance_resource import AllianceResourceFarmer

        self._log(f"[Alliance] {account_name} has {armies_out}/5 marches out. Checking whether the alliance node is eligible.")
        runner = AllianceResourceFarmer(self.game, self.detector, log=self._log)
        sent = runner.run(account_name)
        if not sent and not runner.march_attempted:
            self._log(f"[Alliance] {account_name} did not send a march to the alliance node.")
        return sent, runner.march_attempted

    def _enter_world_map(
        self, screenshot: Path, detection: ScreenDetection,
    ) -> tuple[Path, ScreenDetection]:
        for _attempt in range(_MAX_ACTION_ATTEMPTS):
            if detection.state is not ScreenState.CITY:
                break
            self._transition(FarmState.OPEN_WORLD_MAP, "Opening the world map from City")
            changed = self._press_and_wait(
                screenshot, detection, _NAVIGATION_TEMPLATES / "city_map_button.png",
                confidence_threshold=VIEW_TOGGLE_MIN_CONFIDENCE,
                change_timeout=self._budget(_CITY_TO_MAP_TIMEOUT),
            )
            if changed is not None and changed[1].state is ScreenState.WORLD_MAP:
                return changed
            self.game.wait(_ACTION_RETRY_DELAY)
            screenshot, detection = self._read_screen()
        return screenshot, detection

    def _should_claim_daily_rewards(self) -> bool:
        """Whether this account should have its daily rewards claimed.

        The option can be switched on while the run is going, so the
        setting is read again for every account instead of only once at
        the start.
        """

        if self.daily_rewards:
            return True
        if self.daily_rewards_flag_path is None:
            return False

        from rok_automation.game.flags import daily_rewards_enabled

        if daily_rewards_enabled(self.daily_rewards_flag_path):
            if not self._daily_rewards_enabled_before:
                self._log(
                    "[Rewards] Daily rewards switched on; they will be claimed from the "
                    "next account"
                )
                self._daily_rewards_enabled_before = True
            return True

        if self._daily_rewards_enabled_before:
            self._log("[Rewards] Daily rewards switched off; skipping the claim")
            self._daily_rewards_enabled_before = False
        return False

    def _remember_farmed_node(self, coordinates: tuple[int, int] | None) -> None:
        """Persist a farmed node so later cycles do not march back to it."""

        account_name = self._node_history_account()
        if coordinates is None or not account_name:
            return
        try:
            remember_farmed_node(account_name, coordinates)
        except (OSError, ValueError) as exc:
            self._log(f"[Warning] Could not save recent node {coordinates}: {exc}")
            report_failure(self.game, "farm progress", reason=str(exc), log=self._log)

    def _node_history_account(self) -> str | None:
        name = self.context.account_name
        if name == _CURRENT_ACCOUNT_NAME and self.resource_override is not None:
            return None
        return name

    def _run_one_account(
        self,
        *,
        expected_account_name: str | None = None,
    ) -> FarmContext:
        self._invalidate_observations()
        stats = PerformanceStats()
        started = time.perf_counter()
        with collect_performance(stats):
            try:
                return self._farm_account(expected_account_name=expected_account_name)
            except _SkipAccount:
                raise
            except Exception as exc:
                kind = "march" if isinstance(exc, UnconfirmedMarchError) else "farm"
                report_failure(self.game, kind, reason=str(exc), log=self._log)
                self._reported_exception = exc
                raise
            finally:
                elapsed = time.perf_counter() - started
                snapshot = stats.snapshot()
                self.session_performance.append({
                    "account": self.context.account_name,
                    "elapsed_seconds": round(elapsed, 3),
                    "operations": snapshot,
                })
                self._save_session_summary(status="running")
                self._invalidate_observations()

    def _invalidate_observations(self) -> None:
        self._next_world_screen = None
        self._stockpile_cache = None
        self._selected_resource = None
        self._resource_levels.clear()

    def _farm_account(
        self,
        *,
        expected_account_name: str | None = None,
    ) -> FarmContext:
        self._transition(FarmState.DETECT_ACCOUNT)
        claimer = None
        if self._should_claim_daily_rewards():
            self._transition(FarmState.CLAIM_DAILY_REWARD)
            from rok_automation.automation.daily_reward import DailyRewardClaimer

            claimer = DailyRewardClaimer(
                self.game,
                self.detector,
                log=self._log,
            )
            if not claimer.claim_all():
                self.context.failed_actions.append("Collect Daily Rewards")
                if self._save_current_character_failure is not None:
                    self._save_current_character_failure()
            self.game.wait(_POST_REWARD_SETTLE_DELAY)

        if not self.farm_resources and not self.alliance_resource:
            self.context.account_name = (
                account_name_without_guild(expected_account_name or "") or _CURRENT_ACCOUNT_NAME
            )
            self._check_skip_request()
            self._run_enabled_city_tasks()
            self._transition(FarmState.COMPLETE)
            return self.context

        if claimer is not None:
            screenshot, detection = self._open_world_map_directly()
            if detection.state not in {ScreenState.CITY, ScreenState.WORLD_MAP}:
                if not claimer.ensure_city_view():
                    raise FarmingError("Could not return to City after daily rewards")
                screenshot, detection = self._open_world_map_directly()
        elif expected_account_name is None:
            screenshot, detection = self._open_world_map_directly()
        else:
            screenshot, detection = self._read_screen()
            for _attempt in range(_MAX_ACTION_ATTEMPTS - 1):
                if detection.state is not ScreenState.UNKNOWN:
                    break
                self.game.wait(_ACTION_RETRY_DELAY)
                screenshot, detection = self._read_screen()
            screenshot, detection = self._enter_world_map(screenshot, detection)

        if detection.state is ScreenState.CITY:
            raise FarmingError("Could not confirm the world map after tapping the City map button")

        queue_was_full = detection.state is ScreenState.MARCH_QUEUE_FULL
        if queue_was_full:
            screenshot, detection = self._dismiss_full_march_queue()

        world_flow_states = {
            ScreenState.WORLD_MAP,
            ScreenState.RESOURCE_SEARCH,
            ScreenState.RESOURCE_FOUND,
            ScreenState.NEW_TROOPS_PROMPT,
            ScreenState.TROOP_COMPOSITION,
        }
        if detection.state not in world_flow_states:
            raise FarmingError(
                f"Start farming from the city or world map; detected {detection.state.value}"
            )
        if detection.state is ScreenState.WORLD_MAP and auto_heal_enabled():
            self._read_first_stockpiles(screenshot)

        read_account = self.resource_override is None
        world_detection = self.detector.detect(
            screenshot,
            read_account=read_account,
            read_armies=True,
            candidate_states={ScreenState.WORLD_MAP},
        )
        observed_identity = None
        checked_after_settle = False
        for _attempt in range(_MAX_ACTION_ATTEMPTS - 1):
            if queue_was_full or detection.state is not ScreenState.WORLD_MAP:
                break
            count = world_detection.armies_out if world_detection.state is ScreenState.WORLD_MAP else None
            if count is not None and (count > 0 or checked_after_settle):
                break
            if observed_identity is None and world_detection.account_name and world_detection.preferred_resource:
                observed_identity = world_detection
            # The map button may appear before the right-side march list after login.
            self.game.wait(_MARCH_LIST_SETTLE_DELAY if count == 0 else _ACTION_RETRY_DELAY)
            checked_after_settle |= count == 0
            screenshot = self.game.screenshot()
            world_detection = self.detector.detect(
                screenshot,
                read_account=read_account and observed_identity is None,
                read_armies=True,
                candidate_states={ScreenState.WORLD_MAP},
            )

        if world_detection.state is ScreenState.WORLD_MAP:
            if read_account:
                identity = observed_identity or world_detection
                self.context.account_name = identity.account_name
                self.context.preferred_resource = identity.preferred_resource
            armies_out = world_detection.armies_out
        else:
            # Started mid-flow (e.g. search menu, gather prompt, or march screen
            # already open): still read the account label/army count if visible,
            # and default armies_out to 0 so _farm_one_army continues from the
            # current screen state.
            color_frame = load_color_frame(screenshot)
            if color_frame is not None:
                from rok_automation.vision.account_label import (
                    read_account_label,
                    read_army_count,
                    read_march_queue_count,
                )

                if read_account:
                    account_name, preferred_resource = read_account_label(color_frame)
                    self.context.account_name = account_name
                    self.context.preferred_resource = preferred_resource
                armies_out = (
                    read_march_queue_count(color_frame)
                    if detection.state is ScreenState.NEW_TROOPS_PROMPT
                    else read_army_count(color_frame)
                )
                if armies_out is None:
                    armies_out = 0
            else:
                armies_out = 0
        if queue_was_full:
            armies_out = 5
        if self.resource_override is not None:
            self.context.preferred_resource = self.resource_override
        if expected_account_name:
            if not self.context.account_name:
                self.context.account_name = (
                    account_name_without_guild(expected_account_name)
                    or expected_account_name
                )
            if self.context.preferred_resource is None:
                self.context.preferred_resource = resource_for_account(
                    expected_account_name
                )
        if not self.context.account_name:
            self.context.account_name = _CURRENT_ACCOUNT_NAME
        if self._save_current_character_failure is not None:
            self._save_current_character_failure()
        if self.farm_resources and self.context.preferred_resource is None:
            stockpiles = self.context.first_stockpiles
            if stockpiles is None:
                stockpiles = self._read_stockpiles(screenshot)
            chosen = lowest_stockpile_resource(stockpiles)
            if chosen is not None:
                self.context.preferred_resource = chosen
                self._log(
                    f"[Farm] No resource keyword in {self.context.account_name!r}; "
                    f"selected {chosen.value} — lowest top-bar stockpile "
                    f"({format_resource_amount(stockpiles[chosen] or 0)})"
                )
            else:
                self.context.preferred_resource = random_preferred_resource(
                    self.rng
                )
                self._log(
                    f"[Farm] No resource keyword in {self.context.account_name!r} "
                    "and the top-bar stockpiles were unreadable; randomly "
                    f"selected {self.context.preferred_resource.value} "
                    "(Gold weighted higher)"
                )
        if armies_out is None:
            raise FarmingError(
                "Could not read the world-map troop counter (x/5); "
                "not dispatching without knowing the available army slots"
            )
        if detection.state in {ScreenState.CITY, ScreenState.WORLD_MAP}:
            self._check_skip_request()
        self.context.starting_armies_out = armies_out
        account_name = self.context.account_name
        if not (self.alliance_resource or alliance_resource_enabled()):
            self._log(f"[Alliance] {account_name} is skipping the alliance node because alliance farming is disabled.")
        elif armies_out > 0:
            self._log(
                f"[Alliance] {account_name} is skipping the alliance node because "
                f"{armies_out}/5 marches are already out."
            )
        elif detection.state is not ScreenState.WORLD_MAP:
            self._log(f"[Alliance] Skipping alliance node: started in {detection.state.value}, not World View")
            report_failure(self.game, "alliance res", screenshot=screenshot, log=self._log)
        elif world_detection.state is not ScreenState.WORLD_MAP:
            self._log("[Alliance] Skipping alliance node: could not confirm the world-map troop count")
            report_failure(self.game, "alliance res", screenshot=screenshot, log=self._log)
        else:
            sent, march_attempted = self._send_alliance_march(account_name, armies_out)
            self.context.armies_dispatched += sent
            # Keep the resource/name read over our own city. The camera now
            # points at the alliance node, so do not identify the account again.
            screenshot = self.game.screenshot()
            after = self.detector.detect(
                screenshot, read_account=False, read_armies=True,
                candidate_states={ScreenState.WORLD_MAP, ScreenState.MARCH_QUEUE_FULL},
            )
            if after.state is ScreenState.MARCH_QUEUE_FULL:
                self._dismiss_full_march_queue()
            # Reserve the slot even if the game hasn't updated its counter yet.
            alliance_slots = int(bool(sent or march_attempted))
            armies_out = max(armies_out + alliance_slots, after.armies_out or 0)
            self._next_world_screen = None
        if not self.farm_resources:
            self._run_enabled_city_tasks()
            self._transition(FarmState.COMPLETE)
            return self.context

        dispatch_limit = min(
            self.max_armies,
            5 - armies_out,
        )

        self._log(
            f"[Account] {self.context.account_name}; preferred resource: "
            f"{self.context.preferred_resource.value}"
        )
        self._log(
            f"[Troops] Armies already marching: {armies_out}/5; "
            f"available slots: {5 - armies_out}"
        )
        if dispatch_limit == 0:
            self._run_enabled_city_tasks(post_farming=True)
            self._transition(
                FarmState.COMPLETE,
                "[Troops] All 5 army slots are already in use; nothing to dispatch",
            )
            return self.context

        # The search dialog retains its resource choice after it is closed.
        # Remember that choice for this run and only click a different type.
        self._selected_resource = None
        self._resource_levels = {}
        # A failed level stays unavailable for later armies in this run.
        highest_candidate_level = {
            resource: RESOURCE_LEVELS[0] for resource in Resource
        }
        seen_resource_coordinates: set[tuple[int, int]] = set()
        # Nodes this account farmed in earlier cycles are remembered too:
        # the search can return the same node after the march that went
        # there has arrived, when its route is no longer visible.
        history_account = self._node_history_account()
        if history_account:
            seen_resource_coordinates.update(load_recent_farmed_nodes(history_account))

        for army_number in range(1, dispatch_limit + 1):
            total_army_number = armies_out + army_number
            started = time.perf_counter()
            try:
                dispatched = self._farm_one_army(
                    total_army_number,
                    highest_candidate_level,
                    seen_resource_coordinates,
                )
            except _MarchQueueFull:
                self._dismiss_full_march_queue()
                self._check_skip_request()
                break
            elapsed = time.perf_counter() - started
            record_event("dispatch" if dispatched else "exhausted_search", elapsed)
            if not dispatched:
                self._log(
                    "[Search] No available resource location found for any supported "
                    "resource at levels 8–5",
                )
                break
            self._check_skip_request()

        self._run_enabled_city_tasks(post_farming=True)
        acc_total = self.context.grand_total_farmed
        yield_str = f" (+{acc_total:,} resources)" if acc_total > 0 else ""
        self._transition(
            FarmState.COMPLETE,
            f"[Troops] Dispatched {self.context.armies_dispatched} new armies{yield_str}; "
            f"started with {self.context.starting_armies_out}/5 already marching",
        )
        return self.context

    def _dismiss_full_march_queue(self) -> tuple[Path, ScreenDetection]:
        """Tap the map outside the troop picker and verify it closed."""

        self._log("[Troops] March queue is full (5/5); closing the troop picker")
        for _attempt in range(_MAX_ACTION_ATTEMPTS):
            self.game.tap(384, 252)
            self.game.wait(_ACTION_RETRY_DELAY)
            screenshot, detection = self._read_screen()
            if detection.state is ScreenState.CITY:
                screenshot, detection = self._enter_world_map(screenshot, detection)
            if detection.state is ScreenState.WORLD_MAP:
                return screenshot, detection
            if detection.state is not ScreenState.MARCH_QUEUE_FULL:
                break
        raise FarmingError("Could not return to the world map after closing the full march queue")

    def _run_enabled_city_tasks(self, *, post_farming: bool = False) -> None:
        """Return to the city and perform the currently enabled chores."""

        collect_resources = city_resources_enabled()
        forge_material = forge_material_to_produce()
        collect_pumpkin = event_pumpkin_enabled()
        auto_heal = auto_heal_enabled()
        account_checkpoint = post_farming or not self.farm_resources
        alliance_help = account_checkpoint and alliance_help_enabled()
        buy_vip = account_checkpoint and vip_shop_enabled()
        if not (
            collect_resources or forge_material is not None or collect_pumpkin
            or auto_heal or alliance_help or buy_vip
        ):
            return

        enabled_actions = []
        if collect_resources:
            enabled_actions.append(COLLECT_CITY_RESOURCES)
        if forge_material is not None:
            enabled_actions.append(AUTO_FORGE_MATERIAL)
        if collect_pumpkin:
            enabled_actions.append(COLLECT_EVENT_PUMPKIN)
        if buy_vip:
            enabled_actions.append(BUY_VIP_MATERIAL_CHESTS)
        successes: set[str] = set()
        try:
            self._run_city_tasks_from_current_screen(
                collect_resources=collect_resources, forge_material=forge_material,
                on_success=successes.add, alliance_help=alliance_help, buy_vip=buy_vip,
                collect_pumpkin=collect_pumpkin, auto_heal=auto_heal,
            )
        finally:
            self.context.failed_actions.extend(action for action in enabled_actions if action not in successes)
            if self._save_current_character_failure is not None:
                self._save_current_character_failure()

    def _run_city_tasks_from_current_screen(
        self, *, collect_resources: bool, forge_material: str | None,
        on_success: Callable[[str], None] | None = None,
        alliance_help: bool = False,
        buy_vip: bool = False,
        collect_pumpkin: bool = False,
        auto_heal: bool = False,
    ) -> None:
        """Reach the city and run the requested city tasks."""

        from rok_automation.automation.daily_reward import DailyRewardClaimer

        vip_shop = VipShopRunner(self.game, self.detector, log=self._log) if buy_vip else None

        try:
            returned = DailyRewardClaimer(
                self.game, self.detector, log=self._log, log_tag="City",
            ).ensure_city_view(max_attempts=3)
        except (OSError, RuntimeError, ValueError, cv2.error) as exc:
            self._log(f"[City] Could not return to City View; skipping city tasks: {exc}")
            returned = False
        else:
            if not returned:
                self._log("[City] Could not reach City View; skipping city tasks")
        if not returned:
            if collect_resources:
                report_failure(self.game, "city res", reason="City View unavailable", log=self._log)
            if forge_material is not None:
                report_failure(self.game, "forge", reason="City View unavailable", log=self._log)
            if collect_pumpkin:
                report_failure(self.game, "event pumpkin", reason="City View unavailable", log=self._log)
            if auto_heal:
                report_failure(self.game, "troop heal", reason="City View unavailable", log=self._log)
            if alliance_help:
                report_failure(self.game, "alliance help", reason="City View unavailable", log=self._log)
            if vip_shop is not None:
                vip_shop.save_failure_frame()
            return

        zoom = None
        healing_checked = False

        def zoom_for_tasks() -> CityZoomResult:
            result = prepare_city_zoom(self.game, self.detector, log=self._log)
            if not result.ready:
                reason = "Shared City zoom failed"
                self._log(f"[City] {reason}; skipping tasks that need it")
                for enabled, task in (
                    (collect_pumpkin, "event pumpkin"), (collect_resources, "city res"),
                    (forge_material is not None, "forge"), (buy_vip, "vip shop"),
                ):
                    if enabled:
                        report_failure(self.game, task, screenshot=result.screenshot, reason=reason, log=self._log)
            return result

        def mark_needs_healing() -> bool:
            if self.context.needs_healing:
                return False
            self.context.needs_healing = True
            if auto_heal:
                result = TroopHealer(
                    self.game, self.detector, log=self._log,
                    read_stockpiles=self._read_first_stockpiles,
                ).heal()
                self.context.healing_result = result.status
                if self._save_current_character_failure is not None:
                    self._save_current_character_failure()
            return auto_heal

        if collect_pumpkin:
            zoom = zoom_for_tasks()
            if zoom.ready:
                checked = run_event_pumpkin(
                    self.game, self.detector, log=self._log,
                    on_needs_healing=None if self.context.needs_healing else mark_needs_healing,
                )
                healing_checked = True
                if checked and on_success is not None:
                    on_success(COLLECT_EVENT_PUMPKIN)

        if alliance_help:
            try:
                run_alliance_help(self.game, self.detector, log=self._log)
            except (OSError, RuntimeError, ValueError) as exc:
                report_failure(self.game, "alliance help", reason=str(exc), log=self._log)
                self._log(f"[Alliance Help] Skipped: {exc}")

        if zoom is None and (collect_resources or forge_material is not None or buy_vip):
            zoom = zoom_for_tasks()
        if zoom is not None and zoom.ready and (collect_resources or forge_material is not None):
            self._run_city_tasks(
                collect_resources=collect_resources,
                forge_material=forge_material,
                on_success=on_success,
                zoom_out=False,
                on_needs_healing=None if self.context.needs_healing else mark_needs_healing,
            )
            healing_checked = True
        if not healing_checked and not self.context.needs_healing:
            try:
                screenshot = self.game.screenshot()
                if (
                    self.detector.detect(
                        screenshot, read_account=False, candidate_states={ScreenState.CITY},
                    ).state is ScreenState.CITY
                    and check_hospital_healing(screenshot, log=self._log)
                ):
                    mark_needs_healing()
            except (OSError, RuntimeError, ValueError, cv2.error):
                pass
        if zoom is None:
            return
        if zoom.ready:
            if vip_shop is None:
                return
            result = vip_shop.run(zoom_out=False, allow_zoom_retry=not zoom.returned_from_world)
            if result.completed and on_success is not None:
                on_success(BUY_VIP_MATERIAL_CHESTS)
            if result.navigation_ready:
                return
            self._log("[VIP Shop] Returning to normal navigation recovery")

        try:
            self._read_screen()
        except (OSError, RuntimeError, ValueError, cv2.error) as exc:
            self._log(f"[City] Navigation recovery did not complete: {exc}")

    def _run_city_tasks(
        self,
        *,
        collect_resources: bool,
        forge_material: str | None,
        on_success: Callable[[str], None] | None = None,
        zoom_out: bool = True,
        on_needs_healing: Callable[[], bool | None] | None = None,
    ) -> None:
        """Run optional city chores without letting a missed icon stop the run."""

        activities = []
        if collect_resources:
            activities.append("collect resources")
        if forge_material:
            activities.append(f"forge {forge_material.title()}")
        self._log("[City] Checking city tasks: " + ", ".join(activities))
        try:
            CityTaskRunner(
                self.game,
                self.detector,
                log=self._log,
            ).run(
                collect_resources=collect_resources,
                forge_material=forge_material,
                on_success=on_success,
                zoom_out=zoom_out,
                on_needs_healing=on_needs_healing,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            self._log(f"[City] City tasks skipped: {exc}")

    def _farm_one_army(
        self,
        army_number: int,
        highest_candidate_level: dict[Resource, int],
        seen_resource_coordinates: set[tuple[int, int]],
    ) -> bool:
        """Send one army by following the farming flow from whatever screen is up.

        Flow: city → (map button) → world map → (search button) → search menu
        → (resource, level, Tìm kiếm) → resource found → (Thu thập) →
        Quân mới → Hành quân → world map.

        Every iteration first identifies the current screen and then performs
        only the step that belongs to that screen. If a step fails (missed
        click, timeout, unexpected screen), the next iteration re-identifies
        the screen and continues from there instead of stopping.

        Returns ``True`` when the army was dispatched and ``False`` when no
        target in the search plan had an available node.
        """

        target_list: list[SearchTarget] = list(search_plan(
            self.context.preferred_resource,
            rng=self.rng,
        ))
        target_index = 0
        fallback_ordered = False
        pending_result: tuple[Path, ScreenDetection] | None = None
        pending_screen: tuple[Path, ScreenDetection] | None = None
        require_verified_search = self.resource_override is not None
        reserve_recoveries = 0
        recoveries = 0
        unknown_reads = 0
        last_error = "none"

        def current_target() -> SearchTarget:
            return target_list[min(target_index, len(target_list) - 1)]

        def skip_unavailable_targets() -> None:
            nonlocal target_index
            while (
                target_index < len(target_list)
                and target_list[target_index].level
                > highest_candidate_level[target_list[target_index].resource]
            ):
                target_index += 1

        for _step in range(_MAX_ARMY_STEPS):
            if recoveries > _MAX_RECOVERY_ATTEMPTS:
                raise FarmingError(
                    f"Could not recover the farming flow for army {army_number}/5 "
                    f"after {_MAX_RECOVERY_ATTEMPTS} attempts; last error: {last_error}"
                )
            try:
                if pending_result is not None:
                    # A search just opened a result; handle it directly.
                    screenshot, screen = pending_result
                elif pending_screen is not None:
                    screenshot, screen = pending_screen
                    pending_screen = None
                else:
                    screenshot, screen = self._read_screen()
                state = screen.state

                if state is ScreenState.MARCH_QUEUE_FULL:
                    raise _MarchQueueFull

                if state in {ScreenState.CHAT, ScreenState.MAILBOX, ScreenState.NETWORK_DISCONNECTED}:
                    # A navigation wait can hand us a popup directly, without
                    # passing through _read_screen's normal recovery first.
                    pending_result = None
                    pending_screen = (
                        self._read_screen(initial_screenshot=screenshot)
                        if state is ScreenState.NETWORK_DISCONNECTED else self._read_screen()
                    )
                    continue

                if state is ScreenState.UNKNOWN:
                    unknown_reads += 1
                    if unknown_reads > _MAX_UNKNOWN_READS:
                        raise FarmingError(
                            "Could not recognise the current screen "
                            f"({screen.evidence}); stopping safely"
                        )
                    self._log("Waiting for a recognisable screen…")
                    self.game.wait(_UNKNOWN_SCREEN_WAIT)
                    continue
                unknown_reads = 0

                if state is ScreenState.CITY:
                    self._transition(FarmState.OPEN_WORLD_MAP, "Opening the world map")
                    pending_screen = self._press_and_wait(
                        screenshot,
                        screen,
                        _NAVIGATION_TEMPLATES / "city_map_button.png",
                        confidence_threshold=VIEW_TOGGLE_MIN_CONFIDENCE,
                        change_timeout=self._budget(_CITY_TO_MAP_TIMEOUT),
                    )
                    continue

                if state is ScreenState.WORLD_MAP:
                    self._transition(FarmState.OPEN_SEARCH)
                    pending_screen = self._press_and_wait(
                        screenshot,
                        screen,
                        _NAVIGATION_TEMPLATES / "world_search_button.png",
                        confidence_threshold=WORLD_SEARCH_MIN_CONFIDENCE,
                        change_timeout=1.5,
                    )
                    continue

                if state is ScreenState.RESOURCE_SEARCH:
                    skip_unavailable_targets()
                    if target_index >= len(target_list):
                        return False
                    if (
                        not fallback_ordered
                        and target_list[target_index].resource
                        != self.context.preferred_resource
                    ):
                        # Refresh stockpiles when the preferred resource has
                        # no usable node. Preserve random order for ties and
                        # resources whose stockpile could not be read.
                        fallback_ordered = True
                        stockpiles = (
                            self._read_stockpiles(screenshot)
                            if screenshot is not None else {}
                        )
                        remaining = target_list[target_index:]
                        available = {
                            target.resource for target in remaining
                            if target.level <= highest_candidate_level[target.resource]
                        }
                        known = {
                            resource: amount for resource, amount in stockpiles.items()
                            if resource in available and amount is not None
                        }
                        if known:
                            remaining.sort(
                                key=lambda target: (
                                    target.resource not in known,
                                    known.get(target.resource, 0),
                                )
                            )
                            target_list[target_index:] = remaining
                            chosen = remaining[0].resource
                            self._log(
                                f"[Search] No usable {self.context.preferred_resource.value} node; "
                                f"trying {chosen.value} next — lowest readable "
                                f"available stockpile ({format_resource_amount(known[chosen])})"
                            )
                        else:
                            self._log(
                                "[Search] No fallback stockpiles could be read; "
                                "trying remaining resources in random order"
                            )
                    target = target_list[target_index]
                    self.context.current_target = target
                    self._transition(FarmState.SELECT_TARGET)
                    # Determine which resource tab is currently active on screen.
                    active_resource = screen.preferred_resource
                    if active_resource == target.resource:
                        # Desired resource is already selected and dialog is open.
                        # Do NOT click the icon again, as that toggles the box closed.
                        self._selected_resource = target.resource
                    else:
                        # Dialog is on a different tab (or closed); click to switch/open.
                        self._click_template(
                            _RESOURCE_BUTTONS[target.resource],
                            expected_state=ScreenState.RESOURCE_SEARCH,
                            confidence_threshold=0.62,
                            initial_screenshot=screenshot,
                        )
                        self._selected_resource = target.resource
                        screenshot = None
                    before_search_path, search_screen = self._set_search_level(
                        target.level,
                        initial_screenshot=screenshot,
                    )

                    self._transition(FarmState.SEARCH_RESOURCE)
                    if search_screen.bounds is None:
                        raise FarmingError("Could not locate Search on the verified resource panel")
                    before_search = load_color_frame(before_search_path)
                    if before_search is None:
                        raise FarmingError("Could not read the pre-search screenshot")
                    self._log(
                        f"[Search] Army {army_number}/5: searching for "
                        f"{target.resource.value} Lv{target.level}"
                    )
                    self.game.click(search_screen.bounds, before_search_path)
                    result_path, result = self._wait_for_search_result(before_search)
                    self._transition(FarmState.PROCESS_RESULT)

                    if result.state is ScreenState.NO_RESULT:
                        highest_candidate_level[target.resource] = min(
                            highest_candidate_level[target.resource],
                            target.level - 1,
                        )
                        self._log(
                            f"[Search] No {target.resource.value} Lv{target.level} node found"
                        )
                        target_index += 1
                        continue
                    pending_result = (result_path, result)
                    continue

                if (
                    require_verified_search
                    and pending_result is None
                    and state in _DISPATCH_BUTTONS
                ):
                    last_error = f"Unverified gather flow on the {state.value} screen"
                    self._log(f"[Troops] {last_error}; returning to resource search")
                    if state is ScreenState.RESOURCE_FOUND:
                        pending_screen = self._press_and_wait(
                            screenshot, screen, _NAVIGATION_TEMPLATES / "world_search_button.png",
                            confidence_threshold=WORLD_SEARCH_MIN_CONFIDENCE, change_timeout=1.5,
                        )
                    else:
                        from rok_automation.game.popups import back_out_of_unknown_menu

                        if not back_out_of_unknown_menu(self.game, self.detector, screenshot, log=self._log):
                            self.game.wait(_ACTION_RETRY_DELAY)
                    recoveries += 1
                    continue

                if state is ScreenState.RESOURCE_FOUND:
                    target = current_target()
                    from_search = pending_result is not None
                    if not from_search:
                        self._log("[Troops] Resource panel is open; continuing from Thu thập")
                    result = screen
                    pending_result = None
                    coordinates = result.resource_coordinates
                    if coordinates is None:
                        # One retry: the panel's X/Y text can fail to OCR
                        # on a single frame, and a node whose coordinates
                        # were never read can never be deduplicated.
                        # A new capture can replace the frame behind the old handle.
                        screenshot = None
                        try:
                            self.game.wait(_ACTION_RETRY_DELAY)
                            retry_screenshot = self.game.screenshot()
                            retry = self.detector.detect(
                                retry_screenshot,
                                read_account=False,
                                candidate_states={ScreenState.RESOURCE_FOUND},
                            )
                            if retry.state is ScreenState.RESOURCE_FOUND:
                                screenshot = retry_screenshot
                                result = retry
                                coordinates = retry.resource_coordinates
                        except OSError:
                            pass
                    duplicate_coordinates = next(
                        (
                            prior
                            for prior in seen_resource_coordinates
                            if coordinates is not None
                            and max(
                                abs(coordinates[0] - prior[0]),
                                abs(coordinates[1] - prior[1]),
                            ) <= 2
                        ),
                        None,
                    )
                    skip_reason: str | None = None
                    if duplicate_coordinates is not None:
                        # Search can return the same node after another army
                        # has already been assigned there, even when its
                        # route is not visible in this particular frame.
                        skip_reason = (
                            f"Already handled a node near X:{coordinates[0]} Y:{coordinates[1]}"
                        )
                    elif result.green_route_detected:
                        if coordinates is not None:
                            seen_resource_coordinates.add(coordinates)
                        skip_reason = "A gathering march is already headed to this node"
                    if skip_reason is not None:
                        highest_candidate_level[target.resource] = min(
                            highest_candidate_level[target.resource],
                            target.level - 1,
                        )
                        self._log(
                            f"[Search] {skip_reason}; skipping {target.resource.value} Lv{target.level}"
                        )
                        target_index += 1
                        self._transition(FarmState.OPEN_SEARCH)
                        fresh_path = self.game.screenshot()
                        pending_screen = self._press_and_wait(
                            fresh_path,
                            result,
                            _NAVIGATION_TEMPLATES / "world_search_button.png",
                            confidence_threshold=WORLD_SEARCH_MIN_CONFIDENCE,
                            change_timeout=1.5,
                        )
                        continue

                    if (
                        from_search and reserve_recoveries < _MAX_RESERVE_RECOVERIES and coordinates is not None
                        and screenshot is not None and result.bounds is not None
                        and preference_enabled("estimate_farming_time")
                    ):
                        frame = load_color_frame(screenshot)
                        if frame is not None and reserve_blocked_by_marker(frame, result.bounds):
                            reserve_recoveries += 1
                            self._log("[Search] Map marker covers the reserve. Panning up and reopening the node")
                            height, width = frame.shape[:2]
                            pending_result = self._reopen_node_after_pan(coordinates, width, height)
                            if pending_result is None:
                                require_verified_search = True
                                recoveries += 1
                                last_error = "Could not verify the same node after pan"
                                self._log(f"[Warning] {last_error}. Resuming resource search")
                            else:
                                reserve_recoveries = _MAX_RESERVE_RECOVERIES
                            continue

                    initial_node = (
                        (screenshot, result.bounds)
                        if screenshot is not None and result.bounds is not None else None
                    )
                    if self._dispatch_army(
                        target, army_number, coordinates=coordinates, initial_node=initial_node,
                    ):
                        if coordinates is not None:
                            seen_resource_coordinates.add(coordinates)
                            self._remember_farmed_node(coordinates)
                        return True
                    recoveries += 1
                    last_error = "gather flow fell back before Hành quân"
                    continue

                if state in {
                    ScreenState.NEW_TROOPS_PROMPT,
                    ScreenState.TROOP_COMPOSITION,
                }:
                    self._log(
                        f"[Troops] On the {state.value} screen; continuing the gather flow"
                    )
                    if self._dispatch_army(current_target(), army_number):
                        return True
                    recoveries += 1
                    last_error = "gather flow fell back before Hành quân"
                    continue

                raise FarmingError(f"No farming step for screen {state.value}")
            except FarmingError as error:
                pending_result = None
                pending_screen = None
                recoveries += 1
                last_error = str(error)
                # The resource choice may or may not have been applied.
                self._selected_resource = None
                self._resource_levels.clear()
                self._log(
                    f"[Warning] Step failed ({error}); checking which screen is showing "
                    f"and continuing from there ({recoveries}/{_MAX_RECOVERY_ATTEMPTS})"
                )
                self.game.wait(_ACTION_RETRY_DELAY)

        raise FarmingError(
            f"Army {army_number}/5 did not finish within {_MAX_ARMY_STEPS} steps; "
            f"last error: {last_error}"
        )

    def _reopen_node_after_pan(
        self, coordinates: tuple[int, int], width: int, height: int,
    ) -> tuple[Path, ScreenDetection] | None:
        """Move a covered node farther from the marker and verify each reopen."""
        center = width // 2, height // 2
        try:
            for leftward in (False, True):
                self.game.tap(width // 4, round(height * 0.60))
                closed = self._wait_for_dispatch_change(ScreenState.RESOURCE_FOUND)
                if closed is None or closed[1].state is not ScreenState.WORLD_MAP:
                    return None
                before = load_gray_frame(closed[0])
                if before is None:
                    return None
                y = round(height * 0.66)
                if leftward:
                    start, end = (round(width * 0.42), y), (round(width * 0.23), y)
                else:
                    start, end = (width // 3, y), (width // 3, round(height * 0.39))
                self.game.drag(start, end, closed[0], duration=0.55)
                self.game.wait(_NODE_PAN_SETTLE_DELAY)
                screenshot = self.game.screenshot()
                after_pan = self.detector.detect(
                    screenshot, read_account=False, candidate_states=FARMING_SCREEN_STATES,
                    resource_details=frozenset(),
                )
                if after_pan.state is not ScreenState.WORLD_MAP:
                    return None
                after = load_gray_frame(screenshot)
                if after is None:
                    return None
                center = locate_node_after_pan(before, after, center, leftward=leftward)
                if center is None:
                    return None
                self.game.tap(*center)
                reopened = self._wait_for_dispatch_change(
                    ScreenState.WORLD_MAP, expected_states=(ScreenState.RESOURCE_FOUND,),
                    read_found_details=True,
                )
                if reopened is None or reopened[1].state is not ScreenState.RESOURCE_FOUND:
                    return None
                if reopened[1].resource_coordinates != coordinates:
                    return None
                bounds = reopened[1].bounds
                if leftward or bounds is None:
                    return reopened
                frame = load_color_frame(reopened[0])
                if frame is None or not reserve_blocked_by_marker(frame, bounds):
                    return reopened
                self._log("[Search] Reserve still covered. Panning left and reopening the same node")
        except (AdbError, OSError, cv2.error):
            return None
        return None

    def _read_first_stockpiles(self, screenshot: Path) -> dict[Resource, int | None]:
        """Keep the first stockpile read for healing for the life of this character."""
        if self.context.first_stockpiles is None:
            self.context.first_stockpiles = self._read_stockpiles(screenshot)
        return self.context.first_stockpiles

    def _read_stockpiles(
        self,
        screenshot: Path,
    ) -> dict[Resource, int | None]:
        """Read the top-bar resource amounts from the current screenshot.

        Readable amounts are cached for at most 30 seconds within one account.
        An unreadable frame or a missing OCR engine yields an empty dict so
        the caller can fall back to the random resource choice.
        """

        cached = self._stockpile_cache
        if cached is not None and time.monotonic() - cached[0] < _STOCKPILE_CACHE_SECONDS:
            return dict(cached[1])
        color_frame = load_color_frame(screenshot)
        if color_frame is None:
            return {}
        try:
            amounts = read_resource_bar(color_frame)
            if self.context.first_stockpiles is None:
                self.context.first_stockpiles = dict(amounts)
            if any(amount is not None for amount in amounts.values()):
                self._stockpile_cache = (time.monotonic(), dict(amounts))
            return amounts
        except RuntimeError as error:
            self._log(f"[Warning] Could not read the top-bar stockpiles: {error}")
            return {}

    def _read_screen(self, *, initial_screenshot: Path | None = None) -> tuple[Path, ScreenDetection]:
        """Identify the current farming screen using fast ROI/pinned checks."""

        deadline = time.monotonic() + self._budget(_SCREEN_READ_TIMEOUT)
        previous: ScreenDetection | None = None
        screenshot = initial_screenshot if initial_screenshot is not None else self.game.screenshot()
        detection = ScreenDetection(ScreenState.UNKNOWN, 0.0, "no capture yet")
        from rok_automation.game.popups import (
            back_out_of_unknown_menu, close_chat, close_extended_view, close_mailbox,
            close_scout_manager, close_vip_reward,
        )
        popup_closes = 0
        reconnect_attempts = 0
        scans = 0
        unknown_scans = 0
        waiting_for_load = False
        restarting = False
        poll_delay = self.game.timing.poll_interval
        while True:
            scans += 1
            detection = self.detector.detect(
                screenshot, read_account=False, candidate_states=FARMING_SCREEN_STATES,
                context_key=self._selected_resource, resource_details={ScreenState.RESOURCE_FOUND},
            )
            if detection.state is ScreenState.NETWORK_DISCONNECTED:
                if detection.bounds is None or reconnect_attempts >= _MAX_NETWORK_RECONNECT_ATTEMPTS:
                    raise FarmingError("RoK could not reconnect after the network disconnect dialog")
                self._log("[Warning] RoK lost its network connection. Tapping Xác nhận and waiting to reconnect")
                self.game.click(detection.bounds, screenshot)
                self.game.wait(_NETWORK_RECONNECT_DELAY)
                reconnect_attempts += 1
                previous = None
                popup_closes = scans = unknown_scans = 0
                deadline = max(deadline, time.monotonic() + self._budget(_NETWORK_RECONNECT_TIMEOUT))
                screenshot = self.game.screenshot()
                continue
            if detection.state is ScreenState.LOADING:
                if not waiting_for_load:
                    waiting_for_load = True
                    deadline = time.monotonic() + ACCOUNT_LOAD_TIMEOUT
                    self._log("RoK is loading; waiting for City or World Map")
                if time.monotonic() >= deadline:
                    if restarting:
                        break
                    raise FarmingError("Timed out waiting for RoK to finish loading")
                previous = None
                self.game.wait(max(_ACTION_RETRY_DELAY, self.game.timing.poll_interval))
                screenshot = self.game.screenshot()
                continue
            if popup_closes < 3 and close_vip_reward(
                self.game, screenshot, detection, log=self._log,
            ):
                popup_closes += 1
                screenshot = self.game.screenshot()
                previous = None
                continue
            if detection.state in {ScreenState.CITY, ScreenState.WORLD_MAP, ScreenState.UNKNOWN} and popup_closes < 3:
                if close_extended_view(self.game, self.detector, screenshot, log=self._log):
                    popup_closes += 1
                    screenshot = self.game.screenshot()
                    previous = None
                    continue
            if detection.state is ScreenState.MAILBOX and popup_closes < 3:
                if close_mailbox(self.game, self.detector, screenshot, log=self._log):
                    popup_closes += 1
                    screenshot = self.game.screenshot()
                    previous = None
                    continue
            if detection.state is ScreenState.CHAT and popup_closes < 3:
                close_chat(self.game, screenshot, detection, log=self._log)
                popup_closes += 1
                screenshot = self.game.screenshot()
                previous = None
                continue
            if detection.state is ScreenState.UNKNOWN and popup_closes < 3:
                if close_scout_manager(self.game, self.detector, screenshot, log=self._log):
                    popup_closes += 1
                    screenshot = self.game.screenshot()
                    previous = None
                    continue
                if back_out_of_unknown_menu(
                    self.game, self.detector, screenshot, log=self._log,
                ):
                    popup_closes += 1
                    screenshot = self.game.screenshot()
                    previous = None
                    continue
            stable = (
                previous is not None
                and previous.state is detection.state
                and self._bounds_close(previous.bounds, detection.bounds)
            )
            eligible = detection.state in {ScreenState.CITY, ScreenState.WORLD_MAP} if restarting else (
                detection.state is not ScreenState.UNKNOWN
            )
            if eligible and (detection.confidence >= 0.80 or stable):
                if restarting:
                    self._log("Rise of Kingdoms is ready. Resuming farming on the current character")
                return screenshot, detection
            if detection.state is ScreenState.UNKNOWN:
                unknown_scans = unknown_scans + 1 if previous and previous.state is ScreenState.UNKNOWN else 1
            else:
                unknown_scans = 0
            previous = detection
            if time.monotonic() >= deadline and scans >= MIN_SCREEN_SCANS:
                if restarting:
                    break
                if detection.state is not ScreenState.UNKNOWN or self._restart_game is None or not restart_rok_enabled():
                    return screenshot, detection
                if unknown_scans >= MIN_SCREEN_SCANS:
                    self._log("Screen is still unrecognized. Restarting Rise of Kingdoms on this emulator")
                    self.context.restart_count += 1
                    if self._save_current_character_failure is not None:
                        self._save_current_character_failure()
                    report_failure(self.game, "unknown screen restart", screenshot=screenshot, log=self._log)
                    self._restart_game()
                    self._invalidate_observations()
                    restarting = waiting_for_load = True
                    deadline = time.monotonic() + ACCOUNT_LOAD_TIMEOUT
                    previous = None
                    popup_closes = scans = 0
                    poll_delay = max(_ACTION_RETRY_DELAY, poll_delay)
            self.game.wait(poll_delay)
            screenshot = self.game.screenshot()

        raise EmulatorError("Timed out waiting for City or World Map after restarting Rise of Kingdoms")

    def _press_and_wait(
        self,
        screenshot: Path | None,
        screen: ScreenDetection,
        template_path: Path,
        *,
        confidence_threshold: float,
        change_timeout: float | None = None,
    ) -> tuple[Path, ScreenDetection] | None:
        """Click a navigation button and wait until the screen moves on."""

        if change_timeout is None:
            change_timeout = self._budget(_STEP_CHANGE_TIMEOUT)
        opening_search = template_path.name == "world_search_button.png"
        opening_world = screen.state is ScreenState.CITY and template_path.name == "city_map_button.png"
        if opening_search:
            confidence_threshold = max(confidence_threshold, WORLD_SEARCH_MIN_CONFIDENCE)
        # The World Map detection already includes the search button on this frame.
        reuse_world = (
            screenshot is not None and screen.state is ScreenState.WORLD_MAP
            and screen.bounds is not None and screen.confidence >= confidence_threshold
        )
        if screenshot is None:
            screenshot = self.game.screenshot()
        hit = None
        button_template = template_path
        for scan in range(MIN_SCREEN_SCANS):
            if scan:
                self.game.wait(_ACTION_RETRY_DELAY)
                screenshot = self.game.screenshot()
            if opening_world:
                if scan:
                    view = self.detector.detect(
                        screenshot, read_account=False,
                        candidate_states={ScreenState.CITY, ScreenState.WORLD_MAP, ScreenState.LOADING},
                    )
                    if view.state is ScreenState.LOADING:
                        return self._read_screen(initial_screenshot=screenshot)
                    if view.state is ScreenState.WORLD_MAP:
                        return screenshot, view
                    if view.state is not ScreenState.CITY:
                        self._recover_search_mailbox(screenshot)
                        continue
                toggle = locate_view_toggle(self.detector, screenshot)
                if toggle is not None:
                    button_template, hit = toggle
                    break
            elif opening_search:
                view = screen if scan == 0 and reuse_world else self.detector.detect(
                    screenshot, read_account=False,
                    candidate_states={ScreenState.CITY, ScreenState.WORLD_MAP},
                )
                if view.state is ScreenState.CITY:
                    return screenshot, view
                if (
                    view.state is ScreenState.WORLD_MAP
                    and view.bounds is not None
                    and view.confidence >= confidence_threshold
                ):
                    hit = TemplateHit(view.confidence, view.bounds)
                    break
            else:
                hit = self.detector.locate_template(
                    screenshot,
                    template_path,
                    confidence_threshold=confidence_threshold,
                    context_key=self._selected_resource,
                )
            if hit is not None and hit.confidence >= confidence_threshold:
                break
            hit = None
            self._recover_search_mailbox(screenshot)
        if hit is None:
            if opening_search:
                from rok_automation.game.popups import close_extended_view
                if close_extended_view(self.game, self.detector, screenshot, log=self._log):
                    return self._read_screen()
            button_name = "the fortress or map button" if opening_world else template_path.name
            raise FarmingError(f"Could not locate {button_name} on the {screen.state.value} screen")
        self.game.click(hit.bounds, screenshot)
        next_expected = (
            (ScreenState.RESOURCE_SEARCH,)
            if opening_search
            else (ScreenState.WORLD_MAP,)
            if opening_world
            else ()
        )
        changed = self._wait_for_dispatch_change(
            screen.state,
            timeout=change_timeout,
            expected_states=next_expected,
            read_found_details=True,
        )
        if changed is not None and changed[1].confidence >= 0.80:
            return changed
        return None

    def _set_search_level(
        self,
        desired_level: int,
        *,
        initial_screenshot: Path | None = None,
    ) -> tuple[Path, ScreenDetection]:
        if desired_level not in RESOURCE_LEVELS:
            raise FarmingError(f"Unsupported resource level: {desired_level}")

        resource = self._selected_resource
        screenshot, detection = self._wait_for_search_menu_level(initial_screenshot=initial_screenshot)
        missed = 0
        for _ in range(max(RESOURCE_LEVELS) - 1 + _MAX_ACTION_ATTEMPTS):
            slider = detection.search_slider
            if slider is None:
                raise FarmingError("Could not verify the level slider on the search panel")
            current_level = slider.level
            if resource is not None:
                self._resource_levels[resource] = current_level
            if current_level == desired_level:
                return screenshot, detection

            increasing = current_level < desired_level
            control = slider.plus if increasing else slider.minus
            next_level = current_level + (1 if increasing else -1)
            self.game.click(control.bounds, screenshot)
            self.game.wait(_LEVEL_SETTLE_DELAY)

            screenshot, detection = self._wait_for_search_menu_level()
            if detection.resource_level == current_level:
                self.game.wait(_ACTION_RETRY_DELAY)
                screenshot, detection = self._wait_for_search_menu_level()
            if detection.resource_level == desired_level:
                if resource is not None:
                    self._resource_levels[resource] = desired_level
                return screenshot, detection
            if detection.resource_level == current_level:
                missed += 1
                record_event("level_retry")
                if missed >= _MAX_ACTION_ATTEMPTS:
                    break
            elif detection.resource_level == next_level:
                missed = 0
            else:
                raise FarmingError(f"Unexpected search level change from {current_level} to {detection.resource_level}")

        raise FarmingError(
            f"Could not set search level {desired_level}; menu shows {detection.resource_level}"
        )

    def _wait_for_search_menu_level(
        self,
        *,
        initial_screenshot: Path | None = None,
    ) -> tuple[Path, ScreenDetection]:
        """Wait briefly for the resource menu to finish opening or updating."""

        deadline = time.monotonic() + self._budget(_SEARCH_MENU_READY_TIMEOUT)
        last_detection = ScreenDetection(ScreenState.UNKNOWN, 0, "no search panel")
        attempts = 0
        next_screenshot = initial_screenshot
        while time.monotonic() < deadline or attempts < MIN_SCREEN_SCANS:
            attempts += 1
            screenshot = (
                next_screenshot
                if next_screenshot is not None
                else self.game.screenshot()
            )
            next_screenshot = None
            last_detection = self.detector.detect(
                screenshot,
                read_account=False,
                candidate_states={ScreenState.RESOURCE_SEARCH},
                context_key=self._selected_resource,
            )
            if last_detection.state is ScreenState.UNKNOWN:
                self._recover_search_mailbox(screenshot)
            if (
                last_detection.state is ScreenState.RESOURCE_SEARCH
                and last_detection.search_slider is not None
                and (self._selected_resource is None or last_detection.preferred_resource is self._selected_resource)
            ):
                return screenshot, last_detection
            self.game.wait(_ACTION_RETRY_DELAY)

        if last_detection.state is ScreenState.RESOURCE_SEARCH:
            raise FarmingError("Could not verify the selected resource and level slider")
        raise FarmingError(
            "Search menu did not become ready; "
            f"last detected screen was {last_detection.state.value}"
        )

    def _dispatch_army(
        self,
        target: SearchTarget,
        army_number: int,
        *,
        coordinates: tuple[int, int] | None = None,
        initial_node: tuple[Path, tuple[int, int, int, int]] | None = None,
    ) -> bool:
        """Drive Thu thập → Quân mới → Hành quân by re-reading the screen.

        Uses fast ROI/pinned-position checks and checks the expected next step
        in the chain first while preserving full fallback recovery if a click
        misses and lands on another screen.
        """

        self._transition(FarmState.SEND_TROOPS)
        deadline = time.monotonic() + self._budget(_DISPATCH_TIMEOUT)
        clicks = {state: 0 for state in _DISPATCH_BUTTONS}
        dispatched_at: datetime | None = None
        fallback_since: float | None = None
        last_state = ScreenState.UNKNOWN
        expected_next: tuple[ScreenState, ...] = (ScreenState.RESOURCE_FOUND,)
        pending_frame: tuple[Path, ScreenDetection] | None = None
        menu_backs = 0
        estimate_enabled = preference_enabled("estimate_farming_time")
        node_screen = (
            self._snapshot_gathering_screen(*initial_node)
            if estimate_enabled and initial_node is not None else None
        )
        earlier_node: GatheringScreen | None = None
        troop_screen: GatheringScreen | None = None

        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            if pending_frame is not None:
                screenshot, detection = pending_frame
                pending_frame = None
            else:
                screenshot = self.game.screenshot()
                detection = self.detector.detect(
                    screenshot, read_account=False,
                    candidate_states=_MAP_TRANSITION_STATES if dispatched_at else FARMING_SCREEN_STATES,
                    expected_states=expected_next, context_key=self._selected_resource,
                    resource_details=frozenset(),
                )
            last_state = detection.state

            if detection.state is ScreenState.NETWORK_DISCONNECTED:
                try:
                    self._read_screen(initial_screenshot=screenshot)
                except FarmingError as exc:
                    if dispatched_at is None:
                        raise
                    self._log(f"[Warning] {exc}")
                if dispatched_at is not None:
                    # Reconnecting may show the map even if the server never received March.
                    break
                return False
            if detection.state is ScreenState.MARCH_QUEUE_FULL and dispatched_at is None:
                raise _MarchQueueFull
            if dispatched_at is not None and detection.state is not ScreenState.WORLD_MAP:
                self.game.wait(self.game.timing.poll_interval)
                continue
            if detection.state is ScreenState.CHAT:
                from rok_automation.game.popups import close_chat
                if menu_backs < 3:
                    close_chat(self.game, screenshot, detection, log=self._log)
                    menu_backs += 1
                fallback_since = None
                self.game.wait(self.game.timing.poll_interval)
                continue
            if detection.state is ScreenState.MAILBOX:
                from rok_automation.game.popups import close_mailbox
                if menu_backs < 3 and close_mailbox(
                    self.game, self.detector, screenshot, log=self._log,
                ):
                    menu_backs += 1
                fallback_since = None
                self.game.wait(self.game.timing.poll_interval)
                continue

            if detection.state is ScreenState.UNKNOWN:
                from rok_automation.game.popups import close_scout_manager, back_out_of_unknown_menu
                if close_scout_manager(self.game, self.detector, screenshot, log=self._log):
                    continue
                if menu_backs < 3 and back_out_of_unknown_menu(
                    self.game, self.detector, screenshot, log=self._log,
                ):
                    menu_backs += 1
                    fallback_since = None
                    continue
                fallback_since = None
                self.game.wait(self.game.timing.poll_interval)
                continue

            state = detection.state

            if state in {
                ScreenState.CITY,
                ScreenState.WORLD_MAP,
                ScreenState.RESOURCE_SEARCH,
            }:
                if dispatched_at is not None and state is ScreenState.WORLD_MAP:
                    self.context.armies_dispatched += 1
                    self.context.dispatched_targets.append(target)
                    self.session_targets.append(target)
                    dispatch = RegularDispatch(dispatched_at)
                    self._regular_dispatches.append(dispatch)
                    self._return_estimation_enabled |= estimate_enabled
                    node_yield = resource_node_yield(target.resource, target.level)
                    self._save_gathering_history(target.resource, node_yield)
                    self._save_session_summary(status="running")
                    location = (
                        f"X:{coordinates[0]} Y:{coordinates[1]}"
                        if coordinates is not None
                        else "unreadable; duplicate check unavailable"
                    )
                    self._log(
                        f"[Troops] Army {army_number}/5 dispatched to "
                        f"{target.resource.value} Lv{target.level} "
                        f"(+{node_yield:,} resources); node coordinates: {location}"
                    )
                    if estimate_enabled:
                        self._queue_gathering_estimate(
                            army_number, target.resource, node_screen, troop_screen,
                            earlier_node=earlier_node, dispatch=dispatch,
                        )
                    return True
                if dispatched_at is None:
                    node_screen = earlier_node = None
                    if fallback_since is None:
                        fallback_since = time.monotonic()
                    elif time.monotonic() - fallback_since >= self._budget(
                        _FALLBACK_CONFIRM_SECONDS
                    ) and _scan >= MIN_SCREEN_SCANS:
                        expected = (
                            "Quân mới / Hành quân"
                            if any(clicks.values())
                            else "Thu thập"
                        )
                        self._log(
                            f"[Troops] Gather flow failed: expected the {expected} screen "
                            f"but landed on {state.value}; continuing from {state.value}"
                        )
                        return False
                self.game.wait(self.game.timing.poll_interval)
                continue
            fallback_since = None

            if state not in _DISPATCH_BUTTONS or detection.bounds is None:
                self.game.wait(self.game.timing.poll_interval)
                continue
            if (
                self.resource_override is not None
                and state is not ScreenState.RESOURCE_FOUND
                and not clicks[ScreenState.RESOURCE_FOUND]
            ):
                self._log("[Troops] The verified gather result was replaced before opening it; restarting search")
                return False
            clicks[state] += 1
            template_name = _DISPATCH_BUTTONS[state]
            if clicks[state] > _MAX_ACTION_ATTEMPTS:
                raise FarmingError(
                    f"{template_name} did not respond after "
                    f"{_MAX_ACTION_ATTEMPTS} clicks"
                )
            if state is ScreenState.TROOP_COMPOSITION:
                self._transition(FarmState.VERIFY_GATHERING)
                if estimate_enabled and node_screen is not None:
                    troop_screen = self._snapshot_gathering_screen(screenshot, detection.bounds)
            elif estimate_enabled and state is ScreenState.RESOURCE_FOUND:
                snapshot = self._snapshot_gathering_screen(screenshot, detection.bounds)
                if snapshot is not None:
                    earlier_node, node_screen = node_screen, snapshot
            if clicks[state] > 1:
                self._log(f"[Troops] Retrying {template_name} (attempt {clicks[state]})")
            if state is ScreenState.TROOP_COMPOSITION:
                dispatched_at = datetime.now(UTC)
            self.game.click(detection.bounds, screenshot)
            next_state = _NEXT_DISPATCH_STATE.get(state)
            expected_next = (next_state,) if next_state is not None else ()
            pending_frame = self._wait_for_dispatch_change(
                detection.state,
                expected_states=expected_next,
            )

        if dispatched_at is not None:
            if estimate_enabled:
                self._queue_gathering_estimate(
                    army_number, target.resource, node_screen, troop_screen,
                    earlier_node=earlier_node,
                )
            raise UnconfirmedMarchError(
                "March was submitted but could not be confirmed; stopping with "
                "account progress preserved instead of dispatching again"
            )
        raise FarmingError(
            f"Timed out sending troops to {target.resource.value} "
            f"Lv{target.level}; last detected screen was {last_state.value}"
        )

    @staticmethod
    def _snapshot_gathering_screen(
        screenshot: Path, bounds: tuple[int, int, int, int],
    ) -> GatheringScreen | None:
        try:
            frame = load_color_frame(screenshot)
        except (OSError, ValueError, cv2.error):
            return None
        return GatheringScreen(frame.copy(), bounds) if frame is not None else None

    def _queue_gathering_estimate(
        self,
        army_number: int,
        resource: Resource,
        node_screen: GatheringScreen | None,
        troop_screen: GatheringScreen | None,
        *,
        earlier_node: GatheringScreen | None,
        dispatch: RegularDispatch | None = None,
    ) -> None:
        errors = ErrorScreenshots(self.game, self._log)
        if self._character_errors is not None:
            errors.account = self._character_errors.account
            errors.position = self._character_errors.position
            errors.gmail = self._character_errors.gmail
        if self.context.account_name not in (None, _CURRENT_ACCOUNT_NAME):
            errors.identify(account=account_name_without_guild(self.context.account_name))
        account = errors.account
        if errors.position.isdecimal():
            account = f"{account} (position {errors.position})"
        if self._estimate_executor is None:
            self._estimate_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gathering-estimate")
        future = self._estimate_executor.submit(
            log_gathering_estimate, account, army_number, resource, node_screen, troop_screen,
            earlier_node=earlier_node, confirmed=dispatch is not None,
            dispatched_at=dispatch.dispatched_at if dispatch else None, errors=errors, log=self._log,
        )
        if dispatch is not None:
            self._pending_returns.append((dispatch, future))

    def _collect_gathering_estimates(self, *, wait: bool) -> None:
        if wait and self._estimate_executor is not None:
            self._estimate_executor.shutdown()
            self._estimate_executor = None
        while self._pending_returns and self._pending_returns[0][1].done():
            dispatch, future = self._pending_returns.popleft()
            try:
                dispatch.expected_return_at = future.result()
            except Exception as exc:
                self._log(f"[Warning] Gathering return estimate failed: {exc}")

    def _wait_for_dispatch_change(
        self,
        clicked_state: ScreenState,
        *,
        timeout: float | None = None,
        expected_states: tuple[ScreenState, ...] = (),
        read_found_details: bool = False,
    ) -> tuple[Path, ScreenDetection] | None:
        """Wait until the screen advances past ``clicked_state`` and return it."""

        if timeout is None:
            timeout = self._budget(_STEP_CHANGE_TIMEOUT)
        self.game.wait(_STEP_SETTLE_DELAY)
        deadline = time.monotonic() + timeout
        resource_details = {ScreenState.RESOURCE_FOUND} if read_found_details else frozenset()
        candidates = (
            _MAP_TRANSITION_STATES if expected_states == (ScreenState.WORLD_MAP,)
            else FARMING_SCREEN_STATES
        )
        can_check_expected_control = any(state in _DISPATCH_BUTTONS for state in expected_states)
        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot = self.game.screenshot()
            poll_delay = self._transition_poll_delay(_scan)
            fast_only = can_check_expected_control and self._use_fast_scan(_scan, deadline, poll_delay)
            detection = self.detector.detect(
                screenshot, read_account=False, candidate_states=candidates,
                expected_states=expected_states, context_key=self._selected_resource,
                resource_details=resource_details, fast_only=fast_only,
            )
            if detection.state is not ScreenState.UNKNOWN:
                if detection.state in expected_states or detection.state in {
                    ScreenState.CHAT, ScreenState.MAILBOX, ScreenState.MARCH_QUEUE_FULL, ScreenState.NETWORK_DISCONNECTED,
                }:
                    return screenshot, detection
                if not fast_only and detection.state is not clicked_state and _scan >= MIN_SCREEN_SCANS:
                    return screenshot, detection
            self.game.wait(poll_delay)
        return None

    def _transition_poll_delay(self, scan: int) -> float:
        interval = self.game.timing.poll_interval
        return max(interval, _RETRY_POLL_INTERVAL) if scan >= _FULL_SCAN_INTERVAL else interval

    @staticmethod
    def _use_fast_scan(scan: int, deadline: float, poll_delay: float) -> bool:
        # Full checks run on scans 1, 3 and 6 even if the deadline has already passed.
        return (
            scan > 1 and scan % _FULL_SCAN_INTERVAL != 0
            and (scan < MIN_SCREEN_SCANS or time.monotonic() + poll_delay < deadline)
        )

    @staticmethod
    def _bounds_close(
        first: tuple[int, int, int, int] | None,
        second: tuple[int, int, int, int] | None,
        tolerance: int = 12,
    ) -> bool:
        if first is None or second is None:
            return first is second
        return (
            abs((first[0] + first[2] / 2) - (second[0] + second[2] / 2)) <= tolerance
            and abs((first[1] + first[3] / 2) - (second[1] + second[3] / 2)) <= tolerance
        )

    def _click_template(
        self,
        template_path: Path,
        *,
        expected_state: ScreenState,
        confidence_threshold: float = 0.68,
        initial_screenshot: Path | None = None,
    ) -> Path:
        # The detector validates its resource-specific cached position against
        # the current frame before returning it.
        deadline = time.monotonic() + self._budget(_CONTROL_READY_TIMEOUT)
        last_state = ScreenState.UNKNOWN
        attempts = 0
        next_screenshot = initial_screenshot
        while time.monotonic() < deadline or attempts < MIN_SCREEN_SCANS:
            attempts += 1
            screenshot = (
                next_screenshot
                if next_screenshot is not None
                else self.game.screenshot()
            )
            next_screenshot = None
            hit = self.detector.locate_template(
                screenshot,
                template_path,
                confidence_threshold=confidence_threshold,
                context_key=self._selected_resource,
            )
            if hit is not None:
                last_state = expected_state
                self.game.click(hit.bounds, screenshot)
                return screenshot

            self._recover_search_mailbox(screenshot)
            detection = self.detector.detect(
                screenshot,
                read_account=False,
                candidate_states={expected_state},
                context_key=self._selected_resource,
            )
            last_state = detection.state
            if (
                detection.state is not expected_state
                and detection.state is not ScreenState.UNKNOWN
                and attempts >= MIN_SCREEN_SCANS
            ):
                self._require_state(detection, expected_state)

            self.game.wait(_ACTION_RETRY_DELAY)

        raise FarmingError(
            f"Could not confirm {expected_state.value} and locate "
            f"{template_path.name}; last detected screen was {last_state.value}"
        )

    def _recover_search_mailbox(self, screenshot: Path) -> None:
        """Close an unexpected mailbox and restart the current search step."""
        from rok_automation.game.popups import close_mailbox

        if close_mailbox(self.game, self.detector, screenshot, log=self._log):
            # The outer farming loop re-reads the screen and retries the same
            # target; do not treat an interrupted search as a missing resource.
            raise FarmingError("Closed accidental mailbox; restarting resource search")

    def _wait_for_search_result(
        self,
        before_search: Any,
    ) -> tuple[Path, ScreenDetection]:
        """Wait for a resource result or infer no-result from an unchanged map.

        The search menu and toast cover the coordinate text, so compare stable
        map strips around those overlays. A result opens the gather panel; an
        unsuccessful search leaves the menu and underlying map in place.
        """

        started = time.monotonic()
        deadline = started + self._budget(self.game.timing.transition_timeout)
        settle_until = started + self._budget(_SEARCH_SETTLE_SECONDS)
        unchanged_frames = 0
        last_detection: ScreenDetection | None = None

        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot = self.game.screenshot()
            poll_delay = self._transition_poll_delay(_scan)
            map_settled = unchanged_frames >= _UNCHANGED_SEARCH_FRAMES and time.monotonic() >= settle_until
            fast_only = not map_settled and self._use_fast_scan(_scan, deadline, poll_delay)
            detection = self.detector.detect(
                screenshot, read_account=False, context_key=self._selected_resource,
                candidate_states={ScreenState.RESOURCE_FOUND, ScreenState.RESOURCE_SEARCH, ScreenState.MAILBOX,
                                  ScreenState.NETWORK_DISCONNECTED},
                expected_states=(ScreenState.RESOURCE_FOUND,),
                resource_details={ScreenState.RESOURCE_FOUND}, fast_only=fast_only,
            )
            if detection.state is ScreenState.MAILBOX:
                self._recover_search_mailbox(screenshot)
            if detection.state in {ScreenState.RESOURCE_FOUND, ScreenState.NETWORK_DISCONNECTED}:
                return screenshot, detection
            if fast_only:
                self.game.wait(poll_delay)
                continue
            last_detection = detection
            if detection.state is ScreenState.RESOURCE_SEARCH:
                if self._map_view_changed(before_search, screenshot):
                    unchanged_frames = 0
                else:
                    unchanged_frames += 1

                if (
                    time.monotonic() >= settle_until
                    and unchanged_frames >= _UNCHANGED_SEARCH_FRAMES
                    and _scan >= MIN_SCREEN_SCANS
                ):
                    return screenshot, ScreenDetection(
                        ScreenState.NO_RESULT,
                        1.0,
                        "Map view unchanged after search; no resource location found",
                        detection.bounds,
                    )
            else:
                unchanged_frames = 0

            self.game.wait(poll_delay)

        observed = last_detection.state.value if last_detection else "no screen"
        raise FarmingError(
            "Timed out waiting for a resource result or a stable unchanged map; "
            f"last detected screen was {observed}"
        )

    @staticmethod
    def _map_view_changed(
        before: Any,
        after_path: str | Path,
    ) -> bool:
        """Compare map-only strips, ignoring the search dialog and toast."""

        after = load_color_frame(after_path)
        if after is None or before.shape[:2] != after.shape[:2]:
            return True

        height, width = before.shape[:2]
        regions = (
            (0.04, 0.11, 0.96, 0.36),  # map above the centered dialog/toast
            (0.02, 0.39, 0.15, 0.79),  # left map margin
            (0.86, 0.39, 0.98, 0.79),  # right map margin
        )
        changed_fractions: list[float] = []
        for left, top, right, bottom in regions:
            x1, x2 = round(width * left), round(width * right)
            y1, y2 = round(height * top), round(height * bottom)
            before_region = before[y1:y2, x1:x2]
            after_region = after[y1:y2, x1:x2]
            target_width = max(1, round(before_region.shape[1] * 0.5))
            target_height = max(1, round(before_region.shape[0] * 0.5))
            before_small = cv2.resize(
                feature_gray(before_region),
                (target_width, target_height),
                interpolation=cv2.INTER_AREA,
            )
            after_small = cv2.resize(
                feature_gray(after_region),
                (target_width, target_height),
                interpolation=cv2.INTER_AREA,
            )
            before_small = feature_gray(before_small, blur=True)
            after_small = feature_gray(after_small, blur=True)
            _, changed_fraction = pixel_difference(before_small, after_small, 24)
            changed_fractions.append(changed_fraction)

        # Camera movement changes substantial portions of multiple map strips;
        # small unit and ambient animations should remain below these bounds.
        return max(changed_fractions) >= 0.12 or sum(changed_fractions) >= 0.24

    def _wait_for_states(
        self,
        expected_states: set[ScreenState],
    ) -> tuple[Path, ScreenDetection]:
        timeout = self._budget(self.game.timing.transition_timeout)
        deadline = time.monotonic() + timeout
        last_detection: ScreenDetection | None = None
        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot = self.game.screenshot()
            detection = self.detector.detect(
                screenshot,
                read_account=False,
                candidate_states=expected_states,
            )
            last_detection = detection
            if detection.state in expected_states:
                return screenshot, detection
            self.game.wait(self.game.timing.poll_interval)

        observed = last_detection.state.value if last_detection else "no screen"
        expected = ", ".join(state.value for state in expected_states)
        raise FarmingError(
            f"Timed out waiting for {expected}; last detected screen was {observed}"
        )

    @staticmethod
    def _require_state(
        detection: ScreenDetection,
        expected_state: ScreenState,
    ) -> None:
        if detection.state is not expected_state:
            raise FarmingError(
                f"Expected {expected_state.value} before clicking, "
                f"found {detection.state.value}"
            )

    def _transition(self, state: FarmState, message: str | None = None) -> None:
        self.context.current_state = state
        if message is not None:
            self._log(message)

    def _save_gathering_history(self, resource: Resource, amount: int) -> None:
        emulator = getattr(self.game, "emulator", None)
        instance = getattr(self.game, "instance", None)
        if not self.farm_resources or not isinstance(emulator, EmulatorFamily) or not isinstance(instance, EmulatorInstance):
            return
        dispatch = GatheringDispatch(uuid4().hex, datetime.now(UTC), emulator.key, instance.index, resource, amount)
        try:
            record_dispatch(farming_history_path(), dispatch)
        except (OSError, sqlite3.Error) as exc:
            self._log(f"[WARNING] Could not save farming history: {exc}")

    def _save_session_summary(self, *, status: str = "running") -> None:
        """Write current session yield to a JSON file for live tracking & force stop recovery."""
        if not self.farm_resources or self.session_summary_path is None:
            return
        finalized = status != "running"
        self._collect_gathering_estimates(wait=finalized)
        try:
            totals = calculate_farmed_resources(self.session_targets)
            grand_total = sum(totals.values())
            data = {
                "status": status,
                "timestamp": datetime.now().isoformat(),
                "armies_dispatched": len(self.session_targets),
                "targets": [
                    {
                        "resource": t.resource.value,
                        "level": t.level,
                        "yield": resource_node_yield(t.resource, t.level),
                    }
                    for t in self.session_targets
                ],
                "totals": {r.value: totals[r] for r in Resource},
                "grand_total": grand_total,
                "grand_total_formatted": format_resource_amount(grand_total),
                "character_failures": [failure.to_dict() for failure in self._character_failures],
                "performance": self.session_performance,
            }
            if self._report_run_id is not None:
                data.update(
                    run_id=self._report_run_id,
                    run_start_target_count=self._report_run_start,
                    previous_run_targets=[
                        {"resource": target.resource.value, "level": target.level}
                        for target in self._previous_run_targets
                    ],
                    gathering_returns={
                        "enabled": self._return_estimation_enabled,
                        "finalized": finalized,
                        "dispatches": [dispatch.to_dict() for dispatch in self._regular_dispatches],
                    },
                )
            write_json(self.session_summary_path, data)
        except (OSError, ValueError) as exc:
            self._log(f"[Warning] Could not save the session summary: {exc}")
            report_failure(self.game, "run summary", reason=str(exc), log=self._log)

    def _log_resource_summary(
        self,
        *,
        total_characters: int,
        gmail_accounts: int,
        stopped_early: bool = False,
        interrupted: bool = False,
    ) -> None:
        """Log a formatted breakdown and grand total of all resources gathered."""
        totals = calculate_farmed_resources(self.session_targets)
        grand_total = sum(totals.values())
        army_counts = {
            r: sum(1 for t in self.session_targets if t.resource == r)
            for r in Resource
        }

        resource_labels = {
            Resource.FOOD: "Food (Ngô)",
            Resource.WOOD: "Wood (Gỗ)",
            Resource.STONE: "Stone (Đá)",
            Resource.GOLD: "Gold (Vàng)",
        }

        header_title = (
            "TOTAL RESOURCES FARMED BEFORE FORCE STOP"
            if stopped_early
            else "TOTAL RESOURCES FARMED THIS RUN"
        )

        separator = "=" * 62
        self._log(separator)
        self._log(header_title)
        for resource in (Resource.FOOD, Resource.WOOD, Resource.STONE, Resource.GOLD):
            amount = totals[resource]
            armies = army_counts[resource]
            formatted = format_resource_amount(amount)
            self._log(
                f"  • {resource_labels[resource]:<14}: {formatted:<18} "
                f"across {armies} arm{'y' if armies == 1 else 'ies'}"
            )
        self._log(
            f"  GRAND TOTAL    : {format_resource_amount(grand_total)} "
            f"gathered across {len(self.session_targets)} armies"
        )
        if stopped_early:
            self._log(
                f"  Status         : Force stopped by user after {total_characters} "
                f"RoK character(s)"
            )
        elif interrupted:
            self._log("  Status         : Run interrupted")
        else:
            self._log(
                f"  Accounts cleared: {total_characters} RoK character(s) "
                f"across {gmail_accounts} Gmail account(s)"
            )
        if not self.session_targets:
            self._log("  No new gathering marches were confirmed. Totals count marches confirmed during this run.")
        self._log(separator)

    def _log(self, message: str, tag: str = "Farm") -> None:
        with self._log_lock:
            self.log(format_log(message, tag))
