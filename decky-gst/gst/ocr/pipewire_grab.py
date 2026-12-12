"""Captura da tela pelo PipeWire do gamescope (Steam Deck, modo jogo).

A captura por janela X11 (x11_grab) só funciona em jogos que desenham pela
janela X11. Jogos em tela cheia com Vulkan/DirectX (DXVK/VKD3D no Proton)
entregam a imagem direto ao gamescope, e a janela X11 sai branca/preta.

O gamescope publica a imagem final da tela num nó PipeWire chamado
"gamescope" (o mesmo que a gravação de jogo do Steam usa). Um processo
gst-launch-1.0 (vem no SteamOS) lê esse nó a 2 quadros/s e entrega RGB cru;
uma thread guarda só o quadro mais recente. As coordenadas do quadro são as
da tela (1280x800), já com as faixas pretas — iguais às da seleção de área.
A legenda do próprio GST (overlay externo) não aparece nesse vídeo.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from typing import Optional

import numpy as np

log = logging.getLogger(__name__)

W, H = 1280, 800
FRAME = W * H * 3


def _clean_env():
    """Ambiente para programas do sistema: sem as bibliotecas do Python portátil
    (LD_LIBRARY_PATH), que quebrariam o GStreamer do SteamOS."""
    env = dict(os.environ)
    for k in ("LD_LIBRARY_PATH", "PYTHONPATH", "PYTHONHOME", "LD_PRELOAD"):
        env.pop(k, None)
    return env


def find_gamescope_node() -> Optional[int]:
    if not shutil.which("pw-dump"):
        return None
    try:
        out = subprocess.run(["pw-dump"], capture_output=True, timeout=5, env=_clean_env()).stdout
        for o in json.loads(out or b"[]"):
            props = (o.get("info") or {}).get("props") or {}
            if props.get("node.name") == "gamescope" and "Video" in str(props.get("media.class", "")):
                return int(o["id"])
    except Exception as e:
        log.warning("pw-dump falhou: %s", e)
    return None


class PipeWireGrabber:
    def __init__(self, fps: int = 2):
        self.fps = fps
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None
        self._frame: Optional[np.ndarray] = None
        self._frame_time = 0.0
        self._lock = threading.Lock()
        self._node: Optional[int] = None
        self._last_start = 0.0
        self._busy_until = 0.0  # canal ocupado (outro programa lendo): não insiste

    @staticmethod
    def available() -> bool:
        return bool(shutil.which("gst-launch-1.0")) and find_gamescope_node() is not None

    def _start(self) -> bool:
        if self._proc is not None and self._proc.poll() is None:
            return True
        if time.time() < self._busy_until:
            return False
        if time.time() - self._last_start < 3:  # não fica reiniciando sem parar
            return False
        self._last_start = time.time()
        self._node = find_gamescope_node()
        if self._node is None or not shutil.which("gst-launch-1.0"):
            return False
        cmd = ["gst-launch-1.0", "-q",
               "pipewiresrc", f"path={self._node}", "do-timestamp=true", "keepalive-time=1000", "!",
               "videorate", "drop-only=true", "!", f"video/x-raw,framerate={self.fps}/1", "!",
               "videoconvert", "!", "videoscale", "!",
               f"video/x-raw,format=RGB,width={W},height={H}", "!",
               "fdsink", "fd=1", "sync=false"]
        try:
            self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                          stdin=subprocess.DEVNULL, env=_clean_env(), bufsize=0)
        except Exception as e:
            log.warning("gst-launch falhou: %s", e)
            self._proc = None
            return False
        self._thread = threading.Thread(target=self._reader, args=(self._proc,), daemon=True,
                                        name="PipeWireGrab")
        self._thread.start()
        log.info("Captura PipeWire iniciada (nó %s)", self._node)
        return True

    def _reader(self, proc: subprocess.Popen):
        buf = bytearray(FRAME)
        view = memoryview(buf)
        try:
            while proc.poll() is None:
                got = 0
                while got < FRAME:
                    n = proc.stdout.readinto(view[got:])
                    if not n:
                        return
                    got += n
                arr = np.frombuffer(bytes(buf), dtype=np.uint8).reshape(H, W, 3)
                with self._lock:
                    self._frame, self._frame_time = arr, time.time()
        except Exception as e:
            log.warning("Leitura PipeWire parou: %s", e)

    def frame(self, timeout: float = 3.0) -> Optional[np.ndarray]:
        """Quadro mais recente da tela inteira (RGB, 1280x800)."""
        fresh = self._proc is None or self._proc.poll() is not None
        if not self._start() and self._frame is None:
            return None
        with self._lock:
            if self._frame is not None:
                return self._frame
        if not fresh:  # já tentou e ainda não chegou nada: não fica esperando
            return None
        end = time.time() + timeout
        while time.time() < end:
            with self._lock:
                f = self._frame
            if f is not None:
                return f
            if self._proc is None or self._proc.poll() is not None:
                break
            time.sleep(0.05)
        with self._lock:
            if self._frame is not None:
                return self._frame
        # Nenhum quadro: o canal só aceita um leitor (gravação do Steam, outro
        # programa...). Usa a captura por janela e tenta de novo em 30 s.
        log.warning("Vídeo da tela do gamescope ocupado ou indisponível; usando a janela do jogo")
        self.close()
        self._busy_until = time.time() + 30
        return None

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
        p = self._proc
        self._proc = None
        self._last_start = 0.0  # fechamento normal: pode reabrir na hora
        if p is not None and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=2)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        with self._lock:
            self._frame = None


_pw: Optional[PipeWireGrabber] = None


def get_pipewire_grabber() -> Optional[PipeWireGrabber]:
    global _pw
    if _pw is None:
        if not shutil.which("gst-launch-1.0") or not shutil.which("pw-dump"):
            return None
        _pw = PipeWireGrabber()
    return _pw
