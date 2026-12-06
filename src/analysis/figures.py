"""The key chart for each question, shared by the app pages and the HTML report.

Importing this module registers and enables the "pistachio" Altair theme. Rules from the
dataviz method: one y-axis, thin marks, recessive grid, text in text colors, a tooltip on
every mark. Color by role: green for the result the answer rests on, gray for context, and
INK dashed rules for outside events (never a producer color).
"""

import altair as alt
import pandas as pd

from src.analysis import palette

PRODUCER_ORDER = ["United States", "Iran", "Türkiye", "Other"]
PRODUCTION_COLUMNS = {"us_production_mt": "United States", "iran_production_mt": "Iran",
                      "turkiye_production_mt": "Türkiye", "other_production_mt": "Other"}
HEIGHT = 340
LABELLED_EVENTS = 2  # consumer events named on the chart (the largest rises); the rest are in tooltips
LABEL_ROOM_PCT = 10  # extra axis room so value labels beside the longest bars stay inside the plot
THEME = "pistachio"


@alt.theme.register(THEME, enable=True)
def pistachio_theme() -> alt.theme.ThemeConfig:
    axis = {"labelColor": palette.MUTED, "titleColor": palette.MUTED, "labelFontSize": 11, "titleFontSize": 11,
            "titleFontWeight": 500, "titlePadding": 10, "gridColor": "#ECE6D8", "domainColor": "#D9D1BE",
            "tickColor": "#D9D1BE"}
    # Left padding keeps long axis labels whole when the web font loads after Vega measures the text.
    return {"padding": {"left": 20, "top": 5, "right": 10, "bottom": 5}, "config": {
        "background": "transparent",
        "font": "Inter, sans-serif",
        "view": {"stroke": None},
        "title": {"font": "Fraunces, serif", "fontSize": 17, "fontWeight": 600, "color": palette.INK,
                  "subtitleColor": palette.MUTED, "subtitleFontSize": 12, "anchor": "start", "offset": 12},
        "axis": axis,
        "axisX": {"grid": False},
        "legend": {"orient": "top", "labelColor": palette.INK, "titleColor": palette.MUTED, "labelFontSize": 12,
                   "symbolType": "circle", "columnPadding": 18},
        "range": {"category": palette.CATEGORICAL},
        "bar": {"cornerRadiusEnd": 4},
        "line": {"strokeWidth": 2},
    }}


def market_year_label(year: int) -> str:
    return f"{year}/{str(year + 1)[2:]}"


def _event_marks(events: pd.DataFrame, x_field: str, x_type: str = "O") -> alt.LayerChart:
    """Dashed INK rules with the event's short label above, and the full event in the tooltip."""
    base = alt.Chart(events).encode(
        x=alt.X(f"{x_field}:{x_type}"),
        tooltip=[alt.Tooltip("year:O", title="Year"), alt.Tooltip("label:N", title="Event"),
                 alt.Tooltip("event:N", title="What happened"), alt.Tooltip("source_name:N", title="Source")])
    rule = base.mark_rule(color=palette.INK, strokeDash=[4, 4], strokeWidth=1.5)
    text = base.mark_text(align="left", dx=4, dy=-6, fontSize=11, fontWeight=600, color=palette.INK).encode(
        y=alt.value(0), text="label:N")
    return rule + text


