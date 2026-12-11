from typing import Dict, Set



class InvalidTransferStateTransitionError(Exception):
    """Raised when an invalid state transition is attempted on a TransferRequest."""


class TransferStatus:
    INITIATED = 'INITIATED'
    SETTLED = 'SETTLED'
    REJECTED = 'REJECTED'
    REVERSED = 'REVERSED'

    CHOICES = [
        (INITIATED, 'Initiated'),
        (SETTLED, 'Settled'),
        (REJECTED, 'Rejected'),
        (REVERSED, 'Reversed'),
    ]



class TransferStateMachine:
    """
    Deterministic Finite State Machine (FSM) governing AEGIS transfer lifecycles.
    """

    ALLOWED_TRANSITIONS: Dict[str, Set[str]] = {
        TransferStatus.INITIATED: {
            TransferStatus.SETTLED,
            TransferStatus.REJECTED,
        },
        TransferStatus.SETTLED: {
            TransferStatus.REVERSED,
        },
        TransferStatus.REJECTED: set(),
        TransferStatus.REVERSED: set(),
    }

    REVERSIBLE_STATES: Set[str] = {
        TransferStatus.SETTLED,
    }


    @classmethod
    def can_transition(cls, *, from_status: str, to_status: str) -> bool:
        allowed = cls.ALLOWED_TRANSITIONS.get(from_status, set())
        return to_status in allowed


    @classmethod
    def validate_transition(cls, *, from_status: str, to_status: str) -> None:
        if from_status == to_status:
            return
        if not cls.can_transition(from_status=from_status, to_status=to_status):
            raise InvalidTransferStateTransitionError(
                f'Cannot transition transfer from <{from_status}> to <{to_status}>.'
            )


    @classmethod
    def can_reverse(cls, *, current_status: str) -> bool:
        return current_status in cls.REVERSIBLE_STATES


