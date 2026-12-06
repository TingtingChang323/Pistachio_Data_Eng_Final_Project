"""Chart helpers: one palette, fixed colors per entity, thin marks, tooltips everywhere.

Colors follow the entity, never its rank: the United States is always slot 1 (blue),
Iran slot 2 (orange), Türkiye slot 3 (aqua). Everything else is neutral gray, so at most
three hues are ever on screen together. No chart uses two y-axes.
"""

import altair as alt
import pandas as pd
import streamlit as st

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
GRAY = "#9c9c9c"
CATEGORICAL = [BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED]

PRODUCER_COLORS = {"United States": BLUE, "Iran": ORANGE, "Türkiye": AQUA, "Other": GRAY}
GROUP_COLORS = {"High production": BLUE, "Low production": ORANGE}

SHORT_NAMES = {
    "United States of America": "United States",
    "Iran (Islamic Republic of)": "Iran",
    "China, mainland": "China",
    "China, Hong Kong SAR": "Hong Kong",
    "Syrian Arab Republic": "Syria",
    "Viet Nam": "Vietnam",
    "Russian Federation": "Russia",
    "United Kingdom of Great Britain and Northern Ireland": "United Kingdom",
    "Republic of Korea": "South Korea",
    "Netherlands (Kingdom of the)": "Netherlands",
}

FORM_NAMES = {"open_inshell": "Open in-shell", "closed_shell": "Closed shell",
              "shelling_stock": "Shelling stock", "kernels": "Kernels"}


def short(name: str) -> str:
    return SHORT_NAMES.get(name, name)


def color_scale(names: list[str], fixed: dict[str, str] | None = None) -> alt.Scale:
    """Fixed colors for known entities; the rest take free slots in order, never cycled."""
    fixed = PRODUCER_COLORS if fixed is None else fixed
    taken = set(fixed.values())
    free = [c for c in CATEGORICAL if c not in taken]
    domain, range_ = [], []
    for name in names:
        domain.append(name)
        if name in fixed:
            range_.append(fixed[name])
        elif free:
            range_.append(free.pop(0))
        else:
            range_.append(GRAY)
    return alt.Scale(domain=domain, range=range_)


def tooltip(df: pd.DataFrame, fields: list[tuple[str, str, str]]) -> list[alt.Tooltip]:
    """fields: (column, title, format) triples; format '' for text."""
    return [alt.Tooltip(c, title=t, format=f) if f else alt.Tooltip(c, title=t) for c, t, f in fields]


def lines(df, x, y, color, title, y_title, x_title="", scale=None, fmt=",.0f", x_type="O",
          height=320, legend_title=None):
    """Multi-series line chart with points, crosshair rule, and a shared tooltip."""
    base = alt.Chart(df).encode(
        x=alt.X(f"{x}:{x_type}", title=x_title, axis=alt.Axis(labelAngle=-45 if x_type == "O" else 0)),
        y=alt.Y(f"{y}:Q", title=y_title, axis=alt.Axis(format=fmt.lstrip(",") if "%" in fmt else "~s")),
        color=alt.Color(f"{color}:N", title=legend_title or "", scale=scale
                        or color_scale(sorted(df[color].unique()))),
        tooltip=[alt.Tooltip(f"{x}:{x_type}", title=x_title or x),
                 alt.Tooltip(f"{color}:N", title=legend_title or color),
                 alt.Tooltip(f"{y}:Q", title=y_title, format=fmt)],
    )
    hover = alt.selection_point(fields=[x], nearest=True, on="pointerover", empty=False)
    line = base.mark_line(strokeWidth=2)
    points = base.mark_point(filled=True, size=64).encode(
        opacity=alt.condition(hover, alt.value(1), alt.value(0))).add_params(hover)
    rule = alt.Chart(df).mark_rule(color=GRAY, strokeWidth=1).encode(x=f"{x}:{x_type}").transform_filter(hover)
    return (line + points + rule).properties(title=title, height=height)


def bars(df, x, y, title, y_title, color=None, scale=None, fmt=",.0f", height=320, x_title="",
         horizontal=False, sort=None, tooltip_fields=None, legend_title=""):
    enc_x = alt.X(f"{x}:O", title=x_title, sort=sort, axis=alt.Axis(labelAngle=-45))
    enc_y = alt.Y(f"{y}:Q", title=y_title, axis=alt.Axis(format="~s" if "%" not in fmt else fmt))
    if horizontal:
        enc_x, enc_y = (alt.X(f"{y}:Q", title=y_title, axis=alt.Axis(format="~s" if "%" not in fmt else fmt)),
                        alt.Y(f"{x}:N", title=x_title, sort=sort or "-x"))
    chart = alt.Chart(df).mark_bar(cornerRadiusEnd=4, stroke=None).encode(
        x=enc_x, y=enc_y,
        tooltip=tooltip_fields or [alt.Tooltip(f"{x}", title=x_title or x),
                                   alt.Tooltip(f"{y}:Q", title=y_title, format=fmt)])
    if color:
        chart = chart.encode(color=alt.Color(f"{color}:N", title=legend_title,
                                             scale=scale or color_scale(sorted(df[color].unique()))))
    else:
        chart = chart.encode(color=alt.value(BLUE))
    return chart.properties(title=title, height=height)


def stacked_area(df, x, y, color, title, y_title, order, height=320, fmt=",.0f"):
    return alt.Chart(df).mark_area(opacity=0.9, stroke="white", strokeWidth=1).encode(
        x=alt.X(f"{x}:O", title="", axis=alt.Axis(labelAngle=-45)),
        y=alt.Y(f"{y}:Q", title=y_title, stack=True, axis=alt.Axis(format="~s")),
        color=alt.Color(f"{color}:N", title="", scale=color_scale(order), sort=order),
        order=alt.Order("order:Q"),
        tooltip=[alt.Tooltip(f"{x}:O", title="Year"), alt.Tooltip(f"{color}:N", title="Producer"),
                 alt.Tooltip(f"{y}:Q", title=y_title, format=fmt)],
    ).transform_calculate(order=f"indexof({order!r}, datum['{color}'])").properties(title=title, height=height)


def scatter(df, x, y, color, title, x_title, y_title, label=None, tooltip_fields=None, scale=None,
            height=360, x_fmt="~s", y_fmt=",.2f", legend=True):
    base = alt.Chart(df).encode(
        x=alt.X(f"{x}:Q", title=x_title, scale=alt.Scale(zero=False), axis=alt.Axis(format=x_fmt)),
        y=alt.Y(f"{y}:Q", title=y_title, scale=alt.Scale(zero=False), axis=alt.Axis(format=y_fmt)),
    )
    dots = base.mark_circle(size=80, opacity=0.9, stroke="white", strokeWidth=2).encode(
        color=alt.Color(f"{color}:N", title="", scale=scale or color_scale(sorted(df[color].unique())),
                        legend=alt.Legend() if legend else None),
        tooltip=tooltip_fields or [])
    layers = dots
    if label:
        layers = dots + base.mark_text(dx=7, dy=-7, fontSize=10, align="left", color=GRAY).encode(
            text=f"{label}:N")
    return layers.properties(title=title, height=height)


def show(chart, data: pd.DataFrame | None = None, key: str | None = None) -> None:
    """Render a chart with the Streamlit theme and an optional table view underneath."""
    st.altair_chart(chart, width="stretch", theme="streamlit")
    if data is not None:
        with st.expander("Table view"):
            st.dataframe(data, width="stretch", hide_index=True, key=key)
