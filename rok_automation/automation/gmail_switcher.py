"""Switch between Gmail (Lilith account) logins and track one full Gmail run.

Flow (each step is detected from the screen, so a missed click or a menu that
falls back to an earlier step is recovered by re-detecting the current state):

``Top-Left Governor Portrait`` → ``Cài đặt`` → ``Tài khoản`` →
``Trung Tâm Người Dùng`` → ``Chuyển tài khoản`` → account popup →
dropdown (scrolled all the way to the bottom) → bottom Gmail → ``Đăng nhập``
→ game load.

The dropdown lists logged-in Gmail accounts by most-recent login, so always
picking the bottom (least-recently used) account cycles through every Gmail
exactly once. The Gmail that was active when the run started ends up at the
bottom last; switching back to it completes the run.
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

import cv2
import numpy as np

from rok_automation.game.screen_retry import screen_scan_attempts
from rok_automation.runtime import base_state_dir, worker_state_file
from rok_automation.storage import write_json
from rok_automation.automation.account_switcher import AccountSwitcher, capture_account_screen
from rok_automation.game.console import safe_print, format_log
from rok_automation.game.interface import GameInterface
from rok_automation.vision.account_label import fold_account_text, read_text_detections
from rok_automation.vision.screen import ScreenDetector, load_gray_frame


_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_STATE_DIR = base_state_dir()
_MENU_CLOSE_TEMPLATE = _PROJECT_ROOT / "templates/daily_reward/vip_close_x.png"
DEFAULT_GMAIL_STATE_PATH = _STATE_DIR / "gmail_rotation.json"
DEFAULT_SIGNED_IN_ACCOUNTS_PATH = _STATE_DIR / "signed_in_gmail_accounts.json"
GMAIL_PROGRESS_UPDATED = "[GMAIL_PROGRESS_UPDATED]"


def first_character_gmail_state_path(path: Path | None) -> Path | None:
    """Return the progress file for farming one character per Gmail."""
    return path.with_stem(f"{path.stem}_first_character") if path is not None else None


_SWITCH_TIMEOUT = 120.0
_LOGIN_UI_TIMEOUT = 60.0
_STATE_CHANGE_TIMEOUT = 3.0
_MAX_ACTION_ATTEMPTS = 5
_MAX_DROPDOWN_SCROLLS = 10
_MAX_IDENTITY_READS = 8
_ACTION_RETRY_DELAY = 0.20
_SCROLL_SETTLE_DELAY = 0.35
# A reading must repeat this many times (once) before the entry click
# is trusted, but the switch proceeds after a few attempts if the list
# keeps jittering, so it can never hang.
_MAX_STABILITY_WAITS = 3
_LOGIN_RECLICK_DELAY = 3.0
_LOGIN_SETTLE_DELAY = 3.0
_USER_CENTER_LINGER = 6.0
# Lilith's account web UI is white/grey; RoK screens are saturated. Measured
# on reference screenshots: Lilith UI >= 0.97 low-saturation, RoK <= 0.12.
_LILITH_LOW_SAT_RATIO = 0.80
_LILITH_BRIGHT_RATIO = 0.60

# Normalized label bounds of the settings-menu "Tài khoản" button, per frame
# size, so later switches verify one small crop instead of OCR-ing the menu.
_ACCOUNT_BUTTON_CACHE: dict[tuple[int, int], tuple[float, float, float, float]] = {}
_USER_CENTER_SWITCH_CACHE: dict[tuple[int, int], Box] = {}
_POPUP_LOGIN_CACHE: dict[tuple[int, int], Box] = {}
_POPUP_FIELD_CACHE: dict[tuple[int, int], Box] = {}

_EMAIL_PATTERN = re.compile(r"([a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,})")
_CLIPPED_EMAIL_PATTERN = re.compile(r"([a-z0-9._%+-]+@[a-z0-9.-]*?)(?:\.{2,}|…+)$")
# OCR can drop the ellipsis from a field clipped by the UI width, leaving
# just the visible prefix of the domain.
_TRUNCATED_EMAIL_PATTERN = re.compile(r"([a-z0-9._%+-]+@[a-z0-9][a-z0-9.-]*)$")
_EMAIL_FRAGMENT_CHARS = frozenset("abcdefghijklmnopqrstuvwxyz0123456789._%+-@")
_UID_PATTERN = re.compile(r"u[il1|]d\W*(\d{4,})")
_ACCOUNT_ID_PATTERN = re.compile(r"idtaikho[a-z]*\W*(\d{4,})")

Box = tuple[int, int, int, int]
Detection = tuple[str, Box, float]


# --------------------------------------------------------------------------- #
# Identity & persistent run state
# --------------------------------------------------------------------------- #


def email_key(email: str | None) -> str | None:
    """Normalize an OCR'd email for comparison (case/space-insensitive)."""

    if not email or _clipped_email_prefix(email) is not None:
        return None
    compact = "".join(email.casefold().split())
    match = _EMAIL_PATTERN.search(compact)
    if match is None:
        return None
    local, _, domain = match.group(1).partition("@")
    # OCR occasionally mangles the shared domain ("gmai1.com"); only the
    # local part distinguishes Gmail accounts from each other.
    if "gm" in domain or "mail" in domain:
        domain = "gmail.com"
    return f"{local}@{domain}"


@dataclass(frozen=True)
class GmailIdentity:
    """One Lilith/Gmail login, identified by email and/or numeric UID."""

    email: str | None = None
    uid: str | None = None

    def label(self) -> str:
        if self.email and self.uid:
            return f"{self.email} (UID {self.uid})"
        return self.email or (f"UID {self.uid}" if self.uid else "unknown Gmail")

    def matches(self, other: GmailIdentity | None) -> bool:
        """Compare UIDs when both are known, otherwise compare complete emails.

        Exact comparison only: farm accounts are often numbered
        (``farm06``/``farm07``), so fuzzy matching would merge them.
        """

        if other is None:
            return False
        if self.uid and other.uid:
            return self.uid == other.uid
        mine, theirs = email_key(self.email), email_key(other.email)
        return bool(mine and theirs and mine == theirs)

    def to_dict(self) -> dict[str, str | None]:
        return {"email": self.email, "uid": self.uid}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> GmailIdentity | None:
        if not isinstance(data, dict) or not data:
            return None
        email, uid = data.get("email"), data.get("uid")
        identity = cls(
            email=email.strip() if isinstance(email, str) and email.strip() else None,
            uid=uid.strip() if isinstance(uid, str) and uid.strip() else None,
        )
        return identity if identity.email or identity.uid else None


@dataclass(frozen=True)
class SignedInGmailAccount:
    """A Gmail account shown in the UI's persistent signed-in list."""

    identity: GmailIdentity
    verified: bool = False


