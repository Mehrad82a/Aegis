from collections.abc import Mapping
from typing import Any, Dict, List, Optional
from modules.fraud_engine.contracts import FraudDecision, TransferFraudContext
from shared_kernel.messaging.services.exceptions import ProducerPublishError



class FakeFraudEvaluator:
    """Test fake implementing FraudEvaluatorProtocol."""

    def __init__(
        self,
        *,
        approved: bool = True,
        risk_score: int = 10,
        rejection_reason: str = '',
        triggered_rule: str = '',
    ) -> None:
        self.approved = approved
        self.risk_score = risk_score
        self.rejection_reason = rejection_reason
        self.triggered_rule = triggered_rule
        self.evaluated_contexts: List[TransferFraudContext] = []


    def evaluate_transfer(self, context: TransferFraudContext) -> FraudDecision:
        self.evaluated_contexts.append(context)
        return FraudDecision(
            approved=self.approved,
            risk_score=self.risk_score,
            rejection_reason=self.rejection_reason,
            triggered_rule=self.triggered_rule,
        )



class FakeRedisSlidingWindow:
    """
    In-memory fake simulating the Redis Lua sliding-window sorted-set script
    for deterministic unit testing without a live Redis server.
    """

    def __init__(self) -> None:
        self.sets: Dict[str, List[tuple[int, str]]] = {}

    def eval(
        self,
        script: str,
        numkeys: int,
        key: str,
        window_start_us: int,
        max_transfers: int,
        now_us: int,
        member: str,
        ttl_seconds: int,
    ) -> List[int]:
        entries = self.sets.get(key, [])
        active_entries = [(score, val) for score, val in entries if score > int(window_start_us)]
        current_count = len(active_entries)

        if current_count >= int(max_transfers):
            self.sets[key] = active_entries
            return [0, current_count]

        active_entries.append((int(now_us), str(member)))
        self.sets[key] = active_entries
        return [1, current_count + 1]



class FakeElasticsearchIndices:
    def __init__(self, created_indices: Dict[str, Dict[str, Any]]) -> None:
        self._created_indices = created_indices


    def exists(self, *, index: str) -> bool:
        return index in self._created_indices


    def create(self, *, index: str, body: Dict[str, Any]) -> Dict[str, Any]:
        self._created_indices[index] = body
        return {'acknowledged': True, 'index': index}




class FakeElasticsearchClient:
    """
    In-memory Elasticsearch fake supporting index creation, idempotent document upsert,
    and organization-filtered search + aggregations.
    """

    def __init__(self) -> None:
        self.created_indices: Dict[str, Dict[str, Any]] = {}
        self.documents: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self.indices = FakeElasticsearchIndices(self.created_indices)
        self.raise_on_index: Optional[Exception] = None


    def index(self, *, index: str, id: str, document: Dict[str, Any]) -> Dict[str, Any]:
        if self.raise_on_index is not None:
            raise self.raise_on_index
        self.documents.setdefault(index, {})[id] = dict(document)
        return {'_index': index, '_id': id, 'result': 'created'}


    def search(self, *, index: str, body: Dict[str, Any]) -> Dict[str, Any]:
        docs = list(self.documents.get(index, {}).values())
        filters = body.get('query', {}).get('bool', {}).get('filter', [])

        for f_clause in filters:
            if 'term' in f_clause:
                for field, value in f_clause['term'].items():
                    docs = [d for d in docs if str(d.get(field)) == str(value)]

        total_volume = sum(float(d.get('amount', 0.0)) for d in docs)
        avg_amount = (total_volume / len(docs)) if docs else 0.0
        max_amount = max((float(d.get('amount', 0.0)) for d in docs), default=0.0)

        size = body.get('size', 20)
        offset = body.get('from', 0)
        sliced = docs[offset : offset + size] if size > 0 else []

        return {
            'took': 2,
            'hits': {
                'total': {'value': len(docs)},
                'hits': [{'_source': doc} for doc in sliced],
            },
            'aggregations': {
                'total_volume': {'value': total_volume},
                'average_amount': {'value': avg_amount},
                'max_amount': {'value': max_amount},
                'by_status': {'buckets': []},
                'by_currency': {'buckets': []},
                'high_risk_transactions': {
                    'doc_count': sum(1 for d in docs if int(d.get('fraud_risk_score', 0)) >= 70)
                },
            },
        }



class FakeEventProducer:
    """In-memory fake replacing EventProducer for OutboxRelay testing."""

    def __init__(self, *, should_fail: bool = False) -> None:
        self.should_fail = should_fail
        self.published_events: List[Dict[str, Any]] = []

    def publish(
        self,
        *,
        event_type: str,
        payload: Mapping[str, object],
        event_id: Optional[str] = None,
        source: str = 'aegis-monolith',
    ) -> str:
        if self.should_fail:
            raise ProducerPublishError('Simulated RabbitMQ broker unavailability.')

        resolved_id = event_id or 'fake-event-id'
        self.published_events.append(
            {
                'event_id': resolved_id,
                'event_type': event_type,
                'payload': dict(payload),
                'source': source,
            }
        )
        return resolved_id


