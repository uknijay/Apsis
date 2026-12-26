"""Owner-authenticated binary relay. Addresses are resolved server-side."""
import asyncio
import os

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

router = APIRouter()
_active = set()


@router.websocket("/desktop")
async def legacy_desktop(ws: WebSocket):
    await desktop(ws, None)


@router.websocket("/desktop/{computer_id}")
async def computer_desktop(ws: WebSocket, computer_id: str):
    await desktop(ws, computer_id)


async def desktop(ws: WebSocket, computer_id):
    from services.control.auth import consume, valid

    if ws.headers.get("origin") != os.environ.get("ORIGIN", "https://localhost:8443") or ws.query_params:
        return await ws.close(code=1008)
    try:
        generation = await consume(ws, computer_id)
        if type(generation) is not int or generation < 1 or generation in _active:
            raise ValueError
    except Exception:
        return await ws.close(code=1008)

    _active.add(generation)
    upstream = None
    tasks = []
    try:
        try:
            from providers.colab.client import _config
            import websockets

            # consume() already bound this one-use ticket to an active Colab generation.
            base, token = _config()
            url = base.replace("http://", "ws://", 1).replace("https://", "wss://", 1)
            upstream = await websockets.connect(
                url + f"/desktop/{generation}",
                additional_headers={"Authorization": "Bearer " + token},
                open_timeout=4, max_size=1048576, proxy=None, compression=None,
            )
        except Exception:
            return await ws.close(code=1008)

        async def outbound():
            remaining = 8 * 1024**3
            while True:
                data = await upstream.recv()
                if not isinstance(data, bytes) or not data:
                    return
                remaining -= len(data)
                if remaining < 0:
                    return
                await ws.send_bytes(data)

        async def inbound():
            while True:
                data = await ws.receive_bytes()
                if len(data) > 1048576:
                    return
                await upstream.send(data)

        async def guard():
            while await valid(ws, generation, computer_id or "local"):
                await asyncio.sleep(2)

        protocols = ws.scope.get("subprotocols", [])
        await ws.accept(subprotocol="binary" if "binary" in protocols else None)
        tasks = [asyncio.create_task(fn()) for fn in (outbound, inbound, guard)]
        await asyncio.wait(tasks, timeout=3600, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        _active.discard(generation)
        if upstream is not None:
            try:
                await upstream.close()
            finally:
                try:
                    await ws.close()
                except (RuntimeError, OSError, WebSocketDisconnect):
                    pass
