"""Q2: how have global consumption and trade patterns changed?"""

import pandas as pd

from src.analysis.loaders import short
from src.analysis.summary import Summary, kt, pct


def summarize(ws: pd.DataFrame, wt: pd.DataFrame, im: pd.DataFrame) -> Summary:
    """World consumption (PSD), trade by exporter role and importer (FAOSTAT), first vs latest year."""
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


def summarize_us_shipments(shipments: pd.DataFrame, destinations: pd.DataFrame) -> Summary:
    """Latest ACP crop year to date: exported vs domestic tons and top destinations."""
    latest = shipments.report_month.max()
    crop_year = shipments.loc[shipments.report_month == latest, "crop_year"].iloc[0]
    ytd = shipments[(shipments.report_month == latest) & (shipments.period_type == "ytd")]
    by_flow = ytd.groupby("flow").quantity_mt.sum()
    in_crop = destinations[destinations.crop_year == crop_year]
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
