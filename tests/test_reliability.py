import asyncio
from hashlib import sha256

import pytest
from app.db import Problem, browse, migrate, state
from app.sync import Catalog, snapshot
from app.telegram import Vault
from app.transfers import Transfers, manifest


def test_protected(tmp_path):
    vault = Vault(tmp_path / "vault.dpapi")
    values = {"fake": "isolated-value"}
    vault.save(values)
    assert b"isolated-value" not in vault.path.read_bytes()
    assert vault.load() == values


async def test_another_pc_and_missing_tail(tmp_path, catalog, remote):
    c, cat = catalog
    old = state(c, "head")
    await cat.change(lambda e: e.create(None, "Документы"))
    fresh = tmp_path / "new.sqlite"
    other = migrate(fresh)
    second = Catalog(fresh, remote)
    await second.sync()
    assert snapshot(other) == snapshot(c)
    await second.change(lambda e: e.create(None, "Видео"))
    with pytest.raises(Problem, match="Catalog changed"):
        await cat.change(lambda e: e.create(None, "lost"), old)
    assert snapshot(other) == snapshot(c)
    remote.logs.pop()
    with pytest.raises(Problem, match="Missing metadata"):
        await cat.sync(full=True)
    assert snapshot(other) == snapshot(c)
    other.close()
    second.c.close()


async def test_branch(catalog, remote):
    c, cat = catalog
    await cat.change(lambda e: e.create(None, "A"))
    remote.logs.append(remote.logs[-1])
    with pytest.raises(Problem, match="Sync conflict"):
        await cat.sync()
    assert browse(c)["total"] == 1


async def test_export(catalog):
    c, cat = catalog
    await cat.change(lambda e: e.create(None, "A"))
    export = cat.export()
    await cat.restore_export(export, state(c, "head"))
    assert browse(c)["total"] == 2
    export["storage"] = "wrong"
    with pytest.raises(Problem):
        await cat.restore_export(export, state(c, "head"))


async def test_restart(catalog, remote, tmp_path):
    c, cat = catalog
    config = {"downloads": str(tmp_path), "parallel": 1}
    stage = tmp_path / "staging"
    queue = Transfers(c, cat, stage, config)
    raw = b"abcdefghijklmnopqrstuvwxyz"

    async def stream():
        yield raw

    send = remote.send
    blocked = asyncio.Event()

    async def slow(*args):
        if remote.docs:
            blocked.set()
            await asyncio.Event().wait()
        return await send(*args)

    remote.send = slow
    id = queue.prepare(["restart.txt"], None, len(raw), "keep")
    await queue.receive(id, stream())
    await asyncio.wait_for(blocked.wait(), 5)
    await queue.close()
    remote.send = send
    queue = Transfers(c, cat, stage, config)
    async with asyncio.timeout(5):
        while queue.tasks:
            await asyncio.sleep(0.01)
    assert queue.jobs[id]["status"] == "done"
    assert len(remote.docs) == 4
    obj = manifest(c, [browse(c)["items"][0]["id"]])[0][1]
    assert obj["hash"] == sha256(raw).hexdigest()
    await queue.close()


async def test_reselect(catalog, tmp_path):
    c, cat = catalog
    config = {"downloads": str(tmp_path), "parallel": 1}
    stage = tmp_path / "staging"
    q = Transfers(c, cat, stage, config)
    id = q.prepare(["text.txt"], None, 5, "keep")

    async def broken():
        yield b"hi"

    with pytest.raises(Problem):
        await q.receive(id, broken())
    q.control(id, "reselect")

    async def good():
        yield b"hello"

    await q.receive(id, good())
    async with asyncio.timeout(5):
        while q.tasks:
            await asyncio.sleep(0.01)
    assert q.jobs[id]["status"] == "done"
    await q.close()
