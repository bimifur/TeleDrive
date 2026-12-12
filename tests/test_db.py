import pytest
from app.db import Problem, browse, node, safe, state, uid
from app.sync import snapshot


@pytest.mark.parametrize(
    "bad", ["..", "C:", "file.", "con.txt", "a/b", "a\\b", "nul", "a*", ""]
)
def test_names(bad):
    with pytest.raises(Problem):
        safe(bad)


async def test_recover(catalog, remote):
    c, cat = catalog
    root = await cat.change(lambda e: e.create(None, "Фото"))
    await cat.change(lambda e: e.create(root["id"], "Лето"))
    await cat.backup()
    remote.logs[-1] = (remote.logs[-1][0], b"damaged")
    await cat.change(
        lambda e: e.apply("rename", [root["id"]], None, "Архив", "error", False)
    )
    assert browse(c, section="search", q="РХИ")["total"] == 1
    assert not browse(c, q="фото")["total"]
    expected = snapshot(c)
    c.execute("delete from nodes")
    c.commit()
    await cat.sync(full=True)
    assert snapshot(c) == expected
    remote.fail = True
    with pytest.raises(TimeoutError):
        await cat.change(lambda e: e.create(None, "test"))
    assert snapshot(c) == expected


async def test_refs(catalog):
    c, cat = catalog
    data = {"id": uid(), "size": 0, "parts": []}
    f = await cat.change(lambda e: e.create(None, "a.txt", data=data))

    def act(a):
        return cat.change(lambda e: e.apply(a, [f["id"]], None, "", "keep", True))

    await act("copy")
    await act("trash")
    await act("purge")
    assert len(snapshot(c)["blobs"]) == 1
    assert browse(c)["items"][0]["name"] == "a (2).txt"


async def test_tree(catalog):
    c, cat = catalog
    first = state(c, "head")
    folder = await cat.change(lambda e: e.create(None, "f"))
    inner = await cat.change(lambda e: e.create(folder["id"], "g"))
    with pytest.raises(Problem):
        await cat.change(lambda e: e.create(None, "x"), first)
    with pytest.raises(Problem):
        await cat.change(
            lambda e: e.apply("move", [folder["id"]], inner["id"], "", "keep", False)
        )
    for op in ("trash", "restore"):
        await cat.change(
            lambda e, op=op: e.apply(op, [folder["id"]], None, "", "keep", False)
        )
        assert node(c, inner["id"])["trash"] == (2 if op == "trash" else 0)
