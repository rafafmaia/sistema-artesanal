from decimal import Decimal

from django import template

register = template.Library()


def _decimal(value):
    try:
        return Decimal(value or 0)
    except (TypeError, ValueError):
        return Decimal("0")


def _pt_number(value, places=2):
    number = f"{_decimal(value):,.{places}f}"
    return number.replace(",", "§").replace(".", ",").replace("§", ".")


@register.filter
def brl(value):
    return f"R$ {_pt_number(value, 2)}"


@register.filter
def number_br(value):
    number = _decimal(value)
    places = 2 if number % 1 else 0
    return _pt_number(number, places)


@register.filter
def percent_br(value):
    return f"{_pt_number(value, 1)}%"
