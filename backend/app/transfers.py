import asyncio
import hashlib
import json
import os
import time
import zipfile
from pathlib import Path

from telethon import errors

from .db import Problem, blob, children, dump, now, require, roots, safe, trail, uid
from .telegram import error_name


class Slice:
    def __init__(self, file, size):
        self.file = file
        self.left = size
        self.hash = hashlib.sha256()

    def read(self, n):
        data = self.file.read(min(n, self.left))
        self.hash.update(data)
        self.left -= len(data)
        return data


async def content(remote, data, start=0, end=None):
    if end is None:
        end = data["size"]
    offset = 0
    full = hashlib.sha256()
    for part in data["parts"]:
        a, b = max(0, start - offset), min(part["size"], end - offset)
        offset += part["size"]
        if b <= a:
            continue
        sha = hashlib.sha256()
        length = 0
        async for chunk in remote.stream(part, a, b):
            length += len(chunk)
            sha.update(chunk)
            full.update(chunk)
            yield chunk
        require(length == b - a, "Incomplete download")
        if a == 0 and b == part["size"]:
            require(sha.hexdigest() == part["hash"], "Checksum mismatch")
    if start == 0 and end == data["size"]:
        require(full.hexdigest() == data["hash"], "Checksum mismatch")


def manifest(c, ids):
    result = []
    selected = roots(c, ids)

    def visit(row, path):
        require(not row["trash"], "Wrong state")
        name = path + safe(row["name"])
        if row["blob"]:
            result.append([name, blob(c, row["blob"])])
        else:
            result.append([name + "/", None])
            for child in children(c, row["id"]):
                visit(child, name + "/")

    used = set()
    for r in selected:
        p = ""
        if r["folded"] in used:
            p = r["id"][:8] + "/"
        used.add(r["folded"])
        visit(r, p)
    return result


def digest(file):
    with file.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def finish(temp, folder, name):
    safe(name)
    for i in range(1, 100001):
        dest = folder / (
            name if i == 1 else f"{Path(name).stem} ({i}){Path(name).suffix}"
        )
        try:
            if os.name == "nt":
                temp.rename(dest)
            else:
                os.link(temp, dest)
                temp.unlink()
            return str(dest)
        except FileExistsError:
            continue
    raise Problem("Name conflict")


