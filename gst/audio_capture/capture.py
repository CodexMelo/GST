"""Captura contínua de áudio do sistema (loopback WASAPI via soundcard)."""
from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, Optional

import numpy as np

from .device_manager import get_capture_microphone

log = logging.getLogger(__name__)


class AudioCapture:
    RETRY_SECONDS = 3.0

    def __init__(
        self,
        device_name: Optional[str] = None,
        sample_rate: int = 16000,
        chunk_seconds: float = 0.5,
        max_buffer_seconds: float = 30.0,
        on_chunk: Optional[Callable[[np.ndarray], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ):
        self.device_name = device_name
        self.sample_rate = sample_rate
        self.chunk_seconds = chunk_seconds
        self.max_buffer_seconds = max_buffer_seconds
        self.on_chunk = on_chunk
        self.on_error = on_error
        self.on_status = on_status

        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._running = False
        self._mic = None
        self.queue: "queue.Queue[np.ndarray]" = queue.Queue(
            maxsize=int(max_buffer_seconds / chunk_seconds) + 2
        )

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        t = threading.Thread(target=self._run, daemon=True, name="AudioCapture")
        t.start()
        self._thread = t

    def stop(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive():
            t.join(timeout=5.0)
        self._thread = None
        self._running = False
        self._mic = None

    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                log.exception("on_status falhou")

    def _emit_error(self, exc: Exception) -> None:
        log.error("Captura: %s", exc)
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                log.exception("on_error falhou")

    def _enqueue(self, mono: np.ndarray) -> None:
        """Fila interna limitada: descarta o mais antigo se estiver cheia."""
        try:
            self.queue.put_nowait(mono)
        except queue.Full:
            try:
                self.queue.get_nowait()
            except queue.Empty:
                pass
            try:
                self.queue.put_nowait(mono)
            except queue.Full:
                pass

    def _record_loop(self) -> None:
        mic = get_capture_microphone(self.device_name)
        if mic is None:
            raise RuntimeError("Nenhum dispositivo de áudio encontrado.")
        self._mic = mic
        self._running = True
        self._emit_status(f"Capturando: {mic.name}")
        chunk_frames = int(self.sample_rate * self.chunk_seconds)
        with mic.recorder(samplerate=self.sample_rate) as rec:
            while not self._stop.is_set():
                data = rec.record(numframes=chunk_frames)
                if data is None or len(data) == 0:
                    continue
                mono = data.mean(axis=1).astype(np.float32) if data.ndim > 1 else data.astype(np.float32)
                self._enqueue(mono)
                if self.on_chunk:
                    try:
                        self.on_chunk(mono)
                    except Exception as e:
                        self._emit_error(e)

    def _run(self) -> None:
        """Grava; se o dispositivo cair (troca de saída, fone removido), tenta de novo."""
        last_msg = None
        try:
            while not self._stop.is_set():
                try:
                    self._record_loop()
                    break
                except Exception as e:
                    self._running = False
                    if str(e) != last_msg:  # evita spam de log a cada retry
                        self._emit_error(e)
                        last_msg = str(e)
                    self._emit_status("Erro na captura — tentando reconectar...")
                    self._stop.wait(self.RETRY_SECONDS)
        finally:
            self._running = False

    def get_chunk(self, timeout: float = 0.1) -> Optional[np.ndarray]:
        try:
            return self.queue.get(timeout=timeout)
        except queue.Empty:
            return None
