import time

from app.api import create
from app.runtime import Runtime
from fastapi.testclient import TestClient


def test_local(tmp_path, remote):
    # Initialize a new empty metadata channel like the setup wizard.
    remote.storage = None
    with TestClient(
        create(Runtime(tmp_path, remote), 8878, "test"),
        base_url="http://127.0.0.1:8878",
    ) as c:
        base = "/api/v1"
        assert c.get(base + "/auth").status_code == 401
        c.headers.update({"X-TeleDrive": "1"})
        assert c.post(base + "/session", content="test").is_success
        assert c.post(base + "/session", content="test").status_code == 403
        assert (
            c.get(base + "/auth", headers={"Origin": "https://example.com"}).status_code
            == 403
        )
        assert c.get(base + "/auth").is_success

        async def choose(*a):
            pass

        remote.choose = choose
        res = c.post(base + "/storage", json={"confirm": True})
        assert res.is_success, res.text
        head = res.json()["head"]
        res = c.post(
            base + "/nodes", json={"action": "mkdir", "name": "Папка", "head": head}
        )
        assert res.is_success, res.text
        assert c.get(base + "/nodes").json()["total"] == 1
        id = c.post(base + "/transfers", json={"path": ["a.txt"], "size": 9}).json()
        assert c.put(base + "/transfers/" + id, content=b"012345678").is_success
        for _ in range(50):
            entries = c.get(base + "/nodes").json()["items"]
            if len(entries) == 2:
                break
            time.sleep(0.02)
        res = c.get(
            base + "/content/" + entries[-1]["id"], headers={"Range": "bytes=5-7"}
        )
        assert res.status_code == 206 and res.content == b"567", res.text
