"""Import this before ``app`` or ``tnhr``. The tests must never open the real data.sqlite3."""
import os
import tempfile

os.environ["TNHR_DB"] = os.path.join(tempfile.mkdtemp(), "test.sqlite3")
os.environ.pop("TNHR_DEMO", None)
