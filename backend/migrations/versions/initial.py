from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    for sql in [
        "CREATE TABLE state(key TEXT PRIMARY KEY, value TEXT NOT NULL)",
        "CREATE TABLE blobs(id TEXT PRIMARY KEY, data TEXT NOT NULL)",
        """CREATE TABLE nodes(
        id TEXT PRIMARY KEY, parent TEXT REFERENCES nodes(id) DEFERRABLE INITIALLY DEFERRED,
        name TEXT NOT NULL, folded TEXT NOT NULL, original TEXT NOT NULL, blob TEXT REFERENCES blobs(id) DEFERRABLE INITIALLY DEFERRED,
        size INTEGER, mime TEXT, ext TEXT, kind TEXT, created INTEGER, modified INTEGER,
        favorite INTEGER, trash INTEGER, rev INTEGER)""",
        "CREATE INDEX children ON nodes(parent,trash,folded)",
        "CREATE INDEX refs ON nodes(blob)",
        "CREATE INDEX recent ON nodes(modified)",
        "CREATE VIRTUAL TABLE search USING fts5(folded,tokenize='trigram')",
        "CREATE TRIGGER ins AFTER INSERT ON nodes BEGIN INSERT INTO search(rowid,folded) VALUES(new.rowid,new.folded); END",
        "CREATE TRIGGER del AFTER DELETE ON nodes BEGIN DELETE FROM search WHERE rowid=old.rowid; END",
        "CREATE TRIGGER ren AFTER UPDATE OF folded ON nodes BEGIN UPDATE search SET folded=new.folded WHERE rowid=new.rowid; END",
        "CREATE TABLE missing(id TEXT PRIMARY KEY)",
        "CREATE TABLE pending(id TEXT PRIMARY KEY,data TEXT NOT NULL)",
    ]:
        op.execute(sql)
