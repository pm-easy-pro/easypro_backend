from django.urls import path

from .views import (
    FilterOptionsView,
    LocationListView,
    PropertyDetailView,
    PropertyImageUploadView,
    PropertyListCreateView,
    PropertyManageDetailView,
    PropertyManageListCreateView,
    PropertyRenewView,
    PropertyVideoUploadView,
    PropertyViewersAnalyticsView,
    PropertyViewRecordView,
)

urlpatterns = [
    path("properties/", PropertyListCreateView.as_view(), name="property-list"),
    path(
        "properties/upload-images/",
        PropertyImageUploadView.as_view(),
        name="property-upload-images",
    ),
    path(
        "properties/upload-videos/",
        PropertyVideoUploadView.as_view(),
        name="property-upload-videos",
    ),
    path("properties/manage/", PropertyManageListCreateView.as_view(), name="property-manage-list"),
    path(
        "properties/manage/<int:pk>/viewers/",
        PropertyViewersAnalyticsView.as_view(),
        name="property-manage-viewers",
    ),
    path(
        "properties/manage/<int:pk>/renew/",
        PropertyRenewView.as_view(),
        name="property-manage-renew",
    ),
    path(
        "properties/manage/<int:pk>/",
        PropertyManageDetailView.as_view(),
        name="property-manage-detail",
    ),
    path(
        "properties/<int:pk>/view/",
        PropertyViewRecordView.as_view(),
        name="property-view-record",
    ),
    path("properties/<str:ref>/", PropertyDetailView.as_view(), name="property-detail"),
    path("locations/", LocationListView.as_view(), name="location-list"),
    path("filter-options/", FilterOptionsView.as_view(), name="filter-options"),
]
