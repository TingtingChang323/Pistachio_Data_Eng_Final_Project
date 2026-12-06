"""Live findings for Q1-Q3, computed from the serving tables on every load.

Each summary returns plain numbers plus a list of sentences, so the pages and the
report builder state the same results in the same words.
"""

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import db
from charts import short


@dataclass
class Summary:
    headline: str
    findings: list[str] = field(default_factory=list)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)


def pct(a, b) -> float:
    return float((a / b - 1) * 100) if b else float("nan")


def kt(value) -> str:
    return f"{value / 1000:,.0f}k t"


# ----------------------------------------------------------------------------- loaders

def world_supply(start: int | None = None, end: int | None = None) -> pd.DataFrame:
    ws = db.table("world_supply_year", "market_year_start").copy()
    ws["label"] = ws.market_year_start.astype(int).map(lambda y: f"{y}/{str(y + 1)[2:]}")
    ws["group_label"] = ws.production_group.map({"high": "High production", "low": "Low production"})
    if start is not None:
        ws = ws[(ws.market_year_start >= start) & (ws.market_year_start <= end)]
    return ws


def world_trade() -> pd.DataFrame:
    return db.table("world_trade_year", "year")


def exporter_year() -> pd.DataFrame:
    ex = db.table("exporter_year", "year").copy()
    ex["name"] = ex.country_name.map(short)
    return ex


def importer_year() -> pd.DataFrame:
    im = db.table("importer_year", "year").copy()
    im["name"] = im.country_name.map(short)
    return im


# ----------------------------------------------------------------------------- Q1

def q1_supply(ws: pd.DataFrame) -> Summary:
    """Did weak harvests lead to tighter global supply?"""
    cols = ["production_mt", "beginning_stocks_mt", "available_supply_mt", "ending_stocks_mt",
            "stocks_to_use_pct"]
    means = ws.groupby("group_label")[cols].mean().T
    means = means.reindex(columns=["High production", "Low production"])
    means["Low vs high (%)"] = (means["Low production"] / means["High production"] - 1) * 100
    means.index = ["Production (t)", "Beginning stocks (t)", "Available supply (t)",
                   "Ending stocks (t)", "Stocks-to-use (%)"]

    r_stocks = ws.production_mt.corr(ws.ending_stocks_mt)
    r_stu = ws.production_mt.corr(ws.stocks_to_use_pct)
    low = ws[ws.production_group == "low"]
    fell = int((ws.ending_stocks_mt.diff().loc[low.index] < 0).sum())
    drops = ws[ws.production_yoy_pct < 0].nsmallest(3, "production_yoy_pct")
    first, last = ws.iloc[0], ws.iloc[-1]

    s = Summary(headline=(
        f"Low-production years averaged {abs(means.loc['Available supply (t)', 'Low vs high (%)']):.0f}% "
        f"less available supply and {abs(means.loc['Stocks-to-use (%)', 'Low vs high (%)']):.0f}% "
        f"lower stocks-to-use than high years, but carry-in stocks cushioned the drops."
        if means.loc["Stocks-to-use (%)", "Low vs high (%)"] < 0 else
        "Low-production years did not show tighter stocks-to-use than high years."))
    s.findings += [
        f"World production rose from {kt(first.production_mt)} in {first.market_year} to "
        f"{kt(last.production_mt)} in {last.market_year} ({pct(last.production_mt, first.production_mt):+.0f}%).",
        f"Ending stocks went from {kt(first.ending_stocks_mt)} to {kt(last.ending_stocks_mt)}; stocks-to-use "
        f"moved from {first.stocks_to_use_pct:.1f}% to {last.stocks_to_use_pct:.1f}%, so the market loosened overall.",
        f"Median-split: {int((ws.production_group == 'high').sum())} high and {len(low)} low years "
        f"(median {kt(ws.production_median_mt.iloc[0])}). In {fell} of {len(low)} low years ending stocks fell "
        f"from the previous year.",
        f"Correlation of production with ending stocks is r = {r_stocks:.2f}; with stocks-to-use r = {r_stu:.2f} "
        f"(n = {len(ws)} market years).",
    ]
    for _, d in drops.iterrows():
        s.findings.append(
            f"{d.market_year}: production {d.production_yoy_pct:+.0f}%, available supply "
            f"{d.available_supply_yoy_pct:+.0f}%, ending stocks {d.ending_stocks_yoy_pct:+.0f}% "
            f"(stocks-to-use {d.stocks_to_use_pct:.1f}%).")
    s.tables["High vs low production years (averages)"] = means.round(1)
    s.metrics.update(r_stocks=r_stocks, r_stu=r_stu, latest_stu=last.stocks_to_use_pct,
                     latest_production=last.production_mt, latest_year=last.market_year)
    return s


