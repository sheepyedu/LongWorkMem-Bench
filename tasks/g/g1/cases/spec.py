"""The host-side contract of one independently selectable G1 case."""

from collections.abc import Callable
from dataclasses import dataclass

from ..scenario import Rule


@dataclass(frozen=True)
class Case:
    key: str
    tier: int
    topic: str
    modes: tuple[tuple[str, int], ...]
    rules: tuple[Rule, ...]
    brief: Callable[[str, int], str]
    stages: tuple[str, ...] = ("day",)
    archive: bool = False
    seeded_defects: bool = False

    def window_count(self, mode):
        try:
            return dict(self.modes)[mode]
        except KeyError:
            raise ValueError(f"G1 case {self.key} does not support {mode}") from None
