from decimal import Decimal
import uuid
import pytest

from modules.identity.services.service import IdentityService
from modules.ledger.selectors.selector import (
    get_organization_trial_balance,
    get_wallet_by_id,
)
from modules.ledger.services.exceptions import (
    InsufficientFundsError,
    UnbalancedJournalEntryError,
)
from modules.ledger.services.service import LedgerService, PostingLeg
from modules.transfers.models import TransferRequest
from modules.transfers.services.service import TransferService
from shared_kernel.money import Money
from shared_kernel.outbox.models import OutboxEvent, OutboxEventStatus
from shared_kernel.outbox.relay import OutboxRelay
from tests.fakes.infrastructure import FakeEventProducer, FakeFraudEvaluator




@pytest.mark.integration
@pytest.mark.django_db
def test_double_entry_ledger_invariants_and_rollback() -> None:
    onboarding = IdentityService.register_organization_and_owner(
        organization_name='Acme FinTech',
        organization_slug=f'acme-{uuid.uuid4().hex[:8]}',
        email=f'owner-{uuid.uuid4().hex[:6]}@acme.io',
        full_name='Alice Owner',
        password='StrongPassword123!',
    )
    user = onboarding['user']
    org_id = user.organization_id

    alice_wallet = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Alice Primary USD',
        currency='USD',
    )
    bob_wallet = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='Bob Primary USD',
        currency='USD',
    )

    LedgerService.fund_wallet(
        organization_id=org_id,
        wallet_id=alice_wallet.id,
        amount='1000.0000',
        reference_code=f'FUND-{uuid.uuid4().hex[:8]}',
    )

    # Unbalanced journal entry must be rejected
    with pytest.raises(UnbalancedJournalEntryError):
        LedgerService.post_journal_entry(
            organization_id=org_id,
            reference_code=f'BAD-{uuid.uuid4().hex[:8]}',
            entry_type='P2P_TRANSFER',
            currency='USD',
            postings=[
                PostingLeg(
                    wallet_id=alice_wallet.id,
                    direction='DEBIT',
                    money=Money('100.00', 'USD'),
                ),
                PostingLeg(
                    wallet_id=bob_wallet.id,
                    direction='CREDIT',
                    money=Money('90.00', 'USD'),
                ),
            ],
        )

    # Execute valid P2P transfer with FakeFraudEvaluator
    transfer = TransferService.execute_transfer(
        organization_id=org_id,
        initiator_user_id=user.id,
        idempotency_key=f'idem-{uuid.uuid4()}',
        sender_wallet_id=alice_wallet.id,
        receiver_wallet_id=bob_wallet.id,
        amount='350.0000',
        currency='USD',
        fraud_evaluator=FakeFraudEvaluator(approved=True, risk_score=12),
    )

    alice_refreshed = get_wallet_by_id(wallet_id=alice_wallet.id, organization_id=org_id)
    bob_refreshed = get_wallet_by_id(wallet_id=bob_wallet.id, organization_id=org_id)
    assert alice_refreshed is not None and bob_refreshed is not None
    assert alice_refreshed.cached_balance == Decimal('650.0000')
    assert bob_refreshed.cached_balance == Decimal('350.0000')

    # Overdraft attempt must fail cleanly and leave zero extra outbox/transfer rows
    before_outbox_count = OutboxEvent.objects.filter(aggregate_id=str(transfer.id)).count()
    assert before_outbox_count == 1

    with pytest.raises(InsufficientFundsError):
        TransferService.execute_transfer(
            organization_id=org_id,
            initiator_user_id=user.id,
            idempotency_key=f'idem-overdraft-{uuid.uuid4()}',
            sender_wallet_id=alice_wallet.id,
            receiver_wallet_id=bob_wallet.id,
            amount='9999.0000',
            currency='USD',
            fraud_evaluator=FakeFraudEvaluator(approved=True, risk_score=10),
        )

    assert TransferRequest.objects.filter(organization_id=org_id).count() == 1

    trial_balance = get_organization_trial_balance(organization_id=org_id, currency='USD')
    assert trial_balance['is_balanced'] is True
    assert trial_balance['total_debits'] == '1350.0000'
    assert trial_balance['total_credits'] == '1350.0000'
    assert trial_balance['net_system_balance'] == '0.0000'




@pytest.mark.integration
@pytest.mark.django_db
def test_outbox_relay_publishes_and_handles_retry_exhaustion() -> None:
    onboarding = IdentityService.register_organization_and_owner(
        organization_name='Outbox Corp',
        organization_slug=f'outbox-{uuid.uuid4().hex[:8]}',
        email=f'outbox-{uuid.uuid4().hex[:6]}@corp.io',
        full_name='Relay Owner',
        password='StrongPassword123!',
    )
    user = onboarding['user']
    org_id = user.organization_id

    w1 = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='W1',
        currency='USD',
    )
    w2 = LedgerService.create_wallet_account(
        organization_id=org_id,
        owner_user_id=user.id,
        name='W2',
        currency='USD',
    )
    LedgerService.fund_wallet(
        organization_id=org_id,
        wallet_id=w1.id,
        amount='500.0000',
        reference_code=f'FUND-{uuid.uuid4().hex[:8]}',
    )

    transfer = TransferService.execute_transfer(
        organization_id=org_id,
        initiator_user_id=user.id,
        idempotency_key=f'idem-{uuid.uuid4()}',
        sender_wallet_id=w1.id,
        receiver_wallet_id=w2.id,
        amount='100.0000',
        currency='USD',
        fraud_evaluator=FakeFraudEvaluator(approved=True),
    )

    outbox_event = OutboxEvent.objects.get(aggregate_id=str(transfer.id))
    assert outbox_event.status == OutboxEventStatus.PENDING

    # First test failure retry exhaustion -> FAILED
    failing_producer = FakeEventProducer(should_fail=True)
    failing_relay = OutboxRelay(producer=failing_producer, max_retries=2)
    assert failing_relay.publish_pending_batch() == 0
    outbox_event.refresh_from_db()
    assert outbox_event.status == OutboxEventStatus.PENDING
    assert outbox_event.retry_count == 1

    assert failing_relay.publish_pending_batch() == 0
    outbox_event.refresh_from_db()
    assert outbox_event.status == OutboxEventStatus.FAILED
    assert outbox_event.retry_count == 2

    # Reset to PENDING and verify successful relay -> PROCESSED
    outbox_event.status = OutboxEventStatus.PENDING
    outbox_event.save(update_fields=['status'])

    ok_producer = FakeEventProducer(should_fail=False)
    ok_relay = OutboxRelay(producer=ok_producer)
    assert ok_relay.publish_pending_batch() == 1

    outbox_event.refresh_from_db()
    assert outbox_event.status == OutboxEventStatus.PROCESSED
    assert outbox_event.processed_at is not None
    assert len(ok_producer.published_events) == 1
    assert ok_producer.published_events[0]['event_type'] == 'transfer.settled'


