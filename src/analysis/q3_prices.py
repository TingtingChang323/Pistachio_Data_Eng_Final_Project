"""Q3: how are trade volumes associated with export unit values and producer prices?

Correlations use yearly log changes, not levels: prices that merely trend together would
show a high correlation in levels even when their year-to-year moves are unrelated.
"""

import numpy as np
import pandas as pd

from src.analysis.summary import Insight, Kpi, Summary, pct_change_at, possessive, signed_pct

MAIN_PRODUCERS = ["United States", "Iran", "Türkiye"]
SMALL_EXPORTER_SHARE = 0.05  # below 5% of producer exports, a country's correlations rest on small trades
CLOSE_LINK_R = 0.5           # |r| at or above this counts as prices moving together
WEAK_LINK_R = 0.3            # |r| below this counts as barely related
EXPORTER_TABLE = "Volume, unit value, and producer price by exporter (yearly changes)"
SHOCK_TABLE = "Prices around weather shocks"


def change_correlation(frame: pd.DataFrame, a: str, b: str) -> tuple[float, int]:
    """Correlation of the yearly log changes of columns a and b in a year-sorted frame, and its n."""
    changes = np.log(frame[[a, b]]).diff().dropna()
    return (float(changes[a].corr(changes[b])) if len(changes) > 2 else float("nan")), len(changes)


