"""SiteVoice server: Twilio ConversationRelay webhook + WebSocket.

Run:
    pip install -r requirements.txt
    PUBLIC_HOST=your-host.example python server.py

Twilio setup (needs the account owner's Twilio account):
    1. Point the voice number's webhook to POST https://PUBLIC_HOST/voice
    2. /voice returns TwiML connecting the call to wss://PUBLIC_HOST/relay
    3. ConversationRelay sends setup/prompt/interrupt/dtmf JSON messages;
       this server answers with text tokens Twilio speaks back.
"""
from __future__ import annotations

import asyncio
import json
import os

from aiohttp import web

from sitevoice import Session

PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "localhost:8080")
PORT = int(os.environ.get("PORT", "8080"))


async def voice(request: web.Request) -> web.Response:
    twiml = f"""<?xml version="1.0" encoding="UTF-8"?>
<Response>
  <Connect>
    <ConversationRelay url="wss://{PUBLIC_HOST}/relay"
        welcomeGreeting="SiteVoice. I take quantity notes hands free. What element are you measuring?"
        language="en-US" interruptible="speech" dtmfDetection="true" />
  </Connect>
</Response>"""
    return web.Response(text=twiml, content_type="text/xml")


async def relay(request: web.Request) -> web.WebSocketResponse:
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    session = Session()
    async for msg in ws:
        if msg.type != web.WSMsgType.TEXT:
            continue
        data = json.loads(msg.data)
        kind = data.get("type")
        if kind == "setup":
            continue  # greeting already spoken via welcomeGreeting
        if kind == "prompt" and data.get("last", True):
            reply = session.handle(data.get("voicePrompt", ""))
            await ws.send_json({"type": "text", "token": reply,
                                "last": True})
            if reply.endswith("Goodbye."):
                print(session.draft_markdown(), flush=True)
                await ws.send_json({"type": "end"})
        elif kind == "dtmf":
            await ws.send_json({
                "type": "text",
                "token": f"You pressed {data.get('digit')}. "
                         "Please answer by voice.",
                "last": True})
        # interrupt / error: nothing to send; next prompt continues the flow
    return ws


async def health(request: web.Request) -> web.Response:
    return web.json_response({"ok": True, "service": "sitevoice"})


def main() -> None:
    app = web.Application()
    app.router.add_post("/voice", voice)
    app.router.add_get("/relay", relay)
    app.router.add_get("/health", health)
    web.run_app(app, port=PORT)


if __name__ == "__main__":
    main()
