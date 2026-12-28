"""Command-line entry point for emulator detection and screenshot capture."""

import argparse
import os
import sys
from contextlib import nullcontext
from datetime import datetime
from rok_automation.game.console import WORKER_READY, format_log, safe_print as print
from pathlib import Path
from typing import Any

from rok_automation.automation.controller import FarmingController
from rok_automation.automation.gmail_switcher import DEFAULT_GMAIL_STATE_PATH
from rok_automation.game.emulators import EmulatorInstance, families
from rok_automation.game.error_screenshots import RUN_FOLDER_ENV, RUN_STARTED_AT_ENV, error_screenshot_run, report_failure
from rok_automation.game.frame import CANONICAL_CAPTURE_SIZE
from rok_automation.game.native import open_native_interface, resolve_native_target
from rok_automation.game.pause import clear_paused
from rok_automation.runtime import use_worker_state, worker_state_dir, worker_state_file
from rok_automation.vision.screen import ScreenDetector, ScreenState, save_frame
from rok_automation.logic.resource_selector import (
    RESOURCE_LEVELS,
    Resource,
    format_resource_amount,
)

_RESOURCE_DISPLAY_NAMES = {
    Resource.GOLD: "Gold (Vàng)",
    Resource.STONE: "Stone (Đá)",
    Resource.FOOD: "Food (Ngô)",
    Resource.WOOD: "Wood (Gỗ)",
}


def _run_stockpile_check(game: Any) -> int:
    """Capture the current screen and report stockpiles + farming choice.

    Mirrors the controller's fallback: a resource keyword in the account
    name wins, otherwise the lowest top-bar stockpile is farmed, and the
    weighted-random pick is only used when nothing could be read.
    """

    from rok_automation.logic.resource_selector import (
        lowest_stockpile_resource,
        random_preferred_resource,
    )
    from rok_automation.vision.resource_bar import read_resource_bar
    from rok_automation.vision.screen import ScreenDetector, load_color_frame

    try:
        screenshot_path = game.screenshot()
        save_frame(screenshot_path)
    except (OSError, RuntimeError) as exc:
        print(f"Screenshot failed: {exc}")
        report_failure(game, "stockpiles", reason=str(exc))
        return 1
    print(f"Screenshot saved: {screenshot_path}")

    frame = load_color_frame(screenshot_path)
    if frame is None:
        print(f"Could not read the captured frame: {screenshot_path}")
        report_failure(game, "stockpiles", screenshot=screenshot_path, reason="Could not read the captured frame")
        return 1

    try:
        stockpiles = read_resource_bar(frame)
    except RuntimeError as exc:
        print(f"Stockpile OCR failed: {exc}")
        stockpiles = {}

    print("Stockpiles (top bar):")
    for resource in Resource:
        amount = stockpiles.get(resource)
        if amount is None:
            print(f"  {resource.value}: not readable")
        else:
            print(f"  {resource.value}: {format_resource_amount(amount)}")

    keyword_resource: Resource | None = None
    account_name: str | None = None
    try:
        detection = ScreenDetector().detect(screenshot_path)
        if detection.state.value == "world_map":
            account_name = detection.account_name
            keyword_resource = detection.preferred_resource
    except (OSError, RuntimeError, ValueError):
        pass

    if account_name:
        print(f"Account: {account_name}")
    if keyword_resource is not None:
        print(
            f"Would farm: {keyword_resource.value} — resource keyword in "
            "the account name"
        )
        return 0

    chosen = lowest_stockpile_resource(stockpiles)
    if chosen is not None:
        print(
            f"Would farm: {chosen.value} — lowest top-bar stockpile "
            f"({format_resource_amount(stockpiles[chosen] or 0)})"
        )
    else:
        fallback = random_preferred_resource()
        report_failure(game, "stockpiles", screenshot=screenshot_path, reason="Stockpile values were unreadable")
        print(
            f"Would farm: {fallback.value} — stockpiles unreadable, "
            "random choice (Gold weighted higher)"
        )
    return 0


