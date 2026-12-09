from dataclasses import dataclass, field
import os
from typing import Tuple




@dataclass(frozen=True)
class MessagingSettings:
    rabbitmq_host: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_HOST', 'localhost')
    )
    rabbitmq_port: int = field(
        default_factory=lambda: int(os.environ.get('RABBITMQ_PORT', '5672'))
    )
    rabbitmq_user: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_USER', 'aegis_mq')
    )
    rabbitmq_pass: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_PASSWORD', 'aegis_mq_secret')
    )
    rabbitmq_virtual_host: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_VHOST', 'aegis_vhost')
    )

    heartbeat: int = 600
    blocked_connection_timeout: int = 300
    connection_attempts: int = 10
    retry_delay: int = 5
    socket_timeout: int = 10

    # Main Event Topology (Topic Exchange)
    event_exchange: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_EXCHANGE', 'aegis.events')
    )
    event_queue: str = field(
        default_factory=lambda: os.environ.get(
            'RABBITMQ_QUEUE',
            'aegis.search.indexer.queue',
        )
    )
    subscribed_routing_keys: Tuple[str, ...] = (
        'transfer.settled',
        'transfer.rejected',
        'transfer.reversed',
    )

    # Dead-Letter Topology
    dead_letter_exchange: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_DLX', 'aegis.dlx')
    )
    dead_letter_queue: str = field(
        default_factory=lambda: os.environ.get('RABBITMQ_DLQ', 'aegis.search.indexer.dlq')
    )
    dead_letter_routing_key: str = field(
        default_factory=lambda: os.environ.get(
            'RABBITMQ_DLQ_ROUTING_KEY',
            'aegis.search.indexer.dlq',
        )
    )

    # Consumer QOS
    prefetch_count: int = 1


messaging_settings = MessagingSettings()