class GmailAccountRegistry:
    """Persist accounts supplied manually or observed in Lilith's account UI.

    A manual entry stays in this list even when it cannot be found in the
    game.  Once the game exposes the same identity, it is upgraded to a
    verified entry and any UID read from the game is retained.
    """

    def __init__(
        self,
        path: Path | None = DEFAULT_SIGNED_IN_ACCOUNTS_PATH,
    ) -> None:
        self.path = worker_state_file(path) if path is DEFAULT_SIGNED_IN_ACCOUNTS_PATH else path

    def load(self) -> list[SignedInGmailAccount]:
        if self.path is None or not self.path.exists():
            return []
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        raw_accounts = data.get("accounts", []) if isinstance(data, dict) else []
        if not isinstance(raw_accounts, list):
            return []
        accounts: list[SignedInGmailAccount] = []
        for raw in raw_accounts:
            if not isinstance(raw, dict):
                continue
            identity = GmailIdentity.from_dict(raw)
            if identity is None:
                continue
            accounts.append(
                SignedInGmailAccount(
                    identity=identity,
                    verified=bool(raw.get("verified", False)),
                )
            )
        return accounts

    def add_manual(self, value: str) -> SignedInGmailAccount | None:
        """Add a user-entered address as unknown until the game verifies it."""

        address = value.strip()
        if not address:
            return None
        return self._upsert(GmailIdentity(email=address), verified=False)

    def verify(self, identity: GmailIdentity) -> SignedInGmailAccount | None:
        """Record an account positively observed in the game."""

        if not identity.email and not identity.uid:
            return None
        return self._upsert(identity, verified=True)

    def place(self, identity: GmailIdentity, position: int) -> None:
        """Place an observed account at a zero-based position, shifting other entries."""
        if not identity.email and not identity.uid:
            return
        self.verify(identity)
        accounts = self.load()
        for index, account in enumerate(accounts):
            if self._matches(account.identity, identity):
                accounts.insert(max(0, min(position, len(accounts) - 1)), accounts.pop(index))
                self._save(accounts)
                return

    def verify_many(self, identities: list[GmailIdentity]) -> None:
        for identity in identities:
            try:
                self.verify(identity)
            except OSError:
                # The farming rotation remains authoritative if the optional
                # UI registry cannot be written at this instant.
                continue

    def prune_unfarmed(self, farmed: list[GmailIdentity]) -> int:
        """Remove unmatched OCR entries after a complete farming rotation."""

        # A UID-only read may account for an OCR row that has only an email.
        if not farmed or any(email_key(identity.email) is None for identity in farmed):
            return 0
        accounts = self.load()
        kept = [
            account
            for account in accounts
            if not account.verified or any(account.identity.matches(identity) for identity in farmed)
        ]
        removed = len(accounts) - len(kept)
        if removed:
            self._save(kept)
        return removed

    def remove(self, identity: GmailIdentity) -> bool:
        accounts = self.load()
        kept = [
            account
            for account in accounts
            if not self._matches(account.identity, identity)
        ]
        if len(kept) == len(accounts):
            return False
        self._save(kept)
        return True

    def _upsert(
        self,
        identity: GmailIdentity,
        *,
        verified: bool,
    ) -> SignedInGmailAccount:
        accounts = self.load()
        for index, account in enumerate(accounts):
            if not self._matches(account.identity, identity):
                continue
            merged = GmailIdentity(
                # Prefer the game's reading when it verifies an entry: it
                # corrects harmless manual typos such as gmai1.com.
                email=(
                    identity.email
                    if verified and (email_key(identity.email) or not account.identity.email)
                    else account.identity.email
                ) or identity.email,
                uid=identity.uid or account.identity.uid,
            )
            updated = SignedInGmailAccount(
                identity=merged,
                verified=account.verified or verified,
            )
            accounts[index] = updated
            self._save(accounts)
            return updated

        created = SignedInGmailAccount(identity=identity, verified=verified)
        accounts.append(created)
        self._save(accounts)
        return created

    @staticmethod
    def _matches(left: GmailIdentity, right: GmailIdentity) -> bool:
        if left.matches(right):
            return True
        # Keep manually entered malformed addresses from being duplicated.
        return bool(
            not (left.uid or right.uid)
            and left.email
            and right.email
            and left.email.strip().casefold() == right.email.strip().casefold()
        )

    def _save(self, accounts: list[SignedInGmailAccount]) -> None:
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "accounts": [
                {
                    **account.identity.to_dict(),
                    "verified": account.verified,
                }
                for account in accounts
            ],
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        write_json(self.path, payload)


class InvalidProgressError(OSError):
    """Saved progress is damaged and must not silently become a fresh run."""


@dataclass
class GmailRotation:
    """Remembers which Gmail started the run and which have been farmed.

    Persisted to JSON after every change so a crash or restart resumes the
    same run instead of farming Gmail accounts twice.
    """

    first: GmailIdentity | None = None
    farmed: list[GmailIdentity] = field(default_factory=list)
    current: GmailIdentity | None = None
    completed: bool = False
    switches: int = 0
    character_progress: list[dict] = field(default_factory=list)
    character_history: list[dict] = field(default_factory=list)
    started_at: str | None = None
    path: Path | None = None

    @classmethod
    def load(
        cls,
        path: Path | None = DEFAULT_GMAIL_STATE_PATH,
        *,
        include_completed: bool = False,
    ) -> GmailRotation:
        """Resume an unfinished run, or start a new one."""

        if path is None:
            return cls._new(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return cls._new(path)
        except ValueError as exc:
            raise InvalidProgressError(f"Unreadable Gmail progress in {path}; restore or reset progress") from exc
        if (not isinstance(data, dict)
                or not isinstance(data.get("farmed", []), list)
                or type(data.get("switches", 0)) is not int
                or data.get("switches", 0) < 0
                or type(data.get("completed", False)) is not bool):
            raise InvalidProgressError(f"Invalid Gmail progress in {path}; restore or reset progress")
        rotation = cls(
            first=GmailIdentity.from_dict(data.get("first")),
            farmed=[
                identity
                for identity in (
                    GmailIdentity.from_dict(item)
                    for item in data.get("farmed", [])
                )
                if identity is not None
            ],
            current=GmailIdentity.from_dict(data.get("current")),
            completed=bool(data.get("completed")),
            switches=int(data.get("switches", 0)),
            character_progress=data.get("character_progress", []) if isinstance(data.get("character_progress", []), list) else [],
            character_history=data.get("character_history", []) if isinstance(data.get("character_history", []), list) else [],
            started_at=data.get("started_at"),
            path=path,
        )
        rotation._remember_character_progress()
        if rotation.completed and not include_completed:
            return cls._new(path, character_history=rotation.character_history)
        return rotation

    @classmethod
    def _new(cls, path: Path | None, *, character_history: list[dict] | None = None) -> GmailRotation:
        return cls(
            started_at=datetime.now().isoformat(timespec="seconds"),
            path=path,
            character_history=[
                {key: value for key, value in entry.items() if key != "direction"}
                for entry in (character_history or []) if isinstance(entry, dict)
            ],
        )

    @classmethod
    def farmed_from_path(cls, path: Path | None) -> list[GmailIdentity]:
        """Read progress for display, including a completed run's final state."""

        if path is None or not path.exists():
            return []
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(data, dict):
            return []
        if not isinstance(data.get("farmed", []), list):
            return []
        return [
            identity
            for identity in (
                GmailIdentity.from_dict(item) for item in data.get("farmed", [])
            )
            if identity is not None
        ]

    @classmethod
    def reset_progress(cls, path: Path | None = DEFAULT_GMAIL_STATE_PATH) -> None:
        """Replace the saved Gmail run with an empty, fresh rotation."""

        try:
            previous = cls.load(path, include_completed=True)
        except InvalidProgressError:
            # An explicit reset is the user's way out of damaged progress.
            previous = cls._new(path)
        fresh = cls._new(path, character_history=previous.character_history)
        fresh.save()

    @property
    def is_resumed(self) -> bool:
        return self.first is not None

    def is_farmed(self, identity: GmailIdentity) -> bool:
        return any(identity.matches(farmed) for farmed in self.farmed)

    def mark_farmed(self, identity: GmailIdentity) -> None:
        """Record a Gmail whose RoK characters have all been farmed."""

        if self.first is None:
            self.first = identity
        for index, farmed in enumerate(self.farmed):
            if identity.matches(farmed):
                # Fill in any field (email/UID) that an earlier read missed.
                self.farmed[index] = GmailIdentity(
                    email=farmed.email or identity.email,
                    uid=farmed.uid or identity.uid,
                )
                break
        else:
            self.farmed.append(identity)
        self.current = identity
        self.save()

    def set_manual_farmed(self, identity: GmailIdentity, completed: bool) -> None:
        """Change a display/skip mark without claiming this is the current login."""
        if self.completed:
            self.completed = False
            self.first = None
            self.current = None
            self.switches = 0
        self.farmed = [item for item in self.farmed if not item.matches(identity)]
        if completed:
            self.farmed.append(identity)
        self.save()

    def get_character_progress(self, identity: GmailIdentity) -> dict | None:
        for entry in self.character_progress:
            if not isinstance(entry, dict):
                continue
            saved = GmailIdentity.from_dict(entry.get("identity"))
            if saved and saved.matches(identity):
                return entry
        return None

    def character_farmed_count(self, identity: GmailIdentity) -> int:
        """Count this run's completions; display history supplies position/total only."""
        entry = self.get_character_progress(identity)
        if not entry:
            return 0
        if isinstance(entry.get("farmed_count"), int):
            return entry["farmed_count"]
        index, total = entry.get("index"), entry.get("total")
        if not isinstance(index, int):
            return 0
        skipped = entry.get("skipped_index")
        # A run may farm its initial character before moving to an endpoint.
        if skipped == index:
            return 1
        if entry.get("direction") == 1:
            return index + 1 + int(isinstance(skipped, int) and skipped > index)
        if entry.get("direction") == -1 and isinstance(total, int):
            return total - index + int(isinstance(skipped, int) and skipped < index)
        return 1

    def get_character_display_progress(self, identity: GmailIdentity) -> dict | None:
        """Use current-run progress, falling back to the last remembered run."""
        current = self.get_character_progress(identity)
        if current is not None:
            return current
        for entry in self.character_history:
            if not isinstance(entry, dict):
                continue
            saved = GmailIdentity.from_dict(entry.get("identity"))
            if saved and saved.matches(identity):
                return entry
        return None

    def _remember_character_progress(self) -> None:
        """Keep display history separate from the cursor used to resume farming."""
        for entry in self.character_progress:
            if not isinstance(entry, dict):
                continue
            identity = GmailIdentity.from_dict(entry.get("identity"))
            if identity is None:
                continue
            self.character_history = [
                old for old in self.character_history
                if not (isinstance(old, dict)
                        and (saved := GmailIdentity.from_dict(old.get("identity")))
                        and saved.matches(identity))
            ]
            self.character_history.append(dict(entry))

    def set_character_progress(self, identity: GmailIdentity, index: int,
                               total: int | None, direction: int) -> None:
        self.character_progress = [
            entry for entry in self.character_progress
            if not (isinstance(entry, dict)
                    and (saved := GmailIdentity.from_dict(entry.get("identity")))
                    and saved.matches(identity))
        ]
        self.character_progress.append({"identity": identity.to_dict(),
                                        "index": index, "total": total,
                                        "direction": direction})
        self.save()

    def save(self) -> None:
        self._remember_character_progress()
        if self.path is None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "started_at": self.started_at,
            "first": self.first.to_dict() if self.first else None,
            "farmed": [identity.to_dict() for identity in self.farmed],
            "current": self.current.to_dict() if self.current else None,
            "completed": self.completed,
            "switches": self.switches,
            "character_progress": self.character_progress,
            "character_history": self.character_history,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
        }
        write_json(self.path, payload)