def _build_game(args):
    """Open the emulator connection, or report why it failed."""

    try:
        family, instance, serial = resolve_native_target(args.emulator, args.emulator_index, args.adb_serial)
        pause_flag = worker_state_dir(instance.index) / "pause.flag"
        # The GUI clears the flag before spawning so a later pause is respected.
        if os.environ.get("ROK_GUI_WORKER") != "1":
            clear_paused(pause_flag)
        interface = open_native_interface(
            family, instance, serial,
            adb_path=args.adb_path,
            pause_flag_path=pause_flag,
            log=lambda message: print(format_log(message, "Capture")),
        )
    except Exception as exc:  # noqa: BLE001 - reported to the user
        print(f"Emulator: Disconnected ({exc})")
        family = args.emulator or "mumu"
        instance = f"{family}-{args.emulator_index}" if args.emulator_index is not None else None
        report_failure(None, "connection", reason=str(exc), instance=instance)
        return None

    # Remember the emulator that was asked for, so the next run can use it
    # without repeating the flag.
    if args.emulator:
        try:
            from rok_automation.game.emulators import save_selection

            save_selection(args.emulator, args.emulator_index)
        except OSError:
            pass

    return interface


def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    parser = argparse.ArgumentParser(description="Rise of Kingdoms emulator tools")
    parser.add_argument(
        "--screenshot",
        nargs="?",
        const=True,
        type=Path,
        metavar="PATH",
        help="capture the MuMu game screen over ADB",
    )
    parser.add_argument(
        "--detect-screen",
        action="store_true",
        help="capture MuMu and classify the visible game screen",
    )
    parser.add_argument(
        "--check-stockpiles",
        action="store_true",
        help=(
            "capture the game and report the top-bar stockpiles plus the "
            "resource the automation would choose to farm"
        ),
    )
    parser.add_argument(
        "--farm",
        action="store_true",
        help=(
            "farm each linked RoK character across all logged-in Gmail accounts, "
            "dispatching up to five armies per character"
        ),
    )
    parser.add_argument(
        "--resource-override",
        choices=tuple(resource.value.lower() for resource in Resource),
        help="search this resource first without reading the governor name (requires --farm)",
    )
    parser.add_argument(
        "--cycle-gmail-only", action="store_true",
        help="visit each signed-in Gmail and return to the starting Gmail without farming",
    )
    parser.add_argument(
        "--daily-reward",
        action="store_true",
        help="claim daily VIP and campaign rewards before farming each account",
    )
    parser.add_argument("--alliance-resource", action="store_true",
                        help="attempt one preset #1 march to an eligible alliance resource node before normal farming")
    parser.add_argument(
        "--daily-reward-only",
        action="store_true",
        help="claim daily VIP and campaign rewards on the current account and exit",
    )
    parser.add_argument(
        "--city-tasks-only",
        action="store_true",
        help="collect enabled city resources and forge on the current account without farming",
    )
    parser.add_argument(
        "--account-tasks-only",
        action="store_true",
        help="run enabled account routines without resource searches, using the selected switching scope",
    )
    parser.add_argument(
        "--test-city-resources", action="store_true",
        help="test city resource collection on the current account",
    )
    parser.add_argument(
        "--test-event-pumpkin", action="store_true",
        help="tap the event pumpkin once if visible in the current City view",
    )
    parser.add_argument(
        "--test-vip-shop", action="store_true",
        help="buy the designated VIP blueprint chest on the current character and exit",
    )
    parser.add_argument(
        "--test-alliance-help", action="store_true",
        help="tap the Alliance Help handshake once if visible in the current City or World Map view",
    )
    parser.add_argument(
        "--test-alliance-resource", action="store_true",
        help="attempt one alliance resource march on the current character and exit",
    )
    parser.add_argument(
        "--test-forge-material", choices=("Leather", "Iron", "Wood", "Bone"),
        help="test forge production of the selected material on the current account",
    )
    parser.add_argument(
        "--test-skip-account", choices=("rok", "gmail"),
        help="skip the current RoK or Gmail account without farming",
    )
    parser.add_argument(
        "--no-switch-gmail",
        action="store_true",
        help="farm characters in the current Gmail only (do not switch Gmail accounts)",
    )
    parser.add_argument(
        "--current-rok-only",
        action="store_true",
        help="farm the first starred RoK character per Gmail, or the active one with --no-switch-gmail",
    )
    parser.add_argument(
        "--gmail-state",
        type=Path,
        metavar="PATH",
        help="custom path for Gmail rotation progress JSON",
    )
    parser.add_argument(
        "--search-level",
        type=int,
        choices=RESOURCE_LEVELS,
        help="known active level from controller context for a found resource",
    )
    parser.add_argument(
        "--emulator",
        metavar="NAME",
        help=(
            "emulator family to drive: "
            + ", ".join(family.key for family in families())
            + " (default: mumu)"
        ),
    )
    parser.add_argument(
        "--emulator-index",
        type=int,
        metavar="N",
        help="emulator instance index to drive (default: the running one)",
    )
    parser.add_argument(
        "--adb-serial",
        metavar="SERIAL",
        help="ADB device serial to use (default: the connected emulator)",
    )
    parser.add_argument(
        "--adb-path",
        metavar="PATH",
        help="path to the adb executable (default: MuMu's bundled adb)",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="launch the graphical user interface (ROKauto Control Center)",
    )
    parser.add_argument(
        "--show-console",
        action="store_true",
        help="keep the terminal console visible when launching GUI",
    )
    args = parser.parse_args()
    if args.cycle_gmail_only and (args.farm or args.account_tasks_only or args.no_switch_gmail or args.current_rok_only):
        parser.error("--cycle-gmail-only cannot be combined with account routines or restricted account scope")
    if args.farm and args.account_tasks_only:
        parser.error("--farm and --account-tasks-only select different workflows")
    if args.resource_override is not None and not args.farm:
        parser.error("--resource-override requires --farm")

    if args.gui:
        from rok_automation.ui.app import launch_gui
        return launch_gui(hide_console=not args.show_console)

    try:
        started_at = datetime.fromisoformat(os.environ.get(RUN_STARTED_AT_ENV, ""))
    except ValueError:
        started_at = None
    shared_folder = os.environ.get(RUN_FOLDER_ENV)
    with error_screenshot_run(started_at, shared_folder=Path(shared_folder) if shared_folder else None):
        return _run_worker(args)


