import os
import signal
from types import FrameType
import django
import pika


os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()

from modules.search_analytics.handler import SearchEventHandler
from shared_kernel.messaging.core.logger import get_logger
from shared_kernel.messaging.services.consumer import EventConsumer
from shared_kernel.messaging.services.exceptions import RabbitMQConnectionError


logger = get_logger(__name__)



def main() -> int:
    consumer = EventConsumer(handler=SearchEventHandler())

    def handle_shutdown(signal_number: int, _frame: FrameType | None) -> None:
        logger.info(
            f'[indexer_worker] Shutdown requested: signal=<{signal.Signals(signal_number).name}>'
        )
        consumer.stop()

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info('[indexer_worker] Starting Elasticsearch search indexer consumer.')

    try:
        consumer.start()

    except KeyboardInterrupt:
        logger.info('[indexer_worker] Interrupted.')
        consumer.stop()

    except (RabbitMQConnectionError, pika.exceptions.AMQPError, OSError):
        logger.exception('[indexer_worker] RabbitMQ connection or consumption failed.')
        return 1

    except Exception:
        logger.exception('[indexer_worker] Unexpected worker failure.')
        return 1

    logger.info('[indexer_worker] Stopped cleanly.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())


