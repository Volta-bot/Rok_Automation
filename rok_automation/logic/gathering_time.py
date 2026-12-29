"""Estimate the time needed to gather the observed node reserve."""

from decimal import Decimal

from rok_automation.logic.resource_selector import Resource


_HOURLY_RATES = {
    Resource.FOOD: 138_600,
    Resource.WOOD: 138_600,
    Resource.STONE: 103_950,
    Resource.GOLD: 46_200,
}


def gathering_duration(resource: Resource, reserve: int, bonus: Decimal) -> str:
    seconds = round(3600 * reserve / (_HOURLY_RATES[resource] * (1 + bonus / 100)))
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