@dataclass(frozen=True)
class GmailSwitchResult:
    """Outcome of one Gmail switch attempt."""

    identity: GmailIdentity | None
    run_complete: bool


# --------------------------------------------------------------------------- #
# Screen model for Lilith's account UI
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class _DropdownEntry:
    email: str | None
    uid: str | None
    bounds: Box

    @property
    def identity(self) -> GmailIdentity:
        return GmailIdentity(email=self.email, uid=self.uid)

    @property
    def center_y(self) -> float:
        return self.bounds[1] + self.bounds[3] / 2


@dataclass
class _LilithScreen:
    """What was read from one frame of the Lilith account UI."""

    state: str  # user_center | switch_popup | dropdown_open | lilith_unknown
    switch_link: Box | None = None  # "Chuyển tài khoản" in Trung Tâm Người Dùng
    user_center_close: Box | None = None
    current: GmailIdentity | None = None
    popup_close: Box | None = None
    field_email: str | None = None
    field_bounds: Box | None = None
    login_button: Box | None = None
    confirm_button: Box | None = None
    entries: list[_DropdownEntry] = field(default_factory=list)


class GmailSwitcher:
    """Drive the Lilith account UI to log into the bottom-most Gmail."""

    def __init__(
        self,
        game: GameInterface,
        detector: ScreenDetector,
        *,
        log=safe_print,
        signed_in_accounts: GmailAccountRegistry | None = None,
    ) -> None:
        self.game = game
        self.detector = detector
        self.log = log
        self.signed_in_accounts = signed_in_accounts
        # Reuse the RoK menu-chain detection (portrait → Cài đặt → settings)
        # and the game-load wait from the character switcher.
        self.rok_menus = AccountSwitcher(game, detector, log=log)

    # ------------------------------------------------------------------ #
    # Public entry point
    # ------------------------------------------------------------------ #

    def switch_to_next(
        self,
        rotation: GmailRotation,
        *,
        record_only: bool = False,
        observe_only: bool = False,
        visit_only: bool = False,
        keep_settings_open: bool | Callable[[GmailIdentity], bool] = False,
        leave_open_for_switch: bool | Callable[[GmailIdentity], bool] = False,
        require_uid: bool = False,
    ) -> GmailSwitchResult:
        """Record the current Gmail as farmed and log into the next one.

        Returns ``run_complete=True`` when every Gmail has been farmed: either
        the bottom account is the run's first Gmail (we switch back to it so
        the next run starts from the same place) or only one Gmail exists.
        keep_settings_open can leave RoK Settings open for the next action
        when the current identity is read or verified after login.
        leave_open_for_switch can keep the account screen open after a read
        so the following switch starts there. A callable can decide from the identity.
        """

        def wants_settings(identity: GmailIdentity) -> bool:
            return keep_settings_open(identity) if callable(keep_settings_open) else keep_settings_open

        def finish_read(
            screenshot: Path, lilith: _LilithScreen, identity: GmailIdentity,
        ) -> GmailSwitchResult:
            leave_open = (
                leave_open_for_switch(identity)
                if callable(leave_open_for_switch) else leave_open_for_switch
            )
            if not leave_open:
                self._close_lilith_ui(screenshot, lilith, keep_settings_open=wants_settings(identity))
            return GmailSwitchResult(identity=identity, run_complete=False)

        deadline = time.monotonic() + _SWITCH_TIMEOUT
        clicks = {
            "portrait": 0,
            "settings": 0,
            "account": 0,
            "character_list": 0,
            "switch_link": 0,
            "dropdown": 0,
            "entry": 0,
            "login": 0,
            "confirm": 0,
        }
        current: GmailIdentity | None = None
        identity_reads = 0
        target: GmailIdentity | None = None
        selected_entry: _DropdownEntry | None = None
        previous_field: str | None = None
        returning_to_first = False
        scrolls = 0
        # Identical consecutive readings seen since the last change; a
        # reading must repeat once before the click is trusted, because
        # the list can still be gliding right after a drag.
        stable_reads = 0
        stability_waits = 0
        last_signature: tuple[tuple[str | None, int], ...] | None = None
        last_state = "unknown"

        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot, frame = self._capture()
            lilith = self._read_lilith_screen(frame)

            if lilith is None:
                state, bounds, score = self.rok_menus._detect_menu_state(
                    screenshot,
                    frame,
                )
                last_state = state
                if self.rok_menus._recover_menu_interruption(screenshot, state):
                    continue
                if state == "character_list":
                    # The character traversal leaves this modal open when the
                    # final starred character has been checked. Close it before
                    # trying to open Tài khoản in the settings panel behind it.
                    self._bump(clicks, "character_list", "Character list close button")
                    close_bounds = self._find_game_menu_close(frame)
                    if close_bounds is None:
                        self._log("Could not find the character list close button; retrying")
                        self.game.wait(_ACTION_RETRY_DELAY)
                        continue
                    self._log("Closing character list to switch Gmail accounts")
                    self.game.click(close_bounds, screenshot)
                    self._wait_for_state_change("character_list")
                    continue
                if state == "settings_menu":
                    self._bump(clicks, "account", "Tài khoản button")
                    account_bounds = self._find_account_button(
                        frame,
                        character_button=bounds,
                        use_label=clicks["account"] % 2 == 0,
                    )
                    if account_bounds is None:
                        self._log("Could not find 'Tài khoản' in settings yet; retrying")
                        self.game.wait(_ACTION_RETRY_DELAY)
                        continue
                    self._log(
                        "Clicking 'Tài khoản' in settings"
                        + self._retry_note(clicks["account"])
                    )
                    self.game.click(account_bounds, screenshot)
                    self._wait_for_state_change("settings_menu")
                    continue
                if state == "governor_profile" and bounds is not None:
                    self._bump(clicks, "settings", "Cài đặt button")
                    self._log(
                        f"Clicking settings button (match={score:.3f})"
                        + self._retry_note(clicks["settings"])
                    )
                    self.game.click(bounds, screenshot)
                    self._wait_for_state_change("governor_profile")
                    continue
                if state == "map_or_city" and bounds is not None:
                    self._bump(clicks, "portrait", "Governor portrait")
                    self._log(
                        "Opening governor profile to switch Gmail account"
                        + self._retry_note(clicks["portrait"])
                    )
                    self.game.click(bounds, screenshot)
                    self._wait_for_state_change("map_or_city")
                    continue
                self.game.wait(_ACTION_RETRY_DELAY)
                continue

            last_state = lilith.state

            if current is None and lilith.state in {"switch_popup", "dropdown_open"}:
                # Started with the popup already open: the user center behind
                # the dimmed overlay still shows the current Gmail.
                background = self._read_user_center(frame)
                if (background is not None and background.current is not None
                        and (background.current.uid or (not require_uid and email_key(background.current.email)))):
                    current = background.current
                    self._log(f"Signed in as {current.label()}")
                    if not observe_only:
                        self._record_rotation_current(rotation, current, visit_only=visit_only)
                    if record_only or observe_only:
                        return finish_read(screenshot, lilith, current)
                else:
                    identity_reads += 1
                    if identity_reads >= _MAX_IDENTITY_READS:
                        raise RuntimeError(
                            "Could not read the current Gmail behind the "
                            "'Chuyển tài khoản' popup"
                        )
                    self.game.wait(_ACTION_RETRY_DELAY)
                    continue

            if lilith.state == "user_center":
                if current is None:
                    if lilith.current is not None and (
                        lilith.current.uid or (not require_uid and email_key(lilith.current.email))
                    ):
                        current = lilith.current
                    else:
                        identity_reads += 1
                        if identity_reads < _MAX_IDENTITY_READS:
                            # The web view may still be rendering the email row.
                            self.game.wait(_ACTION_RETRY_DELAY * 2)
                            continue
                        if (lilith.current is None or require_uid
                                or email_key(lilith.current.email) is None):
                            raise RuntimeError(
                                "Could not read the current Gmail address or UID "
                                "in Trung Tâm Người Dùng"
                            )
                        current = lilith.current
                    self._log(f"Signed in as {current.label()}")
                    if not observe_only:
                        self._record_rotation_current(rotation, current, visit_only=visit_only)
                    if record_only or observe_only:
                        return finish_read(screenshot, lilith, current)

                self._record_verified(current)
                if lilith.switch_link is None:
                    self.game.wait(_ACTION_RETRY_DELAY)
                    continue
                self._bump(clicks, "switch_link", "'Chuyển tài khoản' link")
                self._log(
                    "Clicking 'Chuyển tài khoản'"
                    + self._retry_note(clicks["switch_link"])
                )
                self.game.click(lilith.switch_link, screenshot)
                self._wait_for_state_change("user_center")
                continue

            if lilith.state == "dropdown_open":
                self._record_verified_entries(lilith.entries)
                if target is None:
                    signature = self._dropdown_signature(lilith.entries)
                    unchanged = (
                        last_signature is not None and signature == last_signature
                    )
                    at_bottom = (
                        unchanged or scrolls >= _MAX_DROPDOWN_SCROLLS
                    )
                    if not at_bottom:
                        last_signature = signature
                        stable_reads = 0
                        stability_waits = 0
                        scrolls += 1
                        self._scroll_dropdown(
                            screenshot, frame, lilith.entries, lilith.field_bounds,
                        )
                        continue
                    if not unchanged or stable_reads == 0:
                        # The list keeps gliding or bouncing for a moment
                        # after a drag, so a single reading can be out of
                        # date by half a row. Only trust one that repeats
                        # after the settle delay; this costs one capture,
                        # not another scroll. If the reading never
                        # repeats, continue with the latest one after a
                        # few attempts rather than hanging the switch.
                        # stability_waits is deliberately NOT reset here:
                        # a list whose rows appear/disappear between OCR
                        # reads never repeats, and resetting the cap made
                        # the switch loop until the timeout.
                        if not unchanged:
                            stable_reads = 0
                        stable_reads += 1
                        if stability_waits < _MAX_STABILITY_WAITS:
                            stability_waits += 1
                            self.game.wait(_SCROLL_SETTLE_DELAY)
                            continue
                    self._log(
                        "Gmail dropdown is at the bottom; visible accounts: "
                        + ", ".join(entry.identity.label() for entry in lilith.entries)
                    )

                    choice = self._choose_target(rotation, current, lilith.entries)
                    if choice is None:
                        self._log(
                            "No other Gmail account to switch to; "
                            + ("every Gmail account in this cycle has been visited" if visit_only
                               else "every Gmail account in this run has been farmed")
                        )
                        self._close_lilith_ui(screenshot, lilith)
                        rotation.completed = True
                        rotation.save()
                        return GmailSwitchResult(identity=current, run_complete=True)
                    entry, returning_to_first = choice
                    target = entry.identity
                    if returning_to_first:
                        self._log(
                            f"Bottom Gmail is the run's first account "
                            f"({target.label()}); switching back to finish the run"
                        )
                    else:
                        self._log(f"Selecting bottom Gmail account: {target.label()}")
                else:
                    entry = self._entry_for(target, lilith.entries)
                    if entry is None:
                        recovered = self._recover_dropdown_target(screenshot, frame, lilith, target)
                        if recovered is None:
                            continue
                        screenshot, lilith, entry = recovered
                self._bump(clicks, "entry", "Gmail dropdown entry")
                self.game.click(
                    self._entry_click_bounds(entry, lilith.entries),
                    screenshot,
                )
                selected_entry = entry
                previous_field = lilith.field_email
                self._wait_for_state_change("dropdown_open")
                continue

            if lilith.state == "switch_popup":
                if (
                    target is not None
                    and lilith.login_button is not None
                    and selected_entry is not None
                    and self._selection_matches(lilith.field_email, target, selected_entry, previous_field)
                ):
                    self._bump(clicks, "login", "Đăng nhập button")
                    self._log(
                        f"Logging into {target.label()}"
                        + self._retry_note(clicks["login"])
                    )
                    keep_open = not returning_to_first and not rotation.is_farmed(target) and wants_settings(target)
                    self.game.click(lilith.login_button, screenshot)
                    self._wait_for_login(
                        target, selected_label=lilith.field_email, keep_settings_open=keep_open,
                    )
                    if target.email is None and lilith.field_email:
                        target = GmailIdentity(email=lilith.field_email, uid=target.uid)
                    rotation.current = target
                    rotation.switches += 1
                    if returning_to_first:
                        rotation.completed = True
                    rotation.save()
                    return GmailSwitchResult(
                        identity=target,
                        run_complete=returning_to_first,
                    )

                if lilith.field_bounds is None:
                    self.game.wait(_ACTION_RETRY_DELAY)
                    continue
                if target is not None:
                    self._log(
                        f"Popup shows {lilith.field_email or 'no account'} instead "
                        f"of {target.label()}; reopening the dropdown"
                    )
                self._bump(clicks, "dropdown", "Gmail dropdown")
                self.game.click(lilith.field_bounds, screenshot)
                selected_entry = None
                if target is None:
                    last_signature = None
                    scrolls = 0
                    stable_reads = 0
                    stability_waits = 0
                self._wait_for_state_change("switch_popup")
                continue

            # lilith_unknown: web view still loading or an unexpected dialog.
            if lilith.confirm_button is not None:
                self._bump(clicks, "confirm", "confirmation button")
                self._log("Confirming Lilith account dialog")
                self.game.click(lilith.confirm_button, screenshot)
                self._wait_for_state_change("lilith_unknown")
                continue
            self.game.wait(_ACTION_RETRY_DELAY)

        raise RuntimeError(
            "Timed out switching Gmail account; "
            f"last detected state was {last_state}"
        )

    # ------------------------------------------------------------------ #
    # Decisions
    # ------------------------------------------------------------------ #

    def _record_rotation_current(self, rotation: GmailRotation, current: GmailIdentity,
                                 *, visit_only: bool) -> None:
        if visit_only:
            # A switching-only cycle is transient and must never mark a saved
            # farming run complete. The caller supplies an in-memory rotation.
            self._record_verified(current)
            rotation.mark_farmed(current)
            self._log(f"Visited Gmail {current.label()}; {len(rotation.farmed)} account(s) this cycle")
        else:
            self._register_current(rotation, current)

    def _register_current(
        self,
        rotation: GmailRotation,
        current: GmailIdentity,
    ) -> None:
        first_time = rotation.first is None
        self._record_verified(current)
        rotation.mark_farmed(current)
        self._log(GMAIL_PROGRESS_UPDATED)
        if first_time:
            self._log(
                f"Gmail run started from {current.label()}; this account "
                "completes the run when the rotation returns to it"
            )
        else:
            self._log(
                f"Finished all RoK accounts in Gmail {current.label()}; "
                f"{len(rotation.farmed)} Gmail account(s) farmed this run"
            )

    def _record_verified(self, identity: GmailIdentity | None) -> None:
        """Save a Gmail identity positively observed in the game."""

        if self.signed_in_accounts is None or identity is None:
            return
        try:
            self.signed_in_accounts.verify(identity)
        except OSError as exc:
            self._log(f"Could not save the signed-in Gmail list: {exc}")

    def _record_verified_entries(self, entries: list[_DropdownEntry]) -> None:
        for entry in entries:
            if entry.uid or email_key(entry.email):
                self._record_verified(entry.identity)

    def _choose_target(
        self,
        rotation: GmailRotation,
        current: GmailIdentity | None,
        entries: list[_DropdownEntry],
    ) -> tuple[_DropdownEntry, bool] | None:
        """Pick the bottom-most Gmail; returns (entry, returning_to_first).

        The account list is ordered by recent login, so always visit the
        least-recently used account even when it was already farmed.
        """

        for entry in sorted(entries, key=lambda item: item.center_y, reverse=True):
            identity = entry.identity
            if identity.matches(current):
                continue
            if not identity.uid and email_key(identity.email) is None:
                raise RuntimeError(f"Could not verify Gmail {identity.label()} from its dropdown row")
            return entry, bool(rotation.first and identity.matches(rotation.first))

        return None

    @staticmethod
    def _entry_for(
        target: GmailIdentity,
        entries: list[_DropdownEntry],
    ) -> _DropdownEntry | None:
        if target.uid:
            match = next((entry for entry in entries if entry.uid == target.uid), None)
            if match is not None:
                return match
        return next(
            (entry for entry in entries if entry.identity.matches(target)),
            None,
        )

    @staticmethod
    def _dropdown_signature(entries: list[_DropdownEntry]) -> tuple[tuple[str | None, int], ...]:
        return tuple(
            (entry.uid or email_key(entry.email) or entry.email, round(entry.center_y / 15))
            for entry in entries
        )

    @staticmethod
    def _entry_click_bounds(
        entry: _DropdownEntry,
        entries: list[_DropdownEntry],
    ) -> Box:
        """Lower the click into the middle of the account row.

        The dropdown's rows keep a constant pitch: the e-mail text sits
        at the top of its row and the row card extends a full pitch
        below it. Clicking the centre of the text alone can sit high
        enough that the tap is read by the row above, so the click is
        taken from the middle of the row instead. The pitch comes from
        the detected rows themselves, so it follows the dropdown
        wherever it is drawn on screen.
        """

        x, y, width, height = entry.bounds
        if entry.email is None:
            return entry.bounds
        tops = sorted(item.bounds[1] for item in entries)
        pitch = min(
            (below - above for above, below in zip(tops, tops[1:]) if below > above),
            default=0,
        )
        if pitch <= height:
            return entry.bounds
        return (x, y, width, pitch)

    @staticmethod
    def _field_matches(field_email: str | None, target: GmailIdentity) -> bool:
        field_key = email_key(field_email)
        return field_key is not None and field_key == email_key(target.email)

    @classmethod
    def _selection_matches(
        cls, field_email: str | None, target: GmailIdentity, selected_entry: _DropdownEntry,
        previous_field: str | None,
    ) -> bool:
        if cls._field_matches(field_email, target):
            return True
        if not target.uid or target.uid != selected_entry.uid or not field_email:
            return False
        # A clipped label can corroborate a click on an exact UID row, but
        # the User Center must still confirm the UID after login.
        if selected_entry.email is None:
            field_key = email_key(field_email)
            return bool(
                previous_field and previous_field != field_email
                and not _visible_email_labels_match(field_email, previous_field)
                and (field_key is None or field_key != email_key(previous_field))
            )
        return _visible_email_labels_match(field_email, selected_entry.email)

    # ------------------------------------------------------------------ #
    # Actions
    # ------------------------------------------------------------------ #

    def _recover_dropdown_target(
        self, screenshot: Path, frame: Any, screen: _LilithScreen, target: GmailIdentity,
    ) -> tuple[Path, _LilithScreen, _DropdownEntry] | None:
        """Find the chosen account again after the dropdown moved or reopened."""
        self._log(f"Looking for {target.label()} toward the top of the Gmail dropdown")
        for toward_bottom in (False, True):
            for _ in range(_MAX_DROPDOWN_SCROLLS):
                signature = self._dropdown_signature(screen.entries)
                self._scroll_dropdown(
                    screenshot, frame, screen.entries, screen.field_bounds,
                    toward_bottom=toward_bottom,
                )
                screenshot, frame = self._capture()
                observed = self._read_lilith_screen(frame)
                if observed is None or observed.state != "dropdown_open" or not observed.entries:
                    return None
                screen = observed
                entry = self._entry_for(target, screen.entries)
                if entry is not None:
                    return screenshot, screen, entry
                if self._dropdown_signature(screen.entries) == signature:
                    break
        raise RuntimeError(f"Could not find {target.label()} after searching the Gmail dropdown in both directions")

    def _scroll_dropdown(
        self,
        screenshot: Path,
        frame: Any,
        entries: list[_DropdownEntry],
        field_bounds: Box | None,
        *,
        toward_bottom: bool = True,
    ) -> None:
        """Start the swipe on a visible row and move toward the requested end."""

        height = frame.shape[0]
        first, last = entries[0], entries[-1]
        # With few accounts the list ends higher on screen. Starting below it
        # dismisses the dropdown, so put the initial touch on a visible row.
        start, end = (last, first) if toward_bottom else (first, last)
        center_x = round(start.bounds[0] + start.bounds[2] / 2)
        start_y, end_y = round(start.center_y), round(end.center_y)
        minimum_swipe = round(height * 0.08)
        if toward_bottom:
            if field_bounds is not None:
                _, field_y, _, field_height = field_bounds
                end_y = min(end_y, field_y + field_height + round(height * 0.05))
            end_y = max(0, min(end_y, start_y - minimum_swipe))
        else:
            end_y = min(height - 1, max(end_y, start_y + minimum_swipe))

        self.game.drag((center_x, start_y), (center_x, end_y), screenshot)
        self.game.wait(_SCROLL_SETTLE_DELAY)

    def _wait_for_login(
        self, target: GmailIdentity, *, selected_label: str | None = None, keep_settings_open: bool = False,
    ) -> None:
        """Wait for the game to load and confirm the expected UID when known."""

        deadline = time.monotonic() + _LOGIN_UI_TIMEOUT
        last_login_click = time.monotonic()
        user_center_since: float | None = None
        confirmed_uid = False
        extra_clicks = 0
        # RoK can briefly expose stale settings/character menus while the
        # account switch is loading. Let the transition settle before detection.
        self._log("Waiting 3 seconds for Gmail switch to settle before checking the screen")
        self.game.wait(_LOGIN_SETTLE_DELAY)
        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot, frame = self._capture()
            lilith = self._read_lilith_screen(frame)
            if lilith is None:
                state, bounds, _ = self.rok_menus._detect_menu_state(screenshot, frame)
                if state == "mailbox":
                    self.rok_menus._dismiss_mailbox(screenshot)
                    continue
                if state in {"map_or_city", "loading"}:
                    break
                if state == "login_confirmation" and bounds is not None:
                    extra_clicks += 1
                    if extra_clicks > _MAX_ACTION_ATTEMPTS:
                        raise RuntimeError(
                            "Login confirmation 'Có' button did not respond "
                            f"after {_MAX_ACTION_ATTEMPTS} clicks"
                        )
                    self._log("Login confirmation still open; clicking Có again")
                    self.game.click(bounds, screenshot)
                    last_login_click = time.monotonic()
                # Settings, character lists and unknown frames can be stale
                # during reload. Only a loaded game screen completes the switch.
                self.game.wait(_LOGIN_SETTLE_DELAY)
                continue
            now = time.monotonic()
            if lilith.state == "switch_popup" and lilith.login_button is not None:
                user_center_since = None
                if now - last_login_click >= _LOGIN_RECLICK_DELAY:
                    if target.uid and not self._field_matches(lilith.field_email, target):
                        if lilith.field_email == selected_label:
                            self.game.wait(_LOGIN_SETTLE_DELAY)
                            continue
                        raise RuntimeError("Gmail selection changed while waiting for UID verification")
                    extra_clicks += 1
                    if extra_clicks > _MAX_ACTION_ATTEMPTS:
                        raise RuntimeError(
                            "'Đăng nhập' did not switch the Gmail account after "
                            f"{_MAX_ACTION_ATTEMPTS} clicks"
                        )
                    self._log("Account popup still open; clicking 'Đăng nhập' again")
                    if not self._field_matches(lilith.field_email, target):
                        raise RuntimeError(
                            "Gmail selection changed or became unreadable during login; "
                            "stopping instead of logging into an unverified account"
                        )
                    self.game.click(lilith.login_button, screenshot)
                    last_login_click = now
                    self.game.wait(_LOGIN_SETTLE_DELAY)
                    continue
            elif lilith.confirm_button is not None:
                self._log("Confirming Lilith account dialog")
                self.game.click(lilith.confirm_button, screenshot)
                last_login_click = now
                self.game.wait(_LOGIN_SETTLE_DELAY)
                continue
            elif lilith.state == "user_center":
                # Some SDK builds switch in place and leave the user center
                # open on the new account; close it so the game can reload.
                user_center_since = user_center_since or now
                if now - user_center_since >= _USER_CENTER_LINGER:
                    if target.uid and (lilith.current is None or not lilith.current.uid):
                        self.game.wait(_ACTION_RETRY_DELAY)
                        continue
                    if lilith.current is not None and not lilith.current.matches(
                        target
                    ):
                        raise RuntimeError(
                            f"Gmail login did not switch: user center still shows "
                            f"{lilith.current.label()} instead of {target.label()}"
                        )
                    if lilith.user_center_close is not None:
                        confirmed_uid = bool(target.uid)
                        self._log("Closing Trung Tâm Người Dùng after Gmail switch")
                        self._close_lilith_ui(screenshot, lilith)
                        break
            self.game.wait(max(0.25, self.game.timing.poll_interval))
        else:
            raise RuntimeError(
                f"Timed out waiting for the Gmail login to {target.label()} "
                "to close the account screen"
            )

        self._log("Gmail login screen closed; waiting for RoK to load")
        self.rok_menus._wait_for_game(target.email or target.label())
        if target.uid and not confirmed_uid:
            observed = self.switch_to_next(
                GmailRotation(), observe_only=True, require_uid=True,
                keep_settings_open=(lambda identity: identity.uid == target.uid) if keep_settings_open else False,
            ).identity
            if observed.uid != target.uid:
                raise RuntimeError(
                    f"Gmail login did not switch: expected UID {target.uid}, found UID {observed.uid}"
                )
        if target.uid:
            self._log(f"Verified signed-in Gmail UID {target.uid}")

    def _close_lilith_ui(
        self,
        screenshot: Path,
        lilith: _LilithScreen | None,
        *,
        keep_settings_open: bool = False,
    ) -> None:
        """Close the account overlay, optionally continuing back to city or map."""

        deadline = time.monotonic() + self.game.timing.scaled(30.0)
        clicks = {"popup": 0, "user_center": 0, "settings_menu": 0, "governor_profile": 0}
        frame = None
        last_state = "unknown"
        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            if frame is None and lilith is None:
                screenshot, frame = self._capture()
                lilith = self._read_lilith_screen(frame)
            if lilith is not None:
                last_state = lilith.state
                if lilith.state in {"switch_popup", "dropdown_open"}:
                    key, bounds = "popup", lilith.popup_close
                elif lilith.state == "user_center":
                    key, bounds = "user_center", lilith.user_center_close
                else:
                    key, bounds = None, None
            else:
                last_state, _, _ = self.rok_menus._detect_menu_state(screenshot, frame)
                if last_state == "map_or_city" or (keep_settings_open and last_state == "settings_menu"):
                    return
                if self.rok_menus._recover_menu_interruption(screenshot, last_state):
                    key, bounds = None, None
                elif last_state in {"settings_menu", "governor_profile"}:
                    key = last_state
                    bounds = self._find_game_menu_close(frame)
                else:
                    key, bounds = None, None

            if key is not None and bounds is not None:
                self._bump(clicks, key, f"{key} close button")
                self._log(f"Closing {key.replace('_', ' ')}")
                self.game.click(bounds, screenshot)
            self.game.wait(0.6)
            screenshot, frame = self._capture()
            lilith = self._read_lilith_screen(frame)

        destination = "settings, city or map" if keep_settings_open else "the city or map"
        raise RuntimeError(f"Could not return to {destination}; last screen: {last_state}")

    @staticmethod
    def _find_game_menu_close(frame: Any) -> Box | None:
        """Find the X on a centered settings or governor panel."""
        height, width = frame.shape[:2]
        template = load_gray_frame(_MENU_CLOSE_TEMPLATE)
        if template is None:
            raise RuntimeError("Could not load the menu close-button template")
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        left, right = round(width * 0.65), round(width * 0.99)
        bottom = round(height * 0.20)
        region = gray[:bottom, left:right]
        score, (x, y, scale) = ScreenDetector._best_scale_match(
            region, template, maximum_scale=1.35
        )
        if score < 0.75:
            return None
        return (left + x, y, round(template.shape[1] * scale),
                round(template.shape[0] * scale))

    def _wait_for_state_change(self, previous_state: str) -> None:
        """Wait briefly until the screen advances past ``previous_state``."""

        self.game.wait(_ACTION_RETRY_DELAY)
        deadline = time.monotonic() + self.game.timing.scaled(_STATE_CHANGE_TIMEOUT)
        for _scan in screen_scan_attempts(deadline, clock=time.monotonic):
            screenshot, frame = self._capture()
            lilith = self._read_lilith_screen(frame)
            if lilith is not None:
                state = lilith.state
            else:
                state, _bounds, _score = self.rok_menus._detect_menu_state(
                    screenshot,
                    frame,
                )
            if lilith is None and self.rok_menus._recover_menu_interruption(screenshot, state):
                continue
            if state != previous_state and state != "unknown":
                return
            self.game.wait(self.game.timing.poll_interval)

    # ------------------------------------------------------------------ #
    # Vision
    # ------------------------------------------------------------------ #

    @staticmethod
    def _is_lilith_ui(frame: Any) -> bool:
        """Cheap colour gate before any OCR: Lilith's web UI is white/grey."""

        small = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA)
        if small.ndim == 2:
            return False
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        low_saturation = float(np.mean(hsv[..., 1] < 28))
        bright = float(np.mean(hsv[..., 2] > 120))
        return (
            low_saturation >= _LILITH_LOW_SAT_RATIO
            and bright >= _LILITH_BRIGHT_RATIO
        )

    def _read_lilith_screen(self, frame: Any) -> _LilithScreen | None:
        """Classify the Lilith account UI, or return None for RoK screens."""

        if not self._is_lilith_ui(frame):
            return None

        popup = self._read_popup(frame)
        if popup is not None:
            return popup
        screen = self._read_user_center(frame)
        if screen is not None:
            return screen
        unknown = _LilithScreen(state="lilith_unknown")
        unknown.confirm_button = self._find_confirm_button(frame)
        return unknown

    @classmethod
    def _find_red_login_button(cls, frame: Any) -> Box | None:
        """Sub-millisecond HSV color detection for the red 'Đăng nhập' button."""

        height, width = frame.shape[:2]
        cached = _POPUP_LOGIN_CACHE.get((height, width))
        if cached is not None:
            cx, cy, cw, ch = cached
            patch = frame[cy : cy + ch, cx : cx + cw]
            if patch.size > 0:
                hsv = cv2.cvtColor(patch, cv2.COLOR_BGR2HSV)
                mask = cv2.inRange(hsv, (0, 120, 140), (12, 255, 255)) | cv2.inRange(
                    hsv, (170, 120, 140), (180, 255, 255)
                )
                if float(np.mean(mask > 0)) > 0.40:
                    return cached

        rx0, ry0 = round(width * 0.32), round(height * 0.46)
        rx1, ry1 = round(width * 0.68), round(height * 0.62)
        crop = frame[ry0:ry1, rx0:rx1]
        if crop.size == 0:
            return None
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (0, 120, 140), (12, 255, 255)) | cv2.inRange(
            hsv, (170, 120, 140), (180, 255, 255)
        )
        if float(np.mean(mask > 0)) < 0.10:
            return None
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contours:
            bx, by, bw, bh = cv2.boundingRect(c)
            if bw > width * 0.15 and bh > height * 0.03:
                hit = (rx0 + bx, ry0 + by, bw, bh)
                _POPUP_LOGIN_CACHE[(height, width)] = hit
                return hit
        return None

    def _read_user_center(self, frame: Any) -> _LilithScreen | None:
        """Read Trung Tâm Người Dùng: title, UID, email, 'Chuyển tài khoản'.

        Also works on the dimmed background behind the account popup.
        """

        height, width = frame.shape[:2]
        # Targeted static ROI: Left user panel (title, UID, switch button, email)
        crop_region = (0, 0, round(width * 0.52), round(height * 0.35))
        detections = read_text_detections(
            frame,
            crop_region,
            upscale=2.0,
        )
        title = next(
            (
                bounds
                for text, bounds, _score in detections
                if "trungtam" in _compact(text)
                and bounds[1] < height * 0.12
            ),
            None,
        )
        if title is None:
            return None

        screen = _LilithScreen(state="user_center")
        new_switch = self._find_user_center_switch_button(frame)
        emails: list[tuple[int, str]] = []
        uids: list[tuple[int, str]] = []
        for text, bounds, score in detections:
            compact = _compact(text)
            if (
                screen.switch_link is None
                and compact.startswith("chuy")
                and "taikh" in compact
                and bounds[1] < height * 0.25
            ):
                screen.switch_link = bounds
                _USER_CENTER_SWITCH_CACHE[(height, width)] = bounds
            label = _email_label(text)
            if label and score >= 0.5:
                emails.append((bounds[1], label))
                continue
            folded = fold_account_text(text).replace(" ", "")
            match = _UID_PATTERN.search(folded)
            if not match:
                match = _ACCOUNT_ID_PATTERN.search(folded)
            if match:
                uids.append((bounds[1], match.group(1)))
        if new_switch is not None:
            screen.switch_link = new_switch
        # Fallback to cached switch link if OCR missed the button this frame.
        if screen.switch_link is None:
            screen.switch_link = _USER_CENTER_SWITCH_CACHE.get((height, width))

        # The account's own rows are the topmost; popup rows sit lower.
        email = min(emails)[1] if emails else None
        uid = min(uids)[1] if uids else None
        if email or uid:
            screen.current = GmailIdentity(email=email, uid=uid)
        screen.user_center_close = self._find_close_button(
            frame,
            (round(width * 0.90), 0, width - round(width * 0.90), round(height * 0.10)),
        )
        if new_switch is not None:
            # The redesigned center uses a back arrow before the title,
            # rather than the old close button in the top-right corner.
            screen.user_center_close = (
                round(width * 0.018), round(height * 0.015),
                round(width * 0.03), round(height * 0.055),
            )
        return screen

    @staticmethod
    def _find_user_center_switch_button(frame: Any) -> Box | None:
        """Find the red switch button in the redesigned left account panel."""
        height, width = frame.shape[:2]
        left, top = round(width * 0.20), round(height * 0.50)
        right, bottom = round(width * 0.45), round(height * 0.75)
        crop = frame[top:bottom, left:right]
        if crop.size == 0:
            return None
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (0, 120, 140), (12, 255, 255)) | cv2.inRange(
            hsv, (170, 120, 140), (180, 255, 255)
        )
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in sorted(contours, key=cv2.contourArea, reverse=True):
            x, y, w, h = cv2.boundingRect(contour)
            if w >= width * 0.12 and h >= height * 0.04:
                return (left + x, top + y, w, h)
        return None

    def _read_popup(self, frame: Any) -> _LilithScreen | None:
        """Read the centered 'Chuyển tài khoản' popup and its dropdown."""

        height, width = frame.shape[:2]
        left, top = round(width * 0.20), round(height * 0.18)
        detections = read_text_detections(
            frame,
            (left, top, round(width * 0.60), round(height * 0.72)),
            upscale=2.0,
        )
        # The popup title is horizontally centred; the user-center link with
        # the same text sits left of centre, so prefer the most centred hit.
        title_candidates = [
            bounds
            for text, bounds, _score in detections
            if _compact(text).startswith("chuy")
            and "taikh" in _compact(text)
            and abs(bounds[0] + bounds[2] / 2 - width / 2) <= width * 0.07
        ]
        if not title_candidates:
            return None
        title = min(
            title_candidates,
            key=lambda bounds: abs(bounds[0] + bounds[2] / 2 - width / 2),
        )

        below = [item for item in detections if item[1][1] > title[1] + title[3] * 0.5]
        # Wrapped rows must be joined before matching, or the wrapped
        # account vanishes from the list and the dropdown reading
        # alternates between frames (see _merge_wrapped_email_lines).
        below = _merge_wrapped_email_lines(below)
        emails: list[tuple[str, Box]] = []
        uids: list[tuple[str, Box]] = []
        login_button: Box | None = self._find_red_login_button(frame)
        close_button: Box | None = None
        for text, bounds, _score in detections:
            if (
                close_button is None
                and text.strip() in {"×", "x", "X", "✕", "十", "+", "*"}
                and bounds[0] > title[0] + title[2]
                and abs(bounds[1] - title[1]) <= height * 0.06
            ):
                close_button = bounds
        for text, bounds, score in below:
            compact = _compact(text)
            label = _email_label(text)
            if label and score >= 0.5:
                emails.append((label, bounds))
                continue
            folded = fold_account_text(text).replace(" ", "")
            uid_match = _UID_PATTERN.search(folded)
            if not uid_match:
                uid_match = _ACCOUNT_ID_PATTERN.search(folded)
            if uid_match:
                uids.append((uid_match.group(1), bounds))
                continue
            if (
                login_button is None
                and compact.startswith("dang")
                and "nh" in compact
                and len(compact) <= 9
                and not any(char.isdigit() for char in compact)
            ):
                login_button = bounds

        emails.sort(key=lambda item: item[1][1])
        title_bottom = title[1] + title[3]
        field_top_limit = title_bottom + round(height * 0.09)
        field = emails[0] if emails and emails[0][1][1] <= field_top_limit else None
        field_bottom = field[1][1] + field[1][3] if field else field_top_limit
        list_uids = [item for item in uids if item[1][1] >= field_bottom]
        # A real popup always shows its 'Đăng nhập' button or, when the
        # dropdown covers that button, UID rows of the listed accounts.
        if login_button is None and not list_uids:
            return None

        screen = _LilithScreen(state="switch_popup", popup_close=close_button)
        if field:
            screen.field_email, screen.field_bounds = field
            _POPUP_FIELD_CACHE[(height, width)] = field[1]
        elif (height, width) in _POPUP_FIELD_CACHE:
            screen.field_bounds = _POPUP_FIELD_CACHE[(height, width)]
        elif login_button is not None:
            # Empty field: tap the band between the title and 'Đăng nhập'.
            band = max(1, login_button[1] - title_bottom)
            screen.field_bounds = (
                title[0],
                title_bottom + round(band * 0.25),
                title[2],
                max(1, round(band * 0.5)),
            )
        screen.login_button = login_button

        if list_uids:
            screen.state = "dropdown_open"
            row_labels = [(email, bounds) for email, bounds in emails if bounds[1] >= field_bottom]
            unmatched_ids = sorted(list_uids, key=lambda item: item[1][1])
            for index, (email, bounds) in enumerate(row_labels):
                email_height = max(1, bounds[3])
                next_label_y = row_labels[index + 1][1][1] if index + 1 < len(row_labels) else height
                uid_row = next(
                    (
                        (uid_text, uid_bounds)
                        for uid_text, uid_bounds in unmatched_ids
                        if 0 < uid_bounds[1] - bounds[1] <= email_height * 2.2
                        and uid_bounds[1] < next_label_y
                        and abs(uid_bounds[0] - bounds[0]) <= width * 0.05
                    ),
                    None,
                )
                if uid_row is not None:
                    unmatched_ids.remove(uid_row)
                screen.entries.append(_DropdownEntry(email, uid_row[0] if uid_row else None, bounds))
            screen.entries.extend(_DropdownEntry(None, uid, bounds) for uid, bounds in unmatched_ids)
            screen.entries.sort(key=lambda entry: entry.center_y)
        return screen

    def _find_account_button(
        self,
        frame: Any,
        *,
        character_button: Box | None,
        use_label: bool,
    ) -> Box | None:
        """Locate the settings-menu 'Tài khoản' button (icon above its label)."""

        height, width = frame.shape[:2]
        label: Box | None = None
        cached = _ACCOUNT_BUTTON_CACHE.get((height, width))
        if cached is not None:
            nx, ny, nw, nh = cached
            # Verify the pinned label with one small OCR crop.
            crop = (
                round((nx - nw * 0.5) * width),
                round((ny - nh * 1.0) * height),
                round(nw * 2.0 * width),
                round(nh * 3.0 * height),
            )
            for text, bounds, _score in read_text_detections(frame, crop, upscale=2.5):
                if _is_account_label(text):
                    label = bounds
                    break
        if label is None:
            detections = read_text_detections(
                frame,
                (
                    round(width * 0.04),
                    round(height * 0.10),
                    round(width * 0.92),
                    round(height * 0.87),
                ),
                upscale=1.6,
            )
            label = next(
                (bounds for text, bounds, _score in detections if _is_account_label(text)),
                None,
            )
        if label is None:
            return None
        x, y, label_width, label_height = label
        _ACCOUNT_BUTTON_CACHE[(height, width)] = (
            x / width,
            y / height,
            label_width / width,
            label_height / height,
        )
        if use_label:
            return label
        # The icon sits above its label; the 'Nhân vật' template (icon +
        # label) gives the icon-to-label distance at the current scale.
        offset = (
            character_button[3] * 0.44
            if character_button is not None
            else label_height * 2.5
        )
        size = max(label_height * 2, round(offset * 0.6))
        center_x = x + label_width / 2
        center_y = max(size / 2, y + label_height / 2 - offset)
        return (
            round(center_x - size / 2),
            round(center_y - size / 2),
            round(size),
            round(size),
        )

    @staticmethod
    def _find_confirm_button(frame: Any) -> Box | None:
        """Generic Lilith confirmation dialog button (Xác nhận / Đồng ý)."""

        height, width = frame.shape[:2]
        for text, bounds, _score in read_text_detections(
            frame,
            (
                round(width * 0.25),
                round(height * 0.30),
                round(width * 0.50),
                round(height * 0.50),
            ),
            upscale=1.8,
        ):
            compact = _compact(text)
            if compact in {"xacnhan", "xacnhn", "dongy", "dngy", "tieptuc", "tiptuc"}:
                return bounds
        return None

    @staticmethod
    def _find_close_button(frame: Any, region: Box) -> Box | None:
        for text, bounds, _score in read_text_detections(frame, region, upscale=2.0):
            if text.strip() in {"×", "x", "X", "✕", "十", "+", "*"}:
                return bounds
        # Fallback to the canonical top-right corner inside the region.
        rx, ry, rw, rh = region
        if rw >= 20 and rh >= 20:
            return (rx + rw - round(rw * 0.4), ry + round(rh * 0.1), round(rw * 0.3), round(rh * 0.6))
        return None

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def _bump(clicks: dict[str, int], key: str, description: str) -> None:
        clicks[key] += 1
        if clicks[key] > _MAX_ACTION_ATTEMPTS:
            raise RuntimeError(
                f"{description} did not respond after {_MAX_ACTION_ATTEMPTS} clicks"
            )

    @staticmethod
    def _retry_note(count: int) -> str:
        return f" (retry {count - 1})" if count > 1 else ""

    def _capture(self) -> tuple[Path, Any]:
        return capture_account_screen(self.game)

    def _log(self, message: str) -> None:
        self.log(format_log(message, "Gmail"))


