"""Region manager without PySide6 dependency (for Decky plugin)."""
from __future__ import annotations

import logging
from typing import List, Dict, Optional

log = logging.getLogger(__name__)


class RegionManager:
    def __init__(self, settings=None):
        self.settings = settings
        self.regions: List[Dict] = []
        self._load()

    def _load(self):
        if not self.settings:
            return
        try:
            data = self.settings.get("ocr", "regions", default=[])
            if isinstance(data, list):
                self.regions = [dict(r) for r in data]
        except Exception:
            log.exception("Falha ao carregar regiões")
            self.regions = []

    def save(self):
        if self.settings:
            try:
                self.settings.set("ocr", "regions", value=self.regions, save=True)
            except Exception:
                log.exception("Falha ao salvar regiões")

    def add(self, name: str, x: int, y: int, w: int, h: int):
        self.regions.append({"name": name, "x": int(x), "y": int(y), "w": int(w), "h": int(h), "enabled": True})
        self.save()

    def remove(self, idx: int):
        if 0 <= idx < len(self.regions):
            self.regions.pop(idx)
            self.save()

    def update(self, idx: int, **kw):
        if 0 <= idx < len(self.regions):
            self.regions[idx].update(kw)
            self.save()

    def toggle(self, idx: int):
        if 0 <= idx < len(self.regions):
            self.regions[idx]["enabled"] = not self.regions[idx].get("enabled", True)
            self.save()

    def all_enabled(self) -> List[Dict]:
        return [r for r in self.regions if r.get("enabled", True)]