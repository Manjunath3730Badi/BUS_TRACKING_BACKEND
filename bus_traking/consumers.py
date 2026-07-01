import json

from channels.generic.websocket import AsyncWebsocketConsumer


class BusLocationConsumer(AsyncWebsocketConsumer):

    async def connect(self):
        print("WebSocket Connected")

        self.bus_id = self.scope['url_route']['kwargs']['bus_id']

        self.group_name = f"bus_{self.bus_id}"
        print("BUS ID:", self.bus_id)
        print("GROUP:", self.group_name)
        print("CONSUMER CHANNEL LAYER ID:",
              id(self.channel_layer))
        await self.channel_layer.group_add(
            self.group_name,
            self.channel_name
        )
        print("JOINED GROUP:", self.group_name)

        await self.accept()


        print("TEST MESSAGE SENT")


    async def disconnect(self, close_code):
        print("WebSocket Disconnected")
        print("CLOSE CODE:", close_code)

        await self.channel_layer.group_discard(
            self.group_name,
            self.channel_name
        )

    async def location_update(self, event):
        print("EVENT RECEIVED:", event)

        await self.send(
            text_data=json.dumps(event["data"])
        )

        print("MESSAGE SENT TO CLIENT")