def _compact(text: str) -> str:
    """Accent-free, lowercase, letters/digits only (OCR-variant tolerant)."""

    return "".join(char for char in fold_account_text(text) if char.isalnum())


def _email_text(text: str) -> str:
    return "".join(fold_account_text(text).split())


def _clipped_email_prefix(text: str) -> str | None:
    compact = _email_text(text)
    match = _CLIPPED_EMAIL_PATTERN.search(compact)
    if match:
        return match.group(1)
    if _EMAIL_PATTERN.search(compact):
        return None
    match = _TRUNCATED_EMAIL_PATTERN.search(compact)
    return match.group(1) if match else None


def _email_label(text: str) -> str | None:
    prefix = _clipped_email_prefix(text)
    if prefix:
        return f"{prefix}..."
    match = _EMAIL_PATTERN.search(_email_text(text))
    return match.group(1) if match else None


def _visible_email_labels_match(field: str, row: str | None) -> bool:
    if row is None:
        return False
    field_prefix = _clipped_email_prefix(field)
    row_prefix = _clipped_email_prefix(row)
    if field_prefix and row_prefix:
        return field_prefix.startswith(row_prefix) or row_prefix.startswith(field_prefix)
    if field_prefix:
        return _email_text(row).startswith(field_prefix)
    return bool(row_prefix and _email_text(field).startswith(row_prefix))


