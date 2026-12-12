import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
import pytest

from modules.search_analytics.handler import SearchEventHandler
from modules.search_analytics.indexer import TransactionIndexer
from shared_kernel.messaging.services.consumer import EventConsumer
from shared_kernel.messaging.services.exceptions import (
    PermanentProcessingError,
    TransientProcessingError,
)
from tests.fakes.infrastructure import FakeElasticsearchClient




class _InMemoryCacheFake:
    def __init__(self) -> None:
        self.store: dict[str, object] = {}

    def get(self, key: str) -> object:
        return self.store.get(key)

    def set(self, key: str, value: object, timeout: int = 0) -> None:
        self.store[key] = value



@pytest.fixture
def consumer_deps() -> tuple[EventConsumer, MagicMock, MagicMock, MagicMock, MagicMock]:
    config = SimpleNamespace(
        event_queue='aegis.search.indexer.queue',
        prefetch_count=1,
    )
    channel = MagicMock()
    channel.is_open = True
    channel.is_consuming = True

    rabbitmq = MagicMock()
    rabbitmq.connect.return_value = channel
    topology = MagicMock()
    handler = MagicMock()

    consumer = EventConsumer(
        handler=handler,
        rabbitmq=rabbitmq,
        topology=topology,
        config=config,
    )
    return consumer, channel, rabbitmq, topology, handler



@pytest.mark.unit
def test_consumer_acks_successful_event(consumer_deps, transfer_envelope_factory) -> None:
    consumer, channel, _, _, handler = consumer_deps
    envelope = transfer_envelope_factory()
    handler.process.return_value = {'status': 'SETTLED'}

    consumer._callback(
        channel,
        SimpleNamespace(delivery_tag=1, redelivered=False),
        SimpleNamespace(message_id='m1'),
        json.dumps(envelope).encode('utf-8'),
    )

    handler.process.assert_called_once_with(envelope)
    channel.basic_ack.assert_called_once_with(delivery_tag=1)
    channel.basic_nack.assert_not_called()
    channel.basic_reject.assert_not_called()



@pytest.mark.unit
def test_consumer_nacks_first_transient_failure_and_rejects_redelivery(
    consumer_deps,
    transfer_envelope_factory,
) -> None:
    consumer, channel, _, _, handler = consumer_deps
    handler.process.side_effect = TransientProcessingError('ES timeout')
    body = json.dumps(transfer_envelope_factory()).encode('utf-8')

    # First delivery -> NACK with requeue=True
    consumer._callback(
        channel,
        SimpleNamespace(delivery_tag=1, redelivered=False),
        SimpleNamespace(message_id='m1'),
        body,
    )
    channel.basic_nack.assert_called_once_with(delivery_tag=1, requeue=True)
    channel.basic_reject.assert_not_called()

    channel.reset_mock()

    # Second delivery (redelivered=True) -> REJECT to DLQ
    consumer._callback(
        channel,
        SimpleNamespace(delivery_tag=2, redelivered=True),
        SimpleNamespace(message_id='m1'),
        body,
    )
    channel.basic_reject.assert_called_once_with(delivery_tag=2, requeue=False)
    channel.basic_nack.assert_not_called()



@pytest.mark.unit
def test_consumer_rejects_permanent_error_and_invalid_json(
    consumer_deps,
    transfer_envelope_factory,
) -> None:
    consumer, channel, _, _, handler = consumer_deps

    # Malformed JSON
    consumer._callback(
        channel,
        SimpleNamespace(delivery_tag=1, redelivered=False),
        SimpleNamespace(message_id='m1'),
        b'not-valid-json',
    )
    handler.process.assert_not_called()
    channel.basic_reject.assert_called_once_with(delivery_tag=1, requeue=False)

    channel.reset_mock()
    handler.process.side_effect = PermanentProcessingError('Unsupported event')
    consumer._callback(
        channel,
        SimpleNamespace(delivery_tag=2, redelivered=False),
        SimpleNamespace(message_id='m2'),
        json.dumps(transfer_envelope_factory()).encode('utf-8'),
    )
    channel.basic_reject.assert_called_once_with(delivery_tag=2, requeue=False)



@pytest.mark.unit
def test_search_event_handler_indexes_deduplicates_and_classifies_errors(
    transfer_envelope_factory,
) -> None:
    fake_es = FakeElasticsearchClient()
    indexer = TransactionIndexer(es_client=fake_es, index_name='test_tx_idx')
    handler = SearchEventHandler(indexer=indexer)
    fake_cache = _InMemoryCacheFake()

    envelope = transfer_envelope_factory(amount='350.2500')
    transfer_id = envelope['payload']['transfer_id']

    with patch('modules.search_analytics.handler.cache', fake_cache):
        first_res = handler.process(envelope)
        assert first_res['transfer_id'] == transfer_id
        assert first_res['status'] == 'SETTLED'
        assert transfer_id in fake_es.documents['test_tx_idx']

        # Duplicate delivery with same event_id must skip indexing
        second_res = handler.process(envelope)
        assert second_res['status'] == 'duplicate_skipped'

        # Transient Elasticsearch connection error -> TransientProcessingError
        fake_es.raise_on_index = TimeoutError('ES timed out')
        fresh_envelope = transfer_envelope_factory()
        with pytest.raises(TransientProcessingError):
            handler.process(fresh_envelope)

        # Malformed envelope -> PermanentProcessingError
        with pytest.raises(PermanentProcessingError):
            handler.process({'event_id': '', 'event_type': 'transfer.settled'})


