"""Pipeline de OCR: captura de região, OCR, tradução, overlay."""
from __future__ import annotations

import hashlib
import logging
import threading
import time
from typing import Callable, List, Optional

import numpy as np

log = logging.getLogger(__name__)

try:
    import mss
except Exception as e:  # pragma: no cover
    mss = None
    log.warning("mss indisponível: %s", e)

try:
    import cv2
except Exception as e:  # pragma: no cover
    cv2 = None
    log.warning("opencv indisponível: %s", e)


def _detect_language(text: str) -> str:
    if not text:
        return "en"
    counts = {"ja": 0, "ko": 0, "zh": 0, "ar": 0, "ru": 0, "th": 0, "hi": 0}
    for ch in text:
        cp = ord(ch)
        if 0x3040 <= cp <= 0x30FF or 0x31F0 <= cp <= 0x31FF:
            counts["ja"] += 1
        elif 0xAC00 <= cp <= 0xD7AF or 0x1100 <= cp <= 0x11FF:
            counts["ko"] += 1
        elif 0x4E00 <= cp <= 0x9FFF or 0x3400 <= cp <= 0x4DBF:
            counts["zh"] += 1
        elif 0x0600 <= cp <= 0x06FF:
            counts["ar"] += 1
        elif 0x0400 <= cp <= 0x04FF:
            counts["ru"] += 1
        elif 0x0E00 <= cp <= 0x0E7F:
            counts["th"] += 1
        elif 0x0900 <= cp <= 0x097F:
            counts["hi"] += 1
    if counts["ja"] > 0:
        return "ja"
    best = max(counts, key=counts.get)
    if counts[best] > 0:
        return best
    return "en"


