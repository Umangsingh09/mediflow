import json
import logging

from asgiref.sync import async_to_sync
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async

logger = logging.getLogger(__name__)


class QueueConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        await self.channel_layer.group_add("queue_updates", self.channel_name)
        await self.accept()

        # Send initial state on connection
        status_data = await self._get_queue_status()
        await self.send(json.dumps({
            "event": "CONNECTED",
            "message": "Live queue feed ready.",
            "queue": status_data,
        }))
        logger.info("WebSocket client connected: %s", self.channel_name)

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard("queue_updates", self.channel_name)
        logger.info("WebSocket client disconnected: %s (code=%s)", self.channel_name, close_code)

    async def receive(self, text_data=None, bytes_data=None):
        if not text_data:
            return
        try:
            payload = json.loads(text_data)
        except json.JSONDecodeError:
            await self.send(json.dumps({"event": "ERROR", "message": "Invalid JSON payload."}))
            return

        # Handle status request from client
        action = payload.get("action")
        if action == "get_status":
            status_data = await self._get_queue_status()
            await self.send(json.dumps({"event": "QUEUE_UPDATED", "queue": status_data}))
        else:
            await self.send(json.dumps({"event": "ACK", "payload": payload}))

    async def queue_update(self, event):
        """Handle broadcasts from the services layer."""
        await self.send(text_data=json.dumps(event["payload"]))

    @database_sync_to_async
    def _get_queue_status(self):
        from core.services import get_queue_status
        return get_queue_status()
