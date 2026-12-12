"""Atalhos globais (funcionam com o jogo em foco) via pynput — opcional."""
from __future__ import annotations

import logging
from typing import Callable, Dict, Optional

log = logging.getLogger(__name__)

_MODS = {"ctrl": "<ctrl>", "control": "<ctrl>", "shift": "<shift>", "alt": "<alt>",
         "meta": "<cmd>", "win": "<cmd>", "cmd": "<cmd>"}


def to_pynput(seq: str) -> str:
    """'Ctrl+Shift+O' -> '<ctrl>+<shift>+o'."""
    out = []
    for p in (x.strip().lower() for x in seq.split("+")):
        if not p:
            continue
        if p in _MODS:
            out.append(_MODS[p])
        elif len(p) == 1:
            out.append(p)
        else:
            out.append(f"<{p}>")
    return "+".join(out)


class GlobalHotkeys:
    def __init__(self, mapping: Dict[str, Callable[[], None]]):
        """mapping: {'Ctrl+Shift+O': callback}. Callbacks rodam em outra thread."""
        self.mapping = mapping
        self._listener: Optional[object] = None

    def start(self) -> bool:
        try:
            from pynput import keyboard
            self._listener = keyboard.GlobalHotKeys({to_pynput(k): cb for k, cb in self.mapping.items()})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception as e:  # pynput ausente, Wayland, sem permissão...
            log.warning("Atalhos globais indisponíveis (%s); usando atalhos locais.", e)
            self._listener = None
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            except Exception:
                pass
            self._listener = None