def _run_worker(args) -> int:
    game = _build_game(args)
    if game is None:
        return 1

    try:
        instance = getattr(game, "instance", None)
        with use_worker_state(instance.index) if isinstance(instance, EmulatorInstance) else nullcontext():
            if args.gmail_state is None:
                args.gmail_state = worker_state_file(DEFAULT_GMAIL_STATE_PATH)
            return _run_game_command(game, args)
    except Exception as exc:
        print(f"[Error] Automation command stopped: {exc}")
        report_failure(game, "worker", reason=str(exc))
        return 1


def _run_game_command(game, args) -> int:
    if args.test_event_pumpkin:
        from rok_automation.automation.city_tasks import run_event_pumpkin

        return 0 if run_event_pumpkin(game, ScreenDetector(), log=print) else 1

    if args.test_alliance_help:
        from rok_automation.automation.alliance_help import run_alliance_help

        try:
            game.dismiss_mumu_ads = True
            run_alliance_help(game, ScreenDetector(), log=print, allow_world_map=True)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"[Error] Alliance Help test stopped: {exc}")
            report_failure(game, "alliance help", reason=str(exc))
            return 1
        return 0

    if args.test_vip_shop:
        from rok_automation.automation.vip_shop import VipShopRunner

        result = VipShopRunner(game, ScreenDetector(), log=print).run()
        return 0 if result.completed and result.navigation_ready else 1

    if args.test_alliance_resource:
        game.dismiss_mumu_ads = True
        try:
            sent = FarmingController(game).farm_current_alliance_node()
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"[Error] Alliance resource check could not finish ({exc})")
            report_failure(game, "alliance res", reason=str(exc))
            return 1
        return 0 if sent else 1

    if args.check_stockpiles:
        return _run_stockpile_check(game)

    if args.screenshot is not None or args.detect_screen:
        screenshot_path = (args.screenshot if isinstance(args.screenshot, Path)
                           else Path(game.screenshot_path).with_name("mumu.png"))
        try:
            output_path = game.screenshot()
            output_path = save_frame(output_path, screenshot_path)
        except (OSError, RuntimeError) as exc:
            print(f"Screenshot failed: {exc}")
            report_failure(game, "capture", reason=str(exc))
            return 1
        print(f"Screenshot saved: {output_path}")
        print(
            "  (normalised to "
            f"{CANONICAL_CAPTURE_SIZE[0]}x{CANONICAL_CAPTURE_SIZE[1]} "
            "for resolution-independent detection)"
        )

        if args.detect_screen:
            try:
                detector = ScreenDetector()
                detection = detector.detect(
                    output_path,
                    expected_resource_level=args.search_level,
                )
                extended_view = None
                close_control = None
                if detection.state is ScreenState.WORLD_MAP:
                    from rok_automation.game.popups import locate_extended_view
                    extended_view = locate_extended_view(detector, output_path)
                elif detection.state is ScreenState.UNKNOWN:
                    from rok_automation.game.popups import locate_unknown_menu_control
                    close_control = locate_unknown_menu_control(
                        detector, output_path, close_only=True,
                    )
            except (OSError, RuntimeError, ValueError) as exc:
                print(f"Screen detection failed: {exc}")
                report_failure(game, "detect", screenshot=output_path, reason=str(exc))
                return 1
            level = ""
            if detection.state.value in {"resource_search", "resource_found"}:
                level_value = (
                    str(detection.resource_level)
                    if detection.resource_level is not None
                    else "unknown"
                )
                level = f", level={level_value}"
            route = ""
            if detection.green_route_detected is not None:
                route_state = (
                    "detected" if detection.green_route_detected else "not_detected"
                )
                route_confidence = (
                    detection.green_route_confidence
                    if detection.green_route_confidence is not None
                    else 0.0
                )
                route = (
                    f", green_route={route_state}"
                    f" (confidence={route_confidence:.3f})"
                )
            coordinates = ""
            if detection.resource_coordinates is not None:
                x, y = detection.resource_coordinates
                coordinates = f", resource_coordinates=({x},{y})"
            print(
                f"Screen: {detection.state.value}{level}{route}{coordinates} "
                f"(confidence={detection.confidence:.3f}, evidence={detection.evidence})"
            )
            if close_control is not None:
                label, hit = close_control
                control_name = "Close X" if label == "X button" else label
                x, y, width, height = hit.bounds
                print(
                    f"{control_name} detected at ({x + width // 2}, {y + height // 2}) "
                    f"(confidence={hit.confidence:.3f})"
                )
            if detection.state.value == "world_map":
                print(
                    "Extended view popup: "
                    + ("detected" if extended_view is not None else "not detected")
                )
                account_name = detection.account_name or "not recognized"
                resource_name = _RESOURCE_DISPLAY_NAMES.get(
                    detection.preferred_resource,
                    "unknown (no recognized resource keyword)",
                )
                print(
                    f"Account: {account_name}; preferred resource: {resource_name}"
                )
                if detection.armies_out is not None:
                    print(f"Armies already marching: {detection.armies_out}/5")
                else:
                    print("Armies already marching: not recognized")

    game.dismiss_mumu_ads = True
    if args.cycle_gmail_only:
        from rok_automation.automation.gmail_cycle import cycle_gmail_accounts
        try:
            if os.environ.get("ROK_GUI_WORKER") == "1":
                print(WORKER_READY)
            cycle_gmail_accounts(game)
        except KeyboardInterrupt:
            print("[Warning] Gmail cycle stopped by user")
            return 1
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"[Error] Gmail cycle stopped safely: {exc}")
            report_failure(game, "gmail", reason=str(exc))
            return 1
        return 0

    if args.test_skip_account:
        from rok_automation.automation.skip_test import run_skip_test
        try:
            run_skip_test(game, args.test_skip_account, args.gmail_state)
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"Account skip test stopped safely: {exc}")
            report_failure(game, f"{args.test_skip_account} skip", reason=str(exc))
            return 1
        return 0

    if args.test_city_resources or args.test_forge_material:
        try:
            FarmingController(game)._run_city_tasks_from_current_screen(
                collect_resources=args.test_city_resources,
                forge_material=args.test_forge_material,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"City task test stopped safely: {exc}")
            return 1
        return 0

    if args.city_tasks_only and not (args.farm or args.account_tasks_only):
        try:
            FarmingController(game)._run_enabled_city_tasks()
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"City tasks stopped safely: {exc}")
            return 1

    if not args.account_tasks_only and (args.daily_reward_only or (args.daily_reward and not args.farm)):
        from rok_automation.automation.daily_reward import DailyRewardClaimer
        claimer = DailyRewardClaimer(game)
        success = claimer.claim_all()
        return 0 if success else 1

    if args.farm or args.account_tasks_only:
        from rok_automation.game.rok_launch import restart_rok

        try:
            controller = FarmingController(
                game,
                daily_rewards=args.daily_reward,
                alliance_resource=args.alliance_resource,
                farm_resources=args.farm,
                restart_game=lambda: restart_rok(game),
                resource_override=Resource(args.resource_override.title()) if args.resource_override else None,
                switch_gmail=not args.no_switch_gmail,
                switch_rok_accounts=not args.current_rok_only,
                gmail_state_path=args.gmail_state,
            )
            if os.environ.get("ROK_GUI_WORKER") == "1":
                print(WORKER_READY)
            context = controller.run()
        except KeyboardInterrupt:
            print("\n[!] Force stop requested by user.")
            return 1
        except (OSError, RuntimeError, ValueError) as exc:
            print(f"Account routines stopped safely: {exc}")
            return 1
        if context.last_error:
            print(
                f"Account routines stopped after {context.armies_dispatched} armies: "
                f"{context.last_error}"
            )
            return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
