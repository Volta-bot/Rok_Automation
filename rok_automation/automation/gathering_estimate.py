"""Process a march's retained images independently of emulator input."""

from dataclasses import dataclass
from typing import Callable

import numpy as np

from rok_automation.game.error_screenshots import ErrorScreenshots
from rok_automation.logic.gathering_time import gathering_duration
from rok_automation.logic.resource_selector import Resource
from rok_automation.vision.gathering import read_gathering_bonus, read_node_reserve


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
    errors: ErrorScreenshots,
    log: Callable[[str], None],
) -> None:
    def warn(reason: str) -> None:
        if confirmed:
            log(f"[Warning] {account} | Army {army_number}/5 gathering time unavailable ({reason})")

    if node is None:
        warn("node details screen unavailable")
        return
    earlier = (earlier_node.frame, earlier_node.button) if earlier_node is not None else None
    reserve = read_node_reserve(node.frame, node.button, earlier=earlier)
    if reserve is None:
        warn("could not read node reserve")
        errors.save("gathering reserve", frame=node.frame, log_prefix="[Capture]")
        return
    if troops is None:
        warn("troop composition screen unavailable")
        return
    bonus = read_gathering_bonus(troops.frame, troops.button)
    if bonus is None:
        warn("could not read gathering speed bonus")
        errors.save("gathering speed bonus", frame=troops.frame, log_prefix="[Capture]")
        return
    if confirmed:
        duration = gathering_duration(resource, reserve, bonus)
        log(
            f"[Troops] {account} | Army {army_number}/5 estimated farming time {duration} "
            f"({reserve:,} {resource.value} remaining, +{bonus}% gathering speed)"
        )
