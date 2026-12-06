"""Q2: how have global consumption and trade patterns changed?

Consumption comes from USDA PSD market years; trade from FAOSTAT calendar years. Trade shifts
compare averages of WINDOW years, so one unusual year does not set the trend. Each shift is
lined up with the outside events in serving.market_events that fall in the same years.
"""

import pandas as pd

from src.analysis.summary import Insight, Kpi, Summary, change_words, kt, pct, possessive, signed_pct

WINDOW = 3          # years averaged at each end of a trade comparison
TOP_JUMPS = 3       # consumption jumps that count as the largest of the period
TOP_MOVERS = 4      # importers listed as the biggest gainers
MIN_IMPORT_SHARE = 0.01  # a country must take at least 1% of world imports for its imports to be discussed
IMPORTER_TABLE = "Biggest changes in imports"
RANK_WORDS = {1: "largest", 2: "second-largest", 3: "third-largest"}


def consumption_jumps(ws: pd.DataFrame, events: pd.DataFrame) -> pd.DataFrame:
    """Consumer events matched to the consumption change of the market year starting that year, with its rank."""
    yoy = ws.set_index("market_year_start").consumption_yoy_pct.dropna()
    rank = yoy.rank(ascending=False).astype(int)
    consumer = events[(events.category == "consumer") & events.year.isin(yoy.index)]
    return consumer.assign(market_year=consumer.year.map(ws.set_index("market_year_start").market_year),
                           consumption_pct=consumer.year.map(yoy), rank=consumer.year.map(rank))


def importer_shift(im: pd.DataFrame, before: range, after: range) -> pd.DataFrame:
    """Average yearly imports per country in two windows, sorted by the change."""
    def mean_imports(years: range) -> pd.Series:
        return im[im.year.isin(years)].groupby("name").import_mt.sum() / len(years)
    shift = pd.DataFrame({"before": mean_imports(before), "after": mean_imports(after)}).fillna(0)
    shift["change"] = shift.after - shift.before
    return shift.sort_values("change")


def _window_label(years: range) -> str:
    return f"{years[0]}-{years[-1]}"


def _growth_phrase(first: float, last: float) -> str:
    ratio = last / first
    return "doubled" if round(ratio, 1) == 2.0 else f"grew {pct(last, first):.0f}%"


def _headline(ws: pd.DataFrame, cagr: float, top_jumps: pd.DataFrame, policy: pd.DataFrame,
              shift: pd.DataFrame, before: range, after: range) -> str:
    first, last = ws.iloc[0], ws.iloc[-1]
    text = (f"World consumption {_growth_phrase(first.domestic_consumption_mt, last.domestic_consumption_mt)} "
            f"from {kt(first.domestic_consumption_mt)} ({first.market_year}) to {kt(last.domestic_consumption_mt)} "
            f"({last.market_year}), {cagr * 100:+.1f}% a year")
    if not top_jumps.empty:
        text += ", and its largest jumps came in " + " and ".join(
            f"{row.market_year} ({signed_pct(row.consumption_pct)}, {row.label})" for row in top_jumps.itertuples())
    text += "."
    if not policy.empty:
        loser, gainer = shift.iloc[0], shift.iloc[-1]
        first_policy = policy.sort_values("year").iloc[0]
        text += (f" After the {first_policy.year} {first_policy.label}, trade moved from re-export hubs to direct "
                 f"buyers: {possessive(loser.name)} imports fell from {kt(loser.before)} to {kt(loser.after)} a year "
                 f"while {possessive(gainer.name)} rose from {kt(gainer.before)} to {kt(gainer.after)} "
                 f"({_window_label(before)} vs {_window_label(after)} averages).")
    return text


