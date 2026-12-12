import uuid
import pytest
from django.conf import settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient



@pytest.mark.integration
@pytest.mark.django_db
def test_end_to_end_wallet_transfer_idempotency_velocity_and_reversal(
    api_client: APIClient,
) -> None:
    # 1. Register organization & owner
    reg_res = api_client.post(
        reverse('identity:register'),
        data={
            'organization_name': 'E2E Bank',
            'organization_slug': f'e2e-{uuid.uuid4().hex[:8]}',
            'email': f'ceo-{uuid.uuid4().hex[:6]}@e2ebank.io',
            'full_name': 'E2E CEO',
            'password': 'SecurePassword123!',
        },
        format='json',
    )
    assert reg_res.status_code == status.HTTP_201_CREATED
    access_token = reg_res.data['tokens']['access']
    api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')

    # 2. Create two USD wallets
    w1_res = api_client.post(
        reverse('ledger:wallet-list-create'),
        data={'name': 'Treasury Wallet', 'currency': 'USD'},
        format='json',
    )
    w2_res = api_client.post(
        reverse('ledger:wallet-list-create'),
        data={'name': 'Vendor Wallet', 'currency': 'USD'},
        format='json',
    )
    assert w1_res.status_code == status.HTTP_201_CREATED
    assert w2_res.status_code == status.HTTP_201_CREATED
    w1_id = w1_res.data['id']
    w2_id = w2_res.data['id']

    # 3. Fund sender wallet with $5,000
    fund_res = api_client.post(
        reverse('ledger:wallet-fund', kwargs={'wallet_id': w1_id}),
        data={'amount': '5000.0000', 'reference_code': f'DEP-{uuid.uuid4().hex[:8]}'},
        format='json',
    )
    assert fund_res.status_code == status.HTTP_201_CREATED

    # 4. Execute transfer with Idempotency-Key & verify idempotent retry
    idem_key = f'idem-e2e-{uuid.uuid4()}'
    tx_payload = {
        'sender_wallet_id': w1_id,
        'receiver_wallet_id': w2_id,
        'amount': '100.0000',
        'currency': 'USD',
        'description': 'Vendor invoice #1',
    }

    tx_res_1 = api_client.post(
        reverse('transfers:transfer-list-create'),
        data=tx_payload,
        format='json',
        HTTP_IDEMPOTENCY_KEY=idem_key,
    )
    assert tx_res_1.status_code == status.HTTP_201_CREATED
    assert tx_res_1.data['status'] == 'SETTLED'
    transfer_id = tx_res_1.data['id']

    tx_res_2 = api_client.post(
        reverse('transfers:transfer-list-create'),
        data=tx_payload,
        format='json',
        HTTP_IDEMPOTENCY_KEY=idem_key,
    )
    assert tx_res_2.status_code == status.HTTP_201_CREATED
    assert tx_res_2.data['id'] == transfer_id

    # 5. Reverse the settled transfer and verify balance restored
    rev_res = api_client.post(
        reverse('transfers:transfer-reverse', kwargs={'transfer_id': transfer_id}),
        data={'reason': 'Duplicate invoice'},
        format='json',
    )
    assert rev_res.status_code == status.HTTP_200_OK
    assert rev_res.data['status'] == 'REVERSED'

    bal_res = api_client.get(reverse('ledger:wallet-balance', kwargs={'wallet_id': w1_id}))
    assert bal_res.status_code == status.HTTP_200_OK
    assert bal_res.data['balance'] == '5000.0000'

    # 6. Trigger Redis Sliding-Window Velocity Limit (max transfers per window + 1)
    max_allowed = settings.FRAUD_VELOCITY_MAX_TRANSFERS_PER_WINDOW
    for idx in range(max_allowed - 1):
        res = api_client.post(
            reverse('transfers:transfer-list-create'),
            data={
                'idempotency_key': f'idem-burst-{idx}-{uuid.uuid4()}',
                'sender_wallet_id': w1_id,
                'receiver_wallet_id': w2_id,
                'amount': '10.0000',
                'currency': 'USD',
            },
            format='json',
        )
        assert res.status_code == status.HTTP_201_CREATED

    blocked_res = api_client.post(
        reverse('transfers:transfer-list-create'),
        data={
            'idempotency_key': f'idem-burst-blocked-{uuid.uuid4()}',
            'sender_wallet_id': w1_id,
            'receiver_wallet_id': w2_id,
            'amount': '10.0000',
            'currency': 'USD',
        },
        format='json',
    )
    assert blocked_res.status_code == status.HTTP_429_TOO_MANY_REQUESTS

    # 7. Verify organization trial balance remains strictly balanced
    tb_res = api_client.get(reverse('ledger:trial-balance') + '?currency=USD')
    assert tb_res.status_code == status.HTTP_200_OK
    assert tb_res.data['is_balanced'] is True


