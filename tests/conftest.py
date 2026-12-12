from collections.abc import Callable
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, Dict
import uuid
import pytest

if TYPE_CHECKING:
    from rest_framework.test import APIClient


@pytest.fixture
def api_client() -> 'APIClient':
    from rest_framework.test import APIClient

    return APIClient()


@pytest.fixture
def transfer_envelope_factory() -> Callable[..., Dict[str, Any]]:
    """
    Factory for valid AEGIS transfer domain event envelopes.
    """

    def build_envelope(
        *,
        event_id: str | None = None,
        event_type: str = 'transfer.settled',
        transfer_id: str | None = None,
        organization_id: str | None = None,
        initiator_user_id: str | None = None,
        reference_code: str = 'TRX-TEST-001',
        amount: str = '250.0000',
        currency: str = 'USD',
        status: str = 'SETTLED',
        **payload_overrides: Any,
    ) -> Dict[str, Any]:
        resolved_event_id = event_id or str(uuid.uuid4())
        resolved_transfer_id = transfer_id or str(uuid.uuid4())
        resolved_org_id = organization_id or str(uuid.uuid4())
        resolved_user_id = initiator_user_id or str(uuid.uuid4())

        payload: Dict[str, Any] = {
            'transfer_id': resolved_transfer_id,
            'organization_id': resolved_org_id,
            'initiator_user_id': resolved_user_id,
            'idempotency_key': f'idem-{resolved_transfer_id}',
            'journal_entry_id': str(uuid.uuid4()),
            'reference_code': reference_code,
            'sender_wallet_id': str(uuid.uuid4()),
            'sender_account_number': 'AEG-USD-100001',
            'receiver_wallet_id': str(uuid.uuid4()),
            'receiver_account_number': 'AEG-USD-100002',
            'amount': amount,
            'currency': currency,
            'status': status,
            'failure_reason': '',
            'fraud_risk_score': 10,
            'description': 'Test transfer settlement',
            'created_at': datetime.now(timezone.utc).isoformat(),
            **payload_overrides,
        }

        return {
            'event_id': resolved_event_id,
            'event_type': event_type,
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'source': 'aegis-outbox-relay',
            'version': '1.0',
            'payload': payload,
        }

    return build_envelope


