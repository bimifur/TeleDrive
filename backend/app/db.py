import json
import mimetypes
import re
import sqlite3
import time
import unicodedata
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, create_engine


def uid():
    return uuid.uuid4().hex


def now():
    return int(time.time() * 1000)


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


def fold(name):
    return unicodedata.normalize("NFC", name).casefold()


class Problem(Exception):
    pass


def require(test, reason="Invalid data"):
    if not test:
        raise Problem(reason)


def safe(name):
    require(
        isinstance(name, str)
        and name
        and len(name.encode("utf-16-le")) <= 510
        and name == name.rstrip(" .")
        and not re.search(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e\u2066-\u2069]', name)
        and not re.match(
            r"^(con(in\$|out\$)?|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]) *(?:\.|$)",
            name,
            re.IGNORECASE,
        ),
        "Invalid name",
    )
    return name


def classify(name):
    ext = Path(name).suffix.lower().lstrip(".")
    mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    kind = mime.split("/")[0]
    if ext in ("zip", "7z", "rar", "tar", "gz", "bz2", "xz"):
        kind = "archive"
    elif kind not in ("image", "video", "audio"):
        kind = "document"
    return {"ext": ext, "mime": mime, "kind": kind}


def open_db(path):
    c = sqlite3.connect(path)
    c.execute("PRAGMA foreign_keys=ON")
    c.execute("PRAGMA recursive_triggers=ON")
    c.row_factory = sqlite3.Row
    return c


def migrate(path):
    engine = create_engine(URL.create("sqlite", database=str(path)))
    cfg = Config()
    cfg.set_main_option(
        "script_location", str(Path(__file__).resolve().parents[1] / "migrations")
    )
    with engine.begin() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        cfg.attributes["connection"] = conn
        command.upgrade(cfg, "head")
    engine.dispose()
    return open_db(path)


def state(c, key, default=None):
    row = c.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
    return json.loads(row[0]) if row else default


def put(c, key, value):
    c.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (key, dump(value)))


def node(c, id):
    row = c.execute("SELECT * FROM nodes WHERE id=?", (id,)).fetchone()
    require(row, "Not found")
    return dict(row)


def blob(c, id):
    row = c.execute("SELECT data FROM blobs WHERE id=?", (id,)).fetchone()
    require(row, "Not found")
    return json.loads(row[0])


def trail(c, parent):
    path = []
    while parent:
        row = node(c, parent)
        require(
            not row["blob"] and not row["trash"] and len(path) < 256, "Invalid folder"
        )
        path.append(row)
        parent = row["parent"]
    return path[::-1]


def children(c, id):
    return [
        dict(r)
        for r in c.execute("SELECT * FROM nodes WHERE parent IS ? AND trash=0", (id,))
    ]


def roots(c, ids):
    chosen = set(ids)
    require(chosen and None not in chosen)
    return [
        row
        for row in (node(c, i) for i in dict.fromkeys(ids))
        if not any(p["id"] in chosen for p in trail(c, row["parent"]))
    ]


def browse(
    c,
    section="files",
    parent=None,
    q="",
    kind="",
    ext="",
    low=0,
    high=2**63 - 1,
    since=0,
    until=2**63 - 1,
    sort="name",
    desc=False,
    offset=0,
    limit=150,
):
    path = trail(c, parent)
    filters = ["trash=?"]
    args = [int(section == "trash")]
    if section == "files":
        filters.append("parent IS ?")
        args.append(parent)
    elif section == "favorite":
        filters.append("favorite=1")
    elif section == "home":
        sort, desc = "modified", True
        filters.append("(favorite=1 OR parent IS NULL)")
    elif section == "recent":
        sort, desc = "modified", True
        filters.append("blob IS NOT NULL")
    elif section in ("image", "audio", "video", "document", "archive"):
        kind = section
    if kind:
        filters.append("kind=?")
        args.append(kind)
    if ext:
        filters.append("ext=?")
        args.append(ext.lower().lstrip("."))
    if q:
        if len(fold(q)) >= 3:
            filters.append("n.rowid IN (SELECT rowid FROM search WHERE search MATCH ?)")
            args.append('"' + fold(q).replace('"', '""') + '"')
        else:
            filters.append("instr(folded,?)>0")
            args.append(fold(q))
    filters.extend(["size BETWEEN ? AND ?", "modified BETWEEN ? AND ?"])
    args.extend([low, high, since, until])
    order = {
        "name": "folded",
        "size": "size",
        "type": "ext",
        "created": "created",
        "modified": "modified",
    }.get(sort, "folded")
    sql = " FROM nodes n WHERE " + " AND ".join(filters)
    total = c.execute("SELECT count(*)" + sql, args).fetchone()[0]
    rows = c.execute(
        "SELECT *,blob IN (SELECT id FROM missing) AS missing"
        + sql
        + " ORDER BY (blob IS NOT NULL),"
        + order
        + (" DESC" if desc else "")
        + ", id LIMIT ? OFFSET ?",
        [*args, limit, offset],
    )
    return {"items": [dict(r) for r in rows], "total": total, "path": path}


