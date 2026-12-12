import sys, os, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gst.settings.settings import Settings


def test_settings_defaults_and_persist():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "cfg.json")
    s = Settings(path=p)
    assert s.get("overlay", "font_size") == 24
    s.set("overlay", "font_size", value=30)
    s2 = Settings(path=p)
    assert s2.get("overlay", "font_size") == 30


def test_corrupt_config_is_backed_up_and_save_is_atomic():
    import glob
    d = tempfile.mkdtemp()
    p = os.path.join(d, "cfg.json")
    with open(p, "w") as f:
        f.write("{ isto não é json")
    s = Settings(path=p)
    assert s.get("overlay", "font_size") == 24
    assert glob.glob(p + ".corrompido-*")
    assert s.save() is True
    assert not glob.glob(os.path.join(d, "*.tmp"))
