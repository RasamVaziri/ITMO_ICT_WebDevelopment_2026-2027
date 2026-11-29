from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views import (
    DistributionViewSet, EditorViewSet, IndexChangeViewSet, IssueViewSet,
    NewspaperViewSet, PostOfficeViewSet, PrintingHouseViewSet, ShipmentViewSet,
    query_destinations, query_post_offices_by_price, query_printing_addresses,
    query_small_deliveries, query_top_editor, report_printing_houses,
)

router = DefaultRouter()
router.register("editors", EditorViewSet, basename="editor")
router.register("newspapers", NewspaperViewSet, basename="newspaper")
router.register("index-changes", IndexChangeViewSet, basename="index-change")
router.register("issues", IssueViewSet, basename="issue")
router.register("printing-houses", PrintingHouseViewSet, basename="printing-house")
router.register("post-offices", PostOfficeViewSet, basename="post-office")
router.register("distribution", DistributionViewSet, basename="distribution")
router.register("shipments", ShipmentViewSet, basename="shipment")

urlpatterns = [
    path("", include(router.urls)),
    path("queries/printing-addresses/", query_printing_addresses, name="query-printing-addresses"),
    path("queries/top-editor/", query_top_editor, name="query-top-editor"),
    path("queries/post-offices-by-price/", query_post_offices_by_price, name="query-post-offices-by-price"),
    path("queries/small-deliveries/", query_small_deliveries, name="query-small-deliveries"),
    path("queries/destinations/", query_destinations, name="query-destinations"),
    path("reports/printing-houses/", report_printing_houses, name="report-printing-houses"),
]
