import sys
import tempfile
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.api import create
from app.runtime import Runtime
from conftest import Memory


class BrowserRemote(Memory):
    stage = "credentials"
    user = None
    storage = None

    async def login(self, step, p):
        if step == "credentials":
            self.stage = "code"
        elif step == "code":
            self.stage = "password"
        else:
            self.stage = "storage"
            self.user = Memory.user

    async def list_channels(self):
        return []

    async def choose(self, a, b):
        self.storage = Memory.storage

    def remember(self):
        self.stage = "ready"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(
        dir=Path(__file__).resolve().parents[1] / ".cache"
    ) as tmp:
        uvicorn.run(
            create(Runtime(Path(tmp), BrowserRemote()), 8987, "browser-test"),
            host="127.0.0.1",
            port=8987,
            access_log=False,
        )
