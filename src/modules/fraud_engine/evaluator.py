from typing import Optional, Sequence

from modules.fraud_engine.contracts import (
    FraudDecision,
    FraudRule,
    TransferFraudContext,
)
from modules.fraud_engine.rules import (
    SingleTransactionLimitRule,
    SlidingWindowVelocityRule,
)


class FraudRiskEvaluator:
    """
    Executes an ordered pipeline of FraudRules and aggregates the highest risk score.
    Fails fast on the first rejected rule.
    """

    def __init__(self, *, rules: Optional[Sequence[FraudRule]] = None) -> None:
        self._rules: tuple[FraudRule, ...] = (
            tuple(rules)
            if rules is not None
            else (
                SingleTransactionLimitRule(),
                SlidingWindowVelocityRule(),
            )
        )


    def evaluate_transfer(self, context: TransferFraudContext) -> FraudDecision:
        highest_score = 0

        for rule in self._rules:
            decision = rule.evaluate(context)
            highest_score = max(highest_score, decision.risk_score)
            if not decision.approved:
                return decision

        return FraudDecision(
            approved=True,
            risk_score=highest_score,
        )



