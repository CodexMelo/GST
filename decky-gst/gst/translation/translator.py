"""Tradução local com NLLB (ou modelo compatível)."""
from __future__ import annotations

import logging
import os
import re
import threading
from collections import OrderedDict, deque
from typing import Callable, Dict, Optional, Tuple

log = logging.getLogger(__name__)

# Mapeamento extenso de códigos curtos (Whisper/ISO) para códigos NLLB
LANG_TO_NLLB = {
    "en": "eng_Latn", "ja": "jpn_Jpan", "ko": "kor_Hang", "zh": "zho_Hans",
    "es": "spa_Latn", "fr": "fra_Latn", "de": "deu_Latn", "it": "ita_Latn",
    "ru": "rus_Cyrl", "pt": "por_Latn", "ar": "arb_Arab", "hi": "hin_Deva",
    "tr": "tur_Latn", "pl": "pol_Latn", "nl": "nld_Latn", "sv": "swe_Latn",
    "da": "dan_Latn", "no": "nob_Latn", "fi": "fin_Latn", "cs": "ces_Latn",
    "hu": "hun_Latn", "ro": "ron_Latn", "el": "ell_Grek", "he": "heb_Hebr",
    "th": "tha_Thai", "vi": "vie_Latn", "id": "ind_Latn", "ms": "zsm_Latn",
    "uk": "ukr_Cyrl", "bg": "bul_Cyrl", "hr": "hrv_Latn", "sr": "srp_Cyrl",
    "sk": "slk_Latn", "sl": "slv_Latn", "lt": "lit_Latn", "lv": "lvs_Latn",
    "et": "est_Latn", "ca": "cat_Latn", "eu": "eus_Latn", "gl": "glg_Latn",
    "ta": "tam_Taml", "te": "tel_Telu", "bn": "ben_Beng", "ur": "urd_Arab",
    "fa": "pes_Arab", "sw": "swh_Latn", "af": "afr_Latn", "is": "isl_Latn",
    "ga": "gle_Latn", "cy": "cym_Latn", "mt": "mlt_Latn", "mk": "mkd_Cyrl",
    "sq": "als_Latn", "az": "azj_Latn", "kk": "kaz_Cyrl", "uz": "uzn_Latn",
    "mn": "khk_Cyrl", "ka": "kat_Geor", "hy": "hye_Armn", "ne": "npi_Deva",
    "si": "sin_Sinh", "my": "mya_Mymr", "km": "khm_Khmr", "lo": "lao_Laoo",
    "am": "amh_Ethi", "yo": "yor_Latn", "ig": "ibo_Latn", "ha": "hau_Latn",
    "zu": "zul_Latn", "xh": "xho_Latn", "st": "sot_Latn", "sn": "sna_Latn",
    "so": "som_Latn", "mg": "plt_Latn", "ceb": "ceb_Latn", "tl": "tgl_Latn",
    "jw": "jav_Latn", "su": "sun_Latn", "fil": "tgl_Latn",
    "auto": "eng_Latn",
}

# NLLB também suporta variantes de chinês
LANG_TO_NLLB.setdefault("yue", "yue_Hant")

NLLB_TO_SHORT = {v: k for k, v in LANG_TO_NLLB.items()}

_NAME_MULTI = re.compile(r"\b([A-Z][a-zA-Z]{2,}(?:\s+[A-Z][a-zA-Z]{2,})+)\b")
_NAME_ACRONYM = re.compile(r"\b([A-Z]{2,})\b")
CACHE_MAX = 512


