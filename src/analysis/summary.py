"""The result shape shared by Q1-Q4, so the app pages and the report state the same findings."""

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Summary:
    headline: str
    findings: list[str] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)
    sources: dict[str, str] = field(default_factory=dict)  # label -> URL of each outside event cited

    def cite(self, events: pd.DataFrame) -> None:
        """Add each event's source to sources."""
        for event in events.itertuples():
            self.sources[f"{event.year} · {event.event} ({event.source_name})"] = event.source_url


def pct(a, b) -> float:
    """Percent change from b to a."""
    return float((a / b - 1) * 100) if b else float("nan")


def pct_change_at(series: pd.Series, year: int) -> float:
    """Percent change of a year-indexed series from year - 1 to year; NaN when either year is missing."""
    if year not in series.index or year - 1 not in series.index:
        return float("nan")
    return pct(series[year], series[year - 1])


def signed_pct(value: float) -> str:
    """A percent change with its sign, e.g. '+57%'; rounds to '0%' rather than '-0%'."""
    return f"{round(value):+d}%" if round(value) else "0%"


def possessive(name: str) -> str:
    """'Iran' -> "Iran's", 'United States' -> "United States'"."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def kt(value) -> str:
    """Format metric tons as thousands, e.g. '1,132k t'."""
    return f"{value / 1000:,.0f}k t"
