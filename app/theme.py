"""Apply the pistachio look: CSS variables from the shared palette, then app/style.css."""

import base64
from pathlib import Path

import altair as alt
import streamlit as st

from src.analysis import figures, palette

STYLE = Path(__file__).with_name("style.css")
ASSETS = Path(__file__).with_name("assets")
COMMONS = "https://commons.wikimedia.org/wiki/File:"
# Banner photos in app/assets/: (author, license, Wikimedia Commons file). The page shows the credit.
PHOTOS = {
    "pistachio_banner": ("Alexas_Fotos", "CC0", "Pile_of_pistachios.jpg"),
    "supply_banner": ("USDA", "public domain", "Pistachios_in_Tularosa,_New_Mexico_on_21_May_2024_-_1.jpg"),
    "demand_banner": ("USDA", "public domain", "Pistachios_in_Tularosa,_New_Mexico_on_21_May_2024_-_25.jpg"),
    "prices_banner": ("PersianDutchNetwork", "CC BY-SA 4.0", "Persian_Pistachio.jpg"),
    "prediction_banner": ("USDA", "public domain", "Pistachios_in_Tularosa,_New_Mexico_on_21_May_2024_-_2.jpg"),
}


def apply() -> None:
    """Enable the pistachio Altair theme (defined with the key charts) and inject the page CSS."""
    alt.theme.enable(figures.THEME)
    variables = {"pistachio": palette.PISTACHIO, "green-dark": palette.PISTACHIO_DARK, "kernel": palette.KERNEL,
                 "husk": palette.HUSK, "ink": palette.INK, "muted": palette.MUTED, "context": palette.CONTEXT_GRAY}
    root = "; ".join(f"--pst-{name}: {value}" for name, value in variables.items())
    st.html(f"<style>:root {{ {root} }}\n{STYLE.read_text(encoding='utf-8')}</style>")


def icon(name: str) -> str:
    """An SVG from app/assets/ as a data URI, for use in an <img> tag."""
    svg = (ASSETS / f"{name}.svg").read_bytes()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def photo_credit(name: str) -> str:
    author, license_name, file = PHOTOS[name]
    return (f'Photo: {author}, {license_name}, via <a href="{COMMONS}{file}" target="_blank" rel="noopener">'
            "Wikimedia Commons</a>")


def photo(name: str) -> str:
    """A JPEG from app/assets/ as a data URI, so the page needs no static file server."""
    jpeg = (ASSETS / f"{name}.jpg").read_bytes()
    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")
