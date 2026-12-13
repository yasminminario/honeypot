import logging
import os
from pathlib import Path
import signal
from threading import Event as StopEvent

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import InterfaceError, OperationalError

from backend.app.dataset_sources import COWRIE_DATASET_ID, LEGACY_DATASET_ID, require_dataset_source
from backend.app.db import engine
from backend.app.models import Event

from .normalize import normalize

logger = logging.getLogger(__name__)


def persist(record):
    stmt = insert(Event).values(**record).values(dataset_id=COWRIE_DATASET_ID)
    with engine().begin() as connection:
        # The pre-routing collector used the same fingerprint. Keep legacy rows in place.
        if connection.scalar(select(Event.id).where(
            Event.dataset_id == LEGACY_DATASET_ID, Event.fingerprint == record["fingerprint"],
        )) is not None:
            return
        connection.execute(stmt.on_conflict_do_nothing(constraint="uq_event_dataset_fingerprint"))


def follow(path: Path, stop: StopEvent):
    while not stop.is_set():
        try:
            with engine().connect() as connection:
                require_dataset_source(connection, COWRIE_DATASET_ID, "cowrie")
            break
        except (OperationalError, InterfaceError):
            logger.warning("Database unavailable; retrying dataset validation.")
            stop.wait(2)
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
    log_path = os.environ.get("COWRIE_LOG_PATH")
    if not log_path:
        raise SystemExit("Set COWRIE_LOG_PATH to the read-only Cowrie JSON log path.")
    try:
        follow(Path(log_path), stop)
    except RuntimeError as error:
        raise SystemExit(str(error))
