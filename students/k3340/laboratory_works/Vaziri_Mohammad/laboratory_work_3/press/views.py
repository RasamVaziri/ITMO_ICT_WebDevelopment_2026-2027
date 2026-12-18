from decimal import Decimal, InvalidOperation
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Count, Max, Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_date
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import APIException, PermissionDenied, ValidationError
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


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT


def _is_positive_pk(raw: str) -> bool:
    return raw.isascii() and raw.isdecimal() and not raw.startswith("0") and len(raw) <= 18


class ProtectedDestroyMixin:
    protected_error_message = "Нельзя удалить запись, на которую ссылаются другие объекты системы."

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except ProtectedError:
            raise Conflict(self.protected_error_message)


class EditorViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Editor.objects.select_related("user").prefetch_related("newspapers")
    protected_error_message = "Нельзя удалить редактора, за которым закреплены газеты."

    @action(detail=False, methods=["get"])
    def accounts(self, request):
        if not is_operator(request.user):
            raise PermissionDenied("Учётные записи доступны только оператору.")
        rows = User.objects.filter(role=User.Role.EDITOR, is_active=True).order_by("username")
        return Response(list(rows.values("id", "username", "editor_profile__id")))
    serializer_class = EditorSerializer
    permission_classes = [OperatorOrReadOnly]


class NewspaperViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = Newspaper.objects.select_related("editor").all()
    serializer_class = NewspaperSerializer
    permission_classes = [NewspaperPermission]
    protected_error_message = "Нельзя удалить газету, у которой есть выпуски."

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
            "issues": IssueSerializer(newspaper.issues.order_by("-number"), many=True).data,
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
    http_method_names = ["get", "post", "head", "options"]

    @transaction.atomic
    def perform_create(self, serializer):
        # Блокировки берём в том же порядке, что и при закрытии типографии.
        list(PrintingHouse.objects.select_for_update().order_by("id").values_list("id", flat=True))
        newspaper = Newspaper.objects.select_for_update().get(pk=serializer.validated_data["newspaper"].pk)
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


class PrintingHouseViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = PrintingHouse.objects.all()
    serializer_class = PrintingHouseSerializer
    permission_classes = [OperatorOrReadOnly]
    protected_error_message = "Нельзя удалить типографию со связанными маршрутами, поставками или сотрудниками."

    @action(detail=True, methods=["post"], url_path="close")
    @transaction.atomic
    def close(self, request, pk=None):
        if not is_operator(request.user):
            raise PermissionDenied("Закрытие доступно только оператору.")
        options = ClosePrintingHouseSerializer(data=request.data)
        options.is_valid(raise_exception=True)
        date = options.validated_data.get("closed_at") or timezone.localdate()
        targets = options.validated_data["targets"]

        # Один порядок блокировок для двух одновременных закрытий.
        houses = list(PrintingHouse.objects.select_for_update().order_by("id"))
        source = self.get_object()
        if source.status == PrintingHouse.Status.CLOSED:
            raise ValidationError({"detail": "Типография уже закрыта."})
        active = {h.pk for h in houses if h.pk != source.pk and h.status == PrintingHouse.Status.ACTIVE}
        if not active:
            raise Conflict("Невозможно закрыть последнюю действующую типографию.")
        if not set(targets.values()) <= active:
            raise ValidationError({"targets": "Выберите другую действующую типографию."})

        routes = list(Distribution.objects.select_for_update().filter(printing_house=source).order_by("id"))
        # Учитываем и просроченные планы независимо от даты выпуска.
        pending = list(Shipment.objects.select_for_update(of=("self",)).select_related("issue")
                       .filter(printing_house=source, status=Shipment.Status.PLANNED).order_by("id"))
        papers = {row.newspaper_id for row in routes} | {row.issue.newspaper_id for row in pending}
        if not set(targets) <= papers:
            raise ValidationError({"targets": "Выбрана газета без заказов у этой типографии."})
        blocked = {paper: set() for paper in papers}
        pending_keys = {(row.issue_id, row.post_office_id) for row in pending}
        relevant = Shipment.objects.select_for_update(of=("self",)).select_related("issue").filter(
            issue_id__in={row.issue_id for row in pending}, printing_house_id__in=active
        ).order_by("id")
        for row in relevant:
            if row.status != Shipment.Status.PLANNED and (row.issue_id, row.post_office_id) in pending_keys:
                blocked[row.issue.newspaper_id].add(row.printing_house_id)

        loads = {pk: 0 for pk in active}
        existing = {}
        for row in Distribution.objects.filter(printing_house_id__in=active):
            loads[row.printing_house_id] += row.quantity
            key = (row.newspaper_id, row.printing_house_id)
            existing[key] = existing.get(key, 0) + row.quantity
        chosen = {}
        for paper in sorted(papers):
            candidates = active - blocked[paper]
            if paper in targets:
                candidates &= {targets[paper]}
            if not candidates:
                title = Newspaper.objects.get(id=paper).title
                raise Conflict(f"Перенос «{title}» невозможен. Поставка уже отгружена или получена. "
                               "Выберите другую типографию. Изменения отменены.")
            # Сначала используем наибольший тираж этой газеты, затем наименьшую загрузку.
            target = min(candidates, key=lambda pk: (-existing.get((paper, pk), 0), loads[pk], pk))
            chosen[paper] = target
            loads[target] += sum(r.quantity for r in routes if r.newspaper_id == paper)

        for row in routes:
            target = chosen[row.newspaper_id]
            dest = Distribution.objects.select_for_update().filter(
                newspaper_id=row.newspaper_id, printing_house_id=target, post_office_id=row.post_office_id
            ).first()
            if dest is None:
                row.printing_house_id = target
                row.save(update_fields=["printing_house"])
            else:
                dest.quantity += row.quantity
                dest.save(update_fields=["quantity"])
                row.delete()
        for row in pending:
            target = chosen[row.issue.newspaper_id]
            dest = Shipment.objects.select_for_update().order_by("id").filter(
                issue_id=row.issue_id, printing_house_id=target, post_office_id=row.post_office_id
            ).first()
            if dest is None:
                row.printing_house_id = target
                row.save(update_fields=["printing_house"])
            elif dest.status == Shipment.Status.PLANNED:
                dest.quantity += row.quantity
                dest.save(update_fields=["quantity"])
                row.delete()
            else:
                raise Conflict("Статус поставки изменился. Обновите данные и повторите попытку.")

        source.status = PrintingHouse.Status.CLOSED
        source.closed_at = date
        source.save(update_fields=["status", "closed_at"])
        return Response({"id": source.id, "name": source.name, "status": source.status,
                         "closed_at": date, "transferred_distribution_rows": len(routes),
                         "transferred_planned_shipments": len(pending), "targets": chosen})


class PostOfficeViewSet(ProtectedDestroyMixin, viewsets.ModelViewSet):
    queryset = PostOffice.objects.all()
    serializer_class = PostOfficeSerializer
    permission_classes = [OperatorOrReadOnly]
    protected_error_message = "Нельзя удалить почтовое отделение со связанными маршрутами, поставками или сотрудниками."


class DistributionViewSet(viewsets.ModelViewSet):
    queryset = Distribution.objects.select_related("newspaper", "printing_house", "post_office")
    serializer_class = DistributionSerializer
    permission_classes = [OperatorOrReadOnly]


    def _lock_houses(self):
        list(PrintingHouse.objects.select_for_update().order_by("id").values_list("id", flat=True))

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        self._lock_houses()
        return super().create(request, *args, **kwargs)

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        self._lock_houses()
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        self._lock_houses()
        return super().destroy(request, *args, **kwargs)


class ShipmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ShipmentSerializer
    permission_classes = [OperatorOrReadOnly]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Shipment.objects.none()
        qs = Shipment.objects.select_related("issue__newspaper", "printing_house", "post_office")
        if self.action in ("ship", "receive"):
            qs = qs.select_for_update(of=("self",))
        user = self.request.user
        if is_operator(user):
            return qs
        if user.role == User.Role.PRINTING and user.printing_house_id:
            return qs.filter(printing_house_id=user.printing_house_id)
        if user.role == User.Role.POSTAL and user.post_office_id:
            return qs.filter(post_office_id=user.post_office_id)
        raise PermissionDenied("Нет прав на просмотр журнала поставок.")

    @action(detail=True, methods=["post"], url_path="ship", permission_classes=[IsAuthenticated])
    @transaction.atomic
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
    @transaction.atomic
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
        .values("newspaper_id", "newspaper__title", "newspaper__index", "printing_house_id", "printing_house__name", "printing_house__address")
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

    is_pk = _is_positive_pk(ph_param)
    ph_filter = Q(printing_house_id=int(ph_param)) if is_pk else Q(printing_house__name__icontains=ph_param)
    if not is_pk and PrintingHouse.objects.filter(name__icontains=ph_param).count() > 1:
        raise ValidationError({"printing_house": "Найдено несколько типографий. Выберите одну по ID."})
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
        .order_by("-circulation", "newspaper__title", "newspaper_id")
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
        if not min_price.is_finite() or abs(min_price) > 99999999:
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValidationError({"price_gt": "Укажите корректное числовое значение цены price_gt."})

    rows = (
        Distribution.objects.filter(newspaper__price__gt=min_price)
        .values("post_office_id", "post_office__number", "post_office__address", "newspaper_id", "newspaper__title", "newspaper__price")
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
    if not raw.isascii() or not raw.isdigit() or len(raw) > 18 or int(raw) < 1:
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

    np_filter = Q(newspaper_id=int(np_param)) if _is_positive_pk(np_param) else Q(newspaper__title__icontains=np_param)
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
    dates = {}
    for field in ("date_from", "date_to"):
        value = request.query_params.get(field)
        if value:
            try:
                dates[field] = parse_date(value)
            except ValueError:
                dates[field] = None
            if dates[field] is None:
                raise ValidationError({field: "Укажите существующую дату в формате ГГГГ-ММ-ДД."})
    if len(dates) == 2 and dates["date_from"] > dates["date_to"]:
        raise ValidationError({"date_to": "Конец периода раньше начала."})

    qs = Shipment.objects.select_related("issue__newspaper", "post_office")
    if "date_from" in dates:
        qs = qs.filter(issue__release_date__gte=dates["date_from"])
    if "date_to" in dates:
        qs = qs.filter(issue__release_date__lte=dates["date_to"])

    def counts():
        return {"planned": 0, "shipped": 0, "received": 0, "dispatched": 0}

    city = dict(total_copies=0, **counts())
    titles = set()
    houses = {
        h.id: dict(printing_house_id=h.id, printing_house_name=h.name, address=h.address,
                   status=h.status, total_copies=0, by_newspaper={}, by_post_office={}, **counts())
        for h in PrintingHouse.objects.order_by("name", "id")
    }
    for row in qs.order_by("post_office__number", "issue__newspaper__title", "issue__newspaper_id"):
        paper = row.issue.newspaper
        office = row.post_office
        titles.add(paper.id)
        house = houses[row.printing_house_id]
        info = dict(newspaper_id=paper.id, newspaper_title=paper.title, index=paper.index, copies=0)
        title = house["by_newspaper"].setdefault(paper.id, dict(**info, **counts()))
        delivery = house["by_post_office"].setdefault(
            (office.id, paper.id),
            dict(post_office_number=office.number, post_office_address=office.address, **info, **counts())
        )
        for part in (city, house, title, delivery):
            part[row.status] += row.quantity
            part["total_copies" if "total_copies" in part else "copies"] += row.quantity
            part["dispatched"] = part["shipped"] + part["received"]
    for house in houses.values():
        house["distinct_newspapers_count"] = len(house["by_newspaper"])
        house["by_newspaper"] = sorted(house["by_newspaper"].values(), key=lambda x: (x["newspaper_title"], x["index"]))
        house["by_post_office"] = list(house["by_post_office"].values())
    city.update(printing_houses_count=len(houses), distinct_newspapers_count=len(titles))
    return Response({"date_from": dates.get("date_from"), "date_to": dates.get("date_to"),
                     "printing_houses": list(houses.values()), "city_totals": city})
