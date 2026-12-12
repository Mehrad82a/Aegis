import pytest

from modules.transfers.state_machine import (
    InvalidTransferStateTransitionError,
    TransferStateMachine,
    TransferStatus,
)



@pytest.mark.unit
def test_transfer_state_machine_allows_valid_lifecycle_transitions() -> None:
    TransferStateMachine.validate_transition(
        from_status=TransferStatus.INITIATED,
        to_status=TransferStatus.SETTLED,
    )
    TransferStateMachine.validate_transition(
        from_status=TransferStatus.INITIATED,
        to_status=TransferStatus.REJECTED,
    )
    TransferStateMachine.validate_transition(
        from_status=TransferStatus.SETTLED,
        to_status=TransferStatus.REVERSED,
    )
    assert TransferStateMachine.can_reverse(current_status=TransferStatus.SETTLED) is True
    assert TransferStateMachine.can_reverse(current_status=TransferStatus.REJECTED) is False



@pytest.mark.unit
@pytest.mark.parametrize(
    ('from_status', 'to_status'),
    [
        (TransferStatus.REJECTED, TransferStatus.SETTLED),
        (TransferStatus.REJECTED, TransferStatus.REVERSED),
        (TransferStatus.REVERSED, TransferStatus.SETTLED),
        (TransferStatus.INITIATED, TransferStatus.REVERSED),
    ],
)
def test_transfer_state_machine_blocks_invalid_transitions(
    from_status: str,
    to_status: str,
) -> None:
    with pytest.raises(InvalidTransferStateTransitionError):
        TransferStateMachine.validate_transition(
            from_status=from_status,
            to_status=to_status,
        )


