"""The one color definition shared by the app (charts, CSS) and the report.

Producer colors were checked with the dataviz palette validator against SHELL (light mode):
lightness band, chroma floor, colorblind (CVD) separation and normal-vision separation pass.
IRAN_GOLD is below 3:1 against the background, so every chart that uses it keeps a legend
and a table view.

Roles stay the same on every page: green marks the answer, INK marks outside events (never a
producer color, so an event is not mistaken for a country), gray is context.
"""

PISTACHIO = "#93C572"       # brand accent: bands, highlights
PISTACHIO_DARK = "#4F7A28"  # text-safe green: headings, links, the answer in charts
PISTACHIO_LIGHT = "#CFE5B9"  # emphasized table cells: far from the dark green table header
KERNEL = "#EEF5E4"          # pale green: answer card, insight numbers
SHELL = "#FBF8F1"           # page background
HUSK = "#F1EBDD"            # sidebar, card borders
INK = "#23301A"             # body text and event markers
MUTED = "#6B6F5E"           # secondary text
CONTEXT_GRAY = "#B9B4A7"    # context data

US_GREEN = PISTACHIO_DARK
IRAN_GOLD = "#D9A441"
TURKIYE_PLUM = "#A23E72"

PRODUCER_COLORS = {"United States": US_GREEN, "Iran": IRAN_GOLD, "Türkiye": TURKIYE_PLUM, "Other": CONTEXT_GRAY}
CATEGORICAL = [US_GREEN, IRAN_GOLD, TURKIYE_PLUM]
# Series that are measures, not producers (e.g. supply vs stocks), so they never borrow a producer's
# color. Validated as above; PISTACHIO is below 3:1, so these charts keep a legend and table view.
MEASURE_COLORS = [PISTACHIO_DARK, "#3366AA", PISTACHIO]
