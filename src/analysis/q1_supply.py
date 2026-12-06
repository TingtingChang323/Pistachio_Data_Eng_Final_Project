"""Q1: did weak harvests lead to tighter global supplies?

The answer rests on weather shocks from serving.market_events: how much each shock cut one
producer's crop, and how much of that loss the world balance actually felt. A shock year is
the PSD market year starting in the event's calendar year (the harvest it damaged).
"""

import numpy as np
import pandas as pd

from src.analysis.summary import (CAUSE_TERMS, Insight, Kpi, Summary, event_text, kt, pct, pct_change_at, possessive,
                                   signed_pct)

PRODUCTION_COLUMNS = {"840": "us_production_mt", "364": "iran_production_mt", "792": "turkiye_production_mt"}
SHOCK_TABLE = "Weather shocks and the world balance"
HIGH_LOW_TABLE = "High vs low production years (averages)"
OFFSET = "Offset by others (%)"  # other producers' extra harvest as a share of the shocked loss
SHOCK_COLUMNS = ["Shock", "Market year", "Cause", "What happened", "Own crop (%)", "World production (%)", "Available supply (%)",
                 "Stocks-to-use change (pts)", OFFSET]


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
            "Cause": CAUSE_TERMS[shock.category],
            "What happened": event_text(shock),
            "Own crop (%)": pct_change_at(own, shock.year),
            "World production (%)": pct_change_at(by_year.production_mt, shock.year),
            "Available supply (%)": pct_change_at(by_year.available_supply_mt, shock.year),
            "Stocks-to-use change (pts)": by_year.stocks_to_use_pct[shock.year] - by_year.stocks_to_use_pct[shock.year - 1],
            OFFSET: 100 * others_gain / own_loss if own_loss > 0 else np.nan,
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


def _cushion_insight(ws: pd.DataFrame) -> Insight:
    """How much of the average production drop reached available supply, thanks to carried-in stocks."""
    drops = ws[ws.production_yoy_pct < 0]
    production, supply = drops.production_yoy_pct.mean(), drops.available_supply_yoy_pct.mean()
    absorbed = (1 - supply / production) * 100
    return Insight("Stocks absorb much of a bad harvest",
                   f"In the {len(drops)} years world production fell, it fell {abs(production):.0f}% on average, "
                   f"while available supply fell only {abs(supply):.0f}%. Stocks carried in from the year before "
                   f"made up the difference.",
                   f"{absorbed:.0f}%", "of the average production drop absorbed by stocks", "USDA PSD")


def _trend(ws: pd.DataFrame) -> tuple[float, pd.Series]:
    """Annual production growth (%) from a log-linear trend, and each year's deviation from it (%)."""
    years = ws.market_year_start.astype(float)
    slope, intercept = np.polyfit(years, np.log(ws.production_mt), 1)
    deviation = (ws.production_mt / np.exp(intercept + slope * years) - 1) * 100
    return (np.exp(slope) - 1) * 100, deviation


def _headline(shocks: pd.DataFrame, us_receipts: dict | None, recent_us_shock, us_share: float,
              share_year: str) -> str:
    if shocks.empty:
        return "No weather shock in serving.market_events falls within the selected market years."
    own = shocks["Own crop (%)"]
    world = shocks["World production (%)"]
    offset = shocks[OFFSET]
    world_phrase = (f"fell by at most {abs(world.min()):.0f}%" if world.min() < 0 else "still grew")
    text = (f"A weather shock cut one country's crop by {abs(own.max()):.0f}-{abs(own.min()):.0f}%, "
            f"yet world production {world_phrase} in those years, because the other producers made up "
            f"{offset.min():.0f}% or more of the loss.")
    if recent_us_shock is not None and us_receipts is not None:
        text += (f" {recent_us_shock.year} breaks the pattern: the {recent_us_shock.label} hit the United "
                 f"States, which grew {us_share:.0f}% of the world crop in {share_year}, and California receipts "
                 f"through {us_receipts['month']} are {abs(us_receipts['change_pct']):.0f}% below a year earlier.")
    return text


def _kpis(shocks: pd.DataFrame, us_receipts: dict | None, recent_us_shock) -> list[Kpi]:
    if shocks.empty:
        return []
    worst = shocks.loc[shocks["Own crop (%)"].idxmin()]
    offset = shocks[OFFSET]
    kpis = [
        Kpi(signed_pct(worst["Own crop (%)"]),
            f"{possessive(worst.Shock.rsplit(' ', 1)[0])} crop, {worst['Market year']}",
            "Largest single-country loss among the weather shocks", "shock"),
        Kpi(signed_pct(worst["World production (%)"]), "World production the same year",
            "The other producers more than replaced the loss" if worst[OFFSET] > 100
            else "World output fell far less than the shocked country's", "answer"),
        Kpi(f"{offset.min():.0f}-{offset.max():.0f}%", "Share of each loss made up by other producers",
            f"Across the {len(shocks)} shocks in the PSD years", "answer"),
    ]
    if recent_us_shock is not None and us_receipts is not None:
        kpis.append(Kpi(signed_pct(us_receipts["change_pct"]),
                        f"California receipts, {us_receipts['month']} vs a year earlier",
                        f"ACP, after the {recent_us_shock.label}", "shock"))
    return kpis


