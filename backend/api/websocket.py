import asyncio

from fastapi import WebSocket, WebSocketDisconnect
from backend.orchestrator.runner import Runner


async def stream_run(websocket: WebSocket):
    await websocket.accept()
    try:
        data = await websocket.receive_json()
        loop = asyncio.get_running_loop()

        def emit(step, status, detail, payload):
            event = dict(type="agent_update", step=step, status=status, detail=detail, data=payload)
            asyncio.run_coroutine_threadsafe(websocket.send_json(event), loop).result(timeout=10)

        result = await asyncio.to_thread(Runner().run, data["query"], emit)
        await websocket.send_json({"type": "result", "data": result})
    except WebSocketDisconnect:
        return
    except Exception:
        await websocket.send_json({"type": "error", "message": "Could not complete query"})
