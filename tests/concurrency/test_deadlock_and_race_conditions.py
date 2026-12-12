from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import threading
import uuid
import pytest
from django.db import connections

from modules.identity.services.service import IdentityService
from modules.ledger.selectors.selector import (
    get_organization_trial_balance,
    get_wallet_by_id,
)
from modules.ledger.services.service import LedgerService
from modules.transfers.models import TransferRequest
from modules.transfers.services.service import TransferService
from shared_kernel.locks import DistributedLockConflictError
from tests.fakes.infrastructure import FakeFraudEvaluator



@pytest.mark.concurrency
@pytest.mark.django_db(transaction=True)
def test_simultaneous_bidirectional_transfers_never_deadlock() -> None:
    """
    Fires 10 concurrent bidirectional transfers (5 A->B and 5 B->A) behind a
    threading.Barrier to prove Deterministic UUID Lock Ordering eliminates AB-BA deadlocks.
    """
    onboarding = IdentityService.register_organization_and_owner(
        organization_name='Concurrency Bank',
        organization_slug=f'conc-{uuid.uuid4().hex[:8]}',
        email=f'conc-{uuid.uuid4().hex[:6]}@bank.io',
        full_name='Concurrency Owner',
        password='StrongPassword123!',
    )
    user = onboarding['user']
    org_id = user.organization_id

    wallet_a = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Wallet A',
        currency='USD',
    )
    wallet_b = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Wallet B',
        currency='USD',
    )

    LedgerService.fund_wallet(
        organization_id=org_id,
        wallet_id=wallet_a.id,
        amount='5000.0000',
        reference_code=f'FUND-A-{uuid.uuid4().hex[:8]}',
    )
    LedgerService.fund_wallet(
        organization_id=org_id,
        wallet_id=wallet_b.id,
        amount='5000.0000',
        reference_code=f'FUND-B-{uuid.uuid4().hex[:8]}',
    )

    thread_count = 10
    barrier = threading.Barrier(thread_count)
    fraud_fake = FakeFraudEvaluator(approved=True, risk_score=5)


    def run_transfer(index: int) -> str:
        try:
            barrier.wait(timeout=10)
            if index % 2 == 0:
                sender_id, receiver_id = wallet_a.id, wallet_b.id
            else:
                sender_id, receiver_id = wallet_b.id, wallet_a.id

            tx = TransferService.execute_transfer(
                organization_id=org_id,
                initiator_user_id=user.id,
                idempotency_key=f'conc-ab-ba-{index}-{uuid.uuid4()}',
                sender_wallet_id=sender_id,
                receiver_wallet_id=receiver_id,
                amount='100.0000',
                currency='USD',
                fraud_evaluator=fraud_fake,
            )
            return tx.status
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=thread_count) as executor:
        results = list(executor.map(run_transfer, range(thread_count)))

    assert results == ['SETTLED'] * thread_count

    a_final = get_wallet_by_id(wallet_id=wallet_a.id, organization_id=org_id)
    b_final = get_wallet_by_id(wallet_id=wallet_b.id, organization_id=org_id)
    assert a_final is not None and b_final is not None
    assert a_final.cached_balance == Decimal('5000.0000')
    assert b_final.cached_balance == Decimal('5000.0000')

    trial_balance = get_organization_trial_balance(organization_id=org_id, currency='USD')
    assert trial_balance['is_balanced'] is True



@pytest.mark.concurrency
@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_idempotency_key_charges_strictly_once() -> None:
    """
    Fires 6 concurrent threads with the exact same Idempotency-Key behind a Barrier.
    Redis Distributed Lock + DB unique key guarantees the sender is debited strictly once.
    """
    onboarding = IdentityService.register_organization_and_owner(
        organization_name='Idempotency Bank',
        organization_slug=f'idem-bank-{uuid.uuid4().hex[:8]}',
        email=f'idem-{uuid.uuid4().hex[:6]}@bank.io',
        full_name='Idem Owner',
        password='StrongPassword123!',
    )
    user = onboarding['user']
    org_id = user.organization_id

    sender = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Sender',
        currency='USD',
    )
    receiver = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Receiver',
        currency='USD',
    )
    LedgerService.fund_wallet(
        organization_id=org_id,
        wallet_id=sender.id,
        amount='1000.0000',
        reference_code=f'FUND-{uuid.uuid4().hex[:8]}',
    )

    shared_idempotency_key = f'race-idem-{uuid.uuid4()}'
    thread_count = 6
    barrier = threading.Barrier(thread_count)
    fraud_fake = FakeFraudEvaluator(approved=True, risk_score=5)


    def attempt_duplicate(_idx: int) -> str:
        try:
            barrier.wait(timeout=10)
            try:
                tx = TransferService.execute_transfer(
                    organization_id=org_id,
                    initiator_user_id=user.id,
                    idempotency_key=shared_idempotency_key,
                    sender_wallet_id=sender.id,
                    receiver_wallet_id=receiver.id,
                    amount='250.0000',
                    currency='USD',
                    fraud_evaluator=fraud_fake,
                )
                return f'SETTLED:{tx.id}'
            except DistributedLockConflictError:
                return 'LOCK_CONFLICT'
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=thread_count) as executor:
        outcomes = list(executor.map(attempt_duplicate, range(thread_count)))

    settled_ids = {o.split(':')[1] for o in outcomes if o.startswith('SETTLED:')}
    assert len(settled_ids) == 1
    assert TransferRequest.objects.filter(idempotency_key=shared_idempotency_key).count() == 1

    sender_final = get_wallet_by_id(wallet_id=sender.id, organization_id=org_id)
    receiver_final = get_wallet_by_id(wallet_id=receiver.id, organization_id=org_id)
    assert sender_final is not None and receiver_final is not None
    assert sender_final.cached_balance == Decimal('750.0000')
    assert receiver_final.cached_balance == Decimal('250.0000')


