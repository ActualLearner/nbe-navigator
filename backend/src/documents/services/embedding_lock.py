"""One embedding pass at a time across manual and scheduled entry points."""

from contextlib import contextmanager
from hashlib import sha256
from os import getpid
from pathlib import Path
from tempfile import gettempdir

from django.db import connections

# Application-owned advisory-lock namespace; unrelated locks use other keys.
EMBEDDING_LOCK_KEY = 0x42495252454D4244


@contextmanager
def embedding_run_lock():
    """Yield whether this pass owns the lock; never wait behind another run.

    Production uses a dedicated PostgreSQL session (D38/D39), so async ORM
    work or request cleanup cannot release its lock or reenter it. Closing
    that session also releases the lock if the worker exits unexpectedly.
    SQLite runs on one machine and uses an OS file lock for the same lifetime.
    """
    database = connections["default"]
    if database.vendor == "postgresql":
        with _postgres_lock(database) as acquired:
            yield acquired
    else:
        with _sqlite_lock(database.settings_dict["NAME"]) as acquired:
            yield acquired


@contextmanager
def _postgres_lock(database):
    session = database.copy(alias="embedding_run_lock")
    acquired = False
    try:
        with session.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [EMBEDDING_LOCK_KEY])
            acquired = bool(cursor.fetchone()[0])
        yield acquired
    finally:
        try:
            if acquired:
                with session.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_advisory_unlock(%s)", [EMBEDDING_LOCK_KEY]
                    )
        finally:
            session.close()


@contextmanager
def _sqlite_lock(database_name):
    import fcntl

    name = str(database_name)
    # Separate processes have separate in-memory DBs; threads within one
    # process may share Django's memorydb URI and must still contend.
    if name == ":memory:" or "mode=memory" in name:
        name = f"{getpid()}:{name}"
    else:
        name = str(Path(name).resolve())
    identity = sha256(name.encode()).hexdigest()[:24]
    path = Path(gettempdir()) / f"birr-embedding-{identity}.lock"
    with path.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)
