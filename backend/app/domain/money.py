"""Montants en dinar tunisien : ``Decimal`` à trois décimales (SPECS.md §4.1, D-31).

Aucune colonne monétaire n'existe en v1 ; ce module fixe la convention pour tout ajout futur :
``NUMERIC(12,3)`` en base, :class:`decimal.Decimal` en Python, chaîne dans l'API.
Le mot-clé de type à virgule flottante est interdit dans ce paquet (`scripts/check_no_float.py`).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CURRENCY = "TND"
PLACES = Decimal("0.001")
MAX_INTEGER_DIGITS = 9  # NUMERIC(12,3)

Money = Decimal


def to_money(value: Decimal | int | str) -> Decimal:
    """Convertit vers un ``Decimal`` quantifié à 0.001 (arrondi commercial).

    Refuse explicitement les nombres à virgule flottante : leur représentation binaire fausse
    le troisième millime.
    """
    if isinstance(value, bool) or not isinstance(value, Decimal | int | str):
        raise TypeError(f"unsupported amount type {type(value).__name__}; use Decimal or str")
    try:
        amount = Decimal(value).quantize(PLACES, rounding=ROUND_HALF_UP)
    except InvalidOperation as exc:
        raise ValueError(f"invalid amount {value!r}") from exc
    if not amount.is_finite():
        raise ValueError("amount must be finite")
    if len(str(abs(amount).to_integral_value())) > MAX_INTEGER_DIGITS:
        raise ValueError("amount exceeds NUMERIC(12,3)")
    return amount


def format_money(amount: Decimal) -> str:
    """Représentation API : chaîne à trois décimales, sans symbole."""
    return f"{to_money(amount):.3f}"
