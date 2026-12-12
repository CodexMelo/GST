"""Gerenciamento de legendas: quebra em páginas, dedup e duração."""
from __future__ import annotations

import textwrap
import threading
from typing import Callable, List, Optional


class SubtitleEngine:
    """Mostra legendas em "páginas" de até `max_lines` linhas.

    Textos longos NÃO são mais truncados: viram várias páginas exibidas em
    sequência. Um novo `push` substitui o que está na tela.
    """

    MIN_PAGE_SECONDS = 1.5

    def __init__(
        self,
        max_lines: int = 2,
        duration_ms: int = 4000,
        on_update: Optional[Callable[[str], None]] = None,
        line_chars: int = 60,
    ):
        self.max_lines = max(1, int(max_lines))
        self.duration_ms = duration_ms
        self.line_chars = line_chars
        self.on_update = on_update
        self._current = ""
        self._last_text = ""   # só vale enquanto a legenda está na tela
        self._pages: List[str] = []
        self._delays: List[float] = []
        self._index = 0
        self._gen = 0          # invalida timers antigos
        self._lock = threading.Lock()
        self._timer: Optional[threading.Timer] = None

    @property
    def current(self) -> str:
        with self._lock:
            return self._current

    # ------------------------------------------------------------ paginação
    def _paginate(self, text: str) -> List[str]:
        lines = textwrap.wrap(text, width=self.line_chars, break_long_words=True) or [text]
        return ["\n".join(lines[i:i + self.max_lines]) for i in range(0, len(lines), self.max_lines)]

    def _wrap(self, text: str) -> str:  # compatibilidade: primeira página
        return self._paginate(text)[0]

    def _page_delays(self, pages: List[str]) -> List[float]:
        total = max(self.duration_ms, 100) / 1000.0
        if len(pages) == 1:
            return [total]
        full = self.line_chars * self.max_lines
        return [min(total, max(self.MIN_PAGE_SECONDS, total * len(p.replace("\n", " ")) / full)) for p in pages]

    # ---------------------------------------------------------------- timers
    def _arm(self, delay: float, gen: int) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(delay, self._advance, args=(gen,))
        self._timer.daemon = True
        self._timer.start()

    def _advance(self, gen: int) -> None:
        with self._lock:
            if gen != self._gen:
                return
            self._index += 1
            if self._index < len(self._pages):
                self._current = self._pages[self._index]
                self._arm(self._delays[self._index], gen)
            else:
                self._current = ""
                self._last_text = ""
            current = self._current
        self._emit(current)

    def _emit(self, text: str) -> None:
        if self.on_update:
            try:
                self.on_update(text)
            except Exception:
                pass

    # ------------------------------------------------------------------- API
    def push(self, text: str) -> None:
        text = " ".join((text or "").split())
        if not text:
            return
        with self._lock:
            if text == self._last_text:
                return  # idêntica à que ainda está na tela
            self._last_text = text
            self._gen += 1
            self._pages = self._paginate(text)
            self._delays = self._page_delays(self._pages)
            self._index = 0
            self._current = self._pages[0]
            self._arm(self._delays[0], self._gen)
            current = self._current
        self._emit(current)

    def clear(self) -> None:
        with self._lock:
            self._gen += 1
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            self._current = ""
            self._last_text = ""
            self._pages = []
        self._emit("")

    def set_duration(self, ms: int) -> None:
        self.duration_ms = ms

    def set_max_lines(self, n: int) -> None:
        self.max_lines = max(1, int(n))
