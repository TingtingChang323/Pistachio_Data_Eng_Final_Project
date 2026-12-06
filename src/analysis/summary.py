"""The result shape shared by Q1-Q4, so the app pages and the report state the same insights."""

from dataclasses import dataclass, field

import pandas as pd


# The term a table shows for each serving.market_events category.
CAUSE_TERMS = {"weather": "Weather shock", "policy": "Trade policy", "consumer": "Consumer trend"}


@dataclass
class Kpi:
    """One number that backs a claim in the headline."""
    value: str
    label: str
    note: str = ""
    tone: str = "context"  # "answer": supports the answer; "shock": an outside event; "context"


@dataclass
class Insight:
    """One thing the data shows beyond the KPIs: a short claim and one or two full sentences of evidence,
    with the number that carries it shown beside the text."""
    title: str
    text: str
    value: str = ""
    value_label: str = ""
    source: str = ""  # the dataset the number comes from, e.g. "USDA PSD"


@dataclass(frozen=True)
class Source:
    """An outside event cited by a result, with where it was reported."""
    year: int
    event: str
    name: str
    url: str


@dataclass
class Summary:
    headline: str  # the answer, in one or two sentences
    insights: list[Insight] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)
    limitations: list[str] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)  # outside events cited, in citation order
    kpis: list[Kpi] = field(default_factory=list)
    implication: str = ""  # what the result means for growers, traders or buyers
    emphasis: dict[str, list[tuple[int, str, str]]] = field(default_factory=dict)  # table -> (row, column, tone)

    def cite(self, events: pd.DataFrame) -> None:
        """Add each event's source to sources, once."""
        for event in events.itertuples():
            source = Source(int(event.year), event.event, event.source_name, event.source_url)
            if source not in self.sources:
                self.sources.append(source)

    def emphasize(self, table: str, row: int, column: str, tone: str = "answer") -> None:
        """Mark one cell of a table as a key result ("answer") or an outside shock ("shock")."""
        self.emphasis.setdefault(table, []).append((row, column, tone))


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


def change_words(value: float) -> str:
    """A percent change in words, e.g. 'rose 12%', 'fell 4%', 'was flat'."""
    if not round(value):
        return "was flat"
    return f"{'rose' if value > 0 else 'fell'} {abs(round(value))}%"


def event_text(event) -> str:
    """An event's description with its source as a Markdown link, e.g. for a table cell."""
    return f"{event.event}. [{event.source_name}]({event.source_url})"


def possessive(name: str) -> str:
    """'Iran' -> "Iran's", 'United States' -> "United States'"."""
    return f"{name}'" if name.endswith("s") else f"{name}'s"


def kt(value) -> str:
    """Format metric tons as thousands, e.g. '1,132k t'."""
    return f"{value / 1000:,.0f}k t"
