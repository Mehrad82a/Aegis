from typing import Optional
from uuid import UUID
from django.db.models import QuerySet

from modules.transfers.models import TransferRequest


def get_organization_transfers(
    *,
    organization_id: UUID,
    status_filter: Optional[str] = None,
) -> QuerySet[TransferRequest]:
    queryset = TransferRequest.objects.filter(organization_id=organization_id)
    if status_filter:
        queryset = queryset.filter(status=status_filter.strip().upper())
    return queryset.order_by('-created_at')


def get_transfer_by_id(
    *,
    transfer_id: UUID,
    organization_id: Optional[UUID] = None,
) -> Optional[TransferRequest]:
    queryset = TransferRequest.objects.filter(id=transfer_id)
    if organization_id is not None:
        queryset = queryset.filter(organization_id=organization_id)
    return queryset.first()

