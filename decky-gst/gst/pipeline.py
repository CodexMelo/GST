"""Orquestração do pipeline de captura -> reconhecimento -> tradução -> legendas."""
from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, Optional

from .audio_capture.capture import AudioCapture
from .database.db import Database
from .hardware.detector import recommend_device
from .settings.settings import Settings
from .speech_recognition.recognizer import StreamRecognizer, WhisperRecognizer
from .subtitle_engine.engine import SubtitleEngine
from .translation.translator import NLLBTranslator

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        db: Optional[Database] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_language: Optional[Callable[[str], None]] = None,
        on_subtitle: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        self.settings = settings
        self.db = db
        self.on_status = on_status
        self.on_language = on_language
        self.on_subtitle = on_subtitle
        self.on_error = on_error

        self.capture: Optional[AudioCapture] = None
        self.recognizer: Optional[WhisperRecognizer] = None
        self.stream: Optional[StreamRecognizer] = None
        self.translator: Optional[NLLBTranslator] = None
        self.subtitle_engine: Optional[SubtitleEngine] = None

        self._running = False
        self._state_lock = threading.Lock()
        self._trans_queue: "queue.Queue[tuple[str, str]]" = queue.Queue(maxsize=2)  # fala velha é descartada
        self._trans_thread: Optional[threading.Thread] = None
        self._session_stop = threading.Event()  # um evento por sessão start/stop
        self._rec_key = None
        self._trans_key = None

    @property
    def is_running(self) -> bool:
        return self._running

    # ------------------------------------------------------------- start/stop
    def start(self) -> None:
        with self._state_lock:
            if self._running:
                return
            self._running = True
        try:
            self._build()
        except Exception:
            self._running = False  # permite tentar de novo após falha
            raise

    def _build(self) -> None:
        rec_cfg = self.settings.get("recognition")
        audio_cfg = self.settings.get("audio")
        trans_cfg = self.settings.get("translation")
        ov_cfg = self.settings.get("overlay")
        models_path = self.settings.get("app", "models_path")
        hw = recommend_device()  # uma única detecção

        device_rec = rec_cfg.get("device") or hw.get("device", "cpu")
        compute_type = rec_cfg.get("compute_type") or hw.get("compute_type", "int8")
        whisper_model = rec_cfg.get("whisper_model") or "base"
        trans_device = trans_cfg.get("device") or hw.get("translation_device", "cpu")
        trans_model = trans_cfg.get("model_name", "facebook/nllb-200-distilled-600M")
        sample_rate = audio_cfg.get("sample_rate", 16000)

        # --- reaproveita modelos já carregados quando a configuração pesada não mudou
        rec_key = (whisper_model, device_rec, compute_type, models_path)
        if self.recognizer is None or rec_key != self._rec_key:
            if self.recognizer:
                self.recognizer.unload()
            self.recognizer = WhisperRecognizer(
                model_size=whisper_model,
                device=device_rec,
                compute_type=compute_type,
                language=rec_cfg.get("source_language", "auto"),
                models_path=models_path,
                beam_size=rec_cfg.get("beam_size", 1),
                vad_filter=rec_cfg.get("vad_filter", True),
                on_status=self._status,
                on_error=self._error,
            )
            self._rec_key = rec_key
        else:
            self.recognizer.language = rec_cfg.get("source_language", "auto")
            self.recognizer.beam_size = max(1, int(rec_cfg.get("beam_size", 1)))
            self.recognizer.vad_filter = bool(rec_cfg.get("vad_filter", True))

        trans_key = (trans_model, trans_device, models_path)
        target = trans_cfg.get("target_language", "pt")
        if self.translator is None or trans_key != self._trans_key:
            if self.translator:
                self.translator.unload()
            self.translator = NLLBTranslator(
                model_name=trans_model,
                device=trans_device,
                max_length=trans_cfg.get("max_length", 256),
                models_path=models_path,
                target_lang=target,
                beam_size=trans_cfg.get("beam_size", 1),
                on_status=self._status,
                on_error=self._error,
            )
            self._trans_key = trans_key
        else:
            self.translator.configure(target, trans_cfg.get("beam_size", 1), trans_cfg.get("max_length", 256))

        self.subtitle_engine = SubtitleEngine(
            max_lines=ov_cfg.get("max_lines", 2),
            duration_ms=ov_cfg.get("duration_ms", 4000),
            on_update=self._on_subtitle_update,
        )
        self.stream = StreamRecognizer(
            recognizer=self.recognizer,
            min_seconds=rec_cfg.get("min_seconds", 1.5),
            max_seconds=rec_cfg.get("max_seconds", 5.0),
            silence_rms=rec_cfg.get("silence_rms", 0.01),
            # fim de fala percebido mais cedo (antes: até 1 s de espera)
            silence_seconds=min(0.6, float(rec_cfg.get("silence_seconds", 0.6))),
            overlap_seconds=0.3,
            sample_rate=sample_rate,
            on_text=self._on_recognized,
            on_error=self._error,
        )
        self.capture = AudioCapture(
            device_name=audio_cfg.get("device_name"),
            sample_rate=sample_rate,
            chunk_seconds=min(0.25, float(audio_cfg.get("chunk_seconds", 0.25))),  # pedaços menores = reação mais rápida
            max_buffer_seconds=audio_cfg.get("buffer_seconds", 30.0),
            on_chunk=self.stream.feed,
            on_error=self._error,
            on_status=self._status,
        )

        stop = threading.Event()
        self._session_stop = stop
        while not self._trans_queue.empty():  # descarta sobras da sessão anterior
            try:
                self._trans_queue.get_nowait()
            except queue.Empty:
                break
        self._trans_thread = threading.Thread(target=self._trans_loop, args=(stop,), daemon=True, name="TransWorker")
        self._trans_thread.start()
        # modelos carregam em segundo plano: a UI não congela; captura só começa quando prontos
        threading.Thread(target=self._load_and_run, args=(stop,), daemon=True, name="ModelLoader").start()
        self._status("Carregando modelos...")

    def _load_and_run(self, stop: threading.Event) -> None:
        try:
            self.recognizer.preload()
            if stop.is_set():
                return
            self.translator.preload()
            if stop.is_set():
                return
            self.stream.start()
            self.capture.start()
            self._status("Captura iniciada.")
        except Exception as e:
            log.exception("Falha ao iniciar pipeline")
            self._error(e)
            self._status("Falha ao carregar modelos")
            self._running = False

    def stop(self) -> None:
        self._running = False
        self._session_stop.set()
        if self.capture:
            self.capture.stop()
        if self.stream:
            self.stream.stop()
        if self._trans_thread is not None and self._trans_thread is not threading.current_thread():
            self._trans_thread.join(timeout=5.0)
        self._trans_thread = None
        if self.subtitle_engine:
            self.subtitle_engine.clear()
        self._status("Captura interrompida.")

    # -------------------------------------------------------------- callbacks
    def _on_recognized(self, text: str, lang: str) -> None:
        if not text.strip():
            return
        if self.on_language:
            try:
                self.on_language(lang)
            except Exception:
                log.exception("on_language falhou")
        try:
            self._trans_queue.put_nowait((text, lang))
        except queue.Full:  # tradução atrasada: descarta a fala mais antiga
            try:
                self._trans_queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self._trans_queue.put_nowait((text, lang))
            except queue.Full:
                pass

    def _trans_loop(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                text, lang = self._trans_queue.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                translated = self.translator.translate(text, src_lang=lang or "auto")
            except Exception as e:
                self._error(e)
                translated = text
            if not translated or stop.is_set():
                continue
            self.subtitle_engine.push(translated)
            if self.db and self.settings.get("app", "history_enabled", default=True):
                try:
                    self.db.add_history(text, translated, lang,
                                        self.settings.get("translation", "target_language", default="pt"))
                except Exception:
                    log.exception("Falha ao gravar histórico")

    def _on_subtitle_update(self, text: str) -> None:
        if self.on_subtitle:
            try:
                self.on_subtitle(text)
            except Exception:
                log.exception("on_subtitle falhou")

    def _status(self, msg: str) -> None:
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                pass

    def _error(self, exc: Exception) -> None:
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                pass

    def unload_models(self) -> None:
        if self.recognizer:
            self.recognizer.unload()
        if self.translator:
            self.translator.unload()
        self._rec_key = self._trans_key = None
