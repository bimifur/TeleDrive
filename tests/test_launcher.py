import asyncio
from types import SimpleNamespace

import start


async def test_unique_reopen_and_stop(monkeypatch, tmp_path):
    seen = []
    reopen = start.win32event.CreateEvent(None, False, False, None)
    stop = start.win32event.CreateEvent(None, False, False, None)

    def browser(url):
        seen.append(url)
        start.win32event.SetEvent(reopen if len(seen) == 1 else stop)
        return True

    class LocalServer:
        def __init__(self, config):
            self.started = self.should_exit = False

        async def serve(self):
            await asyncio.sleep(0.2)
            assert not seen
            self.started = True
            while not self.should_exit:
                await asyncio.sleep(0.05)

    monkeypatch.setattr(start.webbrowser, "open", browser)
    monkeypatch.setattr(start.uvicorn, "Server", LocalServer)
    monkeypatch.setattr(start, "Runtime", lambda path: SimpleNamespace(remote=None))
    await asyncio.wait_for(start.serve(tmp_path, 8765, reopen, stop), 4)
    assert len(set(seen)) == 2
