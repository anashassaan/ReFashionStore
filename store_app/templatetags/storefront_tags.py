from django import template

from store_app.models import CategoryChoices, SizeChoices

register = template.Library()


@register.filter
def lookup(mapping, key):
    if not mapping:
        return key
    return mapping.get(key, key)


@register.filter
def size_label(code):
    return dict(SizeChoices.choices).get(code, code)


@register.filter
def category_label(code):
    return dict(CategoryChoices.choices).get(code, code)
