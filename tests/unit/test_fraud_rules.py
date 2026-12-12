from decimal import Decimal
import uuid
import pytest

from modules.fraud_engine.contracts import TransferFraudContext
from modules.fraud_engine.evaluator import FraudRiskEvaluator
from modules.fraud_engine.rules import (
    SingleTransactionLimitRule,
    SlidingWindowVelocityRule,
)
from shared_kernel.money import Money
from tests.fakes.infrastructure import FakeRedisSlidingWindow



def _build_context(
    *,
    amount: str = '100.00',
    user_id: uuid.UUID | None = None,
    idem_key: str | None = None,
) -> TransferFraudContext:
    return TransferFraudContext(
        organization_id=uuid.uuid4(),
        initiator_user_id=user_id or uuid.uuid4(),
        sender_wallet_id=uuid.uuid4(),
        receiver_wallet_id=uuid.uuid4(),
        money=Money(amount, 'USD'),
        idempotency_key=idem_key or f'idem-{uuid.uuid4()}',
    )



@pytest.mark.unit
def test_single_transaction_limit_rule_approves_and_rejects() -> None:
    rule = SingleTransactionLimitRule(max_amount=Decimal('1000.0000'))

    ok_decision = rule.evaluate(_build_context(amount='500.00'))
    assert ok_decision.approved is True
    assert 5 <= ok_decision.risk_score <= 40

    blocked_decision = rule.evaluate(_build_context(amount='1500.00'))
    assert blocked_decision.approved is False
    assert blocked_decision.risk_score == 90
    assert blocked_decision.triggered_rule == 'SingleTransactionLimitRule'



@pytest.mark.unit
def test_sliding_window_velocity_rule_blocks_after_max_transfers() -> None:
    fake_redis = FakeRedisSlidingWindow()
    rule = SlidingWindowVelocityRule(
        window_seconds=60,
        max_transfers=3,
        redis_client=fake_redis,
    )
    user_id = uuid.uuid4()

    for idx in range(3):
        decision = rule.evaluate(
            _build_context(user_id=user_id, idem_key=f'tx-{idx}')
        )
        assert decision.approved is True

    fourth_decision = rule.evaluate(
        _build_context(user_id=user_id, idem_key='tx-4')
    )
    assert fourth_decision.approved is False
    assert fourth_decision.risk_score == 95
    assert fourth_decision.triggered_rule == 'SlidingWindowVelocityRule'



@pytest.mark.unit
def test_fraud_risk_evaluator_fails_fast_without_consuming_velocity_quota() -> None:
    fake_redis = FakeRedisSlidingWindow()
    amount_rule = SingleTransactionLimitRule(max_amount=Decimal('500.0000'))
    velocity_rule = SlidingWindowVelocityRule(
        window_seconds=60,
        max_transfers=2,
        redis_client=fake_redis,
    )
    evaluator = FraudRiskEvaluator(rules=[amount_rule, velocity_rule])
    user_id = uuid.uuid4()

    # Oversized transfer fails on SingleTransactionLimitRule before hitting Redis
    rejected = evaluator.evaluate_transfer(
        _build_context(amount='999.00', user_id=user_id, idem_key='oversized')
    )
    assert rejected.approved is False
    assert rejected.triggered_rule == 'SingleTransactionLimitRule'
    assert fake_redis.sets == {}


