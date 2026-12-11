from decimal import Decimal
import time
from typing import Any, Optional
from django.conf import settings
from django_redis import get_redis_connection

from modules.fraud_engine.contracts import FraudDecision, TransferFraudContext

# Atomic Redis Lua Script for Microsecond Sliding-Window Rate Limiting:
# 1. Prune timestamps older than window_start_us.
# 2. Count remaining transfers inside the active rolling window.
# 3. Reject if count >= max_transfers without polluting the sorted set.
# 4. Otherwise record the current transfer timestamp and refresh TTL.
_SLIDING_WINDOW_VELOCITY_LUA = """
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1])
local current_count = redis.call('ZCARD', KEYS[1])
if current_count >= tonumber(ARGV[2]) then
    return {0, current_count}
end
redis.call('ZADD', KEYS[1], tonumber(ARGV[3]), ARGV[4])
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[5]))
return {1, current_count + 1}
"""


class SingleTransactionLimitRule:
    """
    Blocks single transfers exceeding the configured maximum amount threshold
    and assigns a proportional baseline risk score (0-40).
    """

    name = 'SingleTransactionLimitRule'

    def __init__(self, *, max_amount: Optional[Decimal] = None) -> None:
        self._max_amount = (
            max_amount
            if max_amount is not None
            else settings.FRAUD_MAX_SINGLE_TRANSFER_AMOUNT
        )

    def evaluate(self, context: TransferFraudContext) -> FraudDecision:
        amount = context.money.amount
        if amount > self._max_amount:
            return FraudDecision(
                approved=False,
                risk_score=90,
                rejection_reason=(
                    f'Amount {context.money} exceeds single transfer limit '
                    f'of {self._max_amount:.4f} {context.money.currency}.'
                ),
                triggered_rule=self.name,
            )

        if self._max_amount > Decimal('0.0000'):
            ratio = float(amount / self._max_amount)
            proportional_score = min(40, max(5, int(ratio * 40)))
        else:
            proportional_score = 10

        return FraudDecision(
            approved=True,
            risk_score=proportional_score,
        )



class SlidingWindowVelocityRule:
    """
    Tracks per-user transfer frequency over a rolling time window using
    Redis Sorted Sets (ZREMRANGEBYSCORE + ZCARD + ZADD) with microsecond precision.
    """

    name = 'SlidingWindowVelocityRule'

    def __init__(
        self,
        *,
        window_seconds: Optional[int] = None,
        max_transfers: Optional[int] = None,
        redis_client: Optional[Any] = None,
    ) -> None:
        self._window_seconds = (
            window_seconds
            if window_seconds is not None
            else settings.FRAUD_VELOCITY_WINDOW_SECONDS
        )
        self._max_transfers = (
            max_transfers
            if max_transfers is not None
            else settings.FRAUD_VELOCITY_MAX_TRANSFERS_PER_WINDOW
        )
        self._redis_client = redis_client


    def _get_redis(self) -> Any:
        if self._redis_client is not None:
            return self._redis_client
        return get_redis_connection('default')


    def evaluate(self, context: TransferFraudContext) -> FraudDecision:
        redis_conn = self._get_redis()
        velocity_key = f'aegis:fraud:velocity:{context.initiator_user_id}'

        now_us = time.time_ns() // 1000
        window_start_us = now_us - (self._window_seconds * 1_000_000)
        member = f'{now_us}:{context.idempotency_key}'
        ttl_seconds = self._window_seconds + 5

        allowed, observed_count = redis_conn.eval(
            _SLIDING_WINDOW_VELOCITY_LUA,
            1,
            velocity_key,
            window_start_us,
            self._max_transfers,
            now_us,
            member,
            ttl_seconds,
        )

        if not int(allowed):
            return FraudDecision(
                approved=False,
                risk_score=95,
                rejection_reason=(
                    f'Velocity limit exceeded: {observed_count} transfers already '
                    f'attempted within {self._window_seconds}s rolling window '
                    f'(max={self._max_transfers}).'
                ),
                triggered_rule=self.name,
            )

        velocity_score = min(35, int(observed_count) * 5)
        return FraudDecision(
            approved=True,
            risk_score=velocity_score,
        )