def summarize(ws: pd.DataFrame, wt: pd.DataFrame, im: pd.DataFrame, events: pd.DataFrame) -> Summary:
    """Consumption growth and its biggest jumps, the shift away from re-export hubs, and the new buyers."""
    first, last = ws.iloc[0], ws.iloc[-1]
    cagr = (last.domestic_consumption_mt / first.domestic_consumption_mt) ** (
        1 / (last.market_year_start - first.market_year_start)) - 1
    jumps = consumption_jumps(ws, events)
    top_jumps = jumps[jumps["rank"] <= TOP_JUMPS].sort_values("rank")

    policy = events[events.category == "policy"]
    policy_start = int(policy.year.min()) if not policy.empty else int(wt.year.max()) - 2 * WINDOW
    before = range(policy_start - WINDOW, policy_start)
    after = range(int(wt.year.max()) - WINDOW + 1, int(wt.year.max()) + 1)
    shift = importer_shift(im, before, after)
    reexport = {w: wt[wt.year.isin(w)].reexport_share.mean() * 100 for w in (before, after)}

    losers, gainers = shift.head(2), shift.tail(TOP_MOVERS).iloc[::-1]
    s = Summary(headline=_headline(ws, cagr, top_jumps, policy, shift, before, after))

    # Events behind the two largest jumps are in the KPIs. The rest are measured where they happened: a
    # country's event on that country's imports, a world event on world consumption.
    in_kpis = set(top_jumps.head(2).year)
    quoted = []  # events the insights quote, so their sources are cited
    importer_events = events[(events.category == "consumer") & events.m49.notna() & events.year.isin(im.year)]
    for event in importer_events.itertuples():
        country = im[im.m49 == event.m49].set_index("year")
        series = country.import_mt
        if (event.year - 1 in series.index and series.idxmax() == event.year
                and country.share_of_world_imports[event.year] >= MIN_IMPORT_SHARE):
            change = pct(series[event.year], series[event.year - 1])
            quoted.append(event.Index)
            s.insights.append(Insight(
                f"{event.name} imported a record in {event.year}",
                f"{event.name} imported {kt(series[event.year])} of in-shell pistachios in {event.year}, the most "
                f"in any year since {int(im.year.min())} and {abs(change):.0f}% {'more' if change > 0 else 'less'} "
                f"than in {event.year - 1}. {event.source_name} reported that year: \u201c{event.event}.\u201d",
                kt(series[event.year]), f"{possessive(event.name)} imports, {event.year}", "FAOSTAT"))
    yoy = ws.set_index("market_year_start").consumption_yoy_pct
    for event in jumps[jumps.m49.isna() & ~jumps.year.isin(in_kpis)].itertuples():
        previous = ws.set_index("market_year_start").market_year.get(event.year - 1)
        before_text = (f"That came after consumption {change_words(yoy[event.year - 1])} in {previous}. "
                       if pd.notna(yoy.get(event.year - 1)) else "")
        quoted.append(event.Index)
        s.insights.append(Insight(
            f"World consumption {change_words(event.consumption_pct)} in {event.market_year}",
            f"{before_text}{event.source_name} reported that year: \u201c{event.event}.\u201d",
            signed_pct(event.consumption_pct), f"World consumption, {event.market_year}", "USDA PSD"))
    peak = wt.loc[wt.iran_share.idxmax()]
    t1 = wt.iloc[-1]
    s.insights.append(Insight(
        "The United States replaced Iran as the main exporter" if t1.us_share > t1.iran_share
        else "Iran's share of producer exports has fallen",
        f"In {int(peak.year)}, Iran shipped {peak.iran_share * 100:.0f}% of producer exports and the United States "
        f"{peak.us_share * 100:.0f}%. By {int(t1.year)}, Iran's share was {t1.iran_share * 100:.0f}% and the US "
        f"share {t1.us_share * 100:.0f}%.",
        f"{peak.us_share * 100:.0f}% → {t1.us_share * 100:.0f}%",
        f"US share of producer exports, {int(peak.year)}-{int(t1.year)}", "FAOSTAT"))
    s.insights.append(Insight(
        "Pistachios now reach more countries",
        f"{int(wt.iloc[0].importer_count)} countries imported pistachios in {int(wt.iloc[0].year)}; by "
        f"{int(t1.year)}, {int(t1.importer_count)} did.",
        f"{int(wt.iloc[0].importer_count)} → {int(t1.importer_count)}", "Importing countries", "FAOSTAT"))

    s.limitations += [
        f"Consumption covers PSD market years {first.market_year} to {last.market_year}; trade covers FAOSTAT "
        f"calendar years {int(wt.year.min())} to {int(wt.year.max())}.",
        "PSD consumption is derived from the supply balance (supply minus exports and ending stocks), so it "
        "also rises with large harvests such as 2020's record US crop.",
        "FAOSTAT trade covers in-shell pistachios only; shelled kernels, used in confectionery such as Dubai "
        "chocolate, are a separate item.",
    ]
    table = shift.loc[[*losers.index, *gainers.index]].reset_index()
    table.columns = ["Importer", f"Avg imports {_window_label(before)} (t)", f"Avg imports {_window_label(after)} (t)",
                     "Change (t)"]
    s.tables[IMPORTER_TABLE] = table.round(0)
    for row in range(len(table)):
        s.emphasize(IMPORTER_TABLE, row, "Change (t)", "shock" if row < len(losers) else "answer")

    s.kpis = [Kpi(f"×{last.domestic_consumption_mt / first.domestic_consumption_mt:.1f}",
                  f"World consumption, {first.market_year} to {last.market_year}",
                  f"{cagr * 100:+.1f}% a year (USDA PSD)", "answer")]
    s.kpis += [Kpi(signed_pct(row.consumption_pct), f"Consumption, {row.market_year}",
                   f"{RANK_WORDS[row.rank].capitalize()} yearly rise; {row.label}", "shock")
               for row in top_jumps.head(2).itertuples()]
    s.kpis.append(Kpi(f"{reexport[before]:.0f}% → {reexport[after]:.0f}%", "Re-exports' share of world exports",
                      f"{_window_label(before)} vs {_window_label(after)} averages (FAOSTAT)", "answer"))
    s.implication = (f"Demand has grown in bursts that line up with consumer trends, and the main buyers are now end "
                     f"markets such as {', '.join(gainers.index[:-1])} and {gainers.index[-1]} rather than re-export "
                     f"hubs. One market's trade policy redirected these flows within a few years, so a seller's "
                     f"exposure follows import policy as much as consumer demand.")
    cited = events[events.year.isin(top_jumps.year) & (events.category == "consumer")]
    s.cite(pd.concat([policy, cited, events.loc[quoted]]).drop_duplicates())
    s.metrics.update(consumption_cagr=cagr * 100, latest_trade_year=int(t1.year),
                     reexport_before=reexport[before], reexport_after=reexport[after])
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
    exported, domestic = by_flow.get("export", 0), by_flow.get("domestic", 0)
    export_share = 100 * exported / (exported + domestic) if exported + domestic else float("nan")
    s.insights = [
        Insight("Most US shipments go abroad" if export_share > 50 else "Most US shipments stay at home",
                f"In crop year {crop_year} through {latest}, US handlers shipped {exported:,.0f} t abroad "
                f"and {domestic:,.0f} t within the United States (product weight; kernels not converted to "
                f"in-shell).", f"{export_share:.0f}%", "of shipments exported", "ACP"),
        Insight(f"{top.index[0]} is the largest export market so far",
                "The five largest destinations this crop year are "
                + ", ".join(f"{name} ({mt:,.0f} t)" for name, mt in top.items()) + ".",
                f"{top.iloc[0]:,.0f} t", f"Shipped to {top.index[0]}", "ACP"),
    ]
    s.metrics.update(latest_month=latest, export_ytd=exported, domestic_ytd=domestic)
    return s
