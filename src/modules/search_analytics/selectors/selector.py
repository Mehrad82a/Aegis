from decimal import Decimal
from typing import Any, Dict, List, Optional
from uuid import UUID
from django.conf import settings
from elastic_transport import (
    ApiError as ESApiError,
    ConnectionError as ESConnectionError,
    ConnectionTimeout as ESConnectionTimeout,
)
from rest_framework.exceptions import APIException

from modules.search_analytics.client import (
    ensure_transactions_index,
    get_elasticsearch_client,
)


class SearchServiceUnavailableError(APIException):
    status_code = 503
    default_detail = 'Elasticsearch analytics service is temporarily unavailable.'
    default_code = 'search_unavailable'


class TransactionSearchSelector:
    """
    Executes tenant-isolated full-text fuzzy searches, range filters,
    and bucket/metric aggregations against Elasticsearch.
    """

    def __init__(
        self,
        *,
        es_client: Optional[Any] = None,
        index_name: Optional[str] = None,
    ) -> None:
        self._client = es_client if es_client is not None else get_elasticsearch_client()
        self._index_name = index_name or settings.ELASTICSEARCH_TRANSACTIONS_INDEX


    @staticmethod
    def _build_bool_query(
        *,
        organization_id: UUID,
        query: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[str] = None,
        min_amount: Optional[Decimal] = None,
        max_amount: Optional[Decimal] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Dict[str, Any]:
        must_clauses: List[Dict[str, Any]] = []
        filter_clauses: List[Dict[str, Any]] = [
            {'term': {'organization_id': str(organization_id)}},
        ]

        if query and query.strip():
            must_clauses.append(
                {
                    'multi_match': {
                        'query': query.strip(),
                        'fields': [
                            'reference_code.text^3',
                            'description^2',
                            'sender_account_number.text',
                            'receiver_account_number.text',
                        ],
                        'fuzziness': 'AUTO',
                    }
                }
            )

        if currency:
            filter_clauses.append({'term': {'currency': currency.strip().upper()}})

        if status_filter:
            filter_clauses.append({'term': {'status': status_filter.strip().upper()}})

        if min_amount is not None or max_amount is not None:
            amount_range: Dict[str, Any] = {}
            if min_amount is not None:
                amount_range['gte'] = float(min_amount)
            if max_amount is not None:
                amount_range['lte'] = float(max_amount)
            filter_clauses.append({'range': {'amount': amount_range}})

        if date_from or date_to:
            date_range: Dict[str, Any] = {}
            if date_from:
                date_range['gte'] = date_from
            if date_to:
                date_range['lte'] = date_to
            filter_clauses.append({'range': {'created_at': date_range}})

        return {
            'bool': {
                'must': must_clauses,
                'filter': filter_clauses,
            }
        }


    @staticmethod
    def _build_aggregations() -> Dict[str, Any]:
        return {
            'total_volume': {'sum': {'field': 'amount'}},
            'average_amount': {'avg': {'field': 'amount'}},
            'max_amount': {'max': {'field': 'amount'}},
            'by_status': {
                'terms': {'field': 'status', 'size': 10},
                'aggs': {
                    'volume': {'sum': {'field': 'amount'}},
                },
            },
            'by_currency': {
                'terms': {'field': 'currency', 'size': 10},
                'aggs': {
                    'volume': {'sum': {'field': 'amount'}},
                },
            },
        }


    @staticmethod
    def _format_aggregations(raw_aggs: Dict[str, Any]) -> Dict[str, Any]:
        total_volume = raw_aggs.get('total_volume', {}).get('value') or 0.0
        average_amount = raw_aggs.get('average_amount', {}).get('value') or 0.0
        max_amount = raw_aggs.get('max_amount', {}).get('value') or 0.0

        by_status = [
            {
                'status': bucket['key'],
                'count': bucket['doc_count'],
                'volume': f"{bucket.get('volume', {}).get('value') or 0.0:.4f}",
            }
            for bucket in raw_aggs.get('by_status', {}).get('buckets', [])
        ]

        by_currency = [
            {
                'currency': bucket['key'],
                'count': bucket['doc_count'],
                'volume': f"{bucket.get('volume', {}).get('value') or 0.0:.4f}",
            }
            for bucket in raw_aggs.get('by_currency', {}).get('buckets', [])
        ]

        return {
            'total_volume': f'{total_volume:.4f}',
            'average_amount': f'{average_amount:.4f}',
            'max_amount': f'{max_amount:.4f}',
            'by_status': by_status,
            'by_currency': by_currency,
        }


    def search_transactions(
        self,
        *,
        organization_id: UUID,
        query: Optional[str] = None,
        currency: Optional[str] = None,
        status_filter: Optional[str] = None,
        min_amount: Optional[Decimal] = None,
        max_amount: Optional[Decimal] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
        page: int = 1,
        page_size: int = 20,
    ) -> Dict[str, Any]:
        offset = max(0, (page - 1) * page_size)

        search_body: Dict[str, Any] = {
            'from': offset,
            'size': page_size,
            'track_total_hits': True,
            'query': self._build_bool_query(
                organization_id=organization_id,
                query=query,
                currency=currency,
                status_filter=status_filter,
                min_amount=min_amount,
                max_amount=max_amount,
                date_from=date_from,
                date_to=date_to,
            ),
            'sort': [
                {'created_at': {'order': 'desc'}},
            ],
            'aggs': self._build_aggregations(),
        }

        try:
            ensure_transactions_index(self._client, index_name=self._index_name)
            response = self._client.search(index=self._index_name, body=search_body)

        except (ESConnectionError, ESConnectionTimeout, TimeoutError, ConnectionError) as exc:
            raise SearchServiceUnavailableError() from exc

        except ESApiError as exc:
            raise SearchServiceUnavailableError(
                f'Elasticsearch query error: {exc}'
            ) from exc

        hits_meta = response.get('hits', {})
        total_obj = hits_meta.get('total', 0)
        total_count = total_obj.get('value', 0) if isinstance(total_obj, dict) else int(total_obj)
        results = [hit['_source'] for hit in hits_meta.get('hits', [])]

        return {
            'total': total_count,
            'page': page,
            'page_size': page_size,
            'took_ms': response.get('took', 0),
            'results': results,
            'aggregations': self._format_aggregations(response.get('aggregations', {})),
        }


    def get_financial_summary(
        self,
        *,
        organization_id: UUID,
        currency: Optional[str] = None,
        date_from: Optional[str] = None,
        date_to: Optional[str] = None,
    ) -> Dict[str, Any]:
        summary_body: Dict[str, Any] = {
            'size': 0,
            'track_total_hits': True,
            'query': self._build_bool_query(
                organization_id=organization_id,
                currency=currency,
                date_from=date_from,
                date_to=date_to,
            ),
            'aggs': {
                **self._build_aggregations(),
                'high_risk_transactions': {
                    'filter': {'range': {'fraud_risk_score': {'gte': 70}}},
                },
            },
        }


        try:
            ensure_transactions_index(self._client, index_name=self._index_name)
            response = self._client.search(index=self._index_name, body=summary_body)

        except (ESConnectionError, ESConnectionTimeout, TimeoutError, ConnectionError) as exc:
            raise SearchServiceUnavailableError() from exc

        except ESApiError as exc:
            raise SearchServiceUnavailableError(
                f'Elasticsearch summary error: {exc}'
            ) from exc

        hits_meta = response.get('hits', {})
        total_obj = hits_meta.get('total', 0)
        total_count = total_obj.get('value', 0) if isinstance(total_obj, dict) else int(total_obj)
        raw_aggs = response.get('aggregations', {})

        return {
            'organization_id': str(organization_id),
            'total_transactions': total_count,
            'high_risk_count': raw_aggs.get('high_risk_transactions', {}).get('doc_count', 0),
            'took_ms': response.get('took', 0),
            **self._format_aggregations(raw_aggs),
        }

