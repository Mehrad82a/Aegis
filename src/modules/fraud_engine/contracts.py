from dataclasses import dataclass
from typing import Protocol
from uuid import UUID
from rest_framework.exceptions import APIException

from shared_kernel.money import Money




class FraudRejectedError(APIException):
    status_code = 403
    default_detail = 'Transfer blocked by real-time fraud risk engine.'
    default_code = 'fraud_rejected'


class FraudVelocityExceededError(APIException):
    status_code = 429
    default_detail = 'Transfer velocity limit exceeded. Please wait before retrying.'
    default_code = 'fraud_velocity_exceeded'


@dataclass(frozen=True)
class TransferFraudContext:
    organization_id: UUID
    initiator_user_id: UUID
    sender_wallet_id: UUID
    receiver_wallet_id: UUID
    money: Money
    idempotency_key: str


@dataclass(frozen=True)
class FraudDecision:
    approved: bool
    risk_score: int
    rejection_reason: str = ''
    triggered_rule: str = ''


class FraudRule(Protocol):
    """Contract for pluggable real-time fraud evaluation rules."""

    name: str

    def evaluate(self, context: TransferFraudContext) -> FraudDecision:
        ...


class FraudEvaluatorProtocol(Protocol):
    """Contract for fraud risk evaluators injected into TransferService."""

    def evaluate_transfer(self, context: TransferFraudContext) -> FraudDecision:
        ...

