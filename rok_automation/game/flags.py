"""Runtime flags the interface can change while a run is in progress.

The automation runs in its own process, so the interface cannot simply
hand it a new setting. Instead both sides agree on a small file: the
interface writes it, the automation reads it before every account.

That is what makes an option such as *Collect Daily Rewards* work while
a run is going: switching it on takes effect from the next account.
"""

from __future__ import annotations

import os
from pathlib import Path

from rok_automation.runtime import base_state_dir, worker_state_file
from rok_automation.settings import preference_enabled, set_preference

_STATE_DIR = base_state_dir()

# The file the interface writes and the automation reads.
DEFAULT_DAILY_REWARD_FLAG_PATH = _STATE_DIR / "daily_reward.flag"
DEFAULT_CITY_RESOURCES_FLAG_PATH = _STATE_DIR / "city_resources.flag"
EVENT_PUMPKIN_FLAG_FILENAME = "event_pumpkin.flag"
DEFAULT_EVENT_PUMPKIN_FLAG_PATH = _STATE_DIR / EVENT_PUMPKIN_FLAG_FILENAME
VIP_SHOP_FLAG_FILENAME = "vip_shop.flag"
DEFAULT_VIP_SHOP_FLAG_PATH = _STATE_DIR / VIP_SHOP_FLAG_FILENAME
AUTO_HEAL_FLAG_FILENAME = "auto_heal.flag"
AUTO_HEAL_PREFERENCE_ENV = "ROK_AUTO_HEAL_PREFERENCE"
DEFAULT_FORGE_MATERIAL_PATH = _STATE_DIR / "forge_material.txt"
DEFAULT_ALLIANCE_RESOURCE_FLAG_PATH = _STATE_DIR / "alliance_resource.flag"
DEFAULT_ALLIANCE_HELP_FLAG_PATH = _STATE_DIR / "alliance_help.flag"
RESTART_ROK_PREFERENCE_ENV = "ROK_RESTART_ROK_PREFERENCE"


def _flag_enabled(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def _set_flag(enabled: bool, path: Path) -> None:
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("enabled", encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def cuda_ocr_enabled() -> bool:
    return preference_enabled("cuda_ocr")


def set_cuda_ocr_enabled(enabled: bool) -> None:
    set_preference("cuda_ocr", enabled)


def link_with_emulator_enabled() -> bool:
    return preference_enabled("link_with_emulator")


def set_link_with_emulator_enabled(enabled: bool) -> None:
    set_preference("link_with_emulator", enabled)


def restart_rok_enabled() -> bool:
    override = os.environ.get(RESTART_ROK_PREFERENCE_ENV)
    return not _flag_enabled(Path(override)) if override else preference_enabled("restart_rok")


def set_restart_rok_enabled(enabled: bool) -> None:
    if override := os.environ.get(RESTART_ROK_PREFERENCE_ENV):
        _set_flag(not enabled, Path(override))
    else:
        set_preference("restart_rok", enabled)


def alliance_help_enabled(path: Path | None = None) -> bool:
    return _flag_enabled(path or worker_state_file(DEFAULT_ALLIANCE_HELP_FLAG_PATH))


def set_alliance_help(enabled: bool, path: Path | None = None) -> None:
    _set_flag(enabled, path or worker_state_file(DEFAULT_ALLIANCE_HELP_FLAG_PATH))


def alliance_resource_enabled(path: Path | None = DEFAULT_ALLIANCE_RESOURCE_FLAG_PATH) -> bool:
    if path is DEFAULT_ALLIANCE_RESOURCE_FLAG_PATH:
        path = worker_state_file(path)
    return path is not None and path.is_file()


def set_alliance_resource(enabled: bool, path: Path | None = DEFAULT_ALLIANCE_RESOURCE_FLAG_PATH) -> None:
    if path is None:
        return
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("enabled", encoding="utf-8")
    else:
        path.unlink(missing_ok=True)


def _resolve(path: Path | None) -> Path:
    return path or DEFAULT_DAILY_REWARD_FLAG_PATH


def daily_rewards_enabled(path: Path | None = None) -> bool:
    """Whether daily rewards should be claimed for the next account."""

    try:
        return _resolve(path).is_file()
    except OSError:
        return False


def set_daily_rewards(enabled: bool, path: Path | None = None) -> Path:
    """Turn the daily reward option on or off for the running automation."""

    destination = _resolve(path)
    if enabled:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text("enabled", encoding="utf-8")
    else:
        clear_daily_rewards(destination)
    return destination


def clear_daily_rewards(path: Path | None = None) -> None:
    """Remove the daily reward flag."""

    destination = _resolve(path)
    try:
        destination.unlink()
    except FileNotFoundError:
        pass
    except OSError:
        pass


def city_resources_enabled(
    path: Path | None = DEFAULT_CITY_RESOURCES_FLAG_PATH,
) -> bool:
    """Whether city resource-production icons should be collected."""

    if path is DEFAULT_CITY_RESOURCES_FLAG_PATH:
        path = worker_state_file(path)
    try:
        return path is not None and path.is_file()
    except OSError:
        return False


def set_city_resources(
    enabled: bool,
    path: Path | None = DEFAULT_CITY_RESOURCES_FLAG_PATH,
) -> Path | None:
    """Enable or disable city resource collection for the next account."""

    if path is None:
        return None
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("enabled", encoding="utf-8")
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    return path


def vip_shop_enabled(path: Path | None = None) -> bool:
    """Whether to buy the VIP blueprint chest after farming."""
    return _flag_enabled(path or worker_state_file(DEFAULT_VIP_SHOP_FLAG_PATH))


def set_vip_shop(enabled: bool, path: Path | None = None) -> None:
    _set_flag(enabled, path or worker_state_file(DEFAULT_VIP_SHOP_FLAG_PATH))


def event_pumpkin_enabled(path: Path | None = None) -> bool:
    return _flag_enabled(path or worker_state_file(DEFAULT_EVENT_PUMPKIN_FLAG_PATH))


def set_event_pumpkin(enabled: bool, path: Path | None = None) -> None:
    _set_flag(enabled, path or worker_state_file(DEFAULT_EVENT_PUMPKIN_FLAG_PATH))


def auto_heal_enabled(path: Path | None = None) -> bool:
    if path is not None:
        return _flag_enabled(path)
    override = os.environ.get(AUTO_HEAL_PREFERENCE_ENV)
    return _flag_enabled(Path(override)) if override else preference_enabled("auto_heal")


def set_auto_heal(enabled: bool, path: Path | None = None) -> None:
    if path is not None:
        _set_flag(enabled, path)
    elif override := os.environ.get(AUTO_HEAL_PREFERENCE_ENV):
        _set_flag(enabled, Path(override))
    else:
        set_preference("auto_heal", enabled)


def forge_material_to_produce(
    path: Path | None = DEFAULT_FORGE_MATERIAL_PATH,
) -> str | None:
    """Return the selected forge material, or ``None`` when forging is off."""

    if path is DEFAULT_FORGE_MATERIAL_PATH:
        path = worker_state_file(path)
    if path is None:
        return None
    try:
        material = path.read_text(encoding="utf-8").strip().casefold()
    except OSError:
        return None
    return material or None


def set_forge_material(
    material: str | None,
    path: Path | None = DEFAULT_FORGE_MATERIAL_PATH,
) -> Path | None:
    """Select a forge material, or clear the selection to disable forging."""

    if path is None:
        return None
    if material:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(material.strip().casefold(), encoding="utf-8")
    else:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    return path
