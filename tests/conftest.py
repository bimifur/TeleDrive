from typing import ClassVar

import pytest
from app.db import migrate
from app.sync import Catalog


class Memory:
    key = "1-2-3"
    limit = 7
    stage = "ready"
    user: ClassVar = {"id": 1, "name": "Test"}
    storage: ClassVar = [{"id": 2, "name": "Files"}, {"id": 3, "name": "Catalog"}]
    client = None

    def __init__(self):
        self.logs = []
        self.docs = {}
        self.fail = False

    async def publish(self, tag, data):
        if self.fail:
            raise TimeoutError()
        self.logs.append((tag, data))
        return len(self.logs)

    async def history(self, after):
        return [(i, t) for i, (t, d) in enumerate(self.logs, 1) if i > after]

    async def fetch(self, mid):
        return self.logs[mid - 1][1]

    async def send(self, file, size, name, tag, progress):
        mid = len(self.docs) + 1
        self.docs[mid] = file.read(size)
        progress(size, size)
        return mid

    async def stream(self, part, start, end):
        yield self.docs[part["mid"]][start:end]

    async def source(self, part):
        return self.docs[part["mid"]]

    async def delete(self, parts):
        for p in parts:
            self.docs.pop(p["mid"], None)

    async def sponsored(self):
        return []

    async def resume(self):
        pass

    def remember(self):
        pass


@pytest.fixture
def remote():
    return Memory()


@pytest.fixture
async def catalog(tmp_path, remote):
    path = tmp_path / "db"
    c = migrate(path)
    cat = Catalog(path, remote)
    await cat.sync(allow_init=True)
    yield c, cat
    c.close()
    cat.c.close()
