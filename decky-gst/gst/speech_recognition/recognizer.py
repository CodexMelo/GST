"""Reconhecimento de voz com Faster-Whisper."""
from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, List, Optional, Tuple

import numpy as np

try:
    from faster_whisper import WhisperModel
except Exception:  # pragma: no cover
    WhisperModel = None

log = logging.getLogger(__name__)


def cuda_available() -> bool:
    """CUDA para o Whisper (ctranslate2 não depende do torch)."""
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        pass
    try:
        import torch
        return bool(torch.cuda.is_available())
    except Exception:
        return False


class WhisperRecognizer:
    # segmentos que o Whisper "alucina" em trechos sem fala
    NO_SPEECH_PROB = 0.6
    LOW_LOGPROB = -1.0

    def __init__(
        self,
        model_size: str = "base",
        device: str | None = None,
        compute_type: str | None = None,
        language: str = "auto",
        models_path: str | None = None,
        beam_size: int = 1,
        vad_filter: bool = True,
        on_result: Optional[Callable[[str, str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        self.model_size = model_size
        self.device = device or "cpu"
        if self.device == "cuda" and not cuda_available():
            self.device = "cpu"
        self.compute_type = compute_type or ("int8" if self.device == "cpu" else "float16")
        if self.device == "cpu" and self.compute_type in ("float16", "int8_float16"):
            self.compute_type = "int8"  # float16 não é suportado em CPU
        self.language = language
        self.models_path = models_path
        self.beam_size = max(1, int(beam_size))
        self.vad_filter = bool(vad_filter)
        self.on_result = on_result
        self.on_status = on_status
        self.on_error = on_error

        self._model = None
        self._lock = threading.Lock()        # carga/descarga do modelo
        self._infer_lock = threading.Lock()  # uma inferência por vez
        self._last_text = ""

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                log.exception("on_status falhou")

    def _emit_error(self, exc: Exception) -> None:
        log.error("Reconhecimento: %s", exc)
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                log.exception("on_error falhou")

    _HALLUCINATIONS = {
        "thank you", "thank you for watching", "thanks for watching", "subscribe",
        "like and subscribe", "please subscribe", "see you next time",
        "you", "the", "a", "uh", "um", "hmm", "music", "applause",
    }

    @staticmethod
    def _collapse_repeats(text: str) -> str:
        """"Desculpa, desculpa, desculpa." -> "Desculpa." e frases repetidas em
        sequência viram uma só (alucinação típica do Whisper em música)."""
        import re as _re
        if not text:
            return text
        parts = _re.findall(r"[^.!?…]+[.!?…]*", text)
        out = []
        for p in parts:
            p = p.strip()
            if p and (not out or p.lower().strip(" .!?…") != out[-1].lower().strip(" .!?…")):
                out.append(p)
        text = " ".join(out)
        # mesma palavra/expressão 3+ vezes seguidas, separada por vírgula/espaço
        return _re.sub(r"\b(\w+(?:\s+\w+){0,3})(?:[,\s]+\1\b){2,}", r"\1", text, flags=_re.I)

    @staticmethod
    def _is_hallucination(text: str) -> bool:
        t = " ".join(text.lower().split())
        if not t:
            return True
        if len(t) <= 2:
            return True
        words = t.split()
        if len(set(words)) == 1 and len(words) >= 3:
            return True
        if t in WhisperRecognizer._HALLUCINATIONS:
            return True
        for h in WhisperRecognizer._HALLUCINATIONS:
            if t == h or t.startswith(h + " ") or t.endswith(" " + h):
                return True
        return False

    def _ensure_model(self):
        with self._lock:
            if self._model is not None:
                return self._model
            if WhisperModel is None:
                raise RuntimeError("faster_whisper não está instalado.")
            self._emit_status(f"Carregando modelo Whisper: {self.model_size}")
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=self.compute_type,
                download_root=self.models_path,
                cpu_threads=3,  # medido no Deck: 3 = -25% de tempo; 4 não ganha mais
            )
            self._emit_status("Modelo Whisper carregado.")
            return self._model

    def preload(self) -> None:
        self._ensure_model()

    def transcribe(self, audio: np.ndarray, language: Optional[str] = None) -> Tuple[str, str]:
        """Transcreve um array de áudio (16kHz mono float32). Retorna (texto, idioma)."""
        if audio is None or len(audio) == 0:
            return "", ""
        lang = language if language and language != "auto" else None
        if lang is None and self.language and self.language != "auto":
            lang = self.language
        try:
            model = self._ensure_model()  # dentro do try: falha de download não derruba a thread
            with self._infer_lock:
                segments, info = model.transcribe(
                    audio,
                    language=lang,
                    beam_size=self.beam_size,
                    vad_filter=self.vad_filter,
                    condition_on_previous_text=False,
                    # sem "segunda tentativa" com outras temperaturas: em música/ruído
                    # o Whisper refazia o trecho várias vezes (segundos perdidos)
                    temperature=0.0,
                )
                texts = []
                for seg in segments:
                    t = (seg.text or "").strip()
                    if not t:
                        continue
                    nsp = getattr(seg, "no_speech_prob", 0.0) or 0.0
                    lp = getattr(seg, "avg_logprob", 0.0) or 0.0
                    if nsp > self.NO_SPEECH_PROB and lp < self.LOW_LOGPROB:
                        continue
                    if (getattr(seg, "compression_ratio", 0.0) or 0.0) > 2.4:
                        continue  # texto repetitivo = alucinação
                    texts.append(t)
            text = self._collapse_repeats(" ".join(texts).strip())
            # filtra alucinações comuns do Whisper em ruídos/efeitos sonoros
            if text and self._is_hallucination(text):
                text = ""
            detected = lang or (getattr(info, "language", "") or "")
            if text and text == self._last_text:
                return "", detected
            if text:
                self._last_text = text
            return text, detected
        except Exception as e:
            self._emit_error(e)
            return "", ""

    def unload(self) -> None:
        with self._lock:
            self._model = None


class StreamRecognizer:
    """Consome chunks de áudio e emite transcrições com baixa latência.

    Segmenta por silêncio (energia RMS) e por tempo máximo. Trechos sem fala
    são descartados antes de chegar ao Whisper (evita alucinações e CPU/GPU à toa).
    A fila é limitada: se o Whisper ficar mais lento que o tempo real, os chunks
    mais antigos são descartados em vez de acumular latência indefinidamente.
    """

    def __init__(
        self,
        recognizer: WhisperRecognizer,
        min_seconds: float = 1.5,
        max_seconds: float = 5.0,
        silence_rms: float = 0.01,
        silence_seconds: float = 0.8,
        overlap_seconds: float = 0.3,
        sample_rate: int = 16000,
        max_queue_seconds: float = 30.0,
        on_text: Optional[Callable[[str, str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        self.recognizer = recognizer
        self.min_seconds = min_seconds
        self.max_seconds = max(max_seconds, min_seconds)
        self.silence_rms = silence_rms
        self.silence_seconds = silence_seconds
        self.overlap_seconds = overlap_seconds
        self.sample_rate = sample_rate
        self.max_queue_seconds = max_queue_seconds
        self.on_text = on_text
        self.on_error = on_error
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._queue: "queue.Queue[np.ndarray]" = queue.Queue()
        self._queued_seconds = 0.0
        self._reset_buffer()

    def _reset_buffer(self) -> None:
        self._buffer: List[np.ndarray] = []
        self._buffer_seconds = 0.0
        self._silence_seconds_run = 0.0
        self._has_speech = False

    def feed(self, chunk: np.ndarray) -> None:
        # descarta os mais antigos quando há backlog
        self._queue.put(chunk)
        self._queued_seconds += len(chunk) / self.sample_rate
        while self._queued_seconds > self.max_queue_seconds:
            try:
                old = self._queue.get_nowait()
            except queue.Empty:
                break
            self._queued_seconds -= len(old) / self.sample_rate
            log.warning("Backlog de áudio: descartando chunk antigo (Whisper abaixo do tempo real).")

    def start(self) -> None:
        self._stop.clear()
        self._reset_buffer()
        t = threading.Thread(target=self._run, daemon=True, name="StreamRecognizer")
        t.start()          # inicia antes de publicar: stop() concorrente nunca vê thread não iniciada
        self._thread = t

    def stop(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=5.0)
        self._thread = None

    @staticmethod
    def _rms(a: np.ndarray) -> float:
        if a is None or len(a) == 0:
            return 0.0
        return float(np.sqrt(np.mean(a.astype(np.float32) ** 2)))

    def _flush(self, continuing: bool) -> None:
        audio = np.concatenate(self._buffer)
        text, lang = self.recognizer.transcribe(audio)
        if text and self.on_text:
            try:
                self.on_text(text, lang)
            except Exception:
                log.exception("on_text falhou")
        keep = int(self.overlap_seconds * self.sample_rate)
        if continuing and keep > 0 and len(audio) > keep:
            # corte por tempo máximo com fala em andamento: mantém um pouco de contexto
            tail = audio[-keep:]
            self._buffer = [tail]
            self._buffer_seconds = len(tail) / self.sample_rate
            self._silence_seconds_run = 0.0
            self._has_speech = True
        else:
            self._reset_buffer()

    def _process(self, chunk: np.ndarray) -> None:
        dur = len(chunk) / self.sample_rate
        if self._rms(chunk) >= self.silence_rms:
            self._has_speech = True
            self._silence_seconds_run = 0.0
        else:
            self._silence_seconds_run += dur

        if not self._has_speech:
            # silêncio antes da fala: guarda só o último chunk como pré-roll
            self._buffer = [chunk]
            self._buffer_seconds = dur
            return

        self._buffer.append(chunk)
        self._buffer_seconds += dur
        end_of_speech = (
            self._silence_seconds_run >= self.silence_seconds
            and self._buffer_seconds >= self.min_seconds
        )
        too_long = self._buffer_seconds >= self.max_seconds
        if end_of_speech or too_long:
            self._flush(continuing=too_long and not end_of_speech)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                chunk = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            self._queued_seconds = max(0.0, self._queued_seconds - len(chunk) / self.sample_rate)
            try:
                self._process(chunk)
            except Exception as e:  # a thread nunca deve morrer silenciosamente
                log.exception("StreamRecognizer")
                self._reset_buffer()
                if self.on_error:
                    try:
                        self.on_error(e)
                    except Exception:
                        pass
