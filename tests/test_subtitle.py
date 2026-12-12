import time

from gst.subtitle_engine.engine import SubtitleEngine


def test_subtitle_dedup_and_wrap():
    updates = []
    e = SubtitleEngine(max_lines=2, duration_ms=100, on_update=updates.append)
    e.push("Hello world this is a test subtitle line")
    assert updates and updates[-1] != ""
    last = updates[-1]
    e.push("Hello world this is a test subtitle line")
    assert updates[-1] == last
    e.push("Another subtitle")
    assert "Another" in updates[-1]
    e.clear()


def test_long_text_is_paginated_not_truncated():
    e = SubtitleEngine(max_lines=2, duration_ms=1000, line_chars=20)
    words = [f"palavra{i}" for i in range(30)]
    e.push(" ".join(words))
    pages = e._pages
    assert len(pages) > 1
    assert all(p.count("\n") < 2 for p in pages)
    assert " ".join(" ".join(pages).split()) == " ".join(words)  # nenhuma palavra perdida
    e.clear()


def test_same_text_shows_again_after_expiry():
    updates = []
    e = SubtitleEngine(duration_ms=100, on_update=updates.append)
    e.push("Sim.")
    time.sleep(0.4)
    assert updates[-1] == ""
    e.push("Sim.")
    assert updates[-1] == "Sim."
    e.clear()


def test_stale_timer_does_not_clear_new_subtitle():
    updates = []
    e = SubtitleEngine(duration_ms=150, on_update=updates.append)
    e.push("um")
    time.sleep(0.1)
    e.push("dois")
    time.sleep(0.1)  # o timer de "um" venceria aqui
    assert e.current == "dois"
    e.clear()
