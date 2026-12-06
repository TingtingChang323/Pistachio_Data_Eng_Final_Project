"""Q1: did weak harvests lead to tighter global supplies?

The answer rests on weather shocks from serving.market_events: how much each shock cut one
producer's crop, and how much of that loss the world balance actually felt. A shock year is
the PSD market year starting in the event's calendar year (the harvest it damaged).
"""

import numpy as np
import pandas as pd

from src.analysis.summary import Summary, kt, pct, pct_change_at, possessive, signed_pct

PRODUCTION_COLUMNS = {"840": "us_production_mt", "364": "iran_production_mt", "792": "turkiye_production_mt"}
SHOCK_TABLE = "Weather shocks and the world balance"
HIGH_LOW_TABLE = "High vs low production years (averages)"
SHOCK_COLUMNS = ["Shock", "Market year", "Own crop (%)", "World production (%)", "Available supply (%)",
                 "Stocks-to-use change (pts)", "Loss offset by other producers (%)"]


def shock_table(ws: pd.DataFrame, shocks: pd.DataFrame) -> pd.DataFrame:
    """One row per weather shock within the PSD years: the producer's loss and the world's response."""
    by_year = ws.set_index("market_year_start")
    rows = []
    for shock in shocks[shocks.m49.isin(PRODUCTION_COLUMNS)].itertuples():
        if shock.year not in by_year.index or shock.year - 1 not in by_year.index:
            continue
        own = by_year[PRODUCTION_COLUMNS[shock.m49]]
        own_loss = own[shock.year - 1] - own[shock.year]
        others_gain = (by_year.production_mt - own)[shock.year] - (by_year.production_mt - own)[shock.year - 1]
        rows.append({
            "Shock": f"{shock.name} {shock.year}",
            "Market year": by_year.market_year[shock.year],
            "Own crop (%)": pct_change_at(own, shock.year),
            "World production (%)": pct_change_at(by_year.production_mt, shock.year),
            "Available supply (%)": pct_change_at(by_year.available_supply_mt, shock.year),
            "Stocks-to-use change (pts)": by_year.stocks_to_use_pct[shock.year] - by_year.stocks_to_use_pct[shock.year - 1],
            "Loss offset by other producers (%)": 100 * others_gain / own_loss if own_loss > 0 else np.nan,
        })
    return pd.DataFrame(rows, columns=SHOCK_COLUMNS).round(1)


def receipts_to_date(inventory: pd.DataFrame) -> dict | None:
    """California crop receipts in the latest ACP report against the same month a year earlier."""
    receipts = inventory[inventory.inventory_item == "crop_receipts"].groupby("report_month").quantity_mt.sum()
    latest = receipts.index.max()
    year_before = f"{int(latest[:4]) - 1}{latest[4:]}"
    if year_before not in receipts.index:
        return None
    return {"month": latest, "now_mt": receipts[latest], "before_mt": receipts[year_before],
            "change_pct": pct(receipts[latest], receipts[year_before])}


def _cushion_sentence(ws: pd.DataFrame) -> str:
    """How much of the average production drop reached available supply, thanks to carried-in stocks."""
    drops = ws[ws.production_yoy_pct < 0]
    production, supply = drops.production_yoy_pct.mean(), drops.available_supply_yoy_pct.mean()
    return (f"In the {len(drops)} years world production fell, it fell {abs(production):.0f}% on average while "
            f"available supply fell only {abs(supply):.0f}%: beginning stocks absorbed "
            f"{(1 - supply / production) * 100:.0f}% of the drop.")


def _trend(ws: pd.DataFrame) -> tuple[float, pd.Series]:
    """Annual production growth (%) from a log-linear trend, and each year's deviation from it (%)."""
    years = ws.market_year_start.astype(float)
    slope, intercept = np.polyfit(years, np.log(ws.production_mt), 1)
    deviation = (ws.production_mt / np.exp(intercept + slope * years) - 1) * 100
    return (np.exp(slope) - 1) * 100, deviation


def _headline(shocks: pd.DataFrame, us_receipts: dict | None, recent_shock_hit_largest: bool) -> str:
    if shocks.empty:
        return "No weather shock in serving.market_events falls within the selected market years."
    own = shocks["Own crop (%)"]
    world = shocks["World production (%)"]
    offset = shocks["Loss offset by other producers (%)"]
    largest_offset = "more than all" if offset.max() > 100 else f"{offset.max():.0f}%"
    text = (f"Weather shocks cut a single producer's crop by {abs(own.max()):.0f}-{abs(own.min()):.0f}%, yet "
            f"world production moved only {signed_pct(world.min())} to {signed_pct(world.max())} in those years: "
            f"the other producers' harvests offset {offset.min():.0f}% to {largest_offset} of the loss.")
    if recent_shock_hit_largest and us_receipts is not None:
        text += (f" {us_receipts['month'][:4]} is different: the shock hit the largest producer, and ACP crop "
                 f"receipts through {us_receipts['month']} are {abs(us_receipts['change_pct']):.0f}% below a "
                 f"year earlier.")
    return text


