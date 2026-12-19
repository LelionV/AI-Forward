from decimal import Decimal, InvalidOperation

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def money(value, currency=None):
    """3500 -> 'KES 3,500'."""
    try:
        amount = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    currency = currency or settings.CURRENCY
    if amount == amount.to_integral():
        return f"{currency} {amount:,.0f}"
    return f"{currency} {amount:,.2f}"


KEEP_UPPER = {"AI", "ML", "SME", "SMES", "NGO", "SACCO", "ICT", "HR", "CEO", "ROI", "API", "KES"}
SMALL_WORDS = {"and", "or", "of", "the", "for", "in", "on", "to", "a", "an", "with", "&"}


@register.filter
def nice_title(value):
    """'LEVEL 2: AI TOOLS AND PRODUCTIVITY' -> 'Level 2: AI Tools and Productivity'.

    Unlike Django's |title, acronyms such as AI stay upper-case and short joining words stay lower-case.
    """
    words = str(value).split()
    out = []
    for i, word in enumerate(words):
        core = word.strip(":,.;()").upper()
        if core in KEEP_UPPER:
            out.append(word.upper())
        elif i > 0 and word.lower() in SMALL_WORDS and not out[-1].endswith(":"):
            out.append(word.lower())
        else:
            out.append(word[:1].upper() + word[1:].lower())
    return " ".join(out)


@register.filter
def attr(obj, name):
    """Resolve 'a.b' style paths and get_FOO_display for generic list tables."""
    value = obj
    for part in name.split("."):
        display = getattr(value, f"get_{part}_display", None)
        value = display() if callable(display) else getattr(value, part, "")
        if callable(value):
            value = value()
    return value


@register.filter
def field_type(bound_field):
    return bound_field.field.widget.__class__.__name__


@register.filter
def status_class(status):
    """Map model status values to badge colour classes."""
    return {
        "approved": "ok", "active": "ok", "completed": "ok", "confirmed": "ok", "won": "ok",
        "pending": "warn", "submitted": "warn", "partial": "warn", "unmatched": "bad",
        "matched": "ok", "overpaid": "info", "received": "muted", "ignored": "muted", "new": "warn", "contacted": "info",
        "waived": "info", "unpaid": "muted",
        "rejected": "bad", "suspended": "bad", "cancelled": "muted", "closed": "muted",
    }.get(str(status), "muted")


@register.filter
def initials(name):
    parts = [p for p in str(name).split() if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


@register.filter
def paragraphs(text):
    """Split plain text on blank lines for legal pages and notes."""
    return [p.strip() for p in str(text).split("\n\n") if p.strip()]


@register.filter
def split_outcomes(text):
    return [p.strip() for p in str(text).replace("\n", ";").split(";") if p.strip()]
