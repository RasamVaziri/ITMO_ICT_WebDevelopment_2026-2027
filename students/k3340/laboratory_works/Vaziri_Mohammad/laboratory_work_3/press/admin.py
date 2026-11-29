from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import (
    Distribution, Editor, IndexChange, Issue,
    Newspaper, PostOffice, PrintingHouse, Shipment, User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Роль и место работы", {"fields": ("patronymic", "phone", "role", "printing_house", "post_office")}),
    )
    list_display = ("username", "email", "last_name", "first_name", "role", "printing_house", "post_office")
    list_filter = ("role", "is_staff")


@admin.register(Editor)
class EditorAdmin(admin.ModelAdmin):
    list_display = ("last_name", "first_name", "patronymic", "phone", "user")


@admin.register(Newspaper)
class NewspaperAdmin(admin.ModelAdmin):
    list_display = ("title", "index", "price", "periodicity", "editor")
    search_fields = ("title", "index")


@admin.register(IndexChange)
class IndexChangeAdmin(admin.ModelAdmin):
    list_display = ("newspaper", "old_index", "new_index", "changed_at")


@admin.register(Issue)
class IssueAdmin(admin.ModelAdmin):
    list_display = ("newspaper", "number", "release_date", "price")


@admin.register(PrintingHouse)
class PrintingHouseAdmin(admin.ModelAdmin):
    list_display = ("name", "address", "phone", "status", "closed_at")
    list_filter = ("status",)


@admin.register(PostOffice)
class PostOfficeAdmin(admin.ModelAdmin):
    list_display = ("number", "address", "phone")


@admin.register(Distribution)
class DistributionAdmin(admin.ModelAdmin):
    list_display = ("newspaper", "printing_house", "post_office", "quantity")


@admin.register(Shipment)
class ShipmentAdmin(admin.ModelAdmin):
    list_display = ("issue", "printing_house", "post_office", "quantity", "status", "shipped_at", "received_at")
    list_filter = ("status",)
