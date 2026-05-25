from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import TenantViewSet, DataBatchViewSet, NormalizedRecordViewSet, dashboard_stats

router = DefaultRouter()
router.register('tenants', TenantViewSet, basename='tenant')
router.register('batches', DataBatchViewSet, basename='batch')
router.register('records', NormalizedRecordViewSet, basename='record')

urlpatterns = [
    path('', include(router.urls)),
    path('dashboard/', dashboard_stats, name='dashboard-stats'),
]
