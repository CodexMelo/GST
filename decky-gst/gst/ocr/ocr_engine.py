"""Wrapper de OCR: RapidOCR (padrão) ou PaddleOCR."""
from __future__ import annotations

import logging
from typing import List

log = logging.getLogger(__name__)


def available_engines() -> List[str]:
    out = []
    try:
        import rapidocr_onnxruntime  # noqa
        out.append("rapidocr")
    except Exception:
        pass
    try:
        import paddleocr  # noqa
        out.append("paddleocr")
    except Exception:
        pass
    return out


class OCREngine:
    def __init__(self, engine: str = "rapidocr", lang: str = "auto", on_status=None, on_error=None):
        self.engine_name = engine
        self.lang = lang
        self.on_status = on_status
        self.on_error = on_error
        self._engine = None
        self._load()

    def _emit_status(self, msg):
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                log.exception("on_status falhou")

    def _emit_error(self, exc):
        log.error("OCR: %s", exc)
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                log.exception("on_error falhou")

    def _load(self):
        try:
            if self.engine_name == "paddleocr":
                from paddleocr import PaddleOCR
                self._engine = PaddleOCR(use_angle_cls=True, lang=self.lang if self.lang != "auto" else "ch", show_log=False)
            else:
                from rapidocr_onnxruntime import RapidOCR
                # 3 núcleos (medido: 4 não acelera mais) e prioridade baixa: o jogo vem antes
                # det_limit_side_len=480: localizar as linhas numa imagem menor é ~2,5x
                # mais rápido e acha as mesmas linhas; a leitura usa a imagem inteira.
                self._engine = RapidOCR(intra_op_num_threads=3, inter_op_num_threads=1,
                                        det_limit_side_len=480)
            self._emit_status(f"OCR carregado: {self.engine_name}")
        except Exception as e:
            self._emit_error(e)
            self._engine = None

    def recognize(self, image) -> List[dict]:
        if self._engine is None:
            return []
        try:
            out = []
            if self.engine_name == "paddleocr":
                res = self._engine.ocr(image, cls=True)
                if res and res[0]:
                    for line in res[0]:
                        box = line[0]
                        txt = line[1][0]
                        conf = float(line[1][1])
                        if txt.strip():
                            ys = [p[1] for p in box]
                            height = max(ys) - min(ys) if ys else 0
                            out.append({"text": txt.strip(), "score": conf, "box": box, "height": height})
            else:
                try:  # texto de jogo nunca está de cabeça para baixo: pula o classificador
                    result, elapse = self._engine(image, use_cls=False)
                except TypeError:
                    result, elapse = self._engine(image)
                if result:
                    for r in result:
                        box = r[0]
                        txt = r[1]
                        conf = float(r[2])
                        if str(txt).strip():
                            ys = [p[1] for p in box]
                            height = max(ys) - min(ys) if ys else 0
                            out.append({"text": str(txt).strip(), "score": conf, "box": box, "height": height})
            return out
        except Exception as e:
            self._emit_error(e)
            return []

    def unload(self):
        self._engine = None
