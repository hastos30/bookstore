from django.db import models
from django.utils.translation import gettext_lazy as _


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True, verbose_name=_("Назва категорії"))

    slug = models.SlugField(
        max_length=120, unique=True, allow_unicode=True, verbose_name=_("Slug")
    )

    class Meta:
        verbose_name = _("Категорія")
        verbose_name_plural = _("Категорії")
        ordering = ["name"]

    def __str__(self):
        return self.name


class Book(models.Model):
    title = models.CharField(max_length=255, verbose_name=_("Назва книги"))

    author = models.CharField(max_length=150, verbose_name=_("Автор"))

    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name=_("Ціна"))

    description = models.TextField(blank=True, verbose_name=_("Опис"))

    stock = models.PositiveIntegerField(default=0, verbose_name=_("Кількість на складі"))

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="books",
        verbose_name=_("Категорія"),
    )

    class Meta:
        verbose_name = _("Книга")
        verbose_name_plural = _("Книги")
        ordering = ["title"]

    def __str__(self):
        return self.title
