from psycopg_pool import AsyncConnectionPool
import atexit
import asyncio
import os

_pool: AsyncConnectionPool | None = None


async def get_pool() -> AsyncConnectionPool:
    global _pool
    if _pool is None:
        db_url: str = os.environ.get("DATABASE_URL")
        _pool = AsyncConnectionPool(
            conninfo=db_url,
            min_size=1,
            max_size=5,
            open=False,
        )
        await _pool.open()
        # Clean shutdown: close the pool when the process exits.
        # We schedule it on the running loop since atexit is sync.
        atexit.register(
            lambda: asyncio.get_event_loop().run_until_complete(_pool.close())
        )
    return _pool
