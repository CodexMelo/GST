import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gst.translation.translator import NLLBTranslator


def test_cache_dedup():
    t = NLLBTranslator(model_name="dummy", device="cpu")
    # force fallback by monkeypatching _ensure to raise
    def boom():
        raise RuntimeError("no model")
    t._ensure = boom
    r1 = t.translate("hello", "en")
    r2 = t.translate("hello", "en")
    # fallback returns original; cache should make second identical
    assert r1 == r2 == "hello"
    # stats
    assert "en::hello" in t._cache
