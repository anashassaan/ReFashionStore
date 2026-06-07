import json
from collections import OrderedDict
from datetime import timedelta

from django.db.models import Count, Sum
from django.template import Library
from django.utils import timezone

from store_app.models import CategoryChoices, Order, Product

register = Library()


@register.simple_tag
def headline_metrics():
    """Return high-level KPIs for the admin dashboard."""
    period_start = timezone.now() - timedelta(days=30)
    revenue_qs = Order.objects.filter(created_at__gte=period_start)
    total_revenue = revenue_qs.aggregate(total=Sum("total_paid"))
    total_revenue_value = total_revenue.get("total") or 0
    total_orders = revenue_qs.count()
    avg_order = (total_revenue_value / total_orders) if total_orders else 0
    sold_count = Product.objects.filter(is_sold=True).count()
    live_inventory = Product.objects.filter(is_sold=False).count()

    return {
        "revenue": f"PKR {total_revenue_value:,.2f}",
        "orders": total_orders,
        "avg_order": f"PKR {avg_order:,.2f}",
        "sold": sold_count,
        "live_inventory": live_inventory,
    }


@register.simple_tag
def sales_trend(days: int = 7):
    """Generate JSON for sales within the last N days."""
    now = timezone.now()
    start = now - timedelta(days=days - 1)
    date_map = OrderedDict()
    for i in range(days):
        day = (start + timedelta(days=i)).date()
        date_map[day] = 0

    orders = (
        Order.objects.filter(created_at__date__gte=start.date())
        .values("created_at__date")
        .annotate(total=Sum("total_paid"))
    )
    for row in orders:
        date = row["created_at__date"]
        if date in date_map:
            date_map[date] = float(row["total"])

    payload = {
        "labels": [day.strftime("%b %d") for day in date_map.keys()],
        "totals": list(date_map.values()),
    }
    return json.dumps(payload)


@register.simple_tag
def inventory_breakdown():
    data = (
        Product.objects.filter(is_sold=False)
        .values("category")
        .annotate(count=Count("id"))
    )
    label_map = dict(CategoryChoices.choices)
    payload = {
        label_map.get(row["category"], row["category"] or "Unassigned"): row["count"]
        for row in data
    }
    return json.dumps(payload)


@register.simple_tag
def latest_orders(limit: int = 5):
    return Order.objects.order_by("-created_at")[:limit]
