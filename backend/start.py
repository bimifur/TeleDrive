import asyncio
import hashlib
import logging
import os
import secrets
import sys
import webbrowser
from pathlib import Path

import uvicorn
import win32api
import win32event
import winerror
from app.api import create
from app.runtime import Runtime
from dotenv import load_dotenv


async def serve(root, port, reopen, stop):
    app = create(Runtime(root / ".runtime"), port, None)
    config = uvicorn.Config(
        app,
        host="127.0.0.1",
        port=port,
        access_log=False,
        proxy_headers=False,
        timeout_graceful_shutdown=5,
    )
    server = uvicorn.Server(config)

    def launch():
        token = secrets.token_urlsafe(32)
        app.state.launch_token = token
        if not webbrowser.open(f"http://127.0.0.1:{port}/#access={token}"):
            print(
                "Не удалось открыть браузер. Проверьте браузер по умолчанию и повторите запуск."
            )

    async def controls():
        while not server.started:
            await asyncio.sleep(0.1)
        launch()
        while not server.should_exit:
            if win32event.WaitForSingleObject(stop, 0) == win32event.WAIT_OBJECT_0:
                server.should_exit = True
                return
            if win32event.WaitForSingleObject(reopen, 0) == win32event.WAIT_OBJECT_0:
                launch()
            await asyncio.sleep(0.35)

    watcher = asyncio.create_task(controls())
    try:
        await server.serve()
    finally:
        watcher.cancel()
        await asyncio.gather(watcher, return_exceptions=True)


def main():
    root = Path(__file__).resolve().parent.parent
    tag = (
        "Local\\TeleDrive-"
        + hashlib.sha256(str(root).casefold().encode()).hexdigest()[:20]
    )
    reopen = win32event.CreateEvent(None, False, False, tag + "-open")
    running = win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS
    stop = win32event.CreateEvent(None, False, False, tag + "-stop")
    if "--stop" in sys.argv:
        if running:
            win32event.SetEvent(stop)
        return
    if running:
        win32event.SetEvent(reopen)
        return
    load_dotenv(root / ".env")
    port = int(os.environ.get("TELEDRIVE_PORT", "8765"))
    logging.getLogger("telethon").disabled = True
    logging.getLogger("telethon").setLevel(logging.CRITICAL)

    asyncio.run(serve(root, port, reopen, stop))


if __name__ == "__main__":
    main()
