from typing import Any, Dict, Optional, Protocol
from django.conf import settings
from elasticsearch import Elasticsearch



TRANSACTIONS_INDEX_MAPPING: Dict[str, Any] = {
    'settings': {
        'number_of_shards': 1,
        'number_of_replicas': 0,
    },
    'mappings': {
        'properties': {
            'transfer_id': {'type': 'keyword'},
            'organization_id': {'type': 'keyword'},
            'initiator_user_id': {'type': 'keyword'},
            'idempotency_key': {'type': 'keyword'},
            'journal_entry_id': {'type': 'keyword'},
            'reference_code': {
                'type': 'keyword',
                'fields': {
                    'text': {'type': 'text'},
                },
            },
            'sender_wallet_id': {'type': 'keyword'},
            'sender_account_number': {
                'type': 'keyword',
                'fields': {
                    'text': {'type': 'text'},
                },
            },
            'receiver_wallet_id': {'type': 'keyword'},
            'receiver_account_number': {
                'type': 'keyword',
                'fields': {
                    'text': {'type': 'text'},
                },
            },
            'amount': {
                'type': 'scaled_float',
                'scaling_factor': 10000,
            },
            'currency': {'type': 'keyword'},
            'status': {'type': 'keyword'},
            'failure_reason': {'type': 'text'},
            'fraud_risk_score': {'type': 'integer'},
            'description': {
                'type': 'text',
                'fields': {
                    'keyword': {'type': 'keyword', 'ignore_above': 256},
                },
            },
            'created_at': {'type': 'date'},
            'indexed_at': {'type': 'date'},
        }
    },
}


class ElasticsearchClientProtocol(Protocol):
    """Protocol abstracting Elasticsearch operations for clean testing with fakes."""

    @property
    def indices(self) -> Any:
        ...

    def index(self, *, index: str, id: str, document: Dict[str, Any]) -> Any:
        ...

    def search(self, *, index: str, body: Dict[str, Any]) -> Dict[str, Any]:
        ...



def get_elasticsearch_client() -> Elasticsearch:
    return Elasticsearch(
        hosts=[settings.ELASTICSEARCH_HOST],
        request_timeout=5,
    )



def ensure_transactions_index(
    client: Any,
    *,
    index_name: Optional[str] = None,
) -> str:
    resolved_index = index_name or settings.ELASTICSEARCH_TRANSACTIONS_INDEX
    if not client.indices.exists(index=resolved_index):
        client.indices.create(
            index=resolved_index,
            body=TRANSACTIONS_INDEX_MAPPING,
        )
    return resolved_index