class Transfers:
    def __init__(self, c, cat, home, settings):
        import sqlite3

        self.catalog_db = c
        self.db = sqlite3.connect(home.parent / "queue.sqlite")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS transfers(id TEXT PRIMARY KEY,data TEXT NOT NULL)"
        )
        self.cat = cat
        self.remote = cat.remote
        self.home = home
        home.mkdir(parents=True, exist_ok=True)
        self.settings = settings
        self.jobs = {
            id: json.loads(data)
            for id, data in self.db.execute("SELECT * FROM transfers ORDER BY rowid")
        }
        self.tasks = {}
        self.stopping = False
        for j in self.jobs.values():
            if j["status"] in ("running", "waiting", "committing"):
                self.save(j, "queued")
            if j["status"] == "receiving":
                (self.home / j["id"]).unlink(missing_ok=True)
                self.save(j, "failed", "Select file again")
        self.pump()

    def save(self, j, status, error=""):
        j.update(status=status, error=error, speed=0)
        self.jobs[j["id"]] = j
        self.db.execute(
            "INSERT INTO transfers VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data",
            (j["id"], dump(j)),
        )
        self.db.commit()

    def public(self):
        return [
            {
                k: v
                for k, v in j.items()
                if k
                not in (
                    "files",
                    "parts",
                    "hash",
                    "path",
                    "parent",
                    "mode",
                    "saved",
                    "blob",
                )
            }
            for j in reversed(self.jobs.values())
        ]

    def new(self, name, size, kind, **extra):
        j = dict(
            id=uid(),
            name=safe(name),
            size=size,
            kind=kind,
            done=0,
            created=now(),
            **extra,
        )
        self.save(j, "receiving" if kind == "upload" else "queued")
        self.pump()
        return j["id"]

    def prepare(self, path, parent, size, mode, saved=0):
        trail(self.catalog_db, parent)
        require(0 < len(path) < 256 and size >= 0)
        for name in path:
            safe(name)
        return self.new(
            path[-1],
            size,
            "import" if saved else "upload",
            path=path,
            parent=parent,
            mode=mode,
            parts=[],
            blob=uid(),
            saved=saved,
        )

    def download(self, ids):
        files = manifest(self.catalog_db, ids)
        is_zip = len(files) > 1 or not files[0][1]
        name = "TeleDrive.zip" if is_zip else files[0][0]
        return self.new(
            name,
            sum(d["size"] for _, d in files if d),
            "zip" if is_zip else "download",
            files=files,
        )

    async def receive(self, id, stream):
        j = self.jobs[id]
        require(j["status"] == "receiving", "Wrong state")
        path = self.home / id
        sha = hashlib.sha256()
        started = time.monotonic()
        try:
            with path.open("xb") as f:
                async for chunk in stream:
                    require(
                        j["status"] == "receiving"
                        and f.tell() + len(chunk) <= j["size"],
                        "Incomplete upload",
                    )
                    sha.update(chunk)
                    f.write(chunk)
                    j.update(
                        done=f.tell(),
                        speed=int(f.tell() / max(0.1, time.monotonic() - started)),
                    )
                require(f.tell() == j["size"], "Incomplete upload")
            require(not j.get("hash") or j["hash"] == sha.hexdigest(), "Source changed")
            j.update(hash=sha.hexdigest(), done=0)
            self.save(j, "queued")
            self.pump()
        except BaseException:
            if j["status"] != "cancelled":
                self.save(j, "failed", "Select file again")
            path.unlink(missing_ok=True)
            raise

    def pump(self):
        if self.stopping:
            return
        for id, j in self.jobs.items():
            if len(self.tasks) >= self.settings["parallel"]:
                break
            if j["status"] == "queued" and id not in self.tasks:
                task = asyncio.create_task(self.run(j))
                self.tasks[id] = task
                task.add_done_callback(lambda _, key=id: self.finished(key))

    def finished(self, id):
        self.tasks.pop(id, None)
        self.pump()

    async def close(self):
        self.stopping = True
        for id, t in self.tasks.items():
            if self.jobs[id]["status"] != "committing":
                t.cancel()
        await asyncio.gather(*self.tasks.values(), return_exceptions=True)
        self.db.close()

    def control(self, id, action):
        j = self.jobs[id]
        if action == "cancel":
            require(
                j["status"] in ("running", "queued", "receiving", "waiting"),
                "Wrong state",
            )
            if id in self.tasks:
                self.tasks[id].cancel()
            self.save(j, "cancelled")
        elif action == "reselect":
            require(
                j["kind"] == "upload"
                and j["status"] in ("failed", "cancelled")
                and id not in self.tasks
                and not (self.home / id).exists(),
                "Wrong state",
            )
            self.save(j, "receiving")
        elif action == "retry":
            require(
                j["status"] in ("failed", "cancelled") and id not in self.tasks,
                "Wrong state",
            )
            if j["kind"] == "upload" and not (
                j.get("hash") and (self.home / id).is_file()
            ):
                self.save(j, "failed", "Select file again")
                return
            self.save(j, "queued")
            self.pump()
        elif action == "clear":
            require(
                j["status"] in ("failed", "cancelled", "done") and id not in self.tasks,
                "Wrong state",
            )
            (self.home / id).unlink(missing_ok=True)
            self.db.execute("DELETE FROM transfers WHERE id=?", (id,))
            self.db.commit()
            del self.jobs[id]
        else:
            raise Problem("Invalid action")

    async def run(self, j):
        retries = 0
        while True:
            self.save(j, "running")
            start = time.monotonic()
            base = None

            def progress(n, start=start):
                nonlocal base
                if base is None:
                    base = n
                j.update(
                    done=n,
                    speed=max(0, int((n - base) / max(0.1, time.monotonic() - start))),
                )

            try:
                if "files" in j:
                    await self.write(j, progress)
                else:
                    await self.upload(j, progress)
                j["done"] = j["size"]
                self.save(j, "done")
                return
            except asyncio.CancelledError:
                self.save(j, "queued" if self.stopping else "cancelled")
                raise
            except Exception as ex:  # noqa: BLE001 - isolate failures to this queue item
                if isinstance(
                    ex, (errors.FloodWaitError, errors.FloodPremiumWaitError)
                ):
                    delay = ex.seconds
                elif (
                    isinstance(ex, (ConnectionError, asyncio.TimeoutError))
                    and retries < 4
                ):
                    retries += 1
                    delay = 2**retries
                else:
                    self.save(j, "failed", error_name(ex))
                    return
                self.save(j, "waiting", error_name(ex))
                await asyncio.sleep(max(1, delay))

    async def upload(self, j, progress):
        path = self.home / j["id"]
        size = j["size"]
        if j.get("saved") and not j.get("hash"):
            with path.open("wb") as f:
                async for chunk in self.remote.stream(
                    {"saved": True, "mid": j["saved"], "size": size}, 0, size
                ):
                    f.write(chunk)
                    progress(f.tell())
            j["hash"] = await asyncio.to_thread(digest, path)
        require(
            path.is_file()
            and path.stat().st_size == size
            and await asyncio.to_thread(digest, path) == j["hash"],
            "Source changed",
        )
        offset = sum(p["size"] for p in j["parts"])
        progress(offset)
        with path.open("rb") as f:
            f.seek(offset)
            while offset < size:
                length = (
                    size
                    if size <= self.remote.limit and not offset
                    else min(self.remote.limit, 1900 * 1024**2, size - offset)
                )
                part = Slice(f, length)
                i = len(j["parts"])
                tag = f"TD-file/{j['blob']}/{i}"
                name = j["name"] if length == size else f"{j['blob']}.{i:04}.part"
                mid = await self.remote.send(
                    part,
                    length,
                    name,
                    tag,
                    lambda n, total, offset=offset: progress(offset + n),
                )
                require(not part.left, "Incomplete upload")
                j["parts"].append(
                    {
                        "mid": mid,
                        "size": length,
                        "tag": tag,
                        "hash": part.hash.hexdigest(),
                    }
                )
                offset += length
                self.save(j, "running")
        self.save(j, "committing")
        data = {"id": j["blob"], "parts": j["parts"], "hash": j["hash"], "size": size}

        def insert(e):
            if e.c.execute("SELECT id FROM blobs WHERE id=?", (j["blob"],)).fetchone():
                return True
            return e.upload(j["parent"], j["path"], data, j["mode"])

        require(await self.cat.change(insert), "Name conflict")
        path.unlink(missing_ok=True)

    async def write(self, j, progress):
        folder = Path(self.settings["downloads"]).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        temp = folder / (j["id"] + ".part")
        count = 0
        try:
            if j["kind"] == "zip":
                with zipfile.ZipFile(temp, "x", allowZip64=True) as z:
                    for name, data in j["files"]:
                        if not data:
                            z.writestr(name, b"")
                            continue
                        with z.open(name, "w", force_zip64=True) as out:
                            async for chunk in content(self.remote, data):
                                out.write(chunk)
                                count += len(chunk)
                                progress(count)
            else:
                data = j["files"][0][1]
                require(not temp.is_symlink())
                offset = temp.stat().st_size if temp.exists() else 0
                require(offset <= data["size"])
                with temp.open("ab") as out:
                    async for chunk in content(self.remote, data, offset):
                        out.write(chunk)
                        progress(out.tell())
                if await asyncio.to_thread(digest, temp) != data["hash"]:
                    temp.unlink()
                    raise Problem("Checksum mismatch")
            j["target"] = finish(temp, folder, j["name"])
        except BaseException as ex:
            if (j["kind"] == "zip" or isinstance(ex, Problem)) and temp.is_file():
                temp.unlink(missing_ok=True)
            raise
