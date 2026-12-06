"""Q1: did weak harvests lead to tighter global supplies?"""

import pandas as pd

from src.analysis.summary import Summary, kt, pct


def summarize(ws: pd.DataFrame) -> Summary:
    """Compare high- and low-production market years in serving.world_supply_year."""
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
