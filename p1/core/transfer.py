"""Transfer-time model: how long each wave's data takes to move, and whether it fits its cutover window.

The wave limit caps data *volume* (GB). Whether a wave can actually move in its cutover window depends on the link:

  throughput (GB/h) = bandwidth (Mbps) x efficiency x 3600 / 8000

Efficiency covers protocol overhead and contention on a shared link. An optional daily cap models a limit on how
much data may cross the link per day (for example, a change-board rule); once a day's quota is used, the transfer
waits for the next day. A wave fits when all of its data moves within the window. Otherwise the plan flags it and
states how much data must be pre-seeded (replicated or shipped on an offline device) before the window opens.

Deterministic and unit-tested; the validator reports a wave that misses its window as a warning, so it never blocks a
plan on its own.
"""

from dataclasses import asdict, dataclass

GB_PER_MEGABIT_HOUR = 3600 / 8000  # 1 Mbps sustained for one hour moves 0.45 decimal GB


@dataclass(frozen=True)
class LinkModel:
    bandwidth_mbps: float = 1000.0
    efficiency: float = 0.8
    daily_cap_gb: float | None = None
    window_hours: float = 48.0

    def __post_init__(self):
        if self.bandwidth_mbps <= 0 or not 0 < self.efficiency <= 1 or self.window_hours <= 0:
            raise ValueError("bandwidth and window must be positive and efficiency in (0, 1]")
        if self.daily_cap_gb is not None and self.daily_cap_gb <= 0:
            raise ValueError("daily_cap_gb must be positive when set")

    @property
    def gb_per_hour(self) -> float:
        return self.bandwidth_mbps * self.efficiency * GB_PER_MEGABIT_HOUR

    def _capped(self) -> bool:
        return self.daily_cap_gb is not None and self.daily_cap_gb < self.gb_per_hour * 24

    def hours_for(self, gb: float) -> float:
        """Elapsed hours to move `gb`, counting the wait for the next day's quota when a daily cap applies."""
        if gb <= 0:
            return 0.0
        rate = self.gb_per_hour
        if not self._capped():
            return gb / rate
        full_days, rest = divmod(gb, self.daily_cap_gb)
        if rest == 0:  # the last day ends as soon as its quota is moved
            full_days, rest = full_days - 1, self.daily_cap_gb
        return full_days * 24 + rest / rate

    def capacity_gb(self, hours: float) -> float:
        """Data that can move within `hours` (the inverse of hours_for)."""
        rate = self.gb_per_hour
        if not self._capped():
            return hours * rate
        full_days, rest_h = divmod(hours, 24)
        return full_days * self.daily_cap_gb + min(self.daily_cap_gb, rest_h * rate)


def estimate(wave_totals_gb: dict[int, float], link: LinkModel) -> dict:
    """Per-wave transfer time, window fit and pre-seed volume for a plan's wave totals."""
    in_window = link.capacity_gb(link.window_hours)
    rows = []
    for wave, gb in sorted(wave_totals_gb.items()):
        hours = link.hours_for(gb)
        fits = hours <= link.window_hours + 1e-9
        rows.append({"wave": int(wave), "transfer_gb": round(gb, 1), "hours": round(hours, 1),
                     "days": round(hours / 24, 2), "fits_window": fits,
                     "preseed_gb": 0.0 if fits else round(max(0.0, gb - in_window), 1)})
    longest = max(rows, key=lambda r: r["hours"], default=None)
    return {
        **asdict(link),
        "effective_gb_per_hour": round(link.gb_per_hour, 1),
        "max_gb_in_window": round(in_window, 1),
        "waves": rows,
        "waves_over_window": [r["wave"] for r in rows if not r["fits_window"]],
        "longest_wave": longest["wave"] if longest else None,
        "longest_wave_hours": longest["hours"] if longest else 0.0,
        "total_hours": round(sum(r["hours"] for r in rows), 1),
        "preseed_gb_total": round(sum(r["preseed_gb"] for r in rows), 1),
    }
