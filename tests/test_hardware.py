import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gst.hardware.detector import system_summary, recommend_device


def test_system_summary():
    s = system_summary()
    assert "cpu" in s and "ram" in s and "gpu" in s
    assert "recommendation" in s
    r = s["recommendation"]
    assert r["device"] in ("cpu", "cuda")
    assert r["whisper_model"] in ("tiny", "base", "small", "medium", "large-v3")


def test_recommend_device():
    r = recommend_device()
    assert "device" in r and "compute_type" in r
