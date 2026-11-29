from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    Distribution, Editor, IndexChange, Issue,
    Newspaper, PostOffice, PrintingHouse, Shipment, User,
)
from .permissions import IssuePermission, NewspaperPermission, OperatorOrReadOnly, is_operator
from .serializers import (
    ClosePrintingHouseSerializer, DistributionSerializer, EditorSerializer,
    IndexChangeSerializer, IssueSerializer, NewspaperSerializer,
    PostOfficeSerializer, PrintingHouseSerializer, ShipmentSerializer,
)


class EditorViewSet(viewsets.ModelViewSet):
    queryset = Editor.objects.all()
    serializer_class = EditorSerializer
    permission_classes = [OperatorOrReadOnly]


class NewspaperViewSet(viewsets.ModelViewSet):
    queryset = Newspaper.objects.select_related("editor").all()
    serializer_class = NewspaperSerializer
    permission_classes = [NewspaperPermission]

    @action(detail=True, methods=["get"], url_path="info")
    def info(self, request, pk=None):
        """Справка об индексе и цене указанной газеты + история смены индекса и последний выпуск."""
        newspaper = self.get_object()
        last_issue = newspaper.issues.order_by("-number").first()
        total_circ = (
            newspaper.distributions.filter(printing_house__status=PrintingHouse.Status.ACTIVE)
            .aggregate(total=Sum("quantity"))["total"]
            or 0
        )
        return Response({
            "id": newspaper.id,
            "title": newspaper.title,
            "index": newspaper.index,
            "current_price": str(newspaper.price),
            "periodicity": newspaper.periodicity,
            "periodicity_display": newspaper.get_periodicity_display(),
            "editor": EditorSerializer(newspaper.editor).data,
            "total_circulation": total_circ,
            "latest_issue": IssueSerializer(last_issue).data if last_issue else None,
            "index_history": IndexChangeSerializer(newspaper.index_changes.all(), many=True).data,
        })


class IndexChangeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = IndexChange.objects.select_related("newspaper").all()
    serializer_class = IndexChangeSerializer
    permission_classes = [IsAuthenticated]


class IssueViewSet(viewsets.ModelViewSet):
    queryset = Issue.objects.select_related("newspaper").all()
    serializer_class = IssueSerializer
    permission_classes = [IssuePermission]

    @transaction.atomic
    def perform_create(self, serializer):
        newspaper = serializer.validated_data["newspaper"]
        user = self.request.user
        if not is_operator(user):
            if user.role != User.Role.EDITOR or newspaper.editor.user_id != user.id:
                raise PermissionDenied("Редактор может выпускать номера только своих газет.")

        last_num = Issue.objects.filter(newspaper=newspaper).aggregate(m=Max("number"))["m"] or 0
        issue = serializer.save(number=last_num + 1, price=newspaper.price)

        dist_rows = Distribution.objects.filter(
            newspaper=newspaper, printing_house__status=PrintingHouse.Status.ACTIVE
        )
        Shipment.objects.bulk_create([
            Shipment(
                issue=issue,
                printing_house=d.printing_house,
                post_office=d.post_office,
                quantity=d.quantity,
                status=Shipment.Status.PLANNED,
            )
            for d in dist_rows
        ])


