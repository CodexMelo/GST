import pytest

from gst.translation.translator import NLLBTranslator, LANG_TO_NLLB


def test_nllb_codes_are_valid():
    mod = pytest.importorskip("transformers.models.nllb.tokenization_nllb")
    invalid = sorted({c for c in LANG_TO_NLLB.values() if c not in mod.FAIRSEQ_LANGUAGE_CODES})
    assert invalid == []


def test_protect_and_restore_names():
    text, names = NLLBTranslator._protect_names("I met John Smith at NASA")
    assert "John Smith" not in text and "NASA" not in text
    assert NLLBTranslator._restore_names(text, names) == "I met John Smith at NASA"
    assert NLLBTranslator._restore_names("marcadores perdidos", names) is None


def test_all_caps_speech_not_protected():
    text, names = NLLBTranslator._protect_names("GET DOWN NOW")
    assert names == {} and text == "GET DOWN NOW"


def test_same_language_skips_model():
    t = NLLBTranslator(model_name="dummy", device="cpu", target_lang="pt")
    t._ensure = lambda: (_ for _ in ()).throw(AssertionError("não deveria carregar modelo"))
    assert t.translate("Olá, mundo", "pt") == "Olá, mundo"


def test_cache_cleared_when_target_changes_and_is_bounded():
    t = NLLBTranslator(model_name="dummy", device="cpu")
    t._ensure = lambda: (_ for _ in ()).throw(RuntimeError("sem modelo"))
    t.translate("hello", "en")
    assert t._cache
    t.configure("es")
    assert not t._cache
    for i in range(700):
        t.translate(f"texto {i}", "en")
    assert len(t._cache) <= 512