def summarize(ws: pd.DataFrame, events: pd.DataFrame, inventory: pd.DataFrame) -> Summary:
    """Weather shocks against the world balance, the stock cushion, and the high/low production comparison."""
    weather = events[events.category == "weather"].assign(shock=lambda e: e.name + " " + e.year.astype(str))
    shocks = shock_table(ws, weather)
    us_receipts = receipts_to_date(inventory)
    last = ws.iloc[-1]
    # A US shock after the last PSD year is measured with ACP receipts (California handlers).
    after_psd = weather[(weather.year > ws.market_year_start.max()) & (weather.m49 == "840")]
    largest_m49 = max(PRODUCTION_COLUMNS, key=lambda m49: last[PRODUCTION_COLUMNS[m49]])
    recent_us_shock = next(after_psd.itertuples(), None) if largest_m49 == "840" else None
    us_share = 100 * last.us_production_mt / last.production_mt
    first_share = 100 * ws.us_production_mt.iloc[0] / ws.production_mt.iloc[0]
    s = Summary(headline=_headline(shocks, us_receipts, recent_us_shock, us_share, last.market_year),
                kpis=_kpis(shocks, us_receipts, recent_us_shock))
    s.implication = (f"A failure in one country has been absorbed so far, because three producers rarely fail in "
                     f"the same year. The risk is now concentrated: the United States grew {us_share:.0f}% of the "
                     f"world crop in {last.market_year}, up from {first_share:.0f}% in {ws.market_year.iloc[0]}, so "
                     f"a US failure like {after_psd.year.iloc[0] if not after_psd.empty else 'a frost year'}'s "
                     f"leaves the other producers much less room to fill the gap.")

    growth, deviation = _trend(ws)
    first_stocks, last_stocks = ws.stocks_to_use_pct.iloc[0], last.stocks_to_use_pct
    r_deviation = deviation.corr(ws.stocks_to_use_pct)
    r_change = ws.production_yoy_pct.corr(ws.stocks_to_use_pct.diff())
    s.insights = [
        _cushion_insight(ws),
        Insight(f"The market carries a larger buffer than in {ws.market_year.iloc[0]}",
                f"World production grew about {growth:.1f}% a year, from {kt(ws.production_mt.iloc[0])} in "
                f"{ws.market_year.iloc[0]} to {kt(last.production_mt)} in {last.market_year}. Ending stocks grew "
                f"faster, from {first_stocks:.0f}% to {last_stocks:.0f}% of a year's consumption.",
                f"{first_stocks:.0f}% → {last_stocks:.0f}%", "Stocks-to-use", "USDA PSD"),
        Insight("A sudden drop tightens supply; a below-trend year does not",
                f"Stocks-to-use tends to fall in the years production falls from the year before "
                f"(r = {r_change:.2f}). Whether production sits above or below its long-run trend tells almost "
                f"nothing about stocks (r = {r_deviation:.2f}).",
                f"r = {r_change:.2f}", "Production change vs stocks-to-use change", "USDA PSD"),
    ]

    cols = ["production_mt", "beginning_stocks_mt", "available_supply_mt", "ending_stocks_mt", "stocks_to_use_pct"]
    means = ws.groupby("group_label")[cols].mean().T.reindex(columns=["High production", "Low production"])
    means["Low vs high (%)"] = (means["Low production"] / means["High production"] - 1) * 100
    means.index = ["Production (t)", "Beginning stocks (t)", "Available supply (t)", "Ending stocks (t)",
                   "Stocks-to-use (%)"]
    low = ws[ws.production_group == "low"]
    midpoint = ws.market_year_start.median()
    s.tables[SHOCK_TABLE] = shocks
    if not shocks.empty:
        s.emphasize(SHOCK_TABLE, int(shocks["Own crop (%)"].idxmin()), "Own crop (%)", "shock")
        for row in shocks.index[shocks[OFFSET] >= 100]:
            s.emphasize(SHOCK_TABLE, int(row), OFFSET)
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
    s.cite(weather[weather.shock.isin(shocks.Shock) | weather.index.isin(after_psd.index)])
    s.metrics.update(r_deviation=r_deviation, r_change=r_change, trend_growth=growth,
                     r_stocks=ws.production_mt.corr(ws.ending_stocks_mt),
                     latest_stu=last.stocks_to_use_pct, latest_year=last.market_year)
    if us_receipts is not None:
        s.metrics["receipts_change_pct"] = us_receipts["change_pct"]
    return s
