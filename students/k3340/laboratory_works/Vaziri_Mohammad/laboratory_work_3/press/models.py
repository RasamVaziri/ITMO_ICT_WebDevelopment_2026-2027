"""Модели данных «Распределение газет по почтовым отделениям» (ЛР3, вариант 6)."""
from decimal import Decimal
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models


class PrintingHouse(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Работает"
        CLOSED = "closed", "Закрыта"

    name = models.CharField("Название типографии", max_length=200)
    address = models.CharField("Адрес", max_length=255)
    phone = models.CharField("Телефон", max_length=20, blank=True)
    status = models.CharField(
        "Статус", max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    closed_at = models.DateField("Дата закрытия", null=True, blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Типография"
        verbose_name_plural = "Типографии"

    def clean(self):
        if self.status == self.Status.CLOSED and not self.closed_at:
            raise ValidationError({"closed_at": "Для закрытой типографии укажите дату закрытия."})
        if self.status == self.Status.ACTIVE and self.closed_at is not None:
            raise ValidationError({"closed_at": "У работающей типографии дата закрытия должна быть пустой."})

    def __str__(self):
        return f"{self.name} ({self.get_status_display()})"


class PostOffice(models.Model):
    number = models.PositiveIntegerField("Номер отделения", unique=True)
    address = models.CharField("Адрес", max_length=255)
    phone = models.CharField("Телефон", max_length=20, blank=True)

    class Meta:
        ordering = ["number"]
        verbose_name = "Почтовое отделение"
        verbose_name_plural = "Почтовые отделения"

    def __str__(self):
        return f"Почтовое отделение № {self.number} ({self.address})"


class User(AbstractUser):
    class Role(models.TextChoices):
        OPERATOR = "operator", "Оператор"
        EDITOR = "editor", "Редактор"
        PRINTING = "printing", "Сотрудник типографии"
        POSTAL = "postal", "Сотрудник почтового отделения"
        VIEWER = "viewer", "Читатель (просмотр)"

    patronymic = models.CharField("Отчество", max_length=150, blank=True)
    phone = models.CharField("Телефон", max_length=20, blank=True)
    role = models.CharField(
        "Роль", max_length=12, choices=Role.choices, default=Role.VIEWER
    )
    printing_house = models.ForeignKey(
        PrintingHouse,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staff",
        verbose_name="Типография (место работы)",
    )
    post_office = models.ForeignKey(
        PostOffice,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="staff",
        verbose_name="Почтовое отделение (место работы)",
    )

    class Meta:
        verbose_name = "Пользователь"
        verbose_name_plural = "Пользователи"

    def clean(self):
        super().clean()
        if self.role == self.Role.PRINTING and not self.printing_house_id:
            raise ValidationError({"printing_house": "Для сотрудника типографии укажите типографию."})
        if self.role == self.Role.POSTAL and not self.post_office_id:
            raise ValidationError({"post_office": "Для сотрудника почты укажите почтовое отделение."})


class Editor(models.Model):
    last_name = models.CharField("Фамилия", max_length=150)
    first_name = models.CharField("Имя", max_length=150)
    patronymic = models.CharField("Отчество", max_length=150, blank=True)
    phone = models.CharField("Телефон", max_length=20, blank=True)
    user = models.OneToOneField(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="editor_profile",
        verbose_name="Учётная запись",
    )

    class Meta:
        ordering = ["last_name", "first_name"]
        verbose_name = "Редактор"
        verbose_name_plural = "Редакторы"

    @property
    def full_name(self):
        return " ".join(p for p in [self.last_name, self.first_name, self.patronymic] if p)

    def __str__(self):
        return self.full_name


class Newspaper(models.Model):
    class Periodicity(models.TextChoices):
        DAILY = "daily", "Ежедневная"
        WEEKLY = "weekly", "Еженедельная"
        MONTHLY = "monthly", "Ежемесячная"

    title = models.CharField("Название газеты", max_length=200)
    index = models.CharField("Индекс издания", max_length=10, unique=True)
    price = models.DecimalField(
        "Текущая цена экземпляра",
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    periodicity = models.CharField(
        "Периодичность",
        max_length=10,
        choices=Periodicity.choices,
        default=Periodicity.WEEKLY,
    )
    editor = models.ForeignKey(
        Editor,
        on_delete=models.PROTECT,
        related_name="newspapers",
        verbose_name="Главный редактор",
    )

    class Meta:
        ordering = ["title"]
        verbose_name = "Газета"
        verbose_name_plural = "Газеты"

    def save(self, *args, **kwargs):
        old_index = None
        if self.pk:
            prev = Newspaper.objects.filter(pk=self.pk).values_list("index", flat=True).first()
            if prev and prev != self.index:
                old_index = prev
        super().save(*args, **kwargs)
        if old_index:
            IndexChange.objects.create(newspaper=self, old_index=old_index, new_index=self.index)

    def __str__(self):
        return f"{self.title} (индекс {self.index})"


class IndexChange(models.Model):
    newspaper = models.ForeignKey(
        Newspaper, on_delete=models.CASCADE, related_name="index_changes", verbose_name="Газета"
    )
    old_index = models.CharField("Старый индекс", max_length=10)
    new_index = models.CharField("Новый индекс", max_length=10)
    changed_at = models.DateTimeField("Дата изменения", auto_now_add=True)

    class Meta:
        ordering = ["-changed_at", "-id"]
        verbose_name = "Смена индекса"
        verbose_name_plural = "Журнал смены индексов"

    def __str__(self):
        return f"{self.newspaper.title}: {self.old_index} → {self.new_index}"


class Issue(models.Model):
    newspaper = models.ForeignKey(
        Newspaper, on_delete=models.PROTECT, related_name="issues", verbose_name="Газета"
    )
    number = models.PositiveIntegerField("Номер выпуска")
    release_date = models.DateField("Дата выхода")
    price = models.DecimalField(
        "Цена экземпляра выпуска",
        max_digits=8,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )

    class Meta:
        ordering = ["-release_date", "-number"]
        verbose_name = "Выпуск газеты"
        verbose_name_plural = "Выпуски газет"
        constraints = [
            models.UniqueConstraint(fields=["newspaper", "number"], name="unique_issue_number_per_newspaper")
        ]

    def __str__(self):
        return f"{self.newspaper.title} № {self.number} от {self.release_date}"


class Distribution(models.Model):
    newspaper = models.ForeignKey(
        Newspaper, on_delete=models.CASCADE, related_name="distributions", verbose_name="Газета"
    )
    printing_house = models.ForeignKey(
        PrintingHouse, on_delete=models.PROTECT, related_name="distributions", verbose_name="Типография"
    )
    post_office = models.ForeignKey(
        PostOffice, on_delete=models.PROTECT, related_name="distributions", verbose_name="Почтовое отделение"
    )
    quantity = models.PositiveIntegerField(
        "Количество экземпляров на выпуск", validators=[MinValueValidator(1)]
    )

    class Meta:
        ordering = ["newspaper", "printing_house", "post_office"]
        verbose_name = "Строка схемы распределения"
        verbose_name_plural = "Схема распределения"
        constraints = [
            models.UniqueConstraint(
                fields=["newspaper", "printing_house", "post_office"],
                name="unique_distribution_triple",
            )
        ]

    def clean(self):
        if self.printing_house_id and self.printing_house.status != PrintingHouse.Status.ACTIVE:
            raise ValidationError({"printing_house": "Нельзя назначить распределение в закрытую типографию."})

    def __str__(self):
        return f"{self.newspaper.title}: {self.printing_house.name} → ПО №{self.post_office.number} ({self.quantity} экз.)"


class Shipment(models.Model):
    class Status(models.TextChoices):
        PLANNED = "planned", "Запланирована"
        SHIPPED = "shipped", "Отгружена"
        RECEIVED = "received", "Получена"

    issue = models.ForeignKey(
        Issue, on_delete=models.CASCADE, related_name="shipments", verbose_name="Выпуск"
    )
    printing_house = models.ForeignKey(
        PrintingHouse, on_delete=models.PROTECT, related_name="shipments", verbose_name="Типография"
    )
    post_office = models.ForeignKey(
        PostOffice, on_delete=models.PROTECT, related_name="shipments", verbose_name="Почтовое отделение"
    )
    quantity = models.PositiveIntegerField("Количество экземпляров", validators=[MinValueValidator(1)])
    status = models.CharField(
        "Статус поставки", max_length=10, choices=Status.choices, default=Status.PLANNED
    )
    shipped_at = models.DateTimeField("Время отгрузки", null=True, blank=True)
    received_at = models.DateTimeField("Время получения", null=True, blank=True)

    class Meta:
        ordering = ["-issue__release_date", "printing_house", "post_office"]
        verbose_name = "Поставка выпуска"
        verbose_name_plural = "Поставки выпусков"
        constraints = [
            models.UniqueConstraint(
                fields=["issue", "printing_house", "post_office"],
                name="unique_shipment_triple",
            )
        ]

    def __str__(self):
        return f"{self.issue} · {self.printing_house.name} → ПО №{self.post_office.number} ({self.quantity} экз., {self.status})"
