from gst.hotkeys import to_pynput


def test_to_pynput():
    assert to_pynput("Ctrl+Shift+O") == "<ctrl>+<shift>+o"
    assert to_pynput("Alt+F5") == "<alt>+<f5>"
