from decimal import Decimal
import re

from django.contrib import messages
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render

from .models import (
    CategoryChoices,
    Coupon,
    Order,
    OrderItem,
    Product,
    SizeChoices,
)


CARD_PATTERN = re.compile(r"\d{16}")
BRAND_NAME = "Refession Store"


def _catalog_categories(include_empty: bool = True):
    available = (
        Product.objects.filter(is_sold=False)
        .values("category")
        .annotate(total=Count("id"))
    )
    totals = {value: 0 for value, _ in CategoryChoices.choices}
    for entry in available:
        totals[entry["category"]] = entry["total"]

    categories = []
    for value, label in CategoryChoices.choices:
        count = totals.get(value, 0)
        if count or include_empty:
            categories.append(
                {
                    "value": value,
                    "label": label,
                    "count": count,
                }
            )
    return categories


def _base_context(**extra):
    nav_categories = extra.pop("nav_categories", None)
    context = {
        "brand_name": BRAND_NAME,
        "nav_categories": nav_categories
        if nav_categories is not None
        else _catalog_categories(),
    }
    context.update(extra)
    return context


def _get_cart(session):
    raw_cart = session.get("cart", [])
    normalized = []
    for entry in raw_cart:
        if isinstance(entry, dict):
            product_id = entry.get("product_id")
            size = entry.get("size", "")
        else:
            product_id = entry
            size = ""
        if product_id:
            normalized.append({"product_id": product_id, "size": size})
    session["cart"] = normalized
    return normalized


def _cart_items(cart_entries):
    product_ids = [entry["product_id"] for entry in cart_entries]
    products = Product.objects.filter(id__in=product_ids, is_sold=False)
    product_lookup = {product.id: product for product in products}
    grouped = {}
    for entry in cart_entries:
        product = product_lookup.get(entry["product_id"])
        if not product:
            continue
        size = entry.get("size", "")
        key = (product.id, size)
        grouped.setdefault(
            key,
            {
                "product": product,
                "size": size,
                "quantity": 0,
            },
        )
        grouped[key]["quantity"] += 1

    items = []
    for data in grouped.values():
        product = data["product"]
        quantity = data["quantity"]
        unit_price = product.get_sale_price()
        base_price = product.price
        line_total = (unit_price * quantity).quantize(Decimal("0.01"))
        items.append(
            {
                "product": product,
                "size": data["size"],
                "quantity": quantity,
                "line_total": line_total,
                "unit_price": unit_price,
                "base_price": base_price,
            }
        )
    subtotal = sum(entry["line_total"] for entry in items)
    return items, subtotal


def index(request):
    products_qs = Product.objects.filter(is_sold=False)
    category_filter = request.GET.get("category")
    size_filter = request.GET.get("size")

    if category_filter in dict(CategoryChoices.choices):
        products_qs = products_qs.filter(category=category_filter)

    products_qs = products_qs.order_by("-id")
    products = list(products_qs)

    if size_filter in dict(SizeChoices.choices):
        products = [product for product in products if product.has_size(size_filter)]

    categories = _catalog_categories()
    sizes = SizeChoices.choices
    context = _base_context(
        nav_categories=categories,
        products=products,
        categories=categories,
        sizes=sizes,
        active_category=category_filter,
        active_size=size_filter,
    )
    return render(request, "index.html", context)


def cart_add(request, product_id):
    product = get_object_or_404(Product, pk=product_id, is_sold=False)
    if request.method != "POST":
        messages.error(request, "Use the add to bag button to select a size.")
        return redirect("index")
    size = request.POST.get("size", "").strip().upper()
    if product.available_sizes and size not in product.available_sizes:
        messages.error(
            request, "Please select an available size before adding to the bag."
        )
        return redirect("index")
    if not size and product.available_sizes:
        messages.error(request, "Size selection is required for this piece.")
        return redirect("index")

    cart = _get_cart(request.session)
    cart.append({"product_id": product.id, "size": size})
    request.session.modified = True
    messages.success(request, f"{product.name} was added to your bag.")
    return redirect("cart_detail")


def cart_remove(request, product_id):
    cart = _get_cart(request.session)
    size = request.POST.get("size", "") or request.GET.get("size", "")
    for entry in cart:
        if entry["product_id"] == product_id and entry.get("size", "") == size:
            cart.remove(entry)
            request.session.modified = True
            break
    return redirect("cart_detail")


def cart_detail(request):
    cart = _get_cart(request.session)
    items, subtotal = _cart_items(cart)
    discount = Decimal("0.00")

    if request.method == "POST":
        code = request.POST.get("coupon_code", "").strip()
        try:
            coupon = Coupon.objects.get(code__iexact=code, active=True)
            request.session["coupon_code"] = coupon.code
        except Coupon.DoesNotExist:
            request.session["coupon_code"] = None
        return redirect("cart_detail")

    coupon_code = request.session.get("coupon_code")
    if coupon_code:
        try:
            coupon = Coupon.objects.get(code=coupon_code, active=True)
            discount = (
                subtotal * (coupon.discount_amount / Decimal("100"))
                if coupon.is_percentage
                else coupon.discount_amount
            )
            discount = min(discount, subtotal)
        except Coupon.DoesNotExist:
            request.session["coupon_code"] = None

    total = subtotal - discount
    context = _base_context(
        items=items,
        subtotal=subtotal,
        discount=discount,
        total=total,
        coupon_code=coupon_code or "",
    )
    return render(request, "cart.html", context)


def checkout(request):
    cart = _get_cart(request.session)
    items, subtotal = _cart_items(cart)
    if not items:
        return redirect("index")

    discount = Decimal("0.00")
    coupon_code = request.session.get("coupon_code")
    if coupon_code:
        try:
            coupon = Coupon.objects.get(code=coupon_code, active=True)
            discount = (
                subtotal * (coupon.discount_amount / Decimal("100"))
                if coupon.is_percentage
                else coupon.discount_amount
            )
            discount = min(discount, subtotal)
        except Coupon.DoesNotExist:
            request.session["coupon_code"] = None

    total = subtotal - discount

    if request.method == "POST":
        card_number = request.POST.get("card_number", "").strip()
        if not CARD_PATTERN.fullmatch(card_number):
            return render(
                request,
                "checkout.html",
                _base_context(
                    items=items,
                    subtotal=subtotal,
                    discount=discount,
                    total=total,
                    error="Invalid card",
                ),
            )

        order = Order.objects.create(
            customer_name=request.POST.get("name", "").strip(),
            email=request.POST.get("email", "").strip(),
            address=request.POST.get("address", "").strip(),
            card_last_4_digits=card_number[-4:],
            total_paid=total,
        )

        for entry in items:
            product = entry["product"]
            OrderItem.objects.create(
                order=order,
                product=product,
                size=entry.get("size", ""),
            )
            product.is_sold = True
            product.save(update_fields=["is_sold"])

        request.session["cart"] = []
        request.session["coupon_code"] = None
        return redirect("index")

    return render(
        request,
        "checkout.html",
        _base_context(
            items=items,
            subtotal=subtotal,
            discount=discount,
            total=total,
        ),
    )