def production_by_producer(ws: pd.DataFrame, events: pd.DataFrame) -> alt.LayerChart:
    """Q1: stacked production by producer per market year, with weather shocks marked."""
    long = ws.melt(id_vars=["market_year_start"], value_vars=list(PRODUCTION_COLUMNS), var_name="column",
                   value_name="mt")
    long["Producer"] = long.column.map(PRODUCTION_COLUMNS)
    long["Market year"] = long.market_year_start.astype(int).map(market_year_label)
    long["order"] = long.Producer.map(PRODUCER_ORDER.index)
    years = [market_year_label(int(y)) for y in ws.market_year_start]
    bars = alt.Chart(long).mark_bar(stroke=palette.SHELL, strokeWidth=2, cornerRadiusEnd=0).encode(
        x=alt.X("Market year:O", title=None, sort=years, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("mt:Q", title="Metric tons, in-shell", stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color("Producer:N", title=None, sort=PRODUCER_ORDER,
                        scale=alt.Scale(domain=PRODUCER_ORDER,
                                        range=[palette.PRODUCER_COLORS[p] for p in PRODUCER_ORDER])),
        order=alt.Order("order:Q"),
        tooltip=[alt.Tooltip("Market year:O"), alt.Tooltip("Producer:N"),
                 alt.Tooltip("mt:Q", title="Production (t)", format=",.0f")])
    shocks = events[(events.category == "weather") & events.year.isin(ws.market_year_start)].assign(
        **{"Market year": lambda e: e.year.map(market_year_label)})
    return (bars + _event_marks(shocks, "Market year")).properties(
        height=HEIGHT, padding={"top": 5, "bottom": 5, "left": 20, "right": 80},
        title=alt.Title("World production by producer",
                        subtitle="Dashed lines mark weather shocks: one producer's crop drops while another's rises"))


def consumption_change(ws: pd.DataFrame, events: pd.DataFrame) -> alt.LayerChart:
    """Q2: yearly change in world consumption; years with a consumer-trend event in green and labelled."""
    consumer = events[events.category == "consumer"].groupby("year").label.first()
    df = ws.dropna(subset=["consumption_yoy_pct"]).assign(
        **{"Market year": lambda d: d.market_year_start.astype(int).map(market_year_label),
           "Event": lambda d: d.market_year_start.map(consumer).fillna("")})
    df["Role"] = df.Event.map(lambda e: "Consumer-trend year" if e else "Other years")
    labelled = df[df.Event != ""].nlargest(LABELLED_EVENTS, "consumption_yoy_pct").index
    df["Label"] = df.Event.where(df.index.isin(labelled), "")
    base = alt.Chart(df).encode(x=alt.X("Market year:O", title=None, axis=alt.Axis(labelAngle=0)))
    bars = base.mark_bar().encode(
        y=alt.Y("consumption_yoy_pct:Q", title="Change from previous year (%)"),
        color=alt.Color("Role:N", title=None, scale=alt.Scale(domain=["Consumer-trend year", "Other years"],
                                                             range=[palette.PISTACHIO_DARK, palette.CONTEXT_GRAY])),
        tooltip=[alt.Tooltip("Market year:O"), alt.Tooltip("consumption_yoy_pct:Q", title="Change (%)", format="+.1f"),
                 alt.Tooltip("domestic_consumption_mt:Q", title="Consumption (t)", format=",.0f"),
                 alt.Tooltip("Event:N")])
    labels = base.transform_filter(alt.datum.Label != "").mark_text(
        dy=-8, fontSize=11, fontWeight=600, color=palette.INK).encode(
        y=alt.Y("consumption_yoy_pct:Q"), text="Label:N")
    zero = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#D9D1BE").encode(y="y:Q")
    return (bars + labels + zero).properties(
        height=HEIGHT, title=alt.Title("Yearly change in world consumption",
                                       subtitle="Green bars are years with a consumer-trend event; hover for "
                                                "the event (USDA PSD)"))


def importer_change(table: pd.DataFrame) -> alt.LayerChart:
    """Q2: the biggest falls and rises in average yearly imports between two windows."""
    change = table.columns[-1]
    df = table.assign(Direction=lambda d: d[change].map(lambda v: "Fell" if v < 0 else "Rose"))
    base = alt.Chart(df).encode(y=alt.Y("Importer:N", title=None, sort=df.sort_values(change).Importer.tolist()))
    bars = base.mark_bar().encode(
        x=alt.X(f"{change}:Q", title=f"{change}, average per year", axis=alt.Axis(format="~s")),
        color=alt.Color("Direction:N", title=None,
                        scale=alt.Scale(domain=["Rose", "Fell"], range=[palette.PISTACHIO_DARK, palette.CONTEXT_GRAY])),
        tooltip=[alt.Tooltip(c, format=",.0f") if table[c].dtype.kind == "f" else alt.Tooltip(c)
                 for c in table.columns])
    values = base.mark_text(align="left", dx=4, fontSize=11, color=palette.INK).encode(
        x=alt.X(f"{change}:Q"), text=alt.Text(f"{change}:Q", format="+,.0f"))
    window_titles = " vs ".join(c.replace("Avg imports ", "").replace(" (t)", "") for c in table.columns[1:3])
    return (bars + values).properties(height=260, title=alt.Title(
        "Who buys more, who buys less", subtitle=f"Average yearly imports, {window_titles} (FAOSTAT)"))


def shock_price_response(shocks: pd.DataFrame) -> alt.Chart:
    """Q3: grower price vs export unit value change in each shock year and the year after."""
    long = shocks.melt(id_vars=["Shock", "Year", "When"], value_vars=["Grower price (%)", "Export unit value (%)"],
                       var_name="Price", value_name="Change (%)").dropna()
    long["Row"] = long.Shock + " · " + long.When.str.lower()
    long["Price"] = long.Price.str.replace(" (%)", "", regex=False)
    order = list(dict.fromkeys(long.Row))
    base = alt.Chart(long).encode(
        y=alt.Y("Row:N", title=None, sort=order, axis=alt.Axis(labelLimit=260)),
        yOffset=alt.YOffset("Price:N", sort=["Grower price", "Export unit value"]))
    bars = base.mark_bar().encode(
        x=alt.X("Change (%):Q", title="Change from previous year (%)",
                scale=alt.Scale(domain=[min(0, long["Change (%)"].min()) - LABEL_ROOM_PCT,
                                        max(0, long["Change (%)"].max()) + LABEL_ROOM_PCT], nice=False)),
        color=alt.Color("Price:N", title=None, sort=["Grower price", "Export unit value"],
                        scale=alt.Scale(range=[palette.PISTACHIO_DARK, palette.CONTEXT_GRAY])),
        tooltip=[alt.Tooltip("Shock:N"), alt.Tooltip("Year:O"), alt.Tooltip("When:N"), alt.Tooltip("Price:N"),
                 alt.Tooltip("Change (%):Q", format="+.1f")])
    values = base.mark_text(dx=alt.expr("datum['Change (%)'] < 0 ? -4 : 4"),
                            align=alt.expr("datum['Change (%)'] < 0 ? 'right' : 'left'"),
                            fontSize=11, color=palette.INK).encode(
        x="Change (%):Q", text=alt.Text("Change (%):Q", format="+.0f"))
    return (bars + values).properties(height=HEIGHT, title=alt.Title(
        "Farm-gate vs export prices around weather shocks",
        subtitle="Change from the previous year, in the shock year and the year after (FAOSTAT)"))


def error_by_method(by_set: pd.DataFrame) -> alt.LayerChart:
    """Q4: mean absolute error per method on the same predictions; the lowest in green."""
    df = by_set.assign(Role=lambda d: (d["MAE ($/kg)"] == d["MAE ($/kg)"].min()).map({True: "Lowest error",
                                                                                     False: "Other methods"}))
    order = df.sort_values("MAE ($/kg)").Method.tolist()
    base = alt.Chart(df).encode(y=alt.Y("Method:N", title=None, sort=order, axis=alt.Axis(labelLimit=260)))
    bars = base.mark_bar().encode(
        x=alt.X("MAE ($/kg):Q", title="Mean absolute error, US$ per kg"),
        color=alt.Color("Role:N", title=None, scale=alt.Scale(domain=["Lowest error", "Other methods"],
                                                             range=[palette.PISTACHIO_DARK, palette.CONTEXT_GRAY])),
        tooltip=[alt.Tooltip("Method:N"), alt.Tooltip("MAE ($/kg):Q", format="$.2f")])
    values = base.mark_text(align="left", dx=4, fontSize=11, color=palette.INK).encode(
        x="MAE ($/kg):Q", text=alt.Text("MAE ($/kg):Q", format="$.2f"))
    return (bars + values).properties(height=230, title=alt.Title(
        "Forecast error by method", subtitle="Same out-of-sample predictions for every method; lower is better"))
