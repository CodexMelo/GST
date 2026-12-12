import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gst.database.db import Database


def test_db_history():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "t.db")
    db = Database(path=p)
    db.add_history("hello", "ola", "en", "pt")
    rows = db.recent_history(10)
    assert len(rows) == 1
    assert rows[0]["translated_text"] == "ola"
    db.set_kv("k", "v")
    assert db.get_kv("k") == "v"
    db.clear_history()
    assert db.recent_history(10) == []
    db.close()
