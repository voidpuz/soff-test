from django.contrib import admin

from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ["id", "title", "slug"]
    list_display_links = ["id", "title"]
    prepopulated_fields = {"slug": ("title",)}
