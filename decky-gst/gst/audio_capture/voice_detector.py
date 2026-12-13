"""Detector de voz leve: diz quando alguém está falando no áudio do jogo.

Usado pelo modo "OCR só quando houver voz": o áudio não é transcrito (sem
Whisper), só serve de gatilho; quem lê e traduz é o OCR, a partir da legenda
do próprio jogo, que é mais precisa. Usa o Silero VAD (o mesmo do
faster-whisper, ~1 ms por trecho), que separa fala de música e efeitos
melhor que o volume do som.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

import numpy as np

log = logging.getLogger(__name__)

SR = 16000


class VoiceDetector:
    def __init__(self, device_name: Optional[str] = None, hold_seconds: float = 3.0,
                 threshold: float = 0.5, on_status: Optional[Callable[[str], None]] = None):
        self.device_name = device_name
        self.hold_seconds = hold_seconds  # continua "falando" um pouco depois (texto que fica na tela)
        self.threshold = threshold
        self.on_status = on_status
        self.last_voice = 0.0
        self.failed = False  # sem áudio/VAD: o OCR volta a ler sempre (não fica mudo)
        self._buf = np.zeros(0, dtype=np.float32)
        self._lock = threading.Lock()
        self._capture = None
        self._vad = None

    # ------------------------------------------------------------------
    def start(self) -> None:
        try:
            from faster_whisper.vad import get_vad_model
            self._vad = get_vad_model()
            from .capture import AudioCapture
            self._capture = AudioCapture(device_name=self.device_name, sample_rate=SR,
                                         chunk_seconds=0.25, max_buffer_seconds=5.0,
                                         on_chunk=self._feed, on_error=self._error)
            self._capture.start()
            self.failed = False
            log.info("Detector de voz ligado")
        except Exception as e:
            self._error(e)

    def stop(self) -> None:
        c, self._capture = self._capture, None
        if c is not None:
            try:
                c.stop()
            except Exception:
                pass

    def _error(self, e) -> None:
        if not self.failed:
            log.warning("Detector de voz indisponível (%s): OCR volta a ler sempre", e)
            if self.on_status:
                try:
                    self.on_status("Detector de voz indisponível: OCR lendo sempre")
                except Exception:
                    pass
        self.failed = True

    # ------------------------------------------------------------------
    def _speech_prob(self, audio: np.ndarray) -> float:
        n = len(audio) - len(audio) % 512
        if n <= 0:
            return 0.0
        probs = self._vad(audio[-n:])
        return float(np.max(probs)) if np.size(probs) else 0.0

    def _feed(self, chunk: np.ndarray) -> None:
        try:
            with self._lock:
                self._buf = np.concatenate([self._buf, chunk.astype(np.float32)])[-SR:]  # último 1 s
                audio = self._buf
            if self._speech_prob(audio[-SR // 2:]) >= self.threshold:
                self.last_voice = time.monotonic()
        except Exception as e:
            self._error(e)

    def active(self) -> bool:
        """True enquanto há fala (e até hold_seconds depois dela)."""
        if self.failed or self._capture is None:
            return True
        return time.monotonic() - self.last_voice < self.hold_seconds
