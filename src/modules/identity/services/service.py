from typing import Any, Dict, Optional
from uuid import UUID
from django.contrib.auth import authenticate
from django.db import transaction
from django.utils.text import slugify
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied, ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from modules.identity.models import (
    AuditLog,
    Organization,
    OrganizationTier,
    User,
    UserRole,
)
from modules.identity.selectors.selector import get_user_by_email


class IdentityService:
    """
    Application Service Layer for Multi-Tenant Organization onboarding,
    User management, JWT issuing/blacklisting, and Security Audit Logging.
    """

    @staticmethod
    def build_tokens_for_user(*, user: User) -> Dict[str, str]:
        refresh = RefreshToken.for_user(user)
        refresh['email'] = user.email
        refresh['role'] = user.role
        refresh['organization_id'] = str(user.organization_id)
        refresh['organization_tier'] = user.organization.tier

        return {
            'refresh': str(refresh),
            'access': str(refresh.access_token),
        }

    @staticmethod
    def record_audit_log(
        *,
        organization_id: UUID,
        actor_user_id: Optional[UUID],
        action: str,
        target_type: str,
        target_id: str,
        metadata: Optional[Dict[str, Any]] = None,
        ip_address: Optional[str] = None,
    ) -> AuditLog:
        return AuditLog.objects.create(
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            action=action.strip().upper(),
            target_type=target_type.strip().upper(),
            target_id=str(target_id),
            metadata=metadata or {},
            ip_address=ip_address,
        )

    @classmethod
    def register_organization_and_owner(
        cls,
        *,
        organization_name: str,
        organization_slug: str,
        email: str,
        full_name: str,
        password: str,
        tier: str = OrganizationTier.STANDARD,
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        cleaned_slug = slugify(organization_slug.strip().lower())
        if not cleaned_slug:
            raise ValidationError({'organization_slug': 'Organization slug must be valid.'})

        normalized_email = email.strip().lower()

        if Organization.objects.filter(slug=cleaned_slug).exists():
            raise ValidationError(
                {'organization_slug': f'Organization slug "{cleaned_slug}" is already taken.'}
            )

        if User.objects.filter(email=normalized_email).exists():
            raise ValidationError(
                {'email': f'A user with email "{normalized_email}" already exists.'}
            )

        with transaction.atomic():
            organization = Organization.objects.create(
                name=organization_name.strip(),
                slug=cleaned_slug,
                tier=tier,
            )

            user = User.objects.create_user(
                email=normalized_email,
                password=password,
                full_name=full_name.strip(),
                organization=organization,
                role=UserRole.OWNER,
            )

            cls.record_audit_log(
                organization_id=organization.id,
                actor_user_id=user.id,
                action='ORG_AND_OWNER_REGISTERED',
                target_type='ORGANIZATION',
                target_id=str(organization.id),
                metadata={'slug': organization.slug, 'tier': organization.tier},
                ip_address=ip_address,
            )

        tokens = cls.build_tokens_for_user(user=user)
        return {
            'user': user,
            'tokens': tokens,
        }

    @classmethod
    def add_organization_member(
        cls,
        *,
        actor: User,
        email: str,
        full_name: str,
        password: str,
        role: str = UserRole.MEMBER,
        ip_address: Optional[str] = None,
    ) -> User:
        if actor.role not in (UserRole.OWNER, UserRole.ADMIN):
            raise PermissionDenied('Only organization OWNER or ADMIN users can add members.')

        if role == UserRole.OWNER and actor.role != UserRole.OWNER:
            raise PermissionDenied('Only an organization OWNER can assign the OWNER role.')

        normalized_email = email.strip().lower()
        if User.objects.filter(email=normalized_email).exists():
            raise ValidationError(
                {'email': f'A user with email "{normalized_email}" already exists.'}
            )

        with transaction.atomic():
            member = User.objects.create_user(
                email=normalized_email,
                password=password,
                full_name=full_name.strip(),
                organization=actor.organization,
                role=role,
            )

            cls.record_audit_log(
                organization_id=actor.organization_id,
                actor_user_id=actor.id,
                action='MEMBER_ADDED',
                target_type='USER',
                target_id=str(member.id),
                metadata={'member_email': member.email, 'role': member.role},
                ip_address=ip_address,
            )

        return member

    @classmethod
    def login_user(
        cls,
        *,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
    ) -> Dict[str, Any]:
        normalized_email = email.strip().lower()
        user = authenticate(email=normalized_email, password=password)

        if user is None:
            existing_user = get_user_by_email(email=normalized_email)
            if existing_user is not None:
                cls.record_audit_log(
                    organization_id=existing_user.organization_id,
                    actor_user_id=existing_user.id,
                    action='USER_LOGIN_FAILED',
                    target_type='USER',
                    target_id=str(existing_user.id),
                    metadata={'reason': 'invalid_credentials'},
                    ip_address=ip_address,
                )
            raise AuthenticationFailed('Invalid email or password.')

        if not user.is_active:
            raise AuthenticationFailed('This user account is deactivated.')

        if not user.organization.is_active:
            raise AuthenticationFailed('Your organization workspace is currently suspended.')

        cls.record_audit_log(
            organization_id=user.organization_id,
            actor_user_id=user.id,
            action='USER_LOGIN_SUCCEEDED',
            target_type='USER',
            target_id=str(user.id),
            metadata={'role': user.role},
            ip_address=ip_address,
        )

        tokens = cls.build_tokens_for_user(user=user)
        return {
            'user': user,
            'tokens': tokens,
        }

    @classmethod
    def logout_user(
        cls,
        *,
        user: User,
        refresh_token: str,
        ip_address: Optional[str] = None,
    ) -> None:
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError as exc:
            raise ValidationError({'refresh': f'Invalid or expired refresh token: {exc}'}) from exc

        cls.record_audit_log(
            organization_id=user.organization_id,
            actor_user_id=user.id,
            action='USER_LOGOUT',
            target_type='USER',
            target_id=str(user.id),
            ip_address=ip_address,
        )


