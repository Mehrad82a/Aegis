from typing import Optional
from uuid import UUID
from django.db.models import QuerySet

from modules.identity.models import AuditLog, Organization, User


def get_user_by_id(*, user_id: UUID) -> Optional[User]:
    return (
        User.objects.select_related('organization')
        .filter(id=user_id)
        .first()
    )


def get_user_by_email(*, email: str) -> Optional[User]:
    normalized_email = email.strip().lower()
    return (
        User.objects.select_related('organization')
        .filter(email=normalized_email)
        .first()
    )


def get_organization_by_slug(*, slug: str) -> Optional[Organization]:
    return Organization.objects.filter(slug=slug.strip().lower()).first()


def get_organization_users(*, organization_id: UUID) -> QuerySet[User]:
    return (
        User.objects.select_related('organization')
        .filter(organization_id=organization_id)
        .order_by('-created_at')
    )


def get_organization_audit_logs(*, organization_id: UUID) -> QuerySet[AuditLog]:
    return AuditLog.objects.filter(organization_id=organization_id).order_by('-created_at')