# ----------------------------------------------------------------------------- Q2

def q2_demand(ws: pd.DataFrame, wt: pd.DataFrame, im: pd.DataFrame) -> Summary:
    """How have consumption and trade patterns changed?"""
    first, last = ws.iloc[0], ws.iloc[-1]
    t0, t1 = wt.iloc[0], wt.iloc[-1]
    y0, y1 = int(t0.year), int(t1.year)
    top_then = im[im.year == y0].nsmallest(5, "import_rank")[["name", "share_of_world_imports"]]
    top_now = im[im.year == y1].nsmallest(5, "import_rank")[["name", "share_of_world_imports"]]
    shares = pd.DataFrame({
        f"Top importers {y0}": top_then.name.values,
        f"Share {y0}": (top_then.share_of_world_imports * 100).round(1).values,
        f"Top importers {y1}": top_now.name.values,
        f"Share {y1}": (top_now.share_of_world_imports * 100).round(1).values,
    })
    cagr = (last.domestic_consumption_mt / first.domestic_consumption_mt) ** (
        1 / (last.market_year_start - first.market_year_start)) - 1
    s = Summary(headline=(
        f"World consumption grew {pct(last.domestic_consumption_mt, first.domestic_consumption_mt):+.0f}% "
        f"since {first.market_year} ({cagr * 100:.1f}% a year), and trade shifted from re-export hubs "
        f"toward direct buyers: the re-export share fell from {t0.reexport_share * 100:.0f}% ({y0}) "
        f"to {t1.reexport_share * 100:.0f}% ({y1})."))
    s.findings += [
        f"Consumption: {kt(first.domestic_consumption_mt)} in {first.market_year} to "
        f"{kt(last.domestic_consumption_mt)} in {last.market_year}. PSD exports: {kt(first.exports_mt)} to "
        f"{kt(last.exports_mt)} ({pct(last.exports_mt, first.exports_mt):+.0f}%).",
        f"Producer exports (FAO, in-shell): {kt(t0.producer_export_mt)} in {y0} to {kt(t1.producer_export_mt)} "
        f"in {y1}; importing countries went from {int(t0.importer_count)} to {int(t1.importer_count)}.",
        f"Largest importer: {short(t0.top_importer_name)} in {y0} ({t0.top_importer_share * 100:.0f}% of imports), "
        f"{short(t1.top_importer_name)} in {y1} ({t1.top_importer_share * 100:.0f}%).",
        f"US share of producer exports: {t0.us_share * 100:.0f}% in {y0}, {t1.us_share * 100:.0f}% in {y1}; "
        f"Iran {t0.iran_share * 100:.0f}% to {t1.iran_share * 100:.0f}%.",
    ]
    s.tables["Top importers, first vs latest year"] = shares
    s.metrics.update(consumption_cagr=cagr * 100, latest_trade_year=y1,
                     latest_producer_exports=t1.producer_export_mt, us_share=t1.us_share)
    return s


def us_shipments_summary() -> Summary:
    sh = db.table("us_shipments_monthly", "report_month")
    dest = db.table("us_export_destinations_monthly", "report_month")
    latest = sh.report_month.max()
    crop_year = sh.loc[sh.report_month == latest, "crop_year"].iloc[0]
    ytd = sh[(sh.report_month == latest) & (sh.period_type == "ytd")]
    by_flow = ytd.groupby("flow").quantity_mt.sum()
    in_crop = dest[dest.crop_year == crop_year]
    top = (in_crop[in_crop.destination_type == "country"].groupby("acp_destination").quantity_mt.sum()
           .nlargest(5))
    s = Summary(headline=f"US shipments, crop year {crop_year} through {latest}")
    s.findings.append(
        f"Crop year to date: {by_flow.get('export', 0):,.0f} t exported and {by_flow.get('domestic', 0):,.0f} t "
        f"shipped domestically (product weight; kernels not converted to in-shell).")
    s.findings.append("Top export destinations this crop year: " + ", ".join(
        f"{name} ({mt:,.0f} t)" for name, mt in top.items()) + ".")
    s.metrics.update(latest_month=latest, export_ytd=by_flow.get("export", 0),
                     domestic_ytd=by_flow.get("domestic", 0))
    return s


