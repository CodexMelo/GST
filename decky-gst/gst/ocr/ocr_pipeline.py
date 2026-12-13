"""Pipeline de OCR: captura de região, OCR, tradução, overlay."""
from __future__ import annotations

import difflib
import hashlib
import re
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
        self._done_img: dict = {}
        self._changing_since: dict = {}
        # gatilho opcional (modo "só quando houver voz"): função que diz se há
        # fala agora; com ela False o OCR nem captura a tela (economiza CPU)
        self.gate = None
        self._force_gap: dict = {}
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

    def _capture_error(self, exc):
        """Não inunda a tela de notificações: repete o mesmo erro no máx. a cada 15 s."""
        msg = str(exc)
        now = time.time()
        last = getattr(self, "_last_cap_err", ("", 0.0))
        if msg != last[0] or now - last[1] > 15:
            self._last_cap_err = (msg, now)
            self._emit_error(exc)

    def _capture_region(self, region) -> Optional[np.ndarray]:
        # Linux / Steam Deck: captura a janela do jogo (no gamescope a captura
        # da tela inteira, usada pelo mss, falha com X11 BadMatch).
        import sys
        if sys.platform.startswith("linux"):
            # 1º: captura do próprio gamescope — funciona em qualquer jogo,
            #     inclusive tela cheia Vulkan/DirectX, onde a janela X11 sai branca.
            from .gamescope_grab import get_gamescope_grabber
            gs = get_gamescope_grabber()
            if gs is not None:
                img = gs.grab(region["x"], region["y"], region["w"], region["h"])
                if img is not None:
                    return img
            # 2º: janela X11 do jogo (fora do modo jogo)
            from .x11_grab import get_grabber
            g = get_grabber()
            if g is not None:
                try:
                    return g.grab(region["x"], region["y"], region["w"], region["h"])
                except Exception as e:
                    self._capture_error(e)
                    return None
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
            self._capture_error(e)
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

    # ------------------------------------------------------------------ OCR
    @staticmethod
    def _upscale(img: np.ndarray) -> np.ndarray:
        """Texto de jogo é pequeno (a janela do Deck é ~1024-1280 px): ampliar 2x
        faz o RapidOCR separar as palavras ("pelocorredor" -> "pelo corredor")
        e, no Deck, ainda ficou mais rápido. Limita a ~2600 px de largura."""
        if cv2 is None:
            return img
        h, w = img.shape[:2]
        f = min(2.0, 2600.0 / max(1, w), 900.0 / max(1, h))
        if f <= 1.05:
            return img
        return cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_CUBIC)

    @staticmethod
    def _join_lines(items) -> str:
        """Ordena os pedaços lidos de cima p/ baixo e da esquerda p/ direita,
        agrupando os que estão na mesma linha."""
        boxes = []
        for r in items:
            box = r.get("box") or [[0, 0]]
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            boxes.append(((min(ys) + max(ys)) / 2, max(1.0, max(ys) - min(ys)), min(xs), r["text"].strip()))
        boxes.sort(key=lambda b: (b[0], b[2]))
        lines = []
        for cy, h, x, t in boxes:
            if lines and abs(cy - lines[-1]["cy"]) < h * 0.6:
                lines[-1]["parts"].append((x, t))
            else:
                lines.append({"cy": cy, "parts": [(x, t)]})
        out = []
        for ln in lines:
            out.append(" ".join(t for _, t in sorted(ln["parts"])))
        # Menu/lista: linhas curtas que começam com maiúscula e não continuam a
        # frase anterior viram itens separados ("\n"); diálogo vira um parágrafo.
        is_list = len(out) > 1 and all(len(l) <= 28 and l[:1].isupper() for l in out)
        text = ("\n" if is_list else " ").join(re.sub(r"\s+", " ", l).strip() for l in out)
        if is_list:
            return text.strip()
        # palavra quebrada no fim da linha ("conse- guisse"); não mexe em " - " (travessão)
        text = re.sub(r"(?<=[a-záéíóúãõâêôçà])-\s+(?=[a-záéíóúãõâêôçà])", "", text)
        return text.strip()

    @staticmethod
    def _similar(a: str, b: str) -> bool:
        if not a or not b:
            return False
        na, nb = " ".join(a.lower().split()), " ".join(b.lower().split())
        if na == nb:
            return True
        # texto que cresceu (terminou de aparecer) NÃO é repetição
        if abs(len(na) - len(nb)) > 4:
            return False
        return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.88

    def _run(self):
        # Estado por região:
        #   prev  = imagem da leitura anterior (para saber se ainda está mudando)
        #   done  = imagem que já passou pelo OCR (não lê de novo a mesma tela)
        prev_img: dict = {}
        done_img = self._done_img  # atributo: a troca de idioma limpa para reler a tela
        while not self._stop.is_set():
            t0 = time.time()
            ocr_cfg = self.settings.get("ocr") or {}
            interval = min(0.25, float(ocr_cfg.get("interval", 0.25)))  # percebe o texto novo mais cedo
            threshold = float(ocr_cfg.get("min_change_threshold", 0.03))
            min_conf = float(ocr_cfg.get("min_confidence", 0.4))
            min_chars = int(ocr_cfg.get("min_chars", 2))
            min_height = int(ocr_cfg.get("min_text_height", 5))
            max_height = int(ocr_cfg.get("max_text_height", 300))

            gate = self.gate
            if gate is not None:
                try:
                    open_ = gate()
                except Exception:
                    open_ = True
                if not open_:
                    # sem voz: esquece o estado de "mudando" para recomeçar limpo
                    prev_img.clear()
                    self._changing_since.clear()
                    self._force_gap.clear()
                    time.sleep(0.15)
                    continue
            for region in self.region_manager.all_enabled():
                if self._stop.is_set():
                    break
                name = region["name"]
                img = self._capture_region(region)
                if img is None:
                    continue
                # 1) ainda mudando (texto aparecendo letra a letra)? espera um pouco.
                #    Fundo animado (partículas, cenário) nunca para: depois de 2 s
                #    mudando, lê mesmo assim — a regra de repetição evita duplicar.
                last = prev_img.get(name)
                prev_img[name] = img
                now = time.time()
                changing = last is None or self._differs(last, img, threshold)
                forced = False
                if changing:
                    since = self._changing_since.setdefault(name, now)
                    # leitura forçada: 3 s; se não acha texto novo, espaça até 15 s
                    # (combate/cenário sem legenda não gasta CPU à toa)
                    if now - since < self._force_gap.get(name, 3.0):
                        continue
                    forced = True
                self._changing_since[name] = now if changing else self._changing_since.get(name, now)
                if not changing:
                    self._changing_since.pop(name, None)
                    self._force_gap.pop(name, None)  # tela parada: volta ao normal
                # 2) é a mesma tela que já lemos? nada a fazer
                if name in done_img and not self._differs(done_img[name], img, threshold):
                    continue
                done_img[name] = img
                try:
                    results = self.ocr_engine.recognize(self._upscale(img))
                except Exception as e:
                    self._emit_error(e)
                    results = []
                filtered = []
                for r in results:
                    txt = r["text"].strip()
                    if len(txt) < min_chars or r["score"] < min_conf:
                        continue
                    h = r.get("height", 0) / 2.0  # imagem ampliada ~2x
                    if h and (h < min_height or h > max_height):
                        continue
                    if txt.isdigit() and len(txt) <= 4:
                        continue
                    letters = [ch for ch in txt if ch.isalpha()]
                    if not letters:  # só números/símbolos (HUD: "29.28", "90")
                        continue
                    if len(letters) <= 3 and txt.upper() == txt and all(ord(ch) < 0x2E80 for ch in letters):
                        continue  # sigla solta do HUD ("SKL", "LT"); não vale para CJK
                    filtered.append(r)
                full_text = self._join_lines(filtered)
                if forced:
                    nothing_new = len(full_text) < min_chars or self._similar(
                        full_text, self._last_texts.get(name, ""))
                    gap = self._force_gap.get(name, 3.0)
                    self._force_gap[name] = min(15.0, gap * 2) if nothing_new else 3.0
                if len(full_text) < min_chars:
                    # caixa de diálogo sumiu/esvaziou: apaga a legenda também
                    if self._last_texts.get(name):
                        self._last_texts[name] = ""
                        if self.on_subtitle:
                            try:
                                self.on_subtitle("")
                            except Exception:
                                log.exception("on_subtitle falhou")
                    continue
                # mesmo diálogo lido de novo (pequena variação do OCR)? não repete
                if self._similar(full_text, self._last_texts.get(name, "")):
                    continue
                self._last_texts[name] = full_text

                src_lang = ocr_cfg.get("source_language", "auto")
                if src_lang == "auto":
                    src_lang = _detect_language(full_text)

                if full_text in self._cache:
                    translated = self._cache[full_text]
                else:
                    try:
                        translated = self.translator.translate(full_text, src_lang=src_lang)
                    except Exception as e:
                        self._emit_error(e)
                        translated = full_text
                    self._cache[full_text] = translated
                    if len(self._cache) > 300:
                        self._cache.pop(next(iter(self._cache)))
                if not translated:
                    continue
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
            time.sleep(max(0.05, interval - dt))

    def _differs(self, a: np.ndarray, b: np.ndarray, threshold: float) -> bool:
        try:
            if a.shape != b.shape:
                return True
            if cv2 is not None:
                a, b = cv2.resize(a, (96, 48)), cv2.resize(b, (96, 48))
            diff = np.abs(a.astype(np.int16) - b.astype(np.int16))
            # >1,5% dos pixels mudaram bastante = conteúdo mudou (partícula pequena não conta)
            return float(np.mean(diff > 40)) > max(0.015, threshold * 0.5)
        except Exception:
            return True
