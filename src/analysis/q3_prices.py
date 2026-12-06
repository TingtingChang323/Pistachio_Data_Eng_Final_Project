"""Q3: how are trade volumes associated with export unit values and producer prices?"""

import numpy as np
import pandas as pd

from src.analysis.summary import Summary, pct

MAIN_PRODUCERS = ["United States", "Iran", "Türkiye"]


def summarize(wt: pd.DataFrame, ex: pd.DataFrame) -> Summary:
    """World-level and per-producer correlations between volume, unit value and producer price."""
    d = wt.dropna(subset=["producer_export_mt_yoy_pct", "producer_unit_value_yoy_pct"])
    r_yoy = d.producer_export_mt_yoy_pct.corr(d.producer_unit_value_yoy_pct)
    rows = []
    for name in MAIN_PRODUCERS:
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
