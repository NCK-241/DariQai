"""Restore a private SQLite demo snapshot before starting the Render service."""
import base64
import gzip
import os
from pathlib import Path
import sqlite3

secret = Path("/etc/secrets/dariqai-snapshot.txt")
if os.environ.get("DARIQAI_SNAPSHOT_PATH"):
    secret = Path(os.environ["DARIQAI_SNAPSHOT_PATH"])
data = Path(os.environ.setdefault("DARIQAI_DATA", str(Path(__file__).parent / "data")))
data.mkdir(parents=True, exist_ok=True)
database = data / "dariqai.sqlite3"
if not database.exists():
    temp = data / "dariqai.sqlite3.restore"
    temp.write_bytes(gzip.decompress(base64.b64decode(b"".join(secret.read_bytes().split()), validate=True)))
    with sqlite3.connect(temp) as db:
        assert db.execute("pragma integrity_check").fetchone() == ("ok",)
        counts = tuple(db.execute("select count(*) from " + t).fetchone()[0]
                       for t in ("medicines", "pharmacies", "offers", "users", "bookings"))
        assert counts == (96, 12, 1152, 2, 1), counts
    db.close()
    temp.replace(database)
    print("DariQai snapshot restored (medicines/pharmacies/offers/users/bookings):", counts, flush=True)

from main import app
