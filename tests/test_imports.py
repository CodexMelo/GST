def test_imports():
    import gst
    from gst.audio_capture.capture import AudioCapture
    from gst.speech_recognition.recognizer import WhisperRecognizer, StreamRecognizer
    from gst.translation.translator import NLLBTranslator
    from gst.subtitle_engine.engine import SubtitleEngine
    from gst.overlay.overlay_window import OverlayWindow
    from gst.hardware.detector import system_summary
    from gst.settings.settings import Settings
    from gst.database.db import Database
    from gst.interface.main_window import MainWindow
    from gst.pipeline import Pipeline
    from gst.hotkeys import GlobalHotkeys