class Edit:
    def __init__(self, c):
        self.c = c
        self.changed = {}
        self.deleted = []
        self.add = {}
        self.remove = []
        self.result = []

    def write(self, r):
        r.update(folded=fold(safe(r["name"])), modified=now(), rev=r.get("rev", 0) + 1)
        if r["blob"]:
            r.update(classify(r["name"]))
        self.c.execute(
            "INSERT OR REPLACE INTO nodes VALUES(:id,:parent,:name,:folded,:original,:blob,:size,:mime,:ext,:kind,:created,:modified,:favorite,:trash,:rev)",
            r,
        )
        self.changed[r["id"]] = r
        return r

    def free(self, parent, name, mode, exclude=""):
        safe(name)
        candidate = name
        count = 1
        while True:
            existing = self.c.execute(
                "SELECT id FROM nodes WHERE parent IS ? AND folded=? AND trash=0 AND id<>?",
                (parent, fold(candidate), exclude),
            ).fetchone()
            if not existing:
                return candidate
            if mode == "skip":
                return None
            if mode == "replace":
                require(node(self.c, existing[0])["blob"], "Folder exists")
                self.trash(node(self.c, existing[0]), 1)
                return name
            require(mode == "keep", "Name conflict")
            count += 1
            candidate = f"{Path(name).stem} ({count}){Path(name).suffix}"

    def create(self, parent, name, mode="error", data=None):
        require(len(trail(self.c, parent)) < 255, "Invalid folder")
        title = self.free(parent, name, mode)
        if not title:
            return
        if data:
            self.add[data["id"]] = data
            self.c.execute("INSERT INTO blobs VALUES(?,?)", (data["id"], dump(data)))
        return self.write(
            {
                "id": uid(),
                "parent": parent,
                "name": title,
                "original": name,
                "blob": data["id"] if data else None,
                "size": data["size"] if data else 0,
                "mime": "",
                "ext": "",
                "kind": "folder",
                "created": now(),
                "favorite": 0,
                "trash": 0,
            }
        )

    def upload(self, parent, path, data, mode):
        for name in path[:-1]:
            row = self.c.execute(
                "SELECT id FROM nodes WHERE parent IS ? AND folded=? AND trash=0 AND blob IS NULL",
                (parent, fold(safe(name))),
            ).fetchone()
            parent = row[0] if row else self.create(parent, name)["id"]
        return self.create(parent, path[-1], mode, data)

    def trash(self, row, flag):
        # 1 is an independently trashed root. 2 inherits deletion from a parent.
        before = 2 if flag == 0 else 0
        self.write({**row, "trash": flag})
        for item in self.c.execute(
            "SELECT * FROM nodes WHERE parent=? AND trash=?", (row["id"], before)
        ).fetchall():
            self.trash(dict(item), 2 if flag else 0)

    def purge(self, row):
        for item in self.c.execute(
            "SELECT * FROM nodes WHERE parent=?", (row["id"],)
        ).fetchall():
            if item["trash"] == 1:
                self.write({**dict(item), "parent": None})
            else:
                self.purge(dict(item))
        self.deleted.append(row["id"])
        self.c.execute("DELETE FROM nodes WHERE id=?", (row["id"],))
        if (
            row["blob"]
            and not self.c.execute(
                "SELECT 1 FROM nodes WHERE blob=?", (row["blob"],)
            ).fetchone()
        ):
            self.remove.append(row["blob"])
            self.c.execute("DELETE FROM blobs WHERE id=?", (row["blob"],))

    def copy(self, row, parent, name):
        require(len(trail(self.c, parent)) < 255, "Invalid folder")
        new = self.write(
            {
                **row,
                "id": uid(),
                "parent": parent,
                "name": name,
                "created": now(),
                "rev": 0,
            }
        )
        for child in children(self.c, row["id"]):
            self.copy(child, new["id"], child["name"])

    def apply(self, action, ids, parent, name, mode, confirm):
        if action == "mkdir":
            return self.create(parent, name, mode)
        selected = (
            [node(self.c, i) for i in dict.fromkeys(ids)]
            if action in ("restore", "purge")
            else roots(self.c, ids)
        )
        for row in selected:
            require(row["trash"] == int(action in ("restore", "purge")), "Wrong state")
            if action == "favorite":
                self.write({**row, "favorite": 1 - row["favorite"]})
            elif action == "trash":
                self.trash(row, 1)
            elif action == "purge":
                require(confirm, "Confirm deletion")
                self.purge(node(self.c, row["id"]))
            elif action == "restore":
                row = node(self.c, row["id"])
                dest = row["parent"]
                if dest and node(self.c, dest)["trash"]:
                    dest = None
                new = self.free(dest, row["name"], mode)
                if new:
                    self.trash({**row, "name": new, "parent": dest}, 0)
            elif action in ("rename", "move", "copy"):
                dest = row["parent"] if action == "rename" else parent
                require(
                    row["id"] not in {p["id"] for p in trail(self.c, dest)},
                    "Invalid folder",
                )
                new = self.free(
                    dest,
                    name if action == "rename" else row["name"],
                    mode,
                    "" if action == "copy" else row["id"],
                )
                if new:
                    if action == "copy":
                        self.copy(row, dest, new)
                    else:
                        self.write({**row, "parent": dest, "name": new})
            else:
                raise Problem("Invalid action")

    def delta(self):
        return {
            "nodes": list(self.changed.values()),
            "deleted": self.deleted,
            "blobs": list(self.add.values()),
            "removed": self.remove,
        }
