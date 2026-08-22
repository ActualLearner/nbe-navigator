"""Gunicorn worker class for the ASGI app.

Django's ASGI handler rejects the ``lifespan`` protocol scope, so the stock
Uvicorn worker raises "Django can only handle ASGI/HTTP connections" on every
dyno boot (noise in Sentry). Lifespan startup hooks are not used — init runs
in the Heroku release phase instead — so lifespan is switched off here.
"""

from uvicorn.workers import UvicornWorker


class LifespanOffWorker(UvicornWorker):
    CONFIG_KWARGS = {"lifespan": "off"}
