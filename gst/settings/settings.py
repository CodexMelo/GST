"""Configurações do aplicativo (JSON + defaults)."""
from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict

log = logging.getLogger(__name__)

DEFAULT_CONFIG: Dict[str, Any] = {
    "recognition": {
        "source_language": "auto",  # auto ou código ISO
        "whisper_model": "base",
        "compute_type": None,
        "device": None,
        "beam_size": 1,
        "vad_filter": True,
        "min_seconds": 1.5,
        "max_seconds": 5.0,
        "silence_rms": 0.015,     # abaixo disso o trecho é considerado silêncio (mais restritivo para ruídos)
        "silence_seconds": 0.8,   # silêncio que encerra uma fala
    },
    "audio": {
        "device_name": None,
        "sample_rate": 16000,
        "chunk_seconds": 0.5,
        "buffer_seconds": 30.0,
    },
    "translation": {
        "target_language": "pt",
        "model_name": "facebook/nllb-200-distilled-600M",
        "device": None,
        "max_length": 256,
        "beam_size": 1,
    },
    "overlay": {
        "font_size": 24,
        "text_color": "#FFFFFF",
        "outline_color": "#000000",
        "background_color": "#000000",
        "background_alpha": 0.5,
        "position": "bottom",  # top / bottom / custom
        "x": None,
        "y": None,
        "max_lines": 2,
        "duration_ms": 4000,
        "enabled": True,
    },
    "hotkeys": {
        "toggle_overlay": "Ctrl+Shift+O",
        "start_capture": "Ctrl+Shift+S",
        "stop_capture": "Ctrl+Shift+X",
    },
    "app": {
        "autostart": False,
        "hide_main_window": False,
        "models_path": None,
        "history_enabled": True,
        "global_hotkeys": True,  # atalhos que funcionam com o jogo em foco (requer pynput)
    },
    "ocr": {
        "enabled": False,
        "engine": "rapidocr",
        "interval": 0.5,
        "regions": [],
        "min_change_threshold": 0.03,
        "min_confidence": 0.4,
        "min_chars": 2,
        "min_text_height": 5,
        "max_text_height": 300,
        "source_language": "auto",
    },
}


def user_dir() -> Path:
    p = Path(os.path.expanduser("~")) / ".gst"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Settings:
    def __init__(self, path: str | None = None):
        if path is None:
            path = str(user_dir() / "config.json")
        self.path = path
        self.data: Dict[str, Any] = json.loads(json.dumps(DEFAULT_CONFIG))
        self.load()

    def load(self) -> None:
        if not os.path.exists(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                user = json.load(f)
            if not isinstance(user, dict):
                raise ValueError("config.json deve conter um objeto JSON")
            self._deep_update(self.data, user)
        except Exception:
            # não perde a config do usuário: guarda cópia antes de ser sobrescrita
            backup = f"{self.path}.corrompido-{int(time.time())}"
            try:
                shutil.copy2(self.path, backup)
            except OSError:
                backup = "(falha ao copiar)"
            log.exception("config inválida; usando padrões. Cópia em %s", backup)

    def save(self) -> bool:
        """Grava de forma atômica (arquivo temporário + replace)."""
        try:
            directory = os.path.dirname(os.path.abspath(self.path))
            os.makedirs(directory, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=directory, suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self.data, f, indent=2, ensure_ascii=False)
                os.replace(tmp, self.path)
            except Exception:
                if os.path.exists(tmp):
                    os.unlink(tmp)
                raise
            return True
        except Exception:
            log.exception("Falha ao salvar configurações em %s", self.path)
            return False

    def _deep_update(self, base: dict, upd: dict) -> None:
        for k, v in (upd or {}).items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                self._deep_update(base[k], v)
            else:
                base[k] = v

    def get(self, *keys: str, default: Any = None) -> Any:
        cur = self.data
        for k in keys:
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                return default
        return cur

    def set(self, *keys: str, value: Any, save: bool = True) -> None:
        cur = self.data
        for k in keys[:-1]:
            cur = cur.setdefault(k, {})
        cur[keys[-1]] = value
        if save:
            self.save()
