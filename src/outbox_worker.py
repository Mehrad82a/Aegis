import os
import signal
from types import FrameType
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()


from shared_kernel.messaging.core.logger import get_logger
from shared_kernel.outbox.relay import OutboxRelay


logger = get_logger(__name__)



def main() -> int:
    relay = OutboxRelay()

    def handle_shutdown(signal_number: int, _frame: FrameType | None) -> None:
        logger.info(
            f'[outbox_worker] Shutdown requested: signal=<{signal.Signals(signal_number).name}>'
        )
        relay.stop()

    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)

    logger.info('[outbox_worker] Starting Transactional Outbox Relay process.')

    try:
        relay.run_forever()

    except KeyboardInterrupt:
        logger.info('[outbox_worker] Interrupted.')
        relay.stop()

    except Exception:
        logger.exception('[outbox_worker] Unexpected worker failure.')
        return 1

    logger.info('[outbox_worker] Stopped cleanly.')
    return 0



if __name__ == '__main__':
    raise SystemExit(main())


