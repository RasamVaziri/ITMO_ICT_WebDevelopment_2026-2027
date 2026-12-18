from django.db import models
from djoser.serializers import UserCreateSerializer, UserSerializer
from rest_framework import serializers
from .models import (
    Distribution, Editor, IndexChange, Issue,
    Newspaper, PostOffice, PrintingHouse, Shipment, User,
)


class CustomUserCreateSerializer(UserCreateSerializer):
    class Meta(UserCreateSerializer.Meta):
        model = User
        fields = ("id", "username", "password", "email", "first_name", "last_name", "patronymic", "phone")


class CustomUserSerializer(UserSerializer):
    printing_house_name = serializers.CharField(source="printing_house.name", read_only=True)
    post_office_number = serializers.IntegerField(source="post_office.number", read_only=True)

    class Meta(UserSerializer.Meta):
        model = User
        fields = (
            "id", "username", "email", "first_name", "last_name", "patronymic",
            "phone", "role", "is_staff", "is_superuser",
            "printing_house", "printing_house_name",
            "post_office", "post_office_number",
        )
        read_only_fields = ("username", "role", "is_staff", "is_superuser", "printing_house", "post_office")

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.is_superuser or instance.is_staff:
            data["role"] = User.Role.OPERATOR
        return data


class EditorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    username = serializers.CharField(source="user.username", read_only=True, default=None)
    newspapers = serializers.SlugRelatedField(many=True, slug_field="title", read_only=True)

    def validate_user(self, value):
        if value and (value.role != User.Role.EDITOR or not value.is_active):
            raise serializers.ValidationError("Выберите активную учётную запись редактора.")
        return value

    class Meta:
        model = Editor
        fields = ("id", "last_name", "first_name", "patronymic", "full_name", "phone", "user", "username", "newspapers")


class IndexChangeSerializer(serializers.ModelSerializer):
    newspaper_title = serializers.CharField(source="newspaper.title", read_only=True)

    class Meta:
        model = IndexChange
        fields = ("id", "newspaper", "newspaper_title", "old_index", "new_index", "changed_at")


class NewspaperSerializer(serializers.ModelSerializer):
    editor_user_id = serializers.IntegerField(source="editor.user_id", read_only=True)
    editor_name = serializers.CharField(source="editor.full_name", read_only=True)
    total_circulation = serializers.SerializerMethodField()

    class Meta:
        model = Newspaper
        fields = (
            "id", "title", "index", "price", "periodicity",
            "editor", "editor_name", "editor_user_id", "total_circulation",
        )

    def get_total_circulation(self, obj) -> int:
        val = obj.distributions.filter(printing_house__status=PrintingHouse.Status.ACTIVE).aggregate(
            total=models.Sum("quantity")
        )["total"]
        return val or 0

    def validate(self, attrs):
        request = self.context.get("request")
        if request and request.user.role == User.Role.EDITOR and not (request.user.is_staff or request.user.is_superuser):
            allowed = {"price", "index"}
            disallowed = set(attrs.keys()) - allowed
            if disallowed:
                raise serializers.ValidationError(
                    "Редактор вправе изменять только цену и индекс своего издания."
                )
        return attrs


class IssueSerializer(serializers.ModelSerializer):
    newspaper_title = serializers.CharField(source="newspaper.title", read_only=True)
    shipments_count = serializers.IntegerField(source="shipments.count", read_only=True)

    class Meta:
        model = Issue
        fields = ("id", "newspaper", "newspaper_title", "number", "release_date", "price", "shipments_count")
        read_only_fields = ("number", "price", "shipments_count")


class PrintingHouseSerializer(serializers.ModelSerializer):
    active_circulation = serializers.SerializerMethodField()

    class Meta:
        model = PrintingHouse
        fields = ("id", "name", "address", "phone", "status", "closed_at", "active_circulation")
        read_only_fields = ("status", "closed_at", "active_circulation")

    def get_active_circulation(self, obj) -> int:
        return obj.distributions.aggregate(total=models.Sum("quantity"))["total"] or 0


class ClosePrintingHouseSerializer(serializers.Serializer):
    closed_at = serializers.DateField(required=False)
    targets = serializers.DictField(
        child=serializers.IntegerField(), required=False, default=dict
    )


    def validate_targets(self, value):
        if any(not key.isascii() or not key.isdecimal() or len(key) > 18 or key.startswith("0") for key in value):
            raise serializers.ValidationError("Ключ должен быть положительным ID газеты.")
        return {int(key): dest for key, dest in value.items()}


class PostOfficeSerializer(serializers.ModelSerializer):
    total_demand = serializers.SerializerMethodField()

    class Meta:
        model = PostOffice
        fields = ("id", "number", "address", "phone", "total_demand")

    def get_total_demand(self, obj) -> int:
        return obj.distributions.aggregate(total=models.Sum("quantity"))["total"] or 0


class DistributionSerializer(serializers.ModelSerializer):
    newspaper_title = serializers.CharField(source="newspaper.title", read_only=True)
    printing_house_name = serializers.CharField(source="printing_house.name", read_only=True)
    post_office_number = serializers.IntegerField(source="post_office.number", read_only=True)

    class Meta:
        model = Distribution
        fields = (
            "id", "newspaper", "newspaper_title",
            "printing_house", "printing_house_name",
            "post_office", "post_office_number",
            "quantity",
        )

    def validate_printing_house(self, value):
        if value.status != PrintingHouse.Status.ACTIVE:
            raise serializers.ValidationError("Распределение можно задавать только для действующей типографии.")
        return value


class ShipmentSerializer(serializers.ModelSerializer):
    newspaper_id = serializers.IntegerField(source="issue.newspaper_id", read_only=True)
    newspaper_title = serializers.CharField(source="issue.newspaper.title", read_only=True)
    issue_number = serializers.IntegerField(source="issue.number", read_only=True)
    release_date = serializers.DateField(source="issue.release_date", read_only=True)
    printing_house_name = serializers.CharField(source="printing_house.name", read_only=True)
    post_office_number = serializers.IntegerField(source="post_office.number", read_only=True)

    class Meta:
        model = Shipment
        fields = (
            "id", "issue", "newspaper_id", "newspaper_title", "issue_number", "release_date",
            "printing_house", "printing_house_name",
            "post_office", "post_office_number",
            "quantity", "status", "shipped_at", "received_at",
        )
