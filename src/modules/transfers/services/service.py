from decimal import Decimal
import secrets
from typing import Any, Dict, Optional
from uuid import UUID
from django.db import transaction
from rest_framework.exceptions import NotFound, ValidationError

from modules.fraud_engine.contracts import (
    FraudEvaluatorProtocol,
    FraudRejectedError,
    FraudVelocityExceededError,
    TransferFraudContext,
)
from modules.fraud_engine.evaluator import FraudRiskEvaluator
from modules.ledger.selectors.selector import get_wallet_by_id
from modules.ledger.services.service import LedgerService, PostingLeg
from modules.transfers.models import TransferRequest
from modules.transfers.state_machine import (
    InvalidTransferStateTransitionError,
    TransferStateMachine,
    TransferStatus,
)
from shared_kernel.locks import redis_distributed_lock
from shared_kernel.money import Money, MoneyError
from shared_kernel.outbox.relay import OutboxService


class TransferService:
    """
    Application Service Layer orchestrating:
    1. Redis Distributed Idempotency Lock
    2. Real-Time Fraud & Sliding-Window Velocity Evaluation
    3. Deadlock-Free Double-Entry Ledger Posting
    4. Transactional Outbox Event Persistence
    """

    @staticmethod
    def _generate_reference_code() -> str:
        return f'TRX-{secrets.token_hex(6).upper()}'


    @staticmethod
    def _build_event_payload(transfer: TransferRequest) -> Dict[str, Any]:
        return {
            'transfer_id': str(transfer.id),
            'organization_id': str(transfer.organization_id),
            'initiator_user_id': str(transfer.initiator_user_id),
            'idempotency_key': transfer.idempotency_key,
            'journal_entry_id': str(transfer.journal_entry_id) if transfer.journal_entry_id else '',
            'reference_code': transfer.reference_code,
            'sender_wallet_id': str(transfer.sender_wallet_id),
            'sender_account_number': transfer.sender_account_number_snapshot,
            'receiver_wallet_id': str(transfer.receiver_wallet_id),
            'receiver_account_number': transfer.receiver_account_number_snapshot,
            'amount': f'{transfer.amount:.4f}',
            'currency': transfer.currency,
            'status': transfer.status,
            'failure_reason': transfer.failure_reason,
            'fraud_risk_score': transfer.fraud_risk_score,
            'description': transfer.description,
            'created_at': transfer.created_at.isoformat(),
        }



    @classmethod
    def execute_transfer(
        cls,
        *,
        organization_id: UUID,
        initiator_user_id: UUID,
        idempotency_key: str,
        sender_wallet_id: UUID,
        receiver_wallet_id: UUID,
        amount: Decimal | str,
        currency: str = 'USD',
        description: str = '',
        fraud_evaluator: Optional[FraudEvaluatorProtocol] = None,
    ) -> TransferRequest:
        cleaned_key = idempotency_key.strip()
        if not cleaned_key:
            raise ValidationError({'idempotency_key': 'Idempotency key cannot be blank.'})

        if sender_wallet_id == receiver_wallet_id:
            raise ValidationError(
                {'receiver_wallet_id': 'Sender and receiver wallets must be different.'}
            )

        try:
            transfer_money = Money(amount, currency)
        except MoneyError as exc:
            raise ValidationError({'amount': str(exc)}) from exc

        if not transfer_money.is_positive():
            raise ValidationError({'amount': 'Transfer amount must be greater than zero.'})

        evaluator = fraud_evaluator if fraud_evaluator is not None else FraudRiskEvaluator()

        with redis_distributed_lock(f'transfer:{organization_id}:{cleaned_key}', ttl_seconds=15):
            existing = TransferRequest.objects.filter(idempotency_key=cleaned_key).first()
            if existing is not None:
                if existing.organization_id != organization_id:
                    raise ValidationError({'idempotency_key': 'Idempotency key conflict.'})
                return existing

            sender_wallet = get_wallet_by_id(
                wallet_id=sender_wallet_id,
                organization_id=organization_id,
            )
            if sender_wallet is None:
                raise NotFound('Sender wallet account not found in your organization.')

            receiver_wallet = get_wallet_by_id(
                wallet_id=receiver_wallet_id,
                organization_id=organization_id,
            )
            if receiver_wallet is None:
                raise NotFound('Receiver wallet account not found in your organization.')

            if sender_wallet.currency != transfer_money.currency:
                raise ValidationError(
                    {
                        'currency': (
                            f'Sender wallet currency {sender_wallet.currency} '
                            f'does not match {transfer_money.currency}.'
                        )
                    }
                )
            if receiver_wallet.currency != transfer_money.currency:
                raise ValidationError(
                    {
                        'currency': (
                            f'Receiver wallet currency {receiver_wallet.currency} '
                            f'does not match {transfer_money.currency}.'
                        )
                    }
                )

            fraud_context = TransferFraudContext(
                organization_id=organization_id,
                initiator_user_id=initiator_user_id,
                sender_wallet_id=sender_wallet_id,
                receiver_wallet_id=receiver_wallet_id,
                money=transfer_money,
                idempotency_key=cleaned_key,
            )
            fraud_decision = evaluator.evaluate_transfer(fraud_context)
            reference_code = cls._generate_reference_code()

            if not fraud_decision.approved:
                with transaction.atomic():
                    TransferStateMachine.validate_transition(
                        from_status=TransferStatus.INITIATED,
                        to_status=TransferStatus.REJECTED,
                    )
                    rejected_transfer = TransferRequest.objects.create(
                        organization_id=organization_id,
                        initiator_user_id=initiator_user_id,
                        idempotency_key=cleaned_key,
                        reference_code=reference_code,
                        sender_wallet_id=sender_wallet.id,
                        receiver_wallet_id=receiver_wallet.id,
                        sender_account_number_snapshot=sender_wallet.account_number,
                        receiver_account_number_snapshot=receiver_wallet.account_number,
                        amount=transfer_money.amount,
                        currency=transfer_money.currency,
                        status=TransferStatus.REJECTED,
                        failure_reason=fraud_decision.rejection_reason[:255],
                        fraud_risk_score=fraud_decision.risk_score,
                        description=description.strip(),
                    )
                    OutboxService.enqueue_event(
                        aggregate_type='TRANSFER',
                        aggregate_id=rejected_transfer.id,
                        event_type='transfer.rejected',
                        payload=cls._build_event_payload(rejected_transfer),
                    )

                if fraud_decision.triggered_rule == 'SlidingWindowVelocityRule':
                    raise FraudVelocityExceededError(detail=fraud_decision.rejection_reason)
                raise FraudRejectedError(detail=fraud_decision.rejection_reason)

            with transaction.atomic():
                journal_entry = LedgerService.post_journal_entry(
                    organization_id=organization_id,
                    reference_code=reference_code,
                    entry_type='P2P_TRANSFER',
                    currency=transfer_money.currency,
                    description=description.strip() or f'Transfer {reference_code}',
                    postings=[
                        PostingLeg(
                            wallet_id=sender_wallet.id,
                            direction='DEBIT',
                            money=transfer_money,
                        ),
                        PostingLeg(
                            wallet_id=receiver_wallet.id,
                            direction='CREDIT',
                            money=transfer_money,
                        ),
                    ],
                )

                TransferStateMachine.validate_transition(
                    from_status=TransferStatus.INITIATED,
                    to_status=TransferStatus.SETTLED,
                )

                settled_transfer = TransferRequest.objects.create(
                    organization_id=organization_id,
                    initiator_user_id=initiator_user_id,
                    idempotency_key=cleaned_key,
                    reference_code=reference_code,
                    sender_wallet_id=sender_wallet.id,
                    receiver_wallet_id=receiver_wallet.id,
                    sender_account_number_snapshot=sender_wallet.account_number,
                    receiver_account_number_snapshot=receiver_wallet.account_number,
                    amount=transfer_money.amount,
                    currency=transfer_money.currency,
                    status=TransferStatus.SETTLED,
                    fraud_risk_score=fraud_decision.risk_score,
                    journal_entry_id=journal_entry.id,
                    description=description.strip(),
                )

                OutboxService.enqueue_event(
                    aggregate_type='TRANSFER',
                    aggregate_id=settled_transfer.id,
                    event_type='transfer.settled',
                    payload=cls._build_event_payload(settled_transfer),
                )

            return settled_transfer


    @classmethod
    def reverse_transfer(
        cls,
        *,
        organization_id: UUID,
        transfer_id: UUID,
        reason: str = 'Transfer reversed by authorized operator.',
    ) -> TransferRequest:
        with redis_distributed_lock(f'reverse:{transfer_id}', ttl_seconds=15):
            with transaction.atomic():
                transfer = (
                    TransferRequest.objects.select_for_update()
                    .filter(id=transfer_id, organization_id=organization_id)
                    .first()
                )
                if transfer is None:
                    raise NotFound('Transfer request not found.')

                try:
                    TransferStateMachine.validate_transition(
                        from_status=transfer.status,
                        to_status=TransferStatus.REVERSED,
                    )
                except InvalidTransferStateTransitionError as exc:
                    raise ValidationError({'status': str(exc)}) from exc

                reversal_money = Money(transfer.amount, transfer.currency)
                reversal_ref = f'REV-{transfer.reference_code}'

                reversal_entry = LedgerService.post_journal_entry(
                    organization_id=organization_id,
                    reference_code=reversal_ref,
                    entry_type='REVERSAL',
                    currency=transfer.currency,
                    description=f'Reversal of {transfer.reference_code}: {reason.strip()}',
                    postings=[
                        PostingLeg(
                            wallet_id=transfer.receiver_wallet_id,
                            direction='DEBIT',
                            money=reversal_money,
                        ),
                        PostingLeg(
                            wallet_id=transfer.sender_wallet_id,
                            direction='CREDIT',
                            money=reversal_money,
                        ),
                    ],
                )

                transfer.status = TransferStatus.REVERSED
                transfer.reversal_journal_entry_id = reversal_entry.id
                transfer.failure_reason = reason.strip()[:255]
                transfer.save(
                    update_fields=[
                        'status',
                        'reversal_journal_entry_id',
                        'failure_reason',
                        'updated_at',
                    ]
                )

                OutboxService.enqueue_event(
                    aggregate_type='TRANSFER',
                    aggregate_id=transfer.id,
                    event_type='transfer.reversed',
                    payload=cls._build_event_payload(transfer),
                )

                return transfer



