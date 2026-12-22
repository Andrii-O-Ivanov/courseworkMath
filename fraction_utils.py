"""Допоміжні функції для роботи зі звичайними дробами."""

from fractions import Fraction


def to_fraction(value):
    """Перетворює число або рядок ("2,5", "3/4", "10") на Fraction."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, (int, float)):
        return Fraction(value).limit_denominator(10 ** 6)
    text = str(value).strip().replace(",", ".").replace(" ", "")
    if not text:
        raise ValueError("порожнє значення")
    return Fraction(text)


def fmt(value):
    """Подає дріб у вигляді рядка: ціле число або a/b."""
    value = to_fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    return f"{value.numerator}/{value.denominator}"


def fmt_decimal(value, digits=2):
    """Подає дріб у вигляді десяткового числа з заданою точністю."""
    value = to_fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    return f"{float(value):.{digits}f}".replace(".", ",")


def is_integer(value):
    return to_fraction(value).denominator == 1