def exporter_table(ex: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name in MAIN_PRODUCERS:
        e = ex[(ex.name == name) & (ex.export_mt > 0)].sort_values("year")
        priced = e.dropna(subset=["producer_price_usd_per_kg"])
        r_volume, n_volume = change_correlation(e, "export_mt", "unit_value_usd_per_kg")
        r_price, n_price = change_correlation(priced, "unit_value_usd_per_kg", "producer_price_usd_per_kg")
        share = e.share_of_producer_exports_mt.mean()
        rows.append({
            "Exporter": name,
            "Share of producer exports (%)": round(share * 100, 1),
            "r, volume vs unit value": round(r_volume, 2),
            "n (volume)": n_volume,
            "r, unit value vs producer price": round(r_price, 2),
            "n (price)": n_price,
            "Avg unit value ($/kg)": round(e.unit_value_usd_per_kg.mean(), 2),
            "Avg producer price ($/kg)": round(priced.producer_price_usd_per_kg.mean(), 2),
            "Note": "Small exporter: read with care" if share < SMALL_EXPORTER_SHARE else "",
        })
    return pd.DataFrame(rows)


def shock_table(ex: pd.DataFrame, shocks: pd.DataFrame) -> pd.DataFrame:
    """Export volume, unit value and grower price changes in each weather-shock year and the year after."""
    rows = []
    for shock in shocks.itertuples():
        e = ex[ex.m49 == shock.m49].set_index("year")
        for year, when in [(shock.year, "Shock year"), (shock.year + 1, "Year after")]:
            rows.append({"Shock": shock.shock, "Country": shock.name, "Year": year, "When": when,
                         "Grower price (%)": pct_change_at(e.producer_price_usd_per_kg, year),
                         "Export unit value (%)": pct_change_at(e.unit_value_usd_per_kg, year),
                         "Export volume (%)": pct_change_at(e.export_mt, year)})
    table = pd.DataFrame(rows, columns=["Shock", "Country", "Year", "When", "Grower price (%)",
                                        "Export unit value (%)", "Export volume (%)"]).round(1)
    return table.dropna(subset=["Grower price (%)", "Export unit value (%)"], how="all")


def _moved(change: float) -> str:
    """'rose 57%', 'fell 14%' or 'was flat'."""
    if not round(change):
        return "was flat"
    return f"{'rose' if change > 0 else 'fell'} {abs(change):.0f}%"


def _shock_sentence(around: pd.DataFrame, labels: dict[str, str]) -> str:
    """The biggest grower-price move around a shock, and whether grower prices moved more than export prices."""
    if around.empty:
        return "No weather shock falls within the years that have prices."
    grower_moved_more = (around["Grower price (%)"].abs() > around["Export unit value (%)"].abs())
    every_shock = grower_moved_more.groupby(around.Shock).any().all()
    biggest = around.loc[around["Grower price (%)"].abs().idxmax()]
    claim = ("Weather shocks move farm-gate prices more than export prices" if every_shock
             else "Weather shocks move both farm-gate and export prices")
    return (f"{claim}: after the {labels[biggest.Shock]} in {int(biggest.Year)}, {possessive(biggest.Country)} "
            f"grower price {_moved(biggest['Grower price (%)'])} while its export unit value "
            f"{_moved(biggest['Export unit value (%)'])}.")


def _kpis(around: pd.DataFrame, exporters: pd.DataFrame, labels: dict[str, str]) -> list[Kpi]:
    kpis = []
    for when in ["Shock year", "Year after"]:
        rows = around[around.When == when].dropna(subset=["Grower price (%)"])
        if rows.empty:
            continue
        row = rows.loc[rows["Grower price (%)"].abs().idxmax()]
        timing = f"{labels[row.Shock]} year" if when == "Shock year" else f"Year after the {labels[row.Shock]}"
        export_change = signed_pct(row["Export unit value (%)"])
        kpis.append(Kpi(signed_pct(row["Grower price (%)"]), f"{possessive(row.Country)} grower price, {int(row.Year)}",
                        f"{timing[0].upper()}{timing[1:]}; export unit value {export_change}",
                        "shock"))
    for _, row in exporters[exporters.Note == ""].iterrows():
        r = row["r, unit value vs producer price"]
        kpis.append(Kpi(f"r = {r:.2f}", f"{row.Exporter}: export vs grower price",
                        f"Yearly changes, n = {row['n (price)']}", "answer" if abs(r) >= CLOSE_LINK_R else "context"))
    return kpis


def _price_link_sentence(exporters: pd.DataFrame) -> str:
    """Which large exporters' export and grower prices move together."""
    sentences = []
    for _, row in exporters[exporters.Note == ""].iterrows():
        r = row["r, unit value vs producer price"]
        if abs(r) >= CLOSE_LINK_R:
            sentences.append(f"{possessive(row.Exporter)} export and grower prices move together "
                             f"(r = {r:.2f} on yearly changes).")
        else:
            sentences.append(f"{possessive(row.Exporter)} do not (r = {r:.2f}).")
    return " ".join(sentences)


def summarize(wt: pd.DataFrame, ex: pd.DataFrame, events: pd.DataFrame) -> Summary:
    """Price links by exporter, price moves around weather shocks, and the world-level volume link."""
    exporters = exporter_table(ex)
    shocks = events[(events.category == "weather") & events.m49.isin(ex.m49.unique())].assign(
        shock=lambda e: e.name + " " + e.year.astype(str))
    around = shock_table(ex, shocks)
    labels = dict(zip(shocks.shock, shocks.label))
    s = Summary(headline=f"{_shock_sentence(around, labels)} {_price_link_sentence(exporters)}".strip(),
                kpis=_kpis(around, exporters, labels))
    s.implication = ("For growers, a local crop failure lifts the farm-gate price; for importers, export prices "
                     "barely react because other origins fill the gap (see Q1). Iran's farm price in US dollars "
                     "also moves with its exchange rate, so compare it with US prices with care.")

    iran_shocks = shocks[shocks.name == "Iran"]
    if not iran_shocks.empty:
        start = int(iran_shocks.year.min())
        iran = ex[ex.name == "Iran"].set_index("year").loc[start:]
        grower = iran.producer_price_usd_per_kg.dropna()
        s.insights.append(Insight(
            f"Iran's farm price fell back after the {start} frost",
            f"In the {start} frost year, Iran's grower price reached ${grower.iloc[0]:.2f}/kg; by {grower.index[-1]} "
            f"it was ${grower.iloc[-1]:.2f}. Over the same years its export unit value stayed between "
            f"${iran.unit_value_usd_per_kg.min():.2f} and ${iran.unit_value_usd_per_kg.max():.2f}/kg.",
            f"${grower.iloc[0]:.2f} → ${grower.iloc[-1]:.2f}",
            f"Iran grower price, US$/kg, {start}-{grower.index[-1]}", "FAOSTAT"))
    for _, row in exporters[exporters.Note == ""].iterrows():
        r = row["r, volume vs unit value"]
        if abs(r) >= CLOSE_LINK_R or row.Exporter == "United States":
            direction = "lower" if r < 0 else "higher"
            name = "US" if row.Exporter == "United States" else row.Exporter  # as an adjective
            s.insights.append(Insight(
                f"Big {name} export years sell at {direction} prices",
                f"In years when {name} export volume rose, its export unit value tended to "
                f"{'fall' if r < 0 else 'rise'} (r = {r:.2f} over {row['n (volume)']} yearly changes).",
                f"r = {r:.2f}", f"{row.Exporter}: export volume vs unit value", "FAOSTAT"))
    d = wt.dropna(subset=["producer_export_mt_yoy_pct", "producer_unit_value_yoy_pct"])
    r_world = d.producer_export_mt_yoy_pct.corr(d.producer_unit_value_yoy_pct)
    if abs(r_world) < WEAK_LINK_R:
        s.insights.append(Insight(
            "Worldwide, export volume and price move independently",
            f"Across all producers, yearly changes in export volume and unit value are barely related "
            f"(r = {r_world:.2f} over {len(d)} years), so the world total says little about the price.",
            f"r = {r_world:.2f}", "World export volume vs unit value", "FAOSTAT"))

    last = wt.dropna(subset=["weighted_producer_price_usd_per_kg"]).iloc[-1]
    s.limitations += [
        "Unit value is trade value divided by tonnage, an average over product forms and buyers, not a "
        "transaction price.",
        f"Producer prices cover at most {int(exporters['n (price)'].max()) + 1} years per country; the "
        f"{int(last.year)} export-weighted price covers {last.priced_export_share * 100:.0f}% of producer exports.",
        "Iran's grower price is converted to US dollars, so exchange-rate swings move it as much as supply does.",
    ]
    for name in exporters.loc[exporters.Note != "", "Exporter"]:
        s.limitations.append(f"{name} ships less than {SMALL_EXPORTER_SHARE * 100:.0f}% of producer exports, so "
                             f"its correlations rest on small trades.")
    s.tables[EXPORTER_TABLE] = exporters
    s.tables[SHOCK_TABLE] = around.reset_index(drop=True)
    if not around.empty:
        biggest = int(s.tables[SHOCK_TABLE]["Grower price (%)"].abs().idxmax())
        s.emphasize(SHOCK_TABLE, biggest, "Grower price (%)", "shock")
        s.emphasize(SHOCK_TABLE, biggest, "Export unit value (%)")
    for row in exporters.index[(exporters.Note == "")
                               & (exporters["r, unit value vs producer price"].abs() >= CLOSE_LINK_R)]:
        s.emphasize(EXPORTER_TABLE, int(row), "r, unit value vs producer price")
    s.cite(shocks[shocks.shock.isin(around.Shock)])
    s.metrics.update(r_yoy=r_world)
    return s
