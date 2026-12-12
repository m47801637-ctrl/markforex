"""Swing Trade Pair Scanner.

Combines the fundamental pair bias with **daily and weekly** technical
structure. Deliberately no intraday data: confirmation requires the 1D EMA
stack (20 vs 200) *and* the 1W EMA stack (10 vs 30) to agree with the macro
bias, which is what keeps a swing position alive for days-to-weeks.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.market import TechState, pair_frame, technicals
from src.strength import PairBias


@dataclass
class ScanRow:
    base: str
    quote: str
    fund: float
    bias_label: str
    direction: int
    tech: TechState
    confirmation: str
    conviction: int
    rsi_flag: str

    @property
    def pair(self) -> str:
        return f"{self.base}/{self.quote}"

    @property
    def stop(self) -> float:
        """ATR stop in the direction of the bias."""
        return self.tech.stop_long if self.direction > 0 else self.tech.close * 2 - self.tech.stop_long

    @property
    def target(self) -> float:
        """2R target in the direction of the bias."""
        return self.tech.target_long if self.direction > 0 else self.tech.close * 2 - self.tech.target_long


def _confirmation(direction: int, tech_score: float) -> str:
    if direction == 0:
        return "No bias"
    if abs(tech_score) < 0.4:
        return "Partial"
    return "Confirmed" if np.sign(tech_score) == direction else "Conflict"


def _conviction(fund: float, tech: TechState, confirmation: str) -> int:
    strength = 0.6 * abs(fund) + 0.4 * abs(tech.tech_score) * 100.0
    multiplier = {"Confirmed": 1.0, "Partial": 0.75, "Conflict": 0.3}.get(confirmation, 0.5)
    return int(round(min(100.0, max(0.0, strength * multiplier))))


def _rsi_flag(direction: int, value: float) -> str:
    if direction > 0 and value >= 72:
        return "Extended"
    if direction < 0 and value <= 28:
        return "Extended"
    return "OK"


def build_scan(legs: dict, biases: list[PairBias]) -> list[ScanRow]:
    rows: list[ScanRow] = []
    for bias in biases:
        if bias.direction == 0:
            continue
        frame = pair_frame(legs, bias.base, bias.quote)
        if frame.empty or len(frame) < 260:
            continue
        tech = technicals(frame)
        confirmation = _confirmation(bias.direction, tech.tech_score)
        rows.append(
            ScanRow(
                base=bias.base,
                quote=bias.quote,
                fund=bias.fund_score,
                bias_label=bias.label,
                direction=bias.direction,
                tech=tech,
                confirmation=confirmation,
                conviction=_conviction(bias.fund_score, tech, confirmation),
                rsi_flag=_rsi_flag(bias.direction, tech.rsi),
            )
        )
    rows.sort(key=lambda r: (r.confirmation == "Confirmed", r.conviction), reverse=True)
    return rows


def top_long(rows: list[ScanRow], n: int = 3) -> list[ScanRow]:
    longs = [r for r in rows if r.direction > 0]
    longs.sort(key=lambda r: (r.confirmation == "Confirmed", r.conviction, r.fund), reverse=True)
    return longs[:n]


def top_short(rows: list[ScanRow], n: int = 3) -> list[ScanRow]:
    shorts = [r for r in rows if r.direction < 0]
    shorts.sort(key=lambda r: (r.confirmation == "Confirmed", r.conviction, -r.fund), reverse=True)
    return shorts[:n]
