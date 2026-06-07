from django import forms
from django.contrib import admin
from django.utils.html import format_html

from .models import (
    CategoryChoices,
    CategoryDiscount,
    Coupon,
    Order,
    OrderItem,
    Product,
    SizeChoices,
)


class ProductAdminForm(forms.ModelForm):
    available_sizes = forms.MultipleChoiceField(
        choices=SizeChoices.choices,
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Available Sizes",
    )

    class Meta:
        model = Product
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["description"].widget.attrs["rows"] = 4
        if self.instance.pk:
            self.initial["available_sizes"] = self.instance.available_sizes

    def clean_available_sizes(self):
        return self.cleaned_data.get("available_sizes", [])


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    list_display = (
        "name",
        "brand",
        "category",
        "price",
        "sale_price",
        "condition",
        "is_sold",
        "thumbnail",
    )
    list_filter = ("category", "condition", "is_sold")
    search_fields = ("name", "brand", "description")
    fieldsets = (
        (
            "Identity",
            {
                "fields": (
                    "name",
                    "brand",
                    "category",
                    "description",
                    "image",
                    "is_sold",
                )
            },
        ),
        (
            "Inventory",
            {"fields": ("condition", "available_sizes")},
        ),
        (
            "Pricing",
            {
                "fields": (
                    "price",
                    "discount_percentage",
                    "discount_start",
                    "discount_end",
                )
            },
        ),
    )

    def thumbnail(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:50px;width:50px;object-fit:cover;border-radius:4px;"/>',
                obj.image.url,
            )
        return "—"

    thumbnail.short_description = "Preview"

    def sale_price(self, obj):
        price = obj.get_sale_price()
        return f"PKR {price}"

    sale_price.short_description = "Live Price"


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "discount_amount", "is_percentage", "active")
    list_filter = ("is_percentage", "active")
    search_fields = ("code",)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "size")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("customer_name", "email", "total_paid", "created_at")
    readonly_fields = ("card_last_4_digits", "total_paid", "created_at")
    search_fields = ("customer_name", "email", "address")
    inlines = [OrderItemInline]


@admin.register(OrderItem)
class OrderItemAdmin(admin.ModelAdmin):
    list_display = ("order", "product", "size")
    autocomplete_fields = ("order", "product")


@admin.register(CategoryDiscount)
class CategoryDiscountAdmin(admin.ModelAdmin):
    list_display = (
        "category",
        "discount_percentage",
        "discount_start",
        "discount_end",
    )
    list_filter = ("category",)
    search_fields = ("category",)


admin.site.site_header = "Refession Store Command Center"
admin.site.site_title = "Refession Store"
admin.site.index_title = "Executive Dashboard"
admin.site.index_template = "admin/dashboard.html"
