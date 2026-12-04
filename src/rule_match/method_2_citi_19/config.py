"""Maintainable parameters for Method_2_CITI_19.

Formulas and locked conventions come from the desensitized rule text
``rules/Method_2_CITI_19/M2.md``. Market class (developed / emerging) lives
only in this method, not in a global or Step-1 config.

This package must not import ``method_1_gs_1806`` or its config.
Change numbers here, not at call sites.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
RULE_SPEC_PATH = PROJECT_ROOT / "rules" / "Method_2_CITI_19" / "M2.md"

METHOD_ID = "Method_2_CITI_19"
METHOD_LABEL = "M2_CITI_19"
METHOD_TITLE = "Method_2_CITI_19 (packaged base + add-ons)"

# Developed: US / HK listings (USD, HKD). Emerging: A-share (CNY).
DEVELOPED_MARKETS = frozenset({"US", "HK"})
EMERGING_MARKETS = frozenset({"CN"})
DEVELOPED_CURRENCIES = frozenset({"USD", "HKD"})
EMERGING_CURRENCIES = frozenset({"CNY"})

MARKET_GROUP_DEVELOPED = "developed"
MARKET_GROUP_EMERGING = "emerging"

# Market-shock rate and Gains Factor on the opposing side.
DM_SHOCK_RATE = 0.25
DM_GAINS_FACTOR = 0.50
EM_SHOCK_RATE = 0.3125
EM_GAINS_FACTOR = 0.25

DM_MIN_MARGIN_RATE = 0.125
EM_MIN_MARGIN_RATE = 0.188

CONCENTRATION_SHOCK_RATE = 0.50

# Small-cap lines, in listing-currency units. At or below the line is 微盘及小盘.
# 80亿 USD, 100亿 HKD, 200亿 CNY.
YI = 100_000_000
SMALL_CAP_LINE = {
    "US": 80 * YI,
    "HK": 100 * YI,
    "CN": 200 * YI,
}
SMALL_CAP_LINE_BY_CURRENCY = {
    "USD": SMALL_CAP_LINE["US"],
    "HKD": SMALL_CAP_LINE["HK"],
    "CNY": SMALL_CAP_LINE["CN"],
}

# m(r) breakpoints; endpoints step UP into the higher bucket.
# r < 0.25 → 1.0; 0.25 ≤ r < 0.50 → 1.125; 0.50 ≤ r < 0.75 → 1.25; r ≥ 0.75 → 1.5
SMALL_CAP_MULTIPLIER_BREAKS = (
    (0.25, 1.0),
    (0.50, 1.125),
    (0.75, 1.25),
)
SMALL_CAP_MULTIPLIER_TOP = 1.5

# Liquidity days bands.
LIQ_D_ZERO = 0.5          # d <= 0.5 → 0
LIQ_D_FULL = 5.0          # d >= 5 → 100% of residual notional
LIQ_MID_COEFF = 0.04      # 0.04(d-0.5) × [V × (d-0.5)/d] × (1-base_rate)

# Position-concentration tranches: (lo, hi, rate). T(x;a,b)=[min(x,b)-a]_+
POSITION_CONC_TRANCHES = (
    (0.00, 0.05, 0.00),
    (0.05, 0.15, 0.10),
    (0.15, 0.30, 0.20),
    (0.30, 0.50, 0.30),
    (0.50, 1.00, 1.00),
)

# Sector-concentration tranches (used when the Positions table is not all-blank).
SECTOR_CONC_TRANCHES = (
    (0.00, 0.25, 0.00),
    (0.25, 0.50, 0.10),
    (0.50, 1.00, 0.15),
)
SECTOR_ALL_BLANK_RATE = 0.10

# Volatility add-on: 0.50 × [HV90 - 0.80]_+ × residual notional.
VOL_RATE = 0.50
VOL_THRESHOLD = 0.80

CURRENCY_ORDER = ("USD", "HKD", "CNY")

CURRENCY_RULE = (
    "Each name's IM is reported in its listing trading currency. "
    "Same-currency names may be summed. No FX conversion; no cross-currency total."
)

NETTING_RULE = (
    "Lots of the same underlying are netted first; one IM is computed on the residual. "
    "V_i is |signed_mv| of the net name; G is the same-currency GMV."
)

ADDON_NOTIONAL_RULE = (
    "Every add-on is applied to residual notional V_i × (1 − base_rate), "
    "not full V_i. Total IM may exceed V_i."
)

INDUSTRIAL_RULE = (
    "Industrial is optional free text (as typed, after trim) within a currency. "
    "The program may prefix an internal tag such as usd_ind_…. "
    "If every name in the Positions table is blank, a flat 10% sector add-on "
    "applies on residual notional. Otherwise empty names in a currency form "
    "one <ccy>_ind_null basket and go through the official sector schedule."
)


@dataclass(frozen=True)
class MarketGroupParams:
    label: str
    shock_rate: float
    gains_factor: float
    min_margin_rate: float


DEVELOPED_PARAMS = MarketGroupParams(
    label=MARKET_GROUP_DEVELOPED,
    shock_rate=DM_SHOCK_RATE,
    gains_factor=DM_GAINS_FACTOR,
    min_margin_rate=DM_MIN_MARGIN_RATE,
)
EMERGING_PARAMS = MarketGroupParams(
    label=MARKET_GROUP_EMERGING,
    shock_rate=EM_SHOCK_RATE,
    gains_factor=EM_GAINS_FACTOR,
    min_margin_rate=EM_MIN_MARGIN_RATE,
)


def market_group_for(market: str, currency: str) -> MarketGroupParams:
    """Classify a name or book. Listing market code is preferred; currency is the fallback.

    US/HK → developed; CN (A-share) → emerging. If the market code is missing,
    USD/HKD → developed and CNY → emerging. An unrecognized listing is treated
    as developed (no invented emerging surcharge) and should be flagged by the caller.
    """
    m = (market or "").strip().upper()
    c = (currency or "").strip().upper()
    if m in DEVELOPED_MARKETS:
        return DEVELOPED_PARAMS
    if m in EMERGING_MARKETS:
        return EMERGING_PARAMS
    if c in EMERGING_CURRENCIES:
        return EMERGING_PARAMS
    if c in DEVELOPED_CURRENCIES:
        return DEVELOPED_PARAMS
    return DEVELOPED_PARAMS


def small_cap_line_for(market: str, currency: str) -> float | None:
    m = (market or "").strip().upper()
    if m in SMALL_CAP_LINE:
        return float(SMALL_CAP_LINE[m])
    c = (currency or "").strip().upper()
    if c in SMALL_CAP_LINE_BY_CURRENCY:
        return float(SMALL_CAP_LINE_BY_CURRENCY[c])
    return None


def sector_tag(currency: str, industry: str) -> str:
    """Internal tag, e.g. usd_ind_Tech or usd_ind_null. The user does not type this."""
    ccy = (currency or "").strip().lower() or "unk"
    label = (industry or "").strip() or "null"
    return f"{ccy}_ind_{label}"


def parameters_used() -> dict:
    return {
        "method_id": METHOD_ID,
        "method_label": METHOD_LABEL,
        "method_title": METHOD_TITLE,
        "rule_spec": str(RULE_SPEC_PATH.name),
        "rule_spec_path": str(RULE_SPEC_PATH),
        "currency_rule": CURRENCY_RULE,
        "netting_rule": NETTING_RULE,
        "addon_notional_rule": ADDON_NOTIONAL_RULE,
        "industrial_rule": INDUSTRIAL_RULE,
        "developed": asdict(DEVELOPED_PARAMS),
        "emerging": asdict(EMERGING_PARAMS),
        "concentration_shock_rate": CONCENTRATION_SHOCK_RATE,
        "small_cap_line": dict(SMALL_CAP_LINE),
        "small_cap_multiplier_breaks": list(SMALL_CAP_MULTIPLIER_BREAKS),
        "small_cap_multiplier_top": SMALL_CAP_MULTIPLIER_TOP,
        "liquidity": {
            "d_zero": LIQ_D_ZERO,
            "d_full": LIQ_D_FULL,
            "mid_coeff": LIQ_MID_COEFF,
        },
        "position_conc_tranches": [list(t) for t in POSITION_CONC_TRANCHES],
        "sector_conc_tranches": [list(t) for t in SECTOR_CONC_TRANCHES],
        "sector_all_blank_rate": SECTOR_ALL_BLANK_RATE,
        "volatility": {"rate": VOL_RATE, "threshold": VOL_THRESHOLD},
    }
