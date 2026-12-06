"""Q2: how have global consumption and trade patterns changed?

Consumption comes from USDA PSD market years; trade from FAOSTAT calendar years. Trade shifts
compare averages of WINDOW years, so one unusual year does not set the trend. Each shift is
lined up with the outside events in serving.market_events that fall in the same years.
"""

import pandas as pd

from src.analysis.summary import Summary, kt, pct, possessive, signed_pct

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

    for row in jumps.itertuples():
        rank = f", the {RANK_WORDS[row.rank]} rise of {len(ws) - 1} years" if row.rank in RANK_WORDS else ""
        s.findings.append(f"{row.market_year}: consumption {signed_pct(row.consumption_pct)}{rank}, the year of "
                          f"{row.label}.")
    s.findings.append(f"Re-export share of world exports: {reexport[before]:.0f}% in {_window_label(before)}, "
                      f"{reexport[after]:.0f}% in {_window_label(after)}. The biggest drops in imports were "
                      + ", ".join(f"{name} ({kt(row.change)})" for name, row in losers.iterrows())
                      + "; the biggest gains " + ", ".join(f"{name} (+{kt(row.change)})"
                                                           for name, row in gainers.iterrows()) + ".")
    importer_events = events[(events.category == "consumer") & events.m49.notna() & events.year.isin(im.year)]
    for event in importer_events.itertuples():
        country = im[im.m49 == event.m49].set_index("year")
        series = country.import_mt
        if (event.year in series.index and event.year - 1 in series.index
                and country.share_of_world_imports[event.year] >= MIN_IMPORT_SHARE):
            record = " a record," if series.idxmax() == event.year else ""
            s.findings.append(f"{event.name} imported{record} {kt(series[event.year])} in {event.year} "
                              f"({signed_pct(pct(series[event.year], series[event.year - 1]))}), the year of "
                              f"{event.label}.")
    peak = wt.loc[wt.iran_share.idxmax()]
    t1 = wt.iloc[-1]
    s.findings.append(f"Producer exports: Iran's share fell from {peak.iran_share * 100:.0f}% ({int(peak.year)}) to "
                      f"{t1.iran_share * 100:.0f}% ({int(t1.year)}); the US share rose from {peak.us_share * 100:.0f}% "
                      f"to {t1.us_share * 100:.0f}%. Importing countries grew from {int(wt.iloc[0].importer_count)} "
                      f"({int(wt.iloc[0].year)}) to {int(t1.importer_count)}.")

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
    cited = events[events.year.isin(top_jumps.year) & (events.category == "consumer")]
    s.cite(pd.concat([policy, cited, importer_events]).drop_duplicates())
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
    s.findings.append(
        f"Crop year to date: {by_flow.get('export', 0):,.0f} t exported and {by_flow.get('domestic', 0):,.0f} t "
        f"shipped domestically (product weight; kernels not converted to in-shell).")
    s.findings.append("Top export destinations this crop year: " + ", ".join(
        f"{name} ({mt:,.0f} t)" for name, mt in top.items()) + ".")
    s.metrics.update(latest_month=latest, export_ytd=by_flow.get("export", 0),
                     domestic_ytd=by_flow.get("domestic", 0))
    return s