class PrintingHouseViewSet(viewsets.ModelViewSet):
    queryset = PrintingHouse.objects.all()
    serializer_class = PrintingHouseSerializer
    permission_classes = [OperatorOrReadOnly]

    @action(detail=True, methods=["post"], url_path="close")
    def close(self, request, pk=None):
        """Атомарное закрытие типографии с переносом схемы распределения и запланированных поставок."""
        if not is_operator(request.user):
            raise PermissionDenied("Закрывать типографии может только оператор.")

        ph = self.get_object()
        if ph.status == PrintingHouse.Status.CLOSED:
            return Response({"detail": "Типография уже закрыта."}, status=status.HTTP_400_BAD_REQUEST)

        inp = ClosePrintingHouseSerializer(data=request.data)
        inp.is_valid(raise_exception=True)
        closed_at = inp.validated_data.get("closed_at") or timezone.localdate()
        targets_map = {int(k): int(v) for k, v in inp.validated_data.get("targets", {}).items()}

        active_others = list(
            PrintingHouse.objects.filter(status=PrintingHouse.Status.ACTIVE).exclude(pk=ph.pk)
        )
        if not active_others:
            return Response(
                {"detail": "Невозможно закрыть единственную действующую типографию города."},
                status=status.HTTP_409_CONFLICT,
            )

        active_ids = {p.id for p in active_others}
        for target_id in targets_map.values():
            if target_id not in active_ids:
                return Response(
                    {"detail": f"Целевая типография {target_id} не является действующей."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        def pick_target(newspaper_id):
            if newspaper_id in targets_map:
                return targets_map[newspaper_id]
            # 1) Действующая типография, уже печатающая эту газету наибольшим тиражом
            existing = (
                Distribution.objects.filter(newspaper_id=newspaper_id, printing_house_id__in=active_ids)
                .values("printing_house_id")
                .annotate(circ=Sum("quantity"))
                .order_by("-circ", "printing_house_id")
                .first()
            )
            if existing:
                return existing["printing_house_id"]
            # 2) Наименее загруженная действующая типография
            loads = {
                pid: 0 for pid in active_ids
            }
            for row in (
                Distribution.objects.filter(printing_house_id__in=active_ids)
                .values("printing_house_id")
                .annotate(total=Sum("quantity"))
            ):
                loads[row["printing_house_id"]] = row["total"] or 0
            return min(loads.keys(), key=lambda pid: (loads[pid], pid))

        with transaction.atomic():
            transferred_dist = 0
            for d in list(Distribution.objects.select_for_update().filter(printing_house=ph)):
                target_ph_id = pick_target(d.newspaper_id)
                existing_row = Distribution.objects.filter(
                    newspaper_id=d.newspaper_id,
                    printing_house_id=target_ph_id,
                    post_office_id=d.post_office_id,
                ).first()
                if existing_row:
                    existing_row.quantity += d.quantity
                    existing_row.save(update_fields=["quantity"])
                else:
                    Distribution.objects.create(
                        newspaper_id=d.newspaper_id,
                        printing_house_id=target_ph_id,
                        post_office_id=d.post_office_id,
                        quantity=d.quantity,
                    )
                d.delete()
                transferred_dist += 1

            transferred_shipments = 0
            planned_qs = Shipment.objects.select_for_update().select_related("issue").filter(
                printing_house=ph,
                status=Shipment.Status.PLANNED,
                issue__release_date__gte=closed_at,
            )
            for sh in list(planned_qs):
                target_ph_id = pick_target(sh.issue.newspaper_id)
                existing_sh = Shipment.objects.filter(
                    issue=sh.issue,
                    printing_house_id=target_ph_id,
                    post_office=sh.post_office,
                ).first()
                if existing_sh:
                    existing_sh.quantity += sh.quantity
                    existing_sh.save(update_fields=["quantity"])
                    sh.delete()
                else:
                    sh.printing_house_id = target_ph_id
                    sh.save(update_fields=["printing_house"])
                transferred_shipments += 1

            ph.status = PrintingHouse.Status.CLOSED
            ph.closed_at = closed_at
            ph.save(update_fields=["status", "closed_at"])

        return Response({
            "id": ph.id,
            "name": ph.name,
            "status": ph.status,
            "closed_at": str(ph.closed_at),
            "transferred_distribution_rows": transferred_dist,
            "transferred_planned_shipments": transferred_shipments,
        })


class PostOfficeViewSet(viewsets.ModelViewSet):
    queryset = PostOffice.objects.all()
    serializer_class = PostOfficeSerializer
    permission_classes = [OperatorOrReadOnly]


class DistributionViewSet(viewsets.ModelViewSet):
    serializer_class = DistributionSerializer
    permission_classes = [OperatorOrReadOnly]

    def get_queryset(self):
        qs = Distribution.objects.select_related("newspaper", "printing_house", "post_office")
        user = self.request.user
        if user.role == User.Role.PRINTING and user.printing_house_id and not is_operator(user):
            return qs.filter(printing_house_id=user.printing_house_id)
        return qs


class ShipmentViewSet(viewsets.ModelViewSet):
    serializer_class = ShipmentSerializer
    permission_classes = [OperatorOrReadOnly]

    def get_queryset(self):
        qs = Shipment.objects.select_related("issue__newspaper", "printing_house", "post_office")
        user = self.request.user
        if is_operator(user):
            return qs
        if user.role == User.Role.PRINTING and user.printing_house_id:
            return qs.filter(printing_house_id=user.printing_house_id)
        if user.role == User.Role.POSTAL and user.post_office_id:
            return qs.filter(post_office_id=user.post_office_id)
        return qs

    @action(detail=True, methods=["post"], url_path="ship", permission_classes=[IsAuthenticated])
    def ship(self, request, pk=None):
        sh = self.get_object()
        user = request.user
        if not is_operator(user):
            if user.role != User.Role.PRINTING or user.printing_house_id != sh.printing_house_id:
                raise PermissionDenied("Отмечать отгрузку может только сотрудник данной типографии или оператор.")
        if sh.status != Shipment.Status.PLANNED:
            return Response(
                {"detail": f"Нельзя отгрузить поставку со статусом «{sh.get_status_display()}»."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        sh.status = Shipment.Status.SHIPPED
        sh.shipped_at = timezone.now()
        sh.save(update_fields=["status", "shipped_at"])
        return Response(ShipmentSerializer(sh).data)

    @action(detail=True, methods=["post"], url_path="receive", permission_classes=[IsAuthenticated])
    def receive(self, request, pk=None):
        sh = self.get_object()
        user = request.user
        if not is_operator(user):
            if user.role != User.Role.POSTAL or user.post_office_id != sh.post_office_id:
                raise PermissionDenied("Подтверждать получение может только сотрудник данного отделения или оператор.")
        if sh.status != Shipment.Status.SHIPPED:
            return Response(
                {"detail": f"Подтвердить получение можно только после отгрузки (текущий статус: {sh.get_status_display()})."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        sh.status = Shipment.Status.RECEIVED
        sh.received_at = timezone.now()
        sh.save(update_fields=["status", "received_at"])
        return Response(ShipmentSerializer(sh).data)


# ===================== АНАЛИТИЧЕСКИЕ ЗАПРОСЫ ВАРИАНТА 6 (1–5) И ОТЧЁТ =====================

@extend_schema(
    summary="Запрос 1: Адреса типографий, печатающих газету данного наименования",
    parameters=[OpenApiParameter("title", OpenApiTypes.STR, required=True, description="Название или фрагмент названия газеты")],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_printing_addresses(request):
    """Запрос 1: По каким адресам печатаются газеты данного наименования?"""
    title = (request.query_params.get("title") or "").strip()
    if not title:
        raise ValidationError({"title": "Укажите параметр title (название газеты)."})
    rows = (
        Distribution.objects.filter(
            newspaper__title__icontains=title,
            printing_house__status=PrintingHouse.Status.ACTIVE,
        )
        .values("newspaper_id", "newspaper__title", "printing_house_id", "printing_house__name", "printing_house__address")
        .annotate(circulation=Sum("quantity"))
        .order_by("newspaper__title", "printing_house__address")
    )
    return Response(list(rows))


@extend_schema(
    summary="Запрос 2: Фамилия редактора газеты с наибольшим тиражом в указанной типографии",
    parameters=[OpenApiParameter("printing_house", OpenApiTypes.STR, required=True, description="ID или название типографии")],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_top_editor(request):
    """Запрос 2: Фамилия редактора газеты, которая печатается в указанной типографии самым большим тиражом."""
    ph_param = (request.query_params.get("printing_house") or "").strip()
    if not ph_param:
        raise ValidationError({"printing_house": "Укажите ID или название типографии."})

    ph_filter = Q(printing_house_id=int(ph_param)) if ph_param.isdigit() else Q(printing_house__name__icontains=ph_param)
    top = (
        Distribution.objects.filter(ph_filter)
        .values(
            "printing_house_id",
            "printing_house__name",
            "newspaper_id",
            "newspaper__title",
            "newspaper__editor_id",
            "newspaper__editor__last_name",
            "newspaper__editor__first_name",
            "newspaper__editor__patronymic",
        )
        .annotate(circulation=Sum("quantity"))
        .order_by("-circulation", "newspaper__title")
        .first()
    )
    if not top:
        return Response({"detail": "В указанной типографии нет печатаемых газет."}, status=status.HTTP_404_NOT_FOUND)
    return Response({
        "printing_house_id": top["printing_house_id"],
        "printing_house_name": top["printing_house__name"],
        "newspaper_id": top["newspaper_id"],
        "newspaper_title": top["newspaper__title"],
        "circulation": top["circulation"],
        "editor_id": top["newspaper__editor_id"],
        "editor_last_name": top["newspaper__editor__last_name"],
        "editor_full_name": " ".join(
            p for p in [top["newspaper__editor__last_name"], top["newspaper__editor__first_name"], top["newspaper__editor__patronymic"]] if p
        ),
    })


@extend_schema(
    summary="Запрос 3: Почтовые отделения, куда поступает газета с ценой больше указанной",
    parameters=[OpenApiParameter("price_gt", OpenApiTypes.DECIMAL, required=True, description="Минимальный порог цены (₽)")],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_post_offices_by_price(request):
    """Запрос 3: На какие почтовые отделения (адреса) поступает газета с ценой больше указанной?"""
    raw = (request.query_params.get("price_gt") or "").strip()
    try:
        min_price = Decimal(raw)
    except (InvalidOperation, ValueError):
        raise ValidationError({"price_gt": "Укажите корректное числовое значение цены price_gt."})

    rows = (
        Distribution.objects.filter(newspaper__price__gt=min_price)
        .values("post_office_id", "post_office__number", "post_office__address", "newspaper__title", "newspaper__price")
        .annotate(total_quantity=Sum("quantity"))
        .order_by("post_office__number", "newspaper__title")
    )
    return Response(list(rows))


@extend_schema(
    summary="Запрос 4: Газеты и почтовые отделения с поставкой меньше заданного количества",
    parameters=[OpenApiParameter("less_than", OpenApiTypes.INT, required=True, description="Верхний порог количества экз.")],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_small_deliveries(request):
    """Запрос 4: Какие газеты и куда (номер почты) поступают в количестве меньше заданного?"""
    raw = (request.query_params.get("less_than") or "").strip()
    if not raw.isdigit():
        raise ValidationError({"less_than": "Укажите целое положительное число less_than."})
    threshold = int(raw)

    rows = (
        Distribution.objects.values(
            "newspaper_id", "newspaper__title", "post_office_id", "post_office__number", "post_office__address"
        )
        .annotate(total_quantity=Sum("quantity"))
        .filter(total_quantity__lt=threshold)
        .order_by("total_quantity", "post_office__number")
    )
    return Response(list(rows))


@extend_schema(
    summary="Запрос 5: Куда поступает данная газета, печатающаяся по данному адресу",
    parameters=[
        OpenApiParameter("newspaper", OpenApiTypes.STR, required=True, description="ID или название газеты"),
        OpenApiParameter("address", OpenApiTypes.STR, required=True, description="Адрес или фрагмент адреса типографии"),
    ],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def query_destinations(request):
    """Запрос 5: Куда поступает данная газета, печатающаяся по данному адресу?"""
    np_param = (request.query_params.get("newspaper") or "").strip()
    addr_param = (request.query_params.get("address") or "").strip()
    if not np_param or not addr_param:
        raise ValidationError({"detail": "Укажите параметры newspaper и address."})

    np_filter = Q(newspaper_id=int(np_param)) if np_param.isdigit() else Q(newspaper__title__icontains=np_param)
    rows = (
        Distribution.objects.filter(np_filter, printing_house__address__icontains=addr_param)
        .values(
            "newspaper__title",
            "printing_house__name",
            "printing_house__address",
            "post_office_id",
            "post_office__number",
            "post_office__address",
            "quantity",
        )
        .order_by("post_office__number")
    )
    return Response(list(rows))


@extend_schema(
    summary="Сводный отчёт о работе типографий с почтовыми отделениями за период",
    parameters=[
        OpenApiParameter("date_from", OpenApiTypes.DATE, required=False, description="Начало периода (YYYY-MM-DD)"),
        OpenApiParameter("date_to", OpenApiTypes.DATE, required=False, description="Конец периода (YYYY-MM-DD)"),
    ],
    responses={200: OpenApiTypes.OBJECT},
)
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def report_printing_houses(request):
    """Сводный отчёт о работе типографий с почтовыми отделениями города за выбранный период."""
    df_str = request.query_params.get("date_from")
    dt_str = request.query_params.get("date_to")
    qs = Shipment.objects.select_related("issue__newspaper", "printing_house", "post_office")

    if df_str:
        d_from = parse_date(df_str)
        if not d_from:
            raise ValidationError({"date_from": "Формат даты YYYY-MM-DD."})
        qs = qs.filter(issue__release_date__gte=d_from)
    if dt_str:
        d_to = parse_date(dt_str)
        if not d_to:
            raise ValidationError({"date_to": "Формат даты YYYY-MM-DD."})
        qs = qs.filter(issue__release_date__lte=d_to)

    by_ph = {}
    city_total_copies = 0
    city_newspapers = set()

    for sh in qs:
        ph = sh.printing_house
        np_obj = sh.issue.newspaper
        po = sh.post_office
        city_total_copies += sh.quantity
        city_newspapers.add(np_obj.id)

        entry = by_ph.setdefault(ph.id, {
            "printing_house_id": ph.id,
            "printing_house_name": ph.name,
            "address": ph.address,
            "status": ph.status,
            "total_copies": 0,
            "_np_totals": {},
            "_po_np": {},
        })
        entry["total_copies"] += sh.quantity
        entry["_np_totals"][np_obj.title] = entry["_np_totals"].get(np_obj.title, 0) + sh.quantity
        po_key = (po.number, po.address, np_obj.title)
        entry["_po_np"][po_key] = entry["_po_np"].get(po_key, 0) + sh.quantity

    report_items = []
    for ph_id, data in sorted(by_ph.items(), key=lambda x: x[1]["printing_house_name"]):
        report_items.append({
            "printing_house_id": data["printing_house_id"],
            "printing_house_name": data["printing_house_name"],
            "address": data["address"],
            "status": data["status"],
            "distinct_newspapers_count": len(data["_np_totals"]),
            "total_copies": data["total_copies"],
            "by_newspaper": [
                {"newspaper_title": k, "copies": v}
                for k, v in sorted(data["_np_totals"].items())
            ],
            "by_post_office": [
                {
                    "post_office_number": po_num,
                    "post_office_address": po_addr,
                    "newspaper_title": np_title,
                    "copies": copies,
                }
                for (po_num, po_addr, np_title), copies in sorted(data["_po_np"].items())
            ],
        })

    return Response({
        "date_from": df_str,
        "date_to": dt_str,
        "printing_houses": report_items,
        "city_totals": {
            "printing_houses_count": len(report_items),
            "distinct_newspapers_count": len(city_newspapers),
            "total_copies": city_total_copies,
        },
    })
