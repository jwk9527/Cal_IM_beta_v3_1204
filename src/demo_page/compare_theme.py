"""Card theme for Step 3 · Compare.

Each method has exactly two color parameters:
  primary   — outer border, title-bar background, currency labels
  secondary — card body background

The left accent bar is a lighter mix of primary (not a third parameter).
Title text uses a shared off-white so it stays readable on the primary bar.
Numbers use a single neutral dark color so they stay readable if the hex
values are edited later. Add a new method by appending one row.
"""

from __future__ import annotations

# Neutral ink for figures (not a per-method parameter).
NUMBER_COLOR = "#1a1a1a"
MUTED_COLOR = "#4a4a4a"
# Gray-leaning white for the method title on the primary title bar.
TITLE_COLOR = "#eceff1"
# How far the left accent bar is mixed toward white, relative to primary.
ACCENT_LIGHTEN = 0.38


METHOD_CARD_THEMES: dict[str, dict[str, str]] = {
    "M1_GS_1806": {
        "primary": "#1f4e79",
        "secondary": "#f3f7fb",
    },
    "M2_CITI_19": {
        "primary": "#0f5c4c",
        "secondary": "#f0f7f5",
    },
}


def lighten_hex(hex_color: str, amount: float) -> str:
    """Mix a #RRGGBB color toward white by `amount` in [0, 1]."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return hex_color
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    r = round(r + (255 - r) * amount)
    g = round(g + (255 - g) * amount)
    b = round(b + (255 - b) * amount)
    return f"#{r:02x}{g:02x}{b:02x}"


def theme_for(method_label: str) -> dict[str, str]:
    base = METHOD_CARD_THEMES.get(
        method_label,
        {"primary": "#333333", "secondary": "#f6f6f6"},
    )
    primary = base["primary"]
    return {
        "primary": primary,
        "secondary": base["secondary"],
        "accent": lighten_hex(primary, ACCENT_LIGHTEN),
    }
