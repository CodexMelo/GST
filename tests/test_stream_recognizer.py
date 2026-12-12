import numpy as np

from gst.speech_recognition.recognizer import StreamRecognizer


class FakeRec:
    def __init__(self):
        self.calls = []

    def transcribe(self, audio):
        self.calls.append(len(audio))
        return "fala", "en"


def make(rec, got):
    return StreamRecognizer(rec, min_seconds=1.0, max_seconds=3.0, silence_seconds=0.5,
                            sample_rate=1000, on_text=lambda t, l: got.append(t))


def chunk(level, seconds=0.5):
    return np.full(int(1000 * seconds), level, dtype=np.float32)


def test_pure_silence_never_reaches_whisper():
    rec, got = FakeRec(), []
    s = make(rec, got)
    for _ in range(40):
        s._process(chunk(0.0))
    assert rec.calls == [] and got == []


def test_speech_flushes_after_silence():
    rec, got = FakeRec(), []
    s = make(rec, got)
    for _ in range(3):
        s._process(chunk(0.2))
    assert rec.calls == []          # ainda falando
    s._process(chunk(0.0))
    s._process(chunk(0.0))          # 1s de silêncio >= 0.5s
    assert len(rec.calls) == 1 and got == ["fala"]


def test_max_seconds_cuts_continuous_speech_and_keeps_context():
    rec, got = FakeRec(), []
    s = make(rec, got)
    for _ in range(6):              # 3s de fala contínua
        s._process(chunk(0.2))
    assert len(rec.calls) == 1
    assert s._has_speech and s._buffer_seconds > 0


def test_backlog_is_bounded():
    s = StreamRecognizer(FakeRec(), sample_rate=1000, max_queue_seconds=5.0)
    for _ in range(100):
        s.feed(chunk(0.1, 1.0))
    assert s._queue.qsize() <= 6
