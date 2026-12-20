from django import template

register = template.Library()


@register.filter
def ctext(value, outline):
    """Обычный текст курса: экранирует всё и превращает {w:код} и {p:код} в ссылки."""
    return outline.text(value)


@register.filter
def cmarkdown(value, outline):
    """Текст курса в разметке Markdown."""
    return outline.markdown(value)


@register.filter
def status_class(status):
    return {"accepted": "ok", "submitted": "wait", "returned": "back", "needs_stand": "stand", "in_progress": "work"}.get(status, "none")


@register.filter
def has(collection, item):
    return item in collection


@register.filter
def pad2(number):
    return f"{int(number):02d}"


@register.filter
def ru_plural(number, forms):
    """Форма слова после числа: {{ n|ru_plural:"неделя,недели,недель" }}."""
    one, few, many = [item.strip() for item in forms.split(",")]
    number = abs(int(number))
    if number % 10 == 1 and number % 100 != 11:
        return one
    if number % 10 in (2, 3, 4) and number % 100 not in (12, 13, 14):
        return few
    return many
