"""Q3: how are trade volumes associated with export unit values and producer prices?

Correlations use yearly log changes, not levels: prices that merely trend together would
show a high correlation in levels even when their year-to-year moves are unrelated.
"""

import numpy as np
import pandas as pd

from src.analysis.summary import Summary, pct_change_at, possessive, signed_pct

MAIN_PRODUCERS = ["United States", "Iran", "Türkiye"]
SMALL_EXPORTER_SHARE = 0.05  # below 5% of producer exports, a country's correlations rest on small trades
CLOSE_LINK_R = 0.5           # |r| at or above this counts as prices moving together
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
            rows.append({"Shock": shock.label, "Country": shock.name, "Year": year, "When": when,
                         "Grower price (%)": pct_change_at(e.producer_price_usd_per_kg, year),
                         "Export unit value (%)": pct_change_at(e.unit_value_usd_per_kg, year),
                         "Export volume (%)": pct_change_at(e.export_mt, year)})
    table = pd.DataFrame(rows, columns=["Shock", "Country", "Year", "When", "Grower price (%)",
                                        "Export unit value (%)", "Export volume (%)"]).round(1)
    return table.dropna(subset=["Grower price (%)", "Export unit value (%)"], how="all")


def _shock_sentence(around: pd.DataFrame) -> str:
    """The biggest grower-price move around a shock, and whether grower prices moved more than export prices."""
    if around.empty:
        return "No weather shock falls within the years that have prices."
    grower_moved_more = (around["Grower price (%)"].abs() > around["Export unit value (%)"].abs())
    every_shock = grower_moved_more.groupby(around.Shock).any().all()
    biggest = around.loc[around["Grower price (%)"].abs().idxmax()]
    claim = ("Weather shocks show up in grower prices more than in export prices" if every_shock
             else "Weather shocks move both grower and export prices")
    return (f"{claim}: in {int(biggest.Year)}, {possessive(biggest.Country)} grower price moved "
            f"{signed_pct(biggest['Grower price (%)'])} while its export unit value moved "
            f"{signed_pct(biggest['Export unit value (%)'])}.")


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
        label=lambda e: e.name + " " + e.year.astype(str))
    around = shock_table(ex, shocks)
    s = Summary(headline=f"{_shock_sentence(around)} {_price_link_sentence(exporters)}".strip())

    for label, rows in around.groupby("Shock", sort=False):
        s.findings.append(f"{label}: " + "; ".join(
            f"{int(r.Year)} grower price {signed_pct(r['Grower price (%)'])}, export unit value "
            f"{signed_pct(r['Export unit value (%)'])}, export volume {signed_pct(r['Export volume (%)'])}"
            for _, r in rows.iterrows()) + ".")
    for _, row in exporters.iterrows():
        r = row["r, volume vs unit value"]
        if abs(r) >= CLOSE_LINK_R or row.Exporter == "United States":
            s.findings.append(f"{row.Exporter}: bigger export years came with {'lower' if r < 0 else 'higher'} "
                              f"unit values (r = {r:.2f}, n = {row['n (volume)']})"
                              + (", but its exports are small." if row.Note else "."))
    iran_shocks = shocks[shocks.name == "Iran"]
    if not iran_shocks.empty:
        start = int(iran_shocks.year.min())
        iran = ex[ex.name == "Iran"].set_index("year").loc[start:]
        grower = iran.producer_price_usd_per_kg.dropna()
        s.findings.append(f"Since its {start} frost, Iran's grower price in US dollars went from "
                          f"${grower.iloc[0]:.2f} to ${grower.iloc[-1]:.2f}/kg ({grower.index[-1]}), while its "
                          f"export unit value stayed between ${iran.unit_value_usd_per_kg.min():.2f} and "
                          f"${iran.unit_value_usd_per_kg.max():.2f}.")
    d = wt.dropna(subset=["producer_export_mt_yoy_pct", "producer_unit_value_yoy_pct"])
    r_world = d.producer_export_mt_yoy_pct.corr(d.producer_unit_value_yoy_pct)
    s.findings.append(f"World level: yearly changes in producer export volume and unit value are "
                      f"{'barely related' if abs(r_world) < 0.3 else 'related'} (r = {r_world:.2f}, n = {len(d)}).")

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
    s.tables[SHOCK_TABLE] = around
    s.cite(shocks[shocks.label.isin(around.Shock)])
    s.metrics.update(r_yoy=r_world)
    return s
