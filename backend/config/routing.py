from channels.routing import ProtocolTypeRouter, URLRouter
from django.urls import re_path

from core.consumers import QueueConsumer

application = ProtocolTypeRouter(
    {
        "websocket": URLRouter([re_path(r"ws/queue/$", QueueConsumer.as_asgi())]),
    }
)
