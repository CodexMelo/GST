"""Captura da tela pelo próprio gamescope (Steam Deck, modo jogo).

`gamescopectl screenshot arquivo.nv12.bin` grava a imagem final da tela em
NV12 cru (~20 ms, sem compressão). Funciona com qualquer jogo, inclusive tela
cheia Vulkan/DirectX (onde a janela X11 sai branca/preta), e NÃO inclui a
legenda do GST (overlay externo), então o OCR não lê a si mesmo.

Por que não o nó PipeWire "gamescope": o gamescope 3.16 cai (assert em
pipewire.cpp destroy_buffer) quando um leitor externo se desconecta do vídeo,
reiniciando o modo jogo. Este método não mantém conexão nenhuma.
"""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from typing import Optional

import numpy as np

try:
    import cv2
except Exception:  # pragma: no cover
    cv2 = None

log = logging.getLogger(__name__)

W, H = 1280, 800  # coordenadas das áreas (tela do Deck)
# resoluções possíveis da saída (tela do Deck ou monitor externo)
_SIZES = [(1280, 800), (1280, 720), (1920, 1080), (1920, 1200), (1600, 900),
          (2560, 1440), (2560, 1600), (3840, 2160), (1366, 768), (1680, 1050)]
_BY_BYTES = {w * h * 3 // 2: (w, h) for w, h in _SIZES}


def _clean_env():
    """Sem as bibliotecas do Python portátil (quebrariam programas do sistema)."""
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "PYTHONPATH", "PYTHONHOME", "LD_PRELOAD"):
        env.pop(k, None)
    env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return env


class GamescopeGrabber:
    MIN_AGE = 0.6  # no máximo ~1,7 capturas por segundo (cada uma custa um pouco ao gamescope)

    def __init__(self):
        self._lock = threading.Lock()
        self._frame: Optional[np.ndarray] = None
        self._frame_time = 0.0
        self._fail_until = 0.0
        d = "/dev/shm" if os.path.isdir("/dev/shm") else tempfile.gettempdir()
        self._path = os.path.join(d, f"gst-tela-{os.getpid()}.nv12.bin")

    @staticmethod
    def available() -> bool:
        return cv2 is not None and bool(shutil.which("gamescopectl"))

    def _capture(self) -> Optional[np.ndarray]:
        try:
            os.unlink(self._path)
        except FileNotFoundError:
            pass
        try:
            subprocess.run(["gamescopectl", "screenshot", self._path], env=_clean_env(),
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3)
        except Exception as e:
            log.warning("gamescopectl falhou: %s", e)
            return None
        # o gamescope grava o arquivo numa thread própria: espera ficar completo
        end = time.time() + 1.5
        last = -1
        while time.time() < end:
            try:
                n = os.path.getsize(self._path)
            except OSError:
                n = -1
            if n in _BY_BYTES and n == last:
                break
            last = n
            time.sleep(0.01)
        else:
            return None
        try:
            w, h = _BY_BYTES[last]
            raw = np.fromfile(self._path, np.uint8, count=last).reshape(h * 3 // 2, w)
            rgb = cv2.cvtColor(raw, cv2.COLOR_YUV2RGB_NV12)
            if (w, h) != (W, H):  # monitor externo: mesma escala da tela de seleção
                rgb = cv2.resize(rgb, (W, H), interpolation=cv2.INTER_AREA)
            return rgb
        except Exception as e:
            log.warning("Captura do gamescope ilegível: %s", e)
            return None
        finally:
            try:
                os.unlink(self._path)
            except OSError:
                pass

    def frame(self, max_age: Optional[float] = None) -> Optional[np.ndarray]:
        """Tela inteira (RGB, 1280x800); reaproveita a captura recente."""
        age = self.MIN_AGE if max_age is None else max_age
        with self._lock:
            now = time.time()
            if self._frame is not None and now - self._frame_time < age:
                return self._frame
            if now < self._fail_until:
                return None
            f = self._capture()
            if f is None:
                self._fail_until = now + 10  # não insiste: usa a janela X11 enquanto isso
                log.warning("Captura pelo gamescope indisponível; usando a janela do jogo")
                return None
            self._frame, self._frame_time = f, time.time()
            return f

    def grab(self, x: int, y: int, w: int, h: int) -> Optional[np.ndarray]:
        f = self.frame()
        if f is None:
            return None
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(W, int(x + w)), min(H, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return None
        return f[y0:y1, x0:x1].copy()

    def close(self):
        with self._lock:
            self._frame = None


_gs: Optional[GamescopeGrabber] = None


def get_gamescope_grabber() -> Optional[GamescopeGrabber]:
    global _gs
    if _gs is None:
        if not GamescopeGrabber.available():
            return None
        _gs = GamescopeGrabber()
    return _gs