class OCRPipeline:
    def __init__(
        self,
        settings,
        region_manager,
        ocr_engine,
        translator,
        on_status: Optional[Callable[[str], None]] = None,
        on_text: Optional[Callable[[str, str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_latency: Optional[Callable[[float], None]] = None,
        on_subtitle: Optional[Callable[[str], None]] = None,
        on_overlay_visibility: Optional[Callable[[bool], None]] = None,
    ):
        self.settings = settings
        self.region_manager = region_manager
        self.ocr_engine = ocr_engine
        self.translator = translator
        self.on_status = on_status
        self.on_text = on_text
        self.on_error = on_error
        self.on_latency = on_latency
        self.on_subtitle = on_subtitle
        self.on_overlay_visibility = on_overlay_visibility

        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._running = False
        self._last_images: dict = {}
        self._last_texts: dict = {}
        self._cache: dict = {}
        self._last_subtitle: str = ""
        self._recent_subtitles: list = []

    @property
    def is_running(self) -> bool:
        return self._running

    def start(self) -> None:
        if self._running:
            return
        self._stop.clear()
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True, name="OCRPipeline")
        self._thread.start()
        self._emit_status("OCR iniciado.")

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
        self._thread = None
        self._running = False
        self._emit_status("OCR interrompido.")

    def _emit_status(self, msg):
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                log.exception("on_status falhou")

    def _emit_error(self, exc):
        log.error("OCR pipeline: %s", exc)
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                log.exception("on_error falhou")

    def _capture_region(self, region) -> Optional[np.ndarray]:
        if mss is None:
            return None
        try:
            with mss.mss() as sct:
                mon = {"left": region["x"], "top": region["y"], "width": region["w"], "height": region["h"]}
                img = sct.grab(mon)
                arr = np.array(img)[:, :, :3]
                arr = arr[:, :, ::-1].copy()
                return arr
        except Exception as e:
            self._emit_error(e)
            return None

    def _image_changed(self, region_name: str, img: np.ndarray, threshold: float) -> bool:
        prev = self._last_images.get(region_name)
        self._last_images[region_name] = img.copy()
        if prev is None:
            return True
        try:
            if prev.shape != img.shape:
                return True
            a = cv2.resize(prev, (64, 64)) if cv2 is not None else prev
            b = cv2.resize(img, (64, 64)) if cv2 is not None else img
            diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
            changed_pixels = float(np.mean(diff > 25))
            return changed_pixels > threshold
        except Exception:
            h = hashlib.md5(img.tobytes()).hexdigest()
            return True

    def _run(self):
        while not self._stop.is_set():
            t0 = time.time()
            ocr_cfg = self.settings.get("ocr") or {}
            interval = float(ocr_cfg.get("interval", 0.5))
            threshold = float(ocr_cfg.get("min_change_threshold", 0.03))
            min_conf = float(ocr_cfg.get("min_confidence", 0.4))
            min_chars = int(ocr_cfg.get("min_chars", 2))
            min_height = int(ocr_cfg.get("min_text_height", 5))
            max_height = int(ocr_cfg.get("max_text_height", 300))
            src_lang_cfg = ocr_cfg.get("source_language", "auto")

            regions = self.region_manager.all_enabled()
            for region in regions:
                if self._stop.is_set():
                    break
                img = self._capture_region(region)
                if img is None:
                    continue
                if not self._image_changed(region["name"], img, threshold):
                    continue
                try:
                    results = self.ocr_engine.recognize(img)
                except Exception as e:
                    self._emit_error(e)
                    results = []
                filtered = []
                for r in results:
                    txt = r["text"].strip()
                    if len(txt) < min_chars:
                        continue
                    if r["score"] < min_conf:
                        continue
                    h = r.get("height", 0)
                    if h and (h < min_height or h > max_height):
                        continue
                    if txt.isdigit() and len(txt) <= 4:
                        continue
                    filtered.append(r)
                if not filtered and results:
                    best = max(results, key=lambda r: r["score"])
                    if best["score"] >= 0.3:
                        filtered = [best]
                texts = [r["text"] for r in filtered]
                full_text = " ".join(texts).strip()
                if not full_text:
                    continue
                if full_text == self._last_texts.get(region["name"]):
                    continue
                self._last_texts[region["name"]] = full_text

                src_lang = ocr_cfg.get("source_language", "auto")
                if src_lang == "auto":
                    src_lang = _detect_language(full_text)

                # ignora se for o próprio texto da legenda exibida (overlay) ou já em pt
                norm_src = " ".join(full_text.lower().split())
                target_lang = self.settings.get("translation", "target_language", default="pt")
                # dedup direto contra legendas recentes (cobre caso do overlay em pt)
                if any(norm_src in s or s in norm_src for s in self._recent_subtitles):
                    continue
                if src_lang == target_lang:
                    # provavelmente nossa própria legenda ou texto já em pt: não reprocessar
                    if any(norm_src in s or s in norm_src for s in self._recent_subtitles):
                        continue

                if full_text in self._cache:
                    translated = self._cache[full_text]
                else:
                    try:
                        translated = self.translator.translate(full_text, src_lang=src_lang)
                    except Exception as e:
                        self._emit_error(e)
                        translated = full_text
                    self._cache[full_text] = translated

                if translated:
                    # evita loop: ignora se o texto for a própria legenda exibida
                    norm = " ".join(translated.lower().split())
                    if any(norm in s or s in norm for s in self._recent_subtitles):
                        continue
                    self._recent_subtitles.append(norm)
                    if len(self._recent_subtitles) > 8:
                        self._recent_subtitles.pop(0)
                    self._emit_status(f"OCR: {full_text[:60]}")
                    if self.on_subtitle:
                        try:
                            self.on_subtitle(translated)
                        except Exception:
                            log.exception("on_subtitle falhou")
                    if self.on_text:
                        try:
                            self.on_text(full_text, translated)
                        except Exception:
                            log.exception("on_text falhou")

            dt = time.time() - t0
            if self.on_latency:
                try:
                    self.on_latency(dt)
                except Exception:
                    pass
            sleep_time = max(0.05, interval - dt)
            time.sleep(sleep_time)