class NLLBTranslator:
    def __init__(
        self,
        model_name: str = "facebook/nllb-200-distilled-600M",
        device: str | None = None,
        max_length: int = 256,
        models_path: str | None = None,
        target_lang: str = "pt",
        beam_size: int = 1,
        on_status: Optional[Callable[[str], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ):
        self.model_name = model_name
        self.device = device or "cpu"
        if self.device == "cuda":
            try:
                import torch
                if not torch.cuda.is_available():
                    self.device = "cpu"
            except Exception:
                self.device = "cpu"
        self.max_length = max_length
        self.models_path = models_path
        self.target_lang = target_lang
        self.beam_size = max(1, int(beam_size))
        self.on_status = on_status
        self.on_error = on_error

        self._tokenizer = None
        self._model = None
        self._ct2 = None  # ctranslate2.Translator quando disponível (3-4x mais rápido)
        self._lock = threading.RLock()
        self._cache: "OrderedDict[str, str]" = OrderedDict()
        self._history: deque = deque(maxlen=50)

    # ------------------------------------------------------------------ util
    def _emit_status(self, msg: str) -> None:
        if self.on_status:
            try:
                self.on_status(msg)
            except Exception:
                log.exception("on_status falhou")

    def _emit_error(self, exc: Exception) -> None:
        log.error("Tradução: %s", exc)
        if self.on_error:
            try:
                self.on_error(exc)
            except Exception:
                log.exception("on_error falhou")

    def configure(self, target_lang: str, beam_size: int = 1, max_length: int = 256) -> None:
        """Atualiza parâmetros leves sem recarregar o modelo."""
        with self._lock:
            if target_lang != self.target_lang:
                self._cache.clear()  # cache não distingue idioma de destino
            self.target_lang = target_lang
            self.beam_size = max(1, int(beam_size))
            self.max_length = max_length

    # --------------------------------------------------------- ctranslate2
    def _ct2_dir(self) -> str:
        base = self.models_path or os.path.join(os.path.expanduser("~"), ".cache", "gst")
        return os.path.join(base, self.model_name.replace("/", "--") + "-ct2-int8")

    def _convert_ct2(self, out_dir: str) -> bool:
        """Converte o modelo do Hugging Face para ctranslate2 int8 (uma vez só).
        No Steam Deck leva ~20 s e usa ~3,5 GB de RAM durante a conversão."""
        tmp = out_dir + ".tmp"
        try:
            import shutil
            from ctranslate2.converters import TransformersConverter
            self._emit_status("Otimizando o tradutor (só na primeira vez)...")
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(os.path.dirname(out_dir), exist_ok=True)
            TransformersConverter(self.model_name).convert(tmp, quantization="int8", force=True)
            shutil.rmtree(out_dir, ignore_errors=True)
            os.replace(tmp, out_dir)
            return True
        except Exception as e:
            log.warning("Conversão para ctranslate2 falhou, usando transformers: %s", e)
            return False

    def _load_ct2(self) -> bool:
        try:
            import ctranslate2
        except Exception:
            return False
        out = self._ct2_dir()
        if not os.path.isfile(os.path.join(out, "model.bin")) and not self._convert_ct2(out):
            return False
        try:
            cuda = self.device == "cuda"
            self._ct2 = ctranslate2.Translator(
                out, device="cuda" if cuda else "cpu",
                compute_type="int8_float16" if cuda else "int8",
                intra_threads=3,  # medido no Deck: 3 = -25% de tempo; 4 não ganha mais
            )
            return True
        except Exception as e:
            log.warning("ctranslate2 não carregou (%s); usando transformers", e)
            self._ct2 = None
            return False

    def _ensure(self) -> None:
        with self._lock:
            if self._model is not None or self._ct2 is not None:
                return
            try:
                from transformers import AutoTokenizer
            except Exception as e:
                raise RuntimeError("transformers não disponível: " + str(e))
            self._emit_status(f"Carregando modelo de tradução: {self.model_name}")
            kwargs = {"cache_dir": self.models_path} if self.models_path else {}
            if self.models_path:
                os.environ.setdefault("HF_HUB_CACHE", self.models_path)
            self._tokenizer = AutoTokenizer.from_pretrained(self.model_name, **kwargs)
            if self._load_ct2():
                self._emit_status("Modelo de tradução carregado (otimizado).")
                return
            from transformers import AutoModelForSeq2SeqLM
            model = AutoModelForSeq2SeqLM.from_pretrained(self.model_name, **kwargs)
            model.to(self.device)
            if self.device == "cuda":
                model.half()  # metade da VRAM e mais rápido
            model.eval()
            self._model = model
            self._emit_status("Modelo de tradução carregado.")

    def preload(self) -> None:
        self._ensure()

    def _nllb_src(self, src: str) -> str:
        if src in LANG_TO_NLLB:
            return LANG_TO_NLLB[src]
        if src in LANG_TO_NLLB.values():
            return src
        return "eng_Latn"

    def _nllb_tgt(self) -> str:
        return LANG_TO_NLLB.get(self.target_lang, "por_Latn")

    # ------------------------------------------------- proteção de nomes
    @staticmethod
    def _protect_names(text: str) -> Tuple[str, Dict[str, str]]:
        """Troca nomes próprios/siglas por marcadores. Retorna (texto, mapa) — sem estado compartilhado."""
        names: Dict[str, str] = {}
        if text.isupper():  # fala toda em caixa alta não é sigla
            return text, names
        words = [w for w in re.findall(r"[^\W\d_]+", text) if len(w) > 2]
        if words and sum(w[0].isupper() for w in words) / len(words) > 0.6:
            # Título/menu ("New Game", "Exit Game"): tudo maiúsculo não é nome próprio
            return text, names

        def repl(m):
            key = f"__NAME{len(names)}__"
            names[key] = m.group(0)
            return key

        text = _NAME_MULTI.sub(repl, text)
        text = _NAME_ACRONYM.sub(repl, text)
        return text, names

    @staticmethod
    def _restore_names(text: str, names: Dict[str, str]) -> Optional[str]:
        """Restaura os nomes; devolve None se o modelo destruiu algum marcador."""
        for k, v in names.items():
            if k not in text:
                return None
            text = text.replace(k, v)
        return text

    # ------------------------------------------------------------ tradução
    def _max_out(self, srcs) -> int:
        """Limite de saída proporcional à frase: se o modelo "enrolar" (repetir
        palavras), para logo em vez de gerar até 256 tokens (segundos perdidos)."""
        n = max((len(x) for x in srcs), default=0)
        return max(16, min(self.max_length, int(n * 2) + 10))

    def _generate(self, text: str, src_code: str) -> str:
        tok = self._tokenizer
        tok.src_lang = src_code
        if self._ct2 is not None:
            src = tok.convert_ids_to_tokens(tok.encode(text, truncation=True, max_length=self.max_length))
            res = self._ct2.translate_batch(
                [src], target_prefix=[[self._nllb_tgt()]],
                beam_size=self.beam_size, max_decoding_length=self._max_out([src]),
            )
            out = res[0].hypotheses[0]
            if out and out[0] == self._nllb_tgt():
                out = out[1:]
            return tok.decode(tok.convert_tokens_to_ids(out), skip_special_tokens=True).strip()
        import torch
        model = self._model
        inputs = tok(text, return_tensors="pt", truncation=True, max_length=self.max_length)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        forced_bos = tok.convert_tokens_to_ids(self._nllb_tgt())
        with torch.inference_mode():
            out = model.generate(
                **inputs,
                forced_bos_token_id=forced_bos,
                max_new_tokens=self.max_length,
                num_beams=self.beam_size,
            )
        return tok.batch_decode(out, skip_special_tokens=True)[0].strip()

    def _remember(self, key: str, value: str) -> None:
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > CACHE_MAX:
            self._cache.popitem(last=False)

    # Diálogos longos (300-400+ caracteres): o NLLB traduz bem frases curtas e
    # costuma resumir/cortar blocos longos. Divide em frases, traduz cada parte.
    _SENTENCE = re.compile(r"\S.*?(?:[.!?…。！？]+[\"'”»)\]]*(?=\s|$)|$)", re.S)

    def _chunks(self, text: str, limit: int = 200):
        parts = [m.group(0) for m in self._SENTENCE.finditer(text)]
        out, cur = [], ""
        for p in parts:
            p = p.strip()
            if cur and len(cur) + 1 + len(p) > limit:
                out.append(cur)
                cur = p
            else:
                cur = (cur + " " + p).strip()
        if cur:
            out.append(cur)
        return out or [text]

    def translate(self, text: str, src_lang: str = "auto") -> str:
        text = (text or "").strip()
        if "\n" in text:  # itens separados (menu, opções): um por linha
            return "\n".join(self.translate(l, src_lang) for l in text.split("\n") if l.strip())
        if len(text) > 60:
            # uma frase por vez: com várias juntas o NLLB costuma "engolir" a última
            chunks = self._chunks(text, limit=1)
            if len(chunks) > 1:
                parts = self._translate_many(chunks, src_lang)
                for i, (c, t) in enumerate(zip(chunks, parts)):
                    # o NLLB às vezes põe travessão em frase solta ("- Talvez não.")
                    if t[:1] in "-—–" and c[:1] not in "-—–":
                        parts[i] = t.lstrip("-—– ")
                return " ".join(parts).strip()
        return self._translate_one(text, src_lang)

    def _translate_many(self, texts, src_lang: str = "auto"):
        """Várias frases numa chamada só (lote): ~2x mais rápido que uma por vez
        e o resultado é o mesmo de traduzir cada frase separada."""
        if self._ct2 is None and texts:
            self._translate_one(texts[0], src_lang)  # carrega o modelo (e já guarda a 1ª)
        if self._ct2 is None or (src_lang and src_lang != "auto"
                                 and src_lang.split("-")[0] == self.target_lang.split("-")[0]):
            return [self._translate_one(t, src_lang) for t in texts]
        out = [None] * len(texts)
        todo = []
        with self._lock:
            for i, t in enumerate(texts):
                hit = self._cache.get(f"{src_lang}::{t}")
                if hit is not None:
                    out[i] = hit
                else:
                    todo.append(i)
            if todo:
                try:
                    src_code = self._nllb_src(src_lang if src_lang != "auto" else "en")
                    prot = [self._protect_names(texts[i]) for i in todo]
                    tok = self._tokenizer
                    tok.src_lang = src_code
                    srcs = [tok.convert_ids_to_tokens(tok.encode(p, truncation=True, max_length=self.max_length))
                            for p, _ in prot]
                    tgt = self._nllb_tgt()
                    res = self._ct2.translate_batch(
                        srcs, target_prefix=[[tgt]] * len(srcs),
                        beam_size=self.beam_size, max_decoding_length=self._max_out(srcs),
                    )
                    for i, (_, names), r in zip(todo, prot, res):
                        hyp = r.hypotheses[0]
                        if hyp and hyp[0] == tgt:
                            hyp = hyp[1:]
                        tr = tok.decode(tok.convert_tokens_to_ids(hyp), skip_special_tokens=True).strip()
                        if names:
                            tr = self._restore_names(tr, names)
                            if tr is None:  # marcador perdido: traduz sem proteção
                                tr = self._generate(texts[i], src_code)
                        out[i] = tr or texts[i]
                        self._remember(f"{src_lang}::{texts[i]}", out[i])
                        self._history.append((texts[i], out[i]))
                except Exception as e:
                    self._emit_error(e)
                    for i in todo:
                        if out[i] is None:
                            out[i] = texts[i]
        return out

    def _translate_one(self, text: str, src_lang: str = "auto") -> str:
        text = (text or "").strip()
        if not text:
            return ""
        # mesmo idioma: nada a traduzir (poupa CPU/GPU e evita degradar o texto)
        if src_lang and src_lang != "auto" and src_lang.split("-")[0] == self.target_lang.split("-")[0]:
            return text
        key = f"{src_lang}::{text}"
        with self._lock:
            hit = self._cache.get(key)
            if hit is not None:
                self._cache.move_to_end(key)
                return hit
            try:
                self._ensure()
            except Exception as e:
                self._emit_error(e)
                self._remember(key, text)  # evita tempestade de retries
                return text
            try:
                src_code = self._nllb_src(src_lang if src_lang != "auto" else "en")
                protected, names = self._protect_names(text)
                translated = self._generate(protected, src_code)
                restored = self._restore_names(translated, names) if names else translated
                if restored is None:  # marcador perdido: traduz sem proteção
                    restored = self._generate(text, src_code)
                translated = restored or text
                self._remember(key, translated)
                self._history.append((text, translated))
                return translated
            except Exception as e:
                self._emit_error(e)
                self._remember(key, text)
                return text

    def unload(self) -> None:
        with self._lock:
            self._model = None
            self._ct2 = None
            self._tokenizer = None
            try:
                import torch
                if torch.cuda.is_available():
                    torch.cuda.empty_cache()
            except Exception:
                pass
