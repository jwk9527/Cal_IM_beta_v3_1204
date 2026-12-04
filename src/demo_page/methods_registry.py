"""UI method registry. Implementations stay in their own packages."""

from __future__ import annotations

from collections.abc import Callable

from rule_match.method_1_gs_1806 import apply_method_1_gs_1806
from rule_match.method_2_citi_19 import apply_method_2_citi_19

METHOD_OPTIONS = ["M1_GS_1806", "M2_CITI_19"]

METHOD_IMPLEMENTATIONS: dict[str, Callable] = {
    "M1_GS_1806": apply_method_1_gs_1806,
    "M2_CITI_19": apply_method_2_citi_19,
}


def apply_method(method_label: str, portfolio):
    fn = METHOD_IMPLEMENTATIONS.get(method_label)
    if fn is None:
        raise ValueError(f"No implementation registered for {method_label!r}.")
    return fn(portfolio)
