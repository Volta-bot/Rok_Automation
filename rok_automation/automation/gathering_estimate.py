"""Process a march's retained images independently of emulator input."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Callable

import numpy as np

from rok_automation.game.error_screenshots import ErrorScreenshots
from rok_automation.logic.gathering_time import format_duration, gathering_seconds
from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.gathering import read_gathering_bonus, read_march_seconds, read_node_reserve


@dataclass(frozen=True)
class GatheringScreen:
    frame: np.ndarray
    button: tuple[int, int, int, int]


def log_gathering_estimate(
    account: str,
    army_number: int,
    resource: Resource,
    node: GatheringScreen | None,
    troops: GatheringScreen | None,
    *,
    earlier_node: GatheringScreen | None = None,
    confirmed: bool,
    dispatched_at: datetime | None = None,
    errors: ErrorScreenshots,
    log: Callable[[str], None],
) -> datetime | None:
    def warn(reason: str) -> None:
        if confirmed:
            log(f"[Warning] {account} | Army {army_number}/5 gathering time unavailable ({reason})")

    if node is None:
        warn("node details screen unavailable")
        return None
    earlier = (earlier_node.frame, earlier_node.button) if earlier_node is not None else None
    reserve = read_node_reserve(node.frame, node.button, earlier=earlier)
    if reserve is None:
        warn("could not read node reserve")
        errors.save("gathering reserve", frame=node.frame, log_prefix="[Capture]")
        return None
    if troops is None:
        warn("troop composition screen unavailable")
        return None
    bonus = read_gathering_bonus(troops.frame, troops.button)
    if bonus is None:
        warn("could not read gathering speed bonus")
        errors.save("gathering speed bonus", frame=troops.frame, log_prefix="[Capture]")
        return None
    if not confirmed:
        return None
    seconds = gathering_seconds(resource, reserve, bonus)
    log(
        f"[Troops] {account} | Army {army_number}/5 estimated farming time {format_duration(seconds)} "
        f"({reserve:,} {resource.value} remaining, +{bonus}% gathering speed)"
    )
    if dispatched_at is None:
        return None
    march_seconds = read_march_seconds(troops.frame, troops.button)
    if march_seconds is None:
        log(f"[Warning] {account} | Army {army_number}/5 return time unavailable (could not read march timer)")
        errors.save("march timer", frame=troops.frame, log_prefix="[Capture]")
        return None
    return dispatched_at + timedelta(seconds=seconds + 2 * march_seconds)
