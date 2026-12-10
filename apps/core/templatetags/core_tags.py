"""
Core template tags and filters for SHABSHAH.

- format_price: Thousands separator + 'تومان'
- shamsi_date / shamsi_datetime: Persian calendar formatting with Asia/Tehran timezone
- order_status_badge_class: Tailwind CSS classes for order status badges
"""

import zoneinfo
from datetime import date, datetime
from urllib.parse import urlencode

import jdatetime
from django import template
from django.utils import timezone

register = template.Library()

TEHRAN_TZ = zoneinfo.ZoneInfo("Asia/Tehran")


@register.filter(name="persian_digits")
def persian_digits(value):
    """Convert Latin digits in a string/integer to Persian numerals for display."""
    if value is None:
        return ""
    return str(value).translate(_LATIN_TO_PERSIAN)


@register.simple_tag(takes_context=True)
def query_url(context, **kwargs):
    """Build a clean URL query string preserving active filters while updating/removing keys."""
    request = context.get("request")
    params = {}
    if request is not None:
        for key, value in request.GET.items():
            if value != "":
                params[key] = value

    if "page" not in kwargs:
        params.pop("page", None)

    for key, value in kwargs.items():
        if value is None or value == "":
            params.pop(key, None)
        else:
            params[key] = str(value)

    encoded = urlencode(params)
    return f"?{encoded}" if encoded else "?"


@register.filter(name="format_price")
def format_price(value):
    """
    Format an integer/float price with thousands separator, Persian digits, and 'تومان'.

    Example:
        {{ 150000|format_price }} -> "۱۵۰,۰۰۰ تومان"
    """
    if value is None or value == "":
        return "—"
    try:
        val = int(value)
        return f"{val:,}".translate(_LATIN_TO_PERSIAN) + " تومان"
    except (ValueError, TypeError):
        return str(value)


@register.filter(name="shamsi_date")
def shamsi_date(value, format_str="%Y/%m/%d"):
    """
    Convert a Gregorian date or UTC datetime to Shamsi (Jalali) date string.

    Example:
        {{ order.created_at|shamsi_date }} -> "1405/08/17"
    """
    if not value:
        return "—"

    try:
        if isinstance(value, datetime):
            # If naive, make aware; then convert to Tehran timezone
            if timezone.is_naive(value):
                value = timezone.make_aware(value, timezone.utc)
            tehran_dt = value.astimezone(TEHRAN_TZ)
            jdt = jdatetime.datetime.fromgregorian(datetime=tehran_dt)
            return jdt.strftime(format_str)
        elif isinstance(value, date):
            jd = jdatetime.date.fromgregorian(date=value)
            return jd.strftime(format_str)
    except Exception:
        return str(value)

    return str(value)


@register.filter(name="shamsi_datetime")
def shamsi_datetime(value):
    """
    Convert a Gregorian UTC datetime to Shamsi date with time in Tehran timezone.

    Example:
        {{ order.created_at|shamsi_datetime }} -> "1405/08/17 ساعت 19:30"
    """
    if not value:
        return "—"

    try:
        if isinstance(value, datetime):
            if timezone.is_naive(value):
                value = timezone.make_aware(value, timezone.utc)
            tehran_dt = value.astimezone(TEHRAN_TZ)
            jdt = jdatetime.datetime.fromgregorian(datetime=tehran_dt)
            return f"{jdt.strftime('%Y/%m/%d')} ساعت {jdt.strftime('%H:%M')}"
    except Exception:
        return str(value)

    return str(value)


@register.filter(name="order_status_badge_class")
def order_status_badge_class(status):
    """Return Tailwind styling classes for an order status."""
    classes = {
        "pending_payment": "bg-amber-50 text-amber-800 border-amber-300",
        "paid": "bg-emerald-50 text-emerald-800 border-emerald-300",
        "processing": "bg-blue-50 text-blue-800 border-blue-300",
        "shipped": "bg-indigo-50 text-indigo-800 border-indigo-300",
        "delivered": "bg-green-50 text-green-800 border-green-300",
        "expired": "bg-gray-100 text-gray-700 border-gray-300",
        "cancelled": "bg-red-50 text-red-800 border-red-300",
        "payment_review_required": "bg-red-600 text-white border-red-700 font-bold",
    }
    return classes.get(status, "bg-gray-100 text-gray-700 border-gray-300")


@register.filter(name="customer_group_label")
def customer_group_label(group):
    """Return Persian human-readable label for customer group."""
    from apps.accounts.models import CustomerGroup

    labels = dict(CustomerGroup.choices)
    return labels.get(group, group or "مشتری عادی")


_LATIN_TO_PERSIAN = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


@register.filter(name="discount_percent")
def discount_percent(p_or_user_price, retail_price=None):
    """
    Calculate discount percentage and format with Persian digits and percent sign.

    Usage:
        {{ p|discount_percent }}                # when p has 'user_price' and 'retail_price'
        {{ user_price|discount_percent:retail }} # when passed as two values
    Example:
        150000 with retail 200000 -> '۲۵٪'
    """
    if isinstance(p_or_user_price, dict):
        user_price = p_or_user_price.get("user_price")
        retail = p_or_user_price.get("retail_price")
    else:
        user_price = p_or_user_price
        retail = retail_price

    if user_price is None or retail is None:
        return ""

    try:
        user_p = float(user_price)
        retail_p = float(retail)
        if retail_p <= 0 or user_p >= retail_p:
            return ""
        pct = round(((retail_p - user_p) / retail_p) * 100)
        if pct <= 0:
            return ""
        return f"{pct}".translate(_LATIN_TO_PERSIAN) + "٪"
    except (ValueError, TypeError, ZeroDivisionError):
        return ""
