import asyncio
import zipfile
from pathlib import Path

import pytest
from app.db import Problem, browse
from app.transfers import Transfers, content, manifest


async def settle(t, id):
    async with asyncio.timeout(5):
        while t.tasks:
            await asyncio.sleep(0.01)
    assert t.jobs[id]["status"] == "done", t.jobs[id]


async def test_transfer(tmp_path, catalog, remote):
    c, cat = catalog
    t = Transfers(
        c, cat, tmp_path / "stage", {"downloads": str(tmp_path / "out"), "parallel": 2}
    )
    body = b"0123456789abcdefghijk"

    async def stream():
        yield body

    job = t.prepare(["folder", "test.txt"], None, len(body), "keep")
    await t.receive(job, stream())
    await settle(t, job)
    assert len(remote.docs) == 3
    folder = browse(c)["items"][0]["id"]
    item = browse(c, parent=folder)["items"][0]["id"]
    d = manifest(c, [item])[0][1]
    assert b"".join([b async for b in content(remote, d, 4, 12)]) == body[4:12]
    job = t.download([folder])
    await settle(t, job)
    with zipfile.ZipFile(t.jobs[job]["target"]) as z:
        assert z.read("folder/test.txt") == body
    job = t.download([item])
    await settle(t, job)
    assert Path(t.jobs[job]["target"]).read_bytes() == body
    remote.docs[1] = b"badbad!"
    with pytest.raises(Problem):
        [b async for b in content(remote, d)]
    await t.close()