def summarize(ws: pd.DataFrame, events: pd.DataFrame, inventory: pd.DataFrame) -> Summary:
    """Weather shocks against the world balance, the stock cushion, and the high/low production comparison."""
    weather = events[events.category == "weather"].assign(label=lambda e: e.name + " " + e.year.astype(str))
    shocks = shock_table(ws, weather)
    us_receipts = receipts_to_date(inventory)
    last = ws.iloc[-1]
    # A US shock after the last PSD year is measured with ACP receipts (California handlers).
    after_psd = weather[(weather.year > ws.market_year_start.max()) & (weather.m49 == "840")]
    largest_m49 = max(PRODUCTION_COLUMNS, key=lambda m49: last[PRODUCTION_COLUMNS[m49]])
    s = Summary(headline=_headline(shocks, us_receipts, not after_psd.empty and largest_m49 == "840"))

    for _, row in shocks.iterrows():
        producer = row.Shock.rsplit(" ", 1)[0]
        s.findings.append(f"{row.Shock} ({row['Market year']}): {possessive(producer)} crop "
                          f"{signed_pct(row['Own crop (%)'])}, world production "
                          f"{signed_pct(row['World production (%)'])}, available supply "
                          f"{signed_pct(row['Available supply (%)'])}, stocks-to-use "
                          f"{row['Stocks-to-use change (pts)']:+.1f} points.")
    if not after_psd.empty and us_receipts is not None:
        s.findings.append(f"United States {after_psd.year.iloc[0]}: California crop receipts through "
                          f"{us_receipts['month']} were {kt(us_receipts['now_mt'])} against "
                          f"{kt(us_receipts['before_mt'])} a year earlier ({signed_pct(us_receipts['change_pct'])}).")
    s.findings.append(_cushion_sentence(ws))
    growth, deviation = _trend(ws)
    s.findings.append(f"World production grew about {growth:.1f}% a year, from {kt(ws.production_mt.iloc[0])} "
                      f"({ws.market_year.iloc[0]}) to {kt(last.production_mt)} ({last.market_year}); stocks-to-use "
                      f"went from {ws.stocks_to_use_pct.iloc[0]:.1f}% to {last.stocks_to_use_pct:.1f}%.")
    r_deviation = deviation.corr(ws.stocks_to_use_pct)
    r_change = ws.production_yoy_pct.corr(ws.stocks_to_use_pct.diff())
    s.findings.append(f"Tightness follows the year-to-year shock, not the level: production relative to its "
                      f"trend is unrelated to stocks-to-use (r = {r_deviation:.2f}), while the change in production "
                      f"and the change in stocks-to-use move together (r = {r_change:.2f}).")

    cols = ["production_mt", "beginning_stocks_mt", "available_supply_mt", "ending_stocks_mt", "stocks_to_use_pct"]
    means = ws.groupby("group_label")[cols].mean().T.reindex(columns=["High production", "Low production"])
    means["Low vs high (%)"] = (means["Low production"] / means["High production"] - 1) * 100
    means.index = ["Production (t)", "Beginning stocks (t)", "Available supply (t)", "Ending stocks (t)",
                   "Stocks-to-use (%)"]
    low = ws[ws.production_group == "low"]
    midpoint = ws.market_year_start.median()
    s.tables[SHOCK_TABLE] = shocks
    s.tables[HIGH_LOW_TABLE] = means.round(1)

    s.limitations += [
        f"{len(ws)} market years ({ws.market_year.iloc[0]} to {last.market_year}); PSD covers the main producing "
        f"countries, and world totals are their sum.",
        f"High and low years split at the median, but production grew about {growth:.0f}% a year, so "
        f"{int((low.market_year_start < midpoint).sum())} of the {len(low)} low years fall in the first half of the "
        f"period: the split partly compares early years with late ones.",
        "A shock year is the market year whose harvest the event damaged; other changes in the same year "
        "(alternate bearing, new orchards) also move the totals.",
    ]
    if us_receipts is not None:
        s.limitations.append(f"ACP receipts are product weight reported by California handlers through "
                             f"{us_receipts['month']}; the season's deliveries may not be complete.")
    s.cite(weather[weather.label.isin(shocks.Shock) | weather.index.isin(after_psd.index)])
    s.metrics.update(r_deviation=r_deviation, r_change=r_change, trend_growth=growth,
                     r_stocks=ws.production_mt.corr(ws.ending_stocks_mt),
                     latest_stu=last.stocks_to_use_pct, latest_year=last.market_year)
    if us_receipts is not None:
        s.metrics["receipts_change_pct"] = us_receipts["change_pct"]
    return s
