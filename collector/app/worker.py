import logging
import os
from pathlib import Path
import signal
from threading import Event as StopEvent

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import InterfaceError, OperationalError

from backend.app.config import LAB_DATASET_ID
from backend.app.db import engine
from backend.app.models import Event

from .normalize import normalize

logger = logging.getLogger(__name__)


def persist(record):
    stmt = insert(Event).values(dataset_id=LAB_DATASET_ID, **record)
    with engine().begin() as connection:
        connection.execute(stmt.on_conflict_do_nothing(constraint="uq_event_dataset_fingerprint"))


def follow(path: Path, stop: StopEvent):
    # Replays use the database uniqueness constraint.
    while not stop.is_set():
        try:
            stream = path.open("rb")
        except FileNotFoundError:
            stop.wait(1)
            continue
        with stream:
            inode = os.fstat(stream.fileno()).st_ino
            discarding = False
            while not stop.is_set():
                offset = stream.tell()
                line = stream.readline(65537)
                if line.endswith(b"\n"):
                    record = None if discarding else normalize(line)
                    discarding = False
                    if record is not None:
                        while not stop.is_set():
                            try:
                                persist(record)
                                break
                            except (OperationalError, InterfaceError):
                                logger.warning("Database unavailable; retrying ingestion.")
                                stop.wait(2)
                elif len(line) == 65537:
                    discarding = True
                else:
                    try:
                        current = path.stat()
                    except FileNotFoundError:
                        stop.wait(1)
                        continue
                    if current.st_ino != inode or current.st_size < offset:
                        break
                    stream.seek(offset)
                    stop.wait(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    stop = StopEvent()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    follow(Path(os.environ["COWRIE_LOG_PATH"]), stop)
