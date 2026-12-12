import asyncio
import json

from .db import Problem, dump, migrate, now, require, state
from .media import Cache
from .sync import Catalog
from .telegram import Telegram, error_name, errors
from .transfers import Transfers, content


class Runtime:
    def __init__(self, home, remote=None):
        self.home = home.resolve()
        self.home.mkdir(parents=True, exist_ok=True)
        self.remote = remote or Telegram(home)
        self.c = self.cat = self.queue = None
        self.error = ""
        self.starting = False
        self.last = 0
        self.auth_lock = asyncio.Lock()
        self.settings = {
            "parallel": 2,
            "cache": 2048,
            "downloads": str(self.home / "Downloads"),
            "interval": 300,
        }
        self.config = home / "settings.json"
        if self.config.exists():
            self.settings.update(json.loads(self.config.read_text("utf8")))
        self.stats = (None, 0)
        self.picked = None

    async def boot(self):
        self.starting = True
        try:
            await self.remote.resume()
            if self.remote.storage:
                await self.attach()
            self.error = ""
        except errors.UnauthorizedError:
            self.remote.forget()
            self.error = "Session revoked"
        except Exception as ex:  # noqa: BLE001 - keep the recovery wizard available
            self.error = error_name(ex)
        finally:
            self.starting = False

    async def detach(self):
        if self.queue:
            await self.queue.close()
        if self.cat:
            self.cat.c.close()
        if self.c:
            self.c.close()
        self.c = self.cat = self.queue = None
        self.last = 0

    async def attach(self, init=False):
        await self.detach()
        self.base = self.home / self.remote.key
        self.base.mkdir(exist_ok=True)
        path = self.base / "catalog.sqlite"
        self.cache = Cache(self.base / "cache")
        self.c = migrate(path)
        self.cat = Catalog(path, self.remote)
        try:
            await self.cat.sync(allow_init=init)
            self.queue = Transfers(
                self.c, self.cat, self.base / "staging", self.settings
            )
            self.remote.remember()
            self.error = ""
            self.last = now()
        except BaseException:
            await self.detach()
            raise

    async def periodic(self):
        while True:
            await asyncio.sleep(5)
            if self.queue and now() - self.last > self.settings["interval"] * 1000:
                try:
                    await self.cat.sync()
                    self.last = now()
                    self.error = ""
                except errors.UnauthorizedError:
                    await self.detach()
                    self.remote.forget()
                    self.error = "Session revoked"
                except Exception as ex:  # noqa: BLE001 - keep periodic sync running
                    self.error = error_name(ex)
                    await asyncio.sleep(55)

    def status(self):
        r = self.remote
        ready = bool(self.queue)
        head = state(self.c, "head") if ready else ""
        if ready and self.stats[0] != (r.key, head):
            self.stats = (
                (r.key, head),
                self.c.execute(
                    "SELECT coalesce(sum(json_extract(data,'$.size')),0) FROM blobs"
                ).fetchone()[0],
            )
        stage = "storage" if r.stage == "ready" and not ready else r.stage
        return {
            "stage": "starting" if self.starting else stage,
            "user": r.user,
            "storage": r.storage,
            "connected": bool(r.client and r.client.is_connected()),
            "error": self.error or (self.cat.warning if ready else ""),
            "head": head,
            "syncing": ready and self.cat.busy,
            "last": self.last,
            "settings": self.settings,
            "bytes": self.stats[1] if ready else 0,
            "missing": self.c.execute("SELECT count(*) FROM missing").fetchone()[0]
            if ready
            else 0,
            "pending": self.c.execute("SELECT count(*) FROM pending").fetchone()[0]
            if ready
            else 0,
        }

    def configure(self, p):
        require(
            p.downloads in (self.settings["downloads"], self.picked) and p.downloads
        )
        self.settings.update(p.model_dump())
        self.config.write_text(dump(self.settings), "utf8")
        self.cache.trim(p.cache * 1024**2)
        self.queue.pump()

    async def cleanup(self):
        for key, data in self.c.execute("SELECT * FROM pending").fetchall():
            if self.c.execute("SELECT 1 FROM blobs WHERE id=?", (key,)).fetchone():
                continue
            await self.remote.delete(json.loads(data))
            self.c.execute("DELETE FROM pending WHERE id=?", (key,))
            self.c.commit()

    async def change(self, p):
        def edit(e):
            before = {}
            if p.action == "purge":
                require(not self.queue.tasks, "Transfers active")
                before = {
                    i: json.loads(b)["parts"]
                    for i, b in e.c.execute("SELECT * FROM blobs")
                }
            result = e.apply(p.action, p.ids, p.parent, p.name, p.mode, p.confirm)
            for i in e.remove:
                e.c.execute(
                    "INSERT OR REPLACE INTO pending VALUES(?,?)", (i, dump(before[i]))
                )
            return result

        result = await self.cat.change(edit, p.head)
        if p.action == "purge":
            self.cache.trim(0)
            await self.cleanup()
        return result

    async def check(self, deep):
        missing = []
        for id, data in self.c.execute("SELECT * FROM blobs").fetchall():
            try:
                b = json.loads(data)
                if deep:
                    async for _ in content(self.remote, b):
                        pass
                else:
                    for part in b["parts"]:
                        await self.remote.source(part)
            except Problem:
                missing.append((id,))
        self.c.execute("DELETE FROM missing")
        self.c.executemany("INSERT INTO missing VALUES(?)", missing)
        self.c.commit()
        return len(missing)
