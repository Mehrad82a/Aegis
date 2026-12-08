from django.contrib import admin
from django.http import JsonResponse, HttpRequest
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView


def health_check_view(request: HttpRequest) -> JsonResponse:
    return JsonResponse(
        {
            'service': 'aegis-core-monolith',
            'status': 'healthy',
            'version': '1.0.0',
        },
        status=200,
    )


urlpatterns = [
    path('admin/', admin.site.urls),
    path('health/', health_check_view, name='health-check'),
    path('', include('django_prometheus.urls')),
    # OpenAPI 3.0 Schema & Swagger UI
    path('api/schema/', SpectacularAPIView.as_view(), name='api-schema'),
    path(
        'api/docs/',
        SpectacularSwaggerView.as_view(url_name='api-schema'),
        name='api-docs',
    ),
    # Domain Module APIs (will be uncommented/registered as each module is implemented)
    path('api/v1/identity/', include('modules.identity.urls')),
    path('api/v1/ledger/', include('modules.ledger.urls')),
    path('api/v1/transfers/', include('modules.transfers.urls')),
    path('api/v1/analytics/', include('modules.search_analytics.urls')),
]


