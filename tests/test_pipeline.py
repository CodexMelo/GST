import os
import tempfile
import time

import numpy as np
import pytest

import gst.pipeline as pl
from gst.settings.settings import Settings


class FakeRecognizer:
    def __init__(self, **kw):
        self.kw = kw
        self.language = kw.get("language")
        self.loaded = 0

    def preload(self):
        self.loaded += 1
        if self.kw.get("model_size") == "boom":
            raise RuntimeError("falha de download")

    def unload(self):
        pass


class FakeTranslator:
    def __init__(self, **kw):
        pass

    def preload(self):
        pass

    def configure(self, *a, **k):
        pass

    def translate(self, text, src_lang="auto"):
        return text.upper()

    def unload(self):
        pass


class FakeCapture:
    def __init__(self, **kw):
        self.on_chunk = kw["on_chunk"]

    def start(self):
        pass

    def stop(self):
        pass


@pytest.fixture
def pipe(monkeypatch):
    monkeypatch.setattr(pl, "WhisperRecognizer", FakeRecognizer)
    monkeypatch.setattr(pl, "NLLBTranslator", FakeTranslator)
    monkeypatch.setattr(pl, "AudioCapture", FakeCapture)
    s = Settings(path=os.path.join(tempfile.mkdtemp(), "c.json"))
    errors, subs = [], []
    p = pl.Pipeline(s, db=None, on_error=errors.append, on_subtitle=subs.append)
    p.errors, p.subs = errors, subs
    yield p
    p.stop()


def wait(cond, t=3.0):
    end = time.time() + t
    while time.time() < end and not cond():
        time.sleep(0.02)
    return cond()


def test_translation_flows_to_subtitle(pipe):
    pipe.start()
    assert wait(lambda: pipe.stream is not None and pipe.stream._thread is not None)
    pipe._on_recognized("hello there", "en")
    assert wait(lambda: any("HELLO" in s for s in pipe.subs))


def test_models_are_reused_between_sessions(pipe):
    pipe.start()
    wait(lambda: pipe.recognizer.loaded >= 1)
    first = pipe.recognizer
    pipe.stop()
    pipe.start()
    assert pipe.recognizer is first


def test_failed_load_allows_retry(pipe):
    pipe.settings.set("recognition", "whisper_model", value="boom", save=False)
    pipe.start()
    assert wait(lambda: not pipe.is_running and pipe.errors)
    pipe.stop()
    pipe.settings.set("recognition", "whisper_model", value="base", save=False)
    pipe.start()
    assert pipe.is_running
