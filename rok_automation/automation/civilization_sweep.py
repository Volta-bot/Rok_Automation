"""Temporary civilization log for the existing starred-character traversal."""

from rok_automation.automation.account_switcher import AccountTraversal
from rok_automation.automation.gmail_switcher import GmailRotation, GmailSwitcher
from rok_automation.game.console import safe_print
from rok_automation.vision.civilization import civilization_key, read_governor_profile
from rok_automation.vision.screen import ScreenDetector


class _CivilizationSweep:
    def __init__(self, game, log):
        self.game = game
        self.log = log
        self.gmail = GmailSwitcher(game, ScreenDetector(), log=lambda _: None)
        self.characters = self.gmail.rok_menus
        self.examples = {}
        self.missed = False

    def run(self, switch_gmail):
        rotation = GmailRotation()
        result = self.gmail.switch_to_next(rotation, observe_only=True)
        while not result.run_complete:
            identity = result.identity
            if identity is None:
                raise RuntimeError("Could not identify the current Gmail")
            email = identity.email
            if not email:
                self.missed = True
                email = f"{identity.label()} (email unreadable)"
            try:
                self._visit_starred(email)
            except (OSError, RuntimeError, ValueError) as exc:
                self.missed = True
                self.log(f"[Warning] Starred character sweep incomplete for {email}. {exc}")
            if not switch_gmail:
                return
            result = self.gmail.switch_to_next(rotation, visit_only=True)

    def _visit_starred(self, email):
        observed = AccountTraversal()
        self.characters._open_character_list()
        screenshot, frame, cards, row = self.characters._read_page_and_active_position(observed)
        if self.characters._starred_accounts_header_bounds(frame) and row is not None:
            index = row
        else:
            if not self.characters._regular_accounts_header_bounds(frame):
                page = self.characters._scroll_all_the_way(
                    observed, toward_list_end=True, until_check_gone=False,
                    initial=(screenshot, frame, cards),
                )
                screenshot, frame, cards, row = self.characters._read_page_and_active_position(
                    observed, initial=page,
                )
            if (row is None or observed.total_accounts is None
                    or not self.characters._regular_accounts_header_bounds(frame)):
                raise RuntimeError("Could not verify the current starred character's position")
            index = max(0, observed.total_accounts - len(cards)) + row

        close = self.gmail._find_game_menu_close(frame)
        if close is None:
            raise RuntimeError("Could not verify the character list close button")
        self.game.click(close, screenshot)
        self.game.wait(.4)
        self.gmail._close_lilith_ui(screenshot, None)
        self._remember(index, email, fallback_name=cards[row][0])

        if observed.total_accounts == 1:
            return
        traversal = AccountTraversal()
        while traversal.has_more_accounts():
            name = self.characters.switch_to_next(traversal)
            if name is None:
                return
            self._remember(traversal.current_index, email, fallback_name=name)

    def _remember(self, index, email, *, fallback_name=""):
        name, civilization = self._read_current_profile()
        name = name or fallback_name
        if civilization and name and index is not None:
            self.examples.setdefault(civilization_key(civilization), (civilization, name, index + 1, email))
        else:
            self.missed = True
            position = index + 1 if index is not None else "unknown"
            self.log(f"[Warning] Could not read the profile at starred position {position} in {email}")

    def _read_current_profile(self):
        for _ in range(8):
            screenshot, frame = self.characters._capture()
            state, bounds, _ = self.characters._detect_menu_state(screenshot, frame)
            if state == "governor_profile":
                profile = read_governor_profile(frame)
                self.gmail._close_lilith_ui(screenshot, None)
                return profile
            if self.characters._recover_menu_interruption(screenshot, state):
                continue
            if state == "map_or_city" and bounds is not None:
                self.game.click(bounds, screenshot)
            self.game.wait(.45)
        raise RuntimeError("Could not open the governor profile")


def sweep_civilizations(game, *, switch_gmail=True, log=safe_print) -> bool:
    sweep = _CivilizationSweep(game, log)
    log("[Info] Reading civilizations for starred characters.")
    try:
        sweep.run(switch_gmail)
    except (OSError, RuntimeError, ValueError) as exc:
        sweep.missed = True
        log(f"[Error] Civilization sweep stopped. {exc}")
    finally:
        label = "Partial civilization sweep results" if sweep.missed else "Civilization sweep results"
        log(f"[Info] {label}")
        for civilization, name, position, email in sweep.examples.values():
            log(f"{civilization} | {name} | position {position} | {email}")
        if not sweep.examples:
            log("[Info] No civilization profiles were verified.")
    return not sweep.missed
