from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone


class CategoryChoices(models.TextChoices):
    MEN = ("MEN", "Men")
    WOMEN = ("WOMEN", "Women")
    CHILD = ("CHILD", "Child")


class SizeChoices(models.TextChoices):
    XS = ("XS", "XS")
    S = ("S", "S")
    M = ("M", "M")
    L = ("L", "L")
    XL = ("XL", "XL")
    ONE = ("ONE", "One Size")


class Product(models.Model):
    CONDITION_CHOICES = [
        ("Excellent", "Excellent"),
        ("Good", "Good"),
        ("Fair", "Fair"),
    ]

    name = models.CharField(max_length=255)
    brand = models.CharField(max_length=255)
    description = models.TextField()
    price = models.DecimalField(max_digits=10, decimal_places=2)
    condition = models.CharField(max_length=16, choices=CONDITION_CHOICES)
    category = models.CharField(
        max_length=16, choices=CategoryChoices.choices, default=CategoryChoices.MEN
    )
    available_sizes = models.JSONField(default=list, blank=True)
    discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    discount_start = models.DateTimeField(blank=True, null=True)
    discount_end = models.DateTimeField(blank=True, null=True)
    image = models.ImageField(upload_to="products/")
    is_sold = models.BooleanField(default=False)

    def __str__(self) -> str:
        return f"{self.brand} · {self.name}"

    def has_size(self, size: str | None) -> bool:
        if not size:
            return not self.available_sizes
        if not self.available_sizes:
            return True
        return size in self.available_sizes

    def _discount_window_active(self, start, end) -> bool:
        if not self.discount_percentage and not start and not end:
            return False
        now = timezone.now()
        if start and now < start:
            return False
        if end and now > end:
            return False
        return True

    def _product_discount_active(self) -> bool:
        if self.discount_percentage <= 0:
            return False
        if not self._discount_window_active(self.discount_start, self.discount_end):
            return False
        return True

    @property
    def active_discount_percentage(self) -> Decimal:
        percentages = [Decimal("0")]
        if self._product_discount_active():
            percentages.append(self.discount_percentage)
        category_discount = CategoryDiscount.active_percentage_for(self.category)
        if category_discount:
            percentages.append(category_discount)
        return max(percentages)

    def get_sale_price(self) -> Decimal:
        discount = self.active_discount_percentage
        if discount <= 0:
            return self.price
        return (self.price * (Decimal("100") - discount) / Decimal("100")).quantize(
            Decimal("0.01")
        )

    @property
    def has_active_discount(self) -> bool:
        return self.active_discount_percentage > 0


class Coupon(models.Model):
    code = models.CharField(max_length=64, unique=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2)
    is_percentage = models.BooleanField(default=False)
    active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return self.code


class Order(models.Model):
    customer_name = models.CharField(max_length=255)
    email = models.EmailField()
    address = models.TextField()
    card_last_4_digits = models.CharField(max_length=4)
    total_paid = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.customer_name} · {self.created_at:%Y-%m-%d %H:%M}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    size = models.CharField(
        max_length=8,
        choices=SizeChoices.choices,
        blank=True,
        default="",
    )

    def __str__(self) -> str:
        size_display = f" ({self.get_size_display()})" if self.size else ""
        return f"{self.product.name}{size_display} × {self.order_id}"


class CategoryDiscount(models.Model):
    category = models.CharField(
        max_length=16, choices=CategoryChoices.choices, unique=True
    )
    discount_percentage = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    discount_start = models.DateTimeField(blank=True, null=True)
    discount_end = models.DateTimeField(blank=True, null=True)

    class Meta:
        verbose_name = "Category Discount"
        verbose_name_plural = "Category Discounts"

    def __str__(self) -> str:
        return f"{self.get_category_display()} · {self.discount_percentage}%"

    @classmethod
    def active_percentage_for(cls, category: str) -> Decimal:
        if not category:
            return Decimal("0")
        now = timezone.now()
        discount = (
            cls.objects.filter(
                category=category,
                discount_percentage__gt=0,
            )
            .order_by("-discount_percentage")
            .first()
        )
        if not discount:
            return Decimal("0")
        if discount.discount_start and now < discount.discount_start:
            return Decimal("0")
        if discount.discount_end and now > discount.discount_end:
            return Decimal("0")
        return Decimal(discount.discount_percentage)