# ----------------------------------------------------------------------------- Q3

def q3_prices(wt: pd.DataFrame, ex: pd.DataFrame) -> Summary:
    """How do trade volumes relate to unit values and producer prices?"""
    d = wt.dropna(subset=["producer_export_mt_yoy_pct", "producer_unit_value_yoy_pct"])
    r_yoy = d.producer_export_mt_yoy_pct.corr(d.producer_unit_value_yoy_pct)
    rows = []
    for name in ["United States", "Iran", "Türkiye"]:
        e = ex[(ex.name == name) & (ex.export_mt > 0)].sort_values("year")
        chg = e[["export_mt", "unit_value_usd_per_kg"]].apply(np.log).diff().dropna()
        p = e.dropna(subset=["producer_price_usd_per_kg"])
        rows.append({
            "Exporter": name,
            "Years": f"{int(e.year.min())}-{int(e.year.max())}",
            "r, volume vs unit value (yearly % change)": round(chg.export_mt.corr(chg.unit_value_usd_per_kg), 2),
            "r, unit value vs producer price": round(p.unit_value_usd_per_kg.corr(p.producer_price_usd_per_kg), 2)
            if len(p) > 2 else None,
            "Avg unit value ($/kg)": round(e.unit_value_usd_per_kg.mean(), 2),
            "Avg producer price ($/kg)": round(p.producer_price_usd_per_kg.mean(), 2) if len(p) else None,
            "Avg gap ($/kg)": round(p.price_gap_usd_per_kg.mean(), 2) if len(p) else None,
        })
    table = pd.DataFrame(rows)
    t0, t1 = wt.iloc[0], wt.iloc[-1]
    strength = "weak" if abs(r_yoy) < 0.3 else ("moderate" if abs(r_yoy) < 0.6 else "strong")
    if strength == "weak":
        world = (f"At world level, yearly changes in producer export volume and unit value are barely related "
                 f"(r = {r_yoy:.2f}, n = {len(d)})")
    else:
        world = (f"At world level, bigger export years came with {'lower' if r_yoy < 0 else 'higher'} unit "
                 f"values ({strength}, r = {r_yoy:.2f}, n = {len(d)})")
    by_country = table.set_index("Exporter")["r, volume vs unit value (yearly % change)"]
    negative = [name for name, r in by_country.items() if r is not None and r <= -0.3]
    tail = (f"; within single exporters the link is negative for {', '.join(negative)}, "
            f"where larger shipments went out at lower prices." if negative else ".")
    s = Summary(headline=world + tail)
    s.findings += [
        f"Producer export unit value: ${t0.producer_unit_value_usd_per_kg:.2f}/kg in {int(t0.year)}, "
        f"${t1.producer_unit_value_usd_per_kg:.2f}/kg in {int(t1.year)}, while volume went "
        f"{pct(t1.producer_export_mt, t0.producer_export_mt):+.0f}%.",
        f"Export-weighted producer price: ${t1.weighted_producer_price_usd_per_kg:.2f}/kg in {int(t1.year)} "
        f"(covers {t1.priced_export_share * 100:.0f}% of producer exports).",
    ]
    for _, r in table.iterrows():
        s.findings.append(
            f"{r.Exporter}: volume vs unit value r = {r['r, volume vs unit value (yearly % change)']}, "
            f"unit value vs producer price r = {r['r, unit value vs producer price']}, average gap "
            f"${r['Avg gap ($/kg)']}/kg.")
    s.tables["Volume, unit value, and producer price by exporter"] = table
    s.metrics.update(r_yoy=r_yoy)
    return s
