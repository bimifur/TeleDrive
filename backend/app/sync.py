import asyncio
import gzip
import hashlib
import json
import re
import sqlite3

from .db import Edit, Problem, dump, fold, now, open_db, put, require, safe, state, uid
from .telegram import StorageProvider, error_name

ZERO = "0" * 32


def checksum(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(c):
    return {
        "nodes": [dict(r) for r in c.execute("SELECT * FROM nodes")],
        "blobs": [json.loads(r[0]) for r in c.execute("SELECT data FROM blobs")],
        "deleted": [],
        "removed": [],
    }


def validate(c):
    require(not c.execute("PRAGMA foreign_key_check").fetchone(), "Broken links")
    require(
        not c.execute(
            "SELECT 1 FROM nodes WHERE trash=0 GROUP BY parent,folded HAVING count(*)>1"
        ).fetchone(),
        "Name conflict",
    )
    parents = {
        r["id"]: (r["parent"], r["trash"])
        for r in c.execute("SELECT * FROM nodes WHERE blob IS NULL")
    }
    for row in c.execute("SELECT id,parent,name,folded,trash FROM nodes"):
        require(row["folded"] == fold(safe(row["name"])))
        p = row["parent"]
        depth = 0
        while p:
            require(
                p in parents and depth < 255 and (row["trash"] or not parents[p][1]),
                "Invalid folder",
            )
            depth += 1
            p = parents[p][0]


def replay(c, data):
    for b in data["blobs"]:
        require(
            re.fullmatch("[a-f0-9]{32}", b["id"])
            and b["size"] == sum(p["size"] for p in b["parts"])
        )
        for i, p in enumerate(b["parts"]):
            require(
                not p.get("saved")
                and p["tag"] == f"TD-file/{b['id']}/{i}"
                and p["mid"] > 0
                and p["size"] > 0
            )
        c.execute("INSERT INTO blobs VALUES(?,?)", (b["id"], dump(b)))
    for r in data["nodes"]:
        require(re.fullmatch("[a-f0-9]{32}", r["id"]) and safe(r["name"]))
        c.execute(
            "INSERT OR REPLACE INTO nodes VALUES(:id,:parent,:name,:folded,:original,:blob,:size,:mime,:ext,:kind,:created,:modified,:favorite,:trash,:rev)",
            r,
        )
    c.executemany("DELETE FROM nodes WHERE id=?", [(x,) for x in data["deleted"]])
    c.executemany("DELETE FROM blobs WHERE id=?", [(x,) for x in data["removed"]])


class Catalog:
    def __init__(self, path, remote: StorageProvider):
        self.remote = remote
        self.c = open_db(path)
        self.lock = asyncio.Lock()
        self.warning = ""
        self.busy = False
        self.blocked = False

    async def push(self, kind, data, rev):
        prev = state(self.c, "head", ZERO)
        body = {
            "version": 1,
            "storage": self.remote.key,
            "rev": rev,
            "prev": prev,
            "time": now(),
            "data": data,
        }
        raw = await asyncio.to_thread(
            gzip.compress, dump(body).encode(), compresslevel=5
        )
        tag = f"TeleDrive/1 {self.remote.key} {kind} {rev} {prev} {checksum(raw)}"
        mid = await self.remote.publish(tag, raw)
        if kind == "delta":
            sent = await self.remote.history(state(self.c, "cursor", 0))
            if not sent or sent[0] != (mid, tag):
                self.blocked = True
                raise Problem("Sync conflict")
        put(self.c, "cursor", mid)
        put(self.c, "head", rev)

    async def read(self, entry):
        mid, _kind, rev, prev, digest = entry
        raw = await self.remote.fetch(mid)
        require(checksum(raw) == digest, "Checksum mismatch")
        body = json.loads(await asyncio.to_thread(gzip.decompress, raw))
        require(
            body["version"] == 1
            and body["storage"] == self.remote.key
            and body["rev"] == rev
            and body["prev"] == prev,
            "Invalid catalog",
        )
        return body["data"]

    async def pull(self, full=False, allow_init=False):
        c = self.c
        cursor = 0 if full else state(c, "cursor", 0)
        head = ZERO if full else state(c, "head", ZERO)
        entries = []
        # Include the previous message so a missing tail cannot silently reset the journal.
        messages = await self.remote.history(max(0, cursor - 1))
        if cursor:
            require(messages and messages[0][0] == cursor, "Missing metadata")
        for mid, tag in messages:
            fields = tag.split()
            require(
                len(fields) == 6
                and fields[0] == "TeleDrive/1"
                and fields[1] == self.remote.key,
                "Wrong storage",
            )
            if mid <= cursor:
                continue
            kind, rev, prev, digest = fields[2:]
            require(kind in ("snapshot", "delta"), "Invalid catalog")
            entries.append((mid, kind, rev, prev, digest))
        if not entries:
            if cursor:
                return
            require(allow_init and not state(c, "head"), "Missing metadata")
            await self.checkpoint()
            return
        if not cursor:
            local_head = state(c, "head", ZERO)
            if full and local_head != ZERO:
                # Never silently roll a good local database back to a truncated cloud history.
                require(
                    any(item[2] == local_head for item in entries), "Missing metadata"
                )
            parents = {}
            for _, kind, rev, prev, _ in entries:
                if kind == "delta":
                    require(prev not in parents, "Sync conflict")
                    parents[prev] = rev
            for index in reversed(range(len(entries))):
                entry = entries[index]
                if entry[1] != "snapshot":
                    continue
                try:
                    data = await self.read(entry)
                    c.execute("SAVEPOINT rebuild")
                    c.execute("DELETE FROM nodes")
                    c.execute("DELETE FROM blobs")
                    replay(c, data)
                    validate(c)
                    c.execute("RELEASE rebuild")
                except (
                    Problem,
                    KeyError,
                    ValueError,
                    TypeError,
                    gzip.BadGzipFile,
                    EOFError,
                    sqlite3.Error,
                ):
                    if c.in_transaction:
                        try:
                            c.execute("ROLLBACK TO rebuild")
                        except sqlite3.Error:
                            pass
                    continue
                head = entry[2]
                entries = entries[index + 1 :]
                put(c, "cursor", entry[0])
                put(c, "last_snapshot", now())
                break
            else:
                raise Problem("No valid snapshot")
        for item in entries:
            mid, kind, rev, prev, _ = item
            if kind == "delta":
                if head != prev:
                    self.blocked = True
                    raise Problem("Sync conflict")
                replay(c, await self.read(item))
                head = rev
            else:
                require(head == rev, "Sync conflict")
            put(c, "cursor", mid)
        validate(c)
        put(c, "head", head)

    async def sync(self, full=False, allow_init=False):
        async with self.lock:
            self.busy = True
            try:
                self.c.execute("BEGIN")
                await self.pull(full, allow_init)
                self.c.commit()
                self.blocked = False
                self.warning = ""
            except BaseException:
                self.c.rollback()
                raise
            finally:
                self.busy = False

    async def checkpoint(self):
        rev = state(self.c, "head", ZERO)
        await self.push("snapshot", snapshot(self.c), rev)
        put(self.c, "last_snapshot", now())
        put(self.c, "count", 0)

    async def backup(self):
        async with self.lock:
            try:
                self.c.execute("BEGIN")
                await self.pull()
                await self.checkpoint()
                self.c.commit()
            except BaseException:
                self.c.rollback()
                raise

    async def change(self, fn, expected=None):
        async with self.lock:
            self.busy = True
            c = self.c
            try:
                require(not self.blocked, "Sync conflict")
                c.execute("BEGIN")
                await self.pull()
                c.commit()
                if expected:
                    require(expected == state(c, "head"), "Catalog changed")
                c.execute("BEGIN")
                e = Edit(c)
                result = fn(e)
                if not (e.changed or e.deleted):
                    c.rollback()
                    return result
                require(
                    not c.execute("PRAGMA foreign_key_check").fetchone(), "Broken links"
                )
                if any(not r["blob"] for r in e.changed.values()):
                    validate(c)
                await self.push("delta", e.delta(), uid())
                count = state(c, "count", 0) + 1
                put(c, "count", count)
                c.commit()
                if count >= 500 or now() - state(c, "last_snapshot", 0) >= 86400000:
                    try:
                        await self.checkpoint()
                        c.commit()
                    except Exception as ex:  # noqa: BLE001 - the delta is already committed
                        c.rollback()
                        self.warning = error_name(ex)
                return result
            except BaseException:
                c.rollback()
                raise
            finally:
                self.busy = False

    def export(self):
        return {"version": 1, "storage": self.remote.key, "data": snapshot(self.c)}

    async def restore_export(self, body, expected):
        require(
            body.get("storage") == self.remote.key and body.get("version") == 1,
            "Wrong storage",
        )

        # Restore as a separate subtree. Reuse verified, still referenced immutable blobs only.
        def merge(e):
            from .db import blob

            known = set()
            for b in body["data"]["blobs"]:
                require(blob(e.c, b["id"]) == b, "Missing document")
                known.add(b["id"])
            folder = e.create(None, "Restore", "keep")
            records = body["data"]["nodes"]
            ids = {r["id"]: uid() for r in records}
            for r in records:
                require(r["blob"] is None or r["blob"] in known)
                e.write(
                    {
                        **r,
                        "id": ids[r["id"]],
                        "parent": ids[r["parent"]] if r["parent"] else folder["id"],
                    }
                )
            validate(e.c)

        await self.change(merge, expected)
