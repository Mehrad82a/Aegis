import json
from types import SimpleNamespace
from unittest.mock import MagicMock, call
import uuid
import pytest

from shared_kernel.messaging.core.topology import RabbitMQTopology
from shared_kernel.messaging.producer.producer import EventProducer
from shared_kernel.messaging.services.exceptions import ProducerPublishError


@pytest.fixture
def topology_config() -> SimpleNamespace:
    return SimpleNamespace(
        event_exchange='aegis.events',
        event_queue='aegis.search.indexer.queue',
        subscribed_routing_keys=('transfer.settled', 'transfer.rejected'),
        dead_letter_exchange='aegis.dlx',
        dead_letter_queue='aegis.search.indexer.dlq',
        dead_letter_routing_key='aegis.search.indexer.dlq',
    )


@pytest.mark.unit
def test_topology_declares_dlx_and_topic_exchange_in_order(
    topology_config: SimpleNamespace,
) -> None:
    channel = MagicMock()
    channel.is_open = True

    topology = RabbitMQTopology(config=topology_config)
    topology.declare(channel)

    assert channel.exchange_declare.call_args_list == [
        call(
            exchange='aegis.dlx',
            exchange_type='direct',
            durable=True,
        ),
        call(
            exchange='aegis.events',
            exchange_type='topic',
            durable=True,
        ),
    ]

    assert channel.queue_declare.call_args_list == [
        call(
            queue='aegis.search.indexer.dlq',
            durable=True,
            exclusive=False,
            auto_delete=False,
        ),
        call(
            queue='aegis.search.indexer.queue',
            durable=True,
            exclusive=False,
            auto_delete=False,
            arguments={
                'x-dead-letter-exchange': 'aegis.dlx',
                'x-dead-letter-routing-key': 'aegis.search.indexer.dlq',
            },
        ),
    ]

    assert channel.queue_bind.call_args_list == [
        call(
            queue='aegis.search.indexer.dlq',
            exchange='aegis.dlx',
            routing_key='aegis.search.indexer.dlq',
        ),
        call(
            queue='aegis.search.indexer.queue',
            exchange='aegis.events',
            routing_key='transfer.settled',
        ),
        call(
            queue='aegis.search.indexer.queue',
            exchange='aegis.events',
            routing_key='transfer.rejected',
        ),
    ]


@pytest.mark.unit
def test_topology_rejects_closed_channel_and_identical_queues(
    topology_config: SimpleNamespace,
) -> None:
    closed_channel = MagicMock()
    closed_channel.is_open = False

    topology = RabbitMQTopology(config=topology_config)
    with pytest.raises(RuntimeError, match='open RabbitMQ channel'):
        topology.declare(closed_channel)

    topology_config.dead_letter_queue = topology_config.event_queue
    with pytest.raises(ValueError, match='must be different'):
        RabbitMQTopology(config=topology_config)


@pytest.mark.unit
def test_producer_publishes_persistent_event_with_publisher_confirms(
    topology_config: SimpleNamespace,
) -> None:
    channel = MagicMock()
    rabbitmq = MagicMock()
    rabbitmq.connect.return_value = channel
    topology = MagicMock()

    producer = EventProducer(
        rabbitmq=rabbitmq,
        topology=topology,
        config=topology_config,
    )
    fixed_event_id = str(uuid.uuid4())

    returned_id = producer.publish(
        event_type='transfer.settled',
        payload={'transfer_id': 'tx-1', 'amount': '100.0000'},
        event_id=fixed_event_id,
    )

    assert returned_id == fixed_event_id
    topology.declare.assert_called_once_with(channel)
    channel.confirm_delivery.assert_called_once()
    channel.basic_publish.assert_called_once()

    kwargs = channel.basic_publish.call_args.kwargs
    assert kwargs['exchange'] == 'aegis.events'
    assert kwargs['routing_key'] == 'transfer.settled'

    decoded = json.loads(kwargs['body'].decode('utf-8'))
    assert decoded['event_id'] == fixed_event_id
    assert decoded['event_type'] == 'transfer.settled'
    assert decoded['payload'] == {'transfer_id': 'tx-1', 'amount': '100.0000'}

    props = kwargs['properties']
    assert props.delivery_mode == 2
    assert props.content_type == 'application/json'
    assert props.message_id == fixed_event_id
    rabbitmq.close.assert_called_once()


@pytest.mark.unit
def test_producer_wraps_broker_error_and_rejects_non_serializable_payload(
    topology_config: SimpleNamespace,
) -> None:
    rabbitmq = MagicMock()
    rabbitmq.connect.side_effect = OSError('Broker unreachable')
    topology = MagicMock()

    producer = EventProducer(
        rabbitmq=rabbitmq,
        topology=topology,
        config=topology_config,
    )

    with pytest.raises(ProducerPublishError, match='could not be published'):
        producer.publish(event_type='transfer.settled', payload={'transfer_id': 'tx-1'})
    rabbitmq.close.assert_called_once()

    rabbitmq.reset_mock()
    with pytest.raises(ProducerPublishError, match='cannot be serialized'):
        producer.publish(event_type='transfer.settled', payload={'bad': object()})
    rabbitmq.connect.assert_not_called()


