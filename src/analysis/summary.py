"""The result shape shared by Q1-Q3, so the app pages and the report state the same findings."""

from dataclasses import dataclass, field

import pandas as pd


@dataclass
class Summary:
    headline: str
    findings: list[str] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)


def pct(a, b) -> float:
    """Percent change from b to a."""
    return float((a / b - 1) * 100) if b else float("nan")


def kt(value) -> str:
    """Format metric tons as thousands, e.g. '1,132k t'."""
    return f"{value / 1000:,.0f}k t"
