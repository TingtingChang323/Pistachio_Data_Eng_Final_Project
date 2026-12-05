"""Q1 (Supply): Did weak harvests lead to tighter global pistachio supplies?

Uses serving.supply_balance (USDA PSD, 2013/14-2025/26) for the global picture and
serving.us_inventory_monthly (ACP, Sep 2025 - Oct 2026) for US context.

Run:   python q1_supply.py                    # reads from PostgreSQL via psql (PG* env vars)
       python q1_supply.py --csv-dir exports/ # or from supply_balance.csv + us_inventory_monthly.csv
Needs: pandas, numpy, matplotlib.   Output: ./q1_outputs/
"""
import argparse, io, subprocess
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

OUT = Path("q1_outputs")
OUT.mkdir(exist_ok=True)
START = 2013
END = 2025                       
HI = "#2a7f62"
LO = "#c0572b"
GREY = "#777777"
FORM_NAMES = {"open_inshell": "Open In-Shell", "closed_shell": "Closed Shell",
              "shelling_stock": "Shelling Stock", "kernels": "Kernels"}
METRIC_NAMES = {"production_mt": "Production", "beginning_stocks_mt": "Beginning Stocks",
                "available_mt": "Available Supply", "ending_stocks_mt": "Ending Stocks"}
plt.rcParams.update({"figure.dpi": 130, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.alpha": .25})


def load(table, csv_dir):
    if csv_dir:
        return pd.read_csv(Path(csv_dir) / f"{table}.csv")
    r = subprocess.run(["psql", "-X", "-w", "-c", f"\\copy (SELECT * FROM serving.{table}) TO STDOUT CSV HEADER"],
                       capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(f"psql failed for serving.{table}: {r.stderr.strip()}")
    return pd.read_csv(io.StringIO(r.stdout))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / f"{name}.png")
    plt.close(fig)
    print(f"saved {OUT}/{name}.png")


def save_csv(df, name):
    df.to_csv(OUT / f"{name}.csv")
    print(f"saved {OUT}/{name}.csv")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv-dir")
    a = ap.parse_args()
    sb = load("supply_balance", a.csv_dir)
    inv = load("us_inventory_monthly", a.csv_dir)

    # ------------------------------------------------------------------ world balance
    d = sb[(sb.market_year_start >= START) & (sb.market_year_start <= END)]
    w = d.groupby("market_year_start")[["beginning_stocks_mt", "production_mt", "exports_mt",
                                        "domestic_consumption_mt", "ending_stocks_mt"]].sum()
    # Imports are excluded: every imported tonne is another country's export (double count).
    w["available_mt"] = w.beginning_stocks_mt + w.production_mt
    w["stocks_to_use_pct"] = w.ending_stocks_mt / w.domestic_consumption_mt * 100
    w["label"] = [f"{y}/{str(y + 1)[2:]}" for y in w.index]
    median = w.production_mt.median()
    w["group"] = np.where(w.production_mt >= median, "High", "Low")
    w["production_yoy_pct"] = w.production_mt.pct_change() * 100
    w["ending_stocks_yoy_pct"] = w.ending_stocks_mt.pct_change() * 100
    save_csv(w, "q1_world_balance")

    print("\nWorld Balance (Metric Tons, In-Shell)")
    print(w[["label", "production_mt", "beginning_stocks_mt", "available_mt", "ending_stocks_mt",
             "stocks_to_use_pct", "group"]].round(1).to_string(index=False))

    # ------------------------------------------------------------------ high vs low
    cols = ["production_mt", "beginning_stocks_mt", "available_mt", "ending_stocks_mt", "stocks_to_use_pct"]
    g = w.groupby("group")[cols].mean().T[["High", "Low"]]
    g["Low_vs_High_pct"] = (g["Low"] / g["High"] - 1) * 100
    save_csv(g, "q1_high_vs_low_means")
    print(f"\nHigh vs Low Production Years (Split at Median = {median:,.0f} t; "
          f"{(w.group == 'High').sum()} High, {(w.group == 'Low').sum()} Low)")
    print(g.round(1).to_string())

    r_ps = w.production_mt.corr(w.ending_stocks_mt)
    r_pu = w.production_mt.corr(w.stocks_to_use_pct)
    low_years = w[w.group == "Low"]
    fell = int((w.ending_stocks_mt.diff().loc[low_years.index] < 0).sum())
    print(f"\nCorrelation, Production vs Ending Stocks: {r_ps:.2f}; vs Stocks-to-Use: {r_pu:.2f} (n={len(w)})")
    print(f"Low-Production Years in Which Ending Stocks Fell vs The Prior Year: {fell} of {len(low_years)}")

    # Biggest production drops and what happened to stocks
    drops = w[w.production_yoy_pct < 0].nsmallest(3, "production_yoy_pct")
    print("\nThree Biggest Production Declines:")
    print(drops[["label", "production_mt", "production_yoy_pct", "ending_stocks_mt",
                 "ending_stocks_yoy_pct", "stocks_to_use_pct"]].round(1).to_string(index=False))
    # How much of the production drop did carryover absorb?
    w["avail_yoy_pct"] = w.available_mt.pct_change() * 100
    print("\nCushion Check (Production Change vs Available-Supply Change, % YoY):")
    print(drops.join(w[["avail_yoy_pct"]])[["label", "production_yoy_pct", "avail_yoy_pct"]].round(1).to_string(index=False))

    # ------------------------------------------------------------------ who drove production
    prod = d.pivot_table(index="market_year_start", columns="analysis_group", values="production_mt", aggfunc="sum")
    top = prod.sum().nlargest(4).index
    prod = pd.concat([prod[top], prod.drop(columns=top).sum(axis=1).rename("All other")], axis=1)
    save_csv(prod, "q1_production_by_producer")
    print("\nProduction by Producer (in Metric Tons)")
    print(prod.round(0).to_string())

    # ------------------------------------------------------------------ figures
    colors = [HI if x == "High" else LO for x in w.group]
    fig, ax = plt.subplots(2, 2, figsize=(12.5, 8.5))
    ax[0, 0].bar(w.label, w.production_mt / 1000, color=colors)
    ax[0, 0].axhline(median / 1000, ls="--", color=GREY, label="Median")
    ax[0, 0].legend(fontsize=8)
    ax[0, 0].set(title="World Production, In-Shell\nGreen = At/Above Median, Orange = Below", ylabel="Thousand Metric Tons")
    ax[0, 1].plot(w.label, w.available_mt / 1000, marker="o", label="Available (Beginning Stocks + Production)")
    ax[0, 1].plot(w.label, w.beginning_stocks_mt / 1000, marker="o", label="Beginning Stocks")
    ax[0, 1].plot(w.label, w.ending_stocks_mt / 1000, marker="o", label="Ending Stocks")
    ax[0, 1].legend(fontsize=8)
    ax[0, 1].set(title="Available Supply and Stocks, In-Shell", ylabel="Thousand Metric Tons")
    ax[1, 0].bar(w.label, w.stocks_to_use_pct, color=colors)
    ax[1, 0].set(title="Tightness: Ending Stocks as\nPercentage of World Consumption", ylabel="Percent (%)")
    ax[1, 1].scatter(w.production_mt / 1000, w.ending_stocks_mt / 1000, c=colors, s=55)
    for _, row in w.iterrows():
        ax[1, 1].annotate(row.label, (row.production_mt / 1000, row.ending_stocks_mt / 1000), fontsize=7,
                          xytext=(3, 3), textcoords="offset points")
    ax[1, 1].set(title=f"Production vs Ending Stocks (r = {r_ps:.2f})", xlabel="Production (Thousand Metric Tons)",
                 ylabel="Ending Stocks (Thousand Metric Tons)")
    for a_ in (ax[0, 0], ax[0, 1], ax[1, 0]): a_.tick_params(axis="x", rotation=60)
    save(fig, "q1_world_supply")

    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.6))
    gg = g.drop(columns="Low_vs_High_pct").drop(index="stocks_to_use_pct") / 1000
    gg = gg.rename(index=METRIC_NAMES, columns={"High": "High-Production Years", "Low": "Low-Production Years"})
    gg.plot.bar(ax=ax[0], color=[HI, LO], rot=15)
    ax[0].set(title="Average Supply in High vs Low\nProduction Years", ylabel="Thousand Metric Tons", xlabel="")
    ax[0].legend(fontsize=8)
    ax[1].stackplot(w.label, (prod.T / 1000).values, labels=prod.columns, alpha=.9)
    ax[1].legend(title="Producer", fontsize=8, ncol=2, loc="upper left")
    ax[1].set(title="Production by Producer, In-Shell", ylabel="Thousand Metric Tons")
    ax[1].tick_params(axis="x", rotation=60)
    save(fig, "q1_groups_and_producers")

    # ------------------------------------------------------------------ US context (ACP)
    mkt = inv[inv.inventory_item == "estimated_marketable_inventory"].pivot_table(
        index="report_month", columns="product_form", values="quantity_mt", aggfunc="sum").sort_index()
    rec = inv[inv.inventory_item == "crop_receipts"].sort_values("report_month").groupby(
        ["crop_year", "product_form"]).quantity_mt.last().unstack()
    save_csv(mkt, "q1_us_marketable_inventory")
    save_csv(rec, "q1_us_crop_receipts")
    print("\nUS Marketable Inventory by Report Month (in Metric Tons)")
    print(mkt.round(0).to_string())
    print("\nUS Crop Receipts - Latest Report Per Crop Year (in Metric Tons)")
    print(rec.round(0).to_string())
    fig, ax = plt.subplots(1, 2, figsize=(12.5, 4.5))
    mkt.rename(columns=FORM_NAMES).plot(ax=ax[0], marker="o")
    ax[0].set(title="US Marketable Inventory by Month (ACP)", xlabel="", ylabel="Metric Tons")
    ax[0].legend(title="Product Form", fontsize=8)
    ax[0].tick_params(axis="x", rotation=60)
    rec.rename(columns=FORM_NAMES).plot.bar(ax=ax[1], rot=0)
    ax[1].set(title="US Crop Receipts by Crop Year\n(Latest Report, ACP)", xlabel="", ylabel="Metric Tons")
    ax[1].legend(title="Product Form", fontsize=8)
    save(fig, "q1_us_context")
    print("\nDone. Everything is in ./q1_outputs/")


if __name__ == "__main__":
    main()
