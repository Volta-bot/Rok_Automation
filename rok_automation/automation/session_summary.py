"""Per-character failures for the farming session summary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterator

from rok_automation.automation.gmail_switcher import GmailIdentity


@dataclass
class CharacterFailure:
    name: str
    gmail: GmailIdentity | None
    index: int | None
    actions: list[str]

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "gmail": self.gmail.to_dict() if self.gmail else None,
            "index": self.index,
            "actions": self.actions,
        }


def character_failure_lines(failures: list[CharacterFailure]) -> Iterator[str]:
    if failures:
        yield "[Error] RoK character action failures:"
    for number, failure in enumerate(failures, start=1):
        gmail = "unknown Gmail"
        if failure.gmail is not None:
            gmail = failure.gmail.email or failure.gmail.label()
        position = failure.index + 1 if failure.index is not None else "?"
        actions = ", ".join(failure.actions)
        yield f"[Error] {number}. {failure.name} - {gmail} - position {position} - Failed to {actions}"
