from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from modules.identity.views import (
    LoginAPIView,
    LogoutAPIView,
    MeAPIView,
    OrganizationAuditLogListAPIView,
    OrganizationMemberListCreateAPIView,
    RegisterTenantAPIView,
)

app_name = 'identity'

urlpatterns = [
    path('register/', RegisterTenantAPIView.as_view(), name='register'),
    path('login/', LoginAPIView.as_view(), name='login'),
    path('refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('logout/', LogoutAPIView.as_view(), name='logout'),
    path('me/', MeAPIView.as_view(), name='me'),
    path('members/', OrganizationMemberListCreateAPIView.as_view(), name='members'),
    path('audit-logs/', OrganizationAuditLogListAPIView.as_view(), name='audit-logs'),
]

