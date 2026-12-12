from typing import Optional
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from modules.identity.models import UserRole
from modules.identity.selectors.selector import (
    get_organization_audit_logs,
    get_organization_users,
    get_user_by_id,
)
from modules.identity.serializers import (
    AddMemberInputSerializer,
    AuditLogOutputSerializer,
    LoginInputSerializer,
    LogoutInputSerializer,
    RegisterTenantInputSerializer,
    UserOutputSerializer,
)
from modules.identity.services.service import IdentityService



def _get_client_ip(request: Request) -> Optional[str]:
    forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded_for:
        return forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


class RegisterTenantAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=RegisterTenantInputSerializer,
        responses={201: UserOutputSerializer},
        summary='Register a new multi-tenant organization and its owner account',
    )
    def post(self, request: Request) -> Response:
        serializer = RegisterTenantInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = IdentityService.register_organization_and_owner(
            ip_address=_get_client_ip(request),
            **serializer.validated_data,
        )

        return Response(
            {
                'user': UserOutputSerializer(result['user']).data,
                'tokens': result['tokens'],
            },
            status=status.HTTP_201_CREATED,
        )


class LoginAPIView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginInputSerializer,
        responses={200: UserOutputSerializer},
        summary='Authenticate user and issue JWT access & refresh tokens',
    )
    def post(self, request: Request) -> Response:
        serializer = LoginInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        result = IdentityService.login_user(
            ip_address=_get_client_ip(request),
            **serializer.validated_data,
        )

        return Response(
            {
                'user': UserOutputSerializer(result['user']).data,
                'tokens': result['tokens'],
            },
            status=status.HTTP_200_OK,
        )


class LogoutAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=LogoutInputSerializer,
        responses={200: None},
        summary='Blacklist the JWT refresh token and record logout audit event',
    )
    def post(self, request: Request) -> Response:
        serializer = LogoutInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        IdentityService.logout_user(
            user=request.user,
            refresh_token=serializer.validated_data['refresh'],
            ip_address=_get_client_ip(request),
        )

        return Response(
            {'detail': 'Successfully logged out.'},
            status=status.HTTP_200_OK,
        )


class MeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: UserOutputSerializer},
        summary='Retrieve current authenticated user and organization details',
    )
    def get(self, request: Request) -> Response:
        user = get_user_by_id(user_id=request.user.id)
        return Response(UserOutputSerializer(user).data, status=status.HTTP_200_OK)


class OrganizationMemberListCreateAPIView(generics.ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserOutputSerializer

    def get_queryset(self):
        return get_organization_users(organization_id=self.request.user.organization_id)

    @extend_schema(
        request=AddMemberInputSerializer,
        responses={201: UserOutputSerializer},
        summary='Add a new member to the authenticated user organization',
    )
    def create(self, request: Request, *args, **kwargs) -> Response:
        serializer = AddMemberInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        member = IdentityService.add_organization_member(
            actor=request.user,
            ip_address=_get_client_ip(request),
            **serializer.validated_data,
        )

        return Response(
            UserOutputSerializer(member).data,
            status=status.HTTP_201_CREATED,
        )


class OrganizationAuditLogListAPIView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = AuditLogOutputSerializer

    def get_queryset(self):
        if self.request.user.role not in (
            UserRole.OWNER,
            UserRole.ADMIN,
            UserRole.AUDITOR,
        ):
            raise PermissionDenied(
                'You do not have permission to inspect organization audit logs.'
            )
        return get_organization_audit_logs(
            organization_id=self.request.user.organization_id
        )