def _merge_wrapped_email_lines(
    detections: list[tuple[str, Box, float]],
) -> list[tuple[str, Box, float]]:
    """Join the OCR lines of an e-mail row that wrapped onto several lines.

    The dropdown draws long addresses across two or three lines: a long
    local part can wrap before the ``@`` line, and the domain can wrap
    again (``thanhdanhngocthach`` / ``0811200@gmail`` / ``.com``). No
    single line matches the e-mail pattern, so without joining the whole
    wrapped block the row reads as a different address or disappears
    from the list and the dropdown reading alternates between frames.
    """

    ordered = sorted(detections, key=lambda item: (item[1][1], item[1][0]))
    claimed: set[int] = set()
    groups: dict[int, tuple[str, Box, float]] = {}
    skipped: set[int] = set()

    def lines_are_adjacent(above: Box, below: Box) -> bool:
        gap = below[1] - (above[1] + above[3])
        line_height = max(1, min(above[3], below[3]))
        overlaps_x = (
            below[0] < above[0] + above[2]
            and above[0] < below[0] + below[2]
        )
        # OCR can draw slightly overlapping boxes for separate lines.
        return (
            below[1] > above[1]
            and -(line_height // 4) <= gap <= line_height
            and overlaps_x
        )

    def joined_text(first: int, last: int) -> str:
        return "".join(_email_text(ordered[i][0]) for i in range(first, last + 1))

    def is_complete_email(text: str) -> bool:
        compact = _email_text(text)
        return bool(
            _EMAIL_PATTERN.search(compact)
            or _CLIPPED_EMAIL_PATTERN.search(compact)
        )

    for index, (text, _bounds, _score) in enumerate(ordered):
        if index in claimed:
            continue
        compact = _email_text(text)
        if (
            not _is_wrapped_email_fragment(text)
            or "@" not in compact
            or _EMAIL_PATTERN.search(compact) is not None
            or _CLIPPED_EMAIL_PATTERN.search(compact) is not None
        ):
            continue
        start = end = index
        # A local part that wrapped above the line holding the '@'
        # belongs to the same address.
        while start > 0 and start - 1 not in claimed:
            prev_text, prev_bounds, _ = ordered[start - 1]
            if (
                "@" in _email_text(prev_text)
                or not _is_wrapped_email_fragment(prev_text)
                or not lines_are_adjacent(prev_bounds, ordered[start][1])
            ):
                break
            start -= 1
        # A domain wrapped below the '@' line (usually a short TLD
        # fragment such as ``.com``) finishes the address.
        while end + 1 < len(ordered) and end + 1 not in claimed:
            if is_complete_email(joined_text(start, end)):
                break
            next_text, next_bounds, _ = ordered[end + 1]
            if (
                not _is_wrapped_email_fragment(next_text)
                or not lines_are_adjacent(ordered[end][1], next_bounds)
            ):
                break
            end += 1
        if end <= start:
            continue
        joined = joined_text(start, end)
        if not is_complete_email(joined):
            continue
        x1 = min(ordered[i][1][0] for i in range(start, end + 1))
        y1 = min(ordered[i][1][1] for i in range(start, end + 1))
        x2 = max(
            ordered[i][1][0] + ordered[i][1][2]
            for i in range(start, end + 1)
        )
        y2 = max(
            ordered[i][1][1] + ordered[i][1][3]
            for i in range(start, end + 1)
        )
        groups[start] = (
            joined,
            (x1, y1, x2 - x1, y2 - y1),
            min(ordered[i][2] for i in range(start, end + 1)),
        )
        claimed.update(range(start, end + 1))
        skipped.update(range(start + 1, end + 1))

    merged: list[tuple[str, Box, float]] = []
    for index, (text, bounds, score) in enumerate(ordered):
        if index in groups:
            merged.append(groups[index])
        elif index not in skipped:
            merged.append((text, bounds, score))
    return merged


def _is_wrapped_email_fragment(text: str) -> bool:
    compact = _email_text(text)
    core = compact.rstrip(".…")
    return bool(core) and all(char in _EMAIL_FRAGMENT_CHARS for char in core)


def _is_account_label(text: str) -> bool:
    compact = _compact(text)
    return compact.startswith("taikh") and len(compact) <= 9
