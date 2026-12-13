"""Worker process running in portable Python 3.11.
Reads JSON commands from stdin, writes JSON responses to stdout.
"""
import os as _os
try:  # prioridade baixa: o jogo sempre vem primeiro (evita travadas)
    _os.nice(10)
except Exception:
    pass
try:
    # SCHED_IDLE: o worker (e todas as threads que ele criar depois) só usa CPU
    # que o jogo deixou livre — o jogo nunca espera pelo OCR/tradução.
    _os.sched_setscheduler(0, _os.SCHED_IDLE, _os.sched_param(0))
except Exception:
    pass
for _v in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    _os.environ.setdefault(_v, "3")

import json
import os
import sys
import threading
import traceback

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)

# The portable Python's site-packages should already be on path
# since we invoke it with the right PYTHONPATH

from gst.pipeline import Pipeline
from gst.settings.settings import Settings
from gst.audio_capture.device_manager import list_output_devices
from gst.ocr.ocr_engine import OCREngine, available_engines
from gst.ocr.region_decky import RegionManager
from gst.ocr.ocr_pipeline import OCRPipeline

settings = None
pipeline = None
_status = "idle"
_last_subtitle = ""
_last_lang = ""
_last_error = None
_loop = None

# OCR state
ocr_engine = None
region_manager = None
ocr_pipeline = None
_ocr_running = False

def send(obj):
    print(json.dumps(obj), flush=True)

def _is_running():
    return bool(pipeline is not None and getattr(pipeline, "is_running", False))

def on_status(msg):
    global _status
    _status = msg
    send({"event": "status", "status": "running" if _is_running() else "idle",
          "ocr_running": _ocr_running, "message": msg})

def on_language(lang):
    global _last_lang
    _last_lang = lang
    send({"event": "language", "lang": lang})

# ---------------- overlay (legenda por cima do jogo) ----------------
_overlay = None

def _subtitle_mode():
    mode = settings.get("decky", "subtitle_mode", default=None) if settings else None
    if mode not in ("overlay", "toast", "panel"):
        # compatibilidade com a opção antiga "toast_subtitles"
        old = settings.get("decky", "toast_subtitles", default=None) if settings else None
        mode = "toast" if old is True else "overlay"
    return mode

def _get_overlay():
    global _overlay
    if _overlay is None:
        from gst.overlay.deck_overlay import DeckOverlay
        _overlay = DeckOverlay(
            font_size=settings.get("decky", "overlay_font_size", default=26),
            position=settings.get("decky", "overlay_position", default="bottom"),
            opacity=settings.get("decky", "overlay_opacity", default=0.55),
        )
    return _overlay

def on_subtitle(text):
    global _last_subtitle
    _last_subtitle = text
    send({"event": "subtitle", "text": text})
    try:
        if _subtitle_mode() == "overlay":
            _get_overlay().show(text)
        elif _overlay is not None:
            _overlay.hide()
    except Exception as e:
        send({"event": "error", "message": f"Overlay: {e}"})

def on_error(exc):
    global _last_error
    _last_error = str(exc)
    send({"event": "error", "message": str(exc)})

def cmd_start(device_name=None):
    global pipeline, settings
    if pipeline is not None and pipeline.is_running:
        return {"ok": False, "message": "Já em execução"}
    if settings is None:
        return {"ok": False, "message": "Não inicializado"}
    global translator
    if device_name:
        settings.set("audio", "device_name", value=device_name)
    if pipeline is None:  # reaproveita o objeto: não recarrega os modelos a cada início
        pipeline = Pipeline(
            settings=settings,
            on_status=on_status,
            on_language=on_language,
            on_subtitle=on_subtitle,
            on_error=on_error,
        )
    if translator is not None and pipeline.translator is None:
        # o OCR já carregou o tradutor: o áudio usa o mesmo (metade da RAM)
        pipeline.translator = translator
        pipeline._trans_key = _translator_key()
    try:
        pipeline.start()
    except Exception as e:
        return {"ok": False, "message": str(e)}
    translator = pipeline.translator
    return {"ok": True, "message": "Iniciando..."}

def _translator_key():
    """Mesma chave que o Pipeline usa para decidir se recarrega o tradutor."""
    from gst.hardware.detector import recommend_device
    trans_cfg = settings.get("translation") or {}
    device = trans_cfg.get("device") or recommend_device().get("translation_device", "cpu")
    return (trans_cfg.get("model_name", "facebook/nllb-200-distilled-600M"), device,
            settings.get("app", "models_path"))

def _retranslate_screen():
    """Idioma mudou: faz o OCR ler e traduzir de novo o texto que está na tela."""
    if ocr_pipeline is not None:
        try:
            ocr_pipeline._cache.clear()
            ocr_pipeline._last_texts.clear()
            ocr_pipeline._done_img.clear()
        except Exception:
            pass

def cmd_stop():
    global pipeline
    if pipeline is not None:
        try:
            pipeline.stop()
        except Exception as e:
            pass
    if _overlay is not None and not _ocr_running:
        _overlay.hide()
    return {"ok": True, "message": "Parado"}

def cmd_get_status():
    return {
        "running": _is_running(),
        "ocr_running": _ocr_running,
        "status": _status,
        "last_subtitle": _last_subtitle,
        "last_lang": _last_lang,
        "last_error": _last_error,
    }

def cmd_get_state():
    regions = region_manager.regions if region_manager else (settings.get("ocr", "regions", default=[]) or [])
    return {
        "running": _is_running(),
        "ocr_running": _ocr_running,
        "status": _status if isinstance(_status, str) else "",
        "last_subtitle": _last_subtitle,
        "last_lang": _last_lang,
        "device_name": settings.get("audio", "device_name", default=None),
        "whisper_model": settings.get("recognition", "whisper_model", default="base"),
        "target_language": settings.get("translation", "target_language", default="pt"),
        "regions": regions,
        "toast_subtitles": _subtitle_mode() == "toast",
        "subtitle_mode": _subtitle_mode(),
        "ocr_source_language": settings.get("ocr", "source_language", default="auto"),
        "source_language": settings.get("ocr", "source_language", default="auto"),
        "overlay_font_size": settings.get("decky", "overlay_font_size", default=26),
        "overlay_position": settings.get("decky", "overlay_position", default="bottom"),
        "overlay_opacity": settings.get("decky", "overlay_opacity", default=0.55),
        "ocr_trigger": settings.get("ocr", "trigger", default="always"),
    }

def cmd_set_option(section, key, value):
    allowed = {("decky", "toast_subtitles"), ("decky", "subtitle_mode"), ("decky", "overlay_font_size"),
               ("decky", "overlay_position"), ("decky", "overlay_opacity"),
               ("ocr", "interval"), ("ocr", "source_language"), ("ocr", "trigger"),
               ("recognition", "source_language")}
    if (section, key) not in allowed:
        return {"ok": False, "message": "Opção não permitida"}
    settings.set(section, key, value=value)
    if section == "decky" and key.startswith("overlay_") and _overlay is not None:
        _overlay.configure(font_size=settings.get("decky", "overlay_font_size", default=26),
                           position=settings.get("decky", "overlay_position", default="bottom"),
                           opacity=settings.get("decky", "overlay_opacity", default=0.55))
    if key == "subtitle_mode" and value != "overlay" and _overlay is not None:
        _overlay.hide()
    if section == "ocr" and key == "trigger":
        _apply_ocr_trigger()  # vale na hora, com o OCR ligado
    return {"ok": True}

def cmd_overlay_preview():
    """Mostra uma legenda de exemplo por 4 s (para ajustar tamanho/posição)."""
    import threading as _t
    ov = _get_overlay()
    ov.show("Exemplo de legenda do GST: ajuste o tamanho e a posição aqui.")
    _t.Timer(4.0, lambda: ov.show(_last_subtitle if _is_running() or _ocr_running else "")).start()
    return {"ok": True}

def cmd_snapshot():
    """Foto da tela do jogo (1280x800, já com as faixas pretas) em JPEG base64,
    para a tela de seleção de área. Coordenadas da foto = coordenadas da tela."""
    import base64, io
    from PIL import Image
    from gst.ocr.x11_grab import get_grabber, SCREEN_W, SCREEN_H
    from gst.ocr.gamescope_grab import get_gamescope_grabber
    gs = get_gamescope_grabber()
    frame = gs.frame(max_age=0) if gs is not None else None
    if frame is not None and float(frame[::8, ::8].std()) < 4:
        frame = None  # quadro vazio (jogo carregando): tenta a janela
    if frame is not None:  # tela exatamente como aparece (qualquer tipo de jogo)
        out = io.BytesIO()
        Image.fromarray(frame, "RGB").save(out, "JPEG", quality=70)
        return {"ok": True, "width": SCREEN_W, "height": SCREEN_H,
                "image": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()}
    g = get_grabber()
    if g is None:
        return {"ok": False, "message": "Captura de tela indisponível"}
    t = g.find_game_window()
    if t is None:
        return {"ok": False, "message": "Nenhum jogo aberto. Abra o jogo e tente de novo."}
    g._target, g._target_time = t, __import__("time").time()
    _, _, ww, wh = t
    arr = g.grab(0, 0, SCREEN_W, SCREEN_H)  # janela inteira
    if arr is None or float(arr[::8, ::8].std()) < 4:
        return {"ok": False, "message": "A foto veio vazia (preta/branca). Desligue a Gravação de jogo "
                "do Steam (ela ocupa a captura), deixe o jogo na tela e tente de novo."}
    img = Image.fromarray(arr, "RGB")
    scale = min(SCREEN_W / ww, SCREEN_H / wh)
    dw, dh = max(1, round(ww * scale)), max(1, round(wh * scale))
    canvas = Image.new("RGB", (SCREEN_W, SCREEN_H), (0, 0, 0))
    canvas.paste(img.resize((dw, dh)), ((SCREEN_W - dw) // 2, (SCREEN_H - dh) // 2))
    out = io.BytesIO()
    canvas.save(out, "JPEG", quality=70)
    return {"ok": True, "width": SCREEN_W, "height": SCREEN_H,
            "image": "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()}

def cmd_diag():
    lines = [f"Python {sys.version.split()[0]}",
             f"DISPLAY={os.environ.get('DISPLAY')}  XAUTHORITY={'sim' if os.environ.get('XAUTHORITY') else 'não'}",
             f"PULSE_SERVER={os.environ.get('PULSE_SERVER')}"]
    for mod in ("numpy", "soundcard", "faster_whisper", "ctranslate2", "torch", "transformers", "rapidocr_onnxruntime", "mss", "cv2"):
        try:
            __import__(mod)
            lines.append(f"OK  {mod}")
        except Exception as e:
            lines.append(f"ERRO {mod}: {str(e)[:120]}")
    try:
        import getpass
        lines.append(f"Usuário: {getpass.getuser()}")
    except Exception:
        pass
    try:
        from gst.audio_capture.device_manager import last_error, get_capture_microphone
        devs = list_output_devices()
        if devs:
            mic = get_capture_microphone(None)
            lines.append(f"Áudio: OK {sum(1 for d in devs if d.get('id') != '@default')} saída(s); padrão = {getattr(mic, 'name', '?')}")
        else:
            lines.append("ERRO áudio: nenhuma saída encontrada" + (f" ({last_error()[:120]})" if last_error() else ""))
    except Exception as e:
        lines.append(f"ERRO áudio: {str(e)[:120]}")
    try:
        from gst.ocr.gamescope_grab import get_gamescope_grabber
        gs = get_gamescope_grabber()
        f = gs.frame(max_age=0) if gs is not None else None
        if f is not None:
            lines.append(f"Tela (gamescope): OK {f.shape[1]}x{f.shape[0]}")
        else:
            lines.append("Tela (gamescope): indisponível — usando a janela X11")
    except Exception as e:
        lines.append(f"Tela (gamescope): {str(e)[:100]}")
    try:
        from gst.ocr.x11_grab import get_grabber
        g = get_grabber()
        if g is None:
            lines.append("ERRO tela: libX11 indisponível")
        else:
            t = g.find_game_window()
            if t is None:
                lines.append("Tela: nenhuma janela de jogo (abra um jogo e rode de novo)")
            else:
                img = g.grab(0, 0, 64, 64)
                lines.append(f"Tela: OK janela {t[2]}x{t[3]} em {t[0]}, captura {img.shape[1]}x{img.shape[0]}")
    except Exception as e:
        lines.append(f"ERRO tela: {str(e)[:120]}")
    return {"ok": not any(l.startswith("ERRO") for l in lines), "lines": lines}

def cmd_list_devices():
    try:
        return list_output_devices()
    except Exception as e:
        return []

def cmd_set_target_language(lang):
    """Idioma de SAÍDA: vale para áudio e OCR, na hora (sem reiniciar)."""
    if settings is None:
        return {"ok": False, "message": "Não inicializado"}
    settings.set("translation", "target_language", value=lang)
    tr = translator or (pipeline.translator if pipeline is not None else None)
    if tr is not None:
        tr.configure(lang, tr.beam_size, tr.max_length)
    _retranslate_screen()
    return {"ok": True}

def cmd_set_source_language(lang):
    """Idioma ORIGINAL do jogo: vale para o reconhecimento de fala e o OCR."""
    if settings is None:
        return {"ok": False, "message": "Não inicializado"}
    lang = lang or "auto"
    settings.set("recognition", "source_language", value=lang, save=False)
    settings.set("ocr", "source_language", value=lang)
    if pipeline is not None and getattr(pipeline, "recognizer", None) is not None:
        pipeline.recognizer.language = lang
    _retranslate_screen()
    return {"ok": True}

def cmd_set_whisper_model(model):
    if settings is None:
        return {"ok": False, "message": "Não inicializado"}
    settings.set("recognition", "whisper_model", value=model)
    return {"ok": True}

# ---------------- OCR commands ----------------
def cmd_ocr_start():
    global _ocr_running
    if not _ensure_ocr():
        return {"ok": False, "message": "OCR não disponível (instale rapidocr ou paddleocr)"}
    if _ocr_running:
        return {"ok": False, "message": "OCR já em execução"}
    try:
        ocr_pipeline.start()
        _ocr_running = True
        _apply_ocr_trigger()
        return {"ok": True, "message": "OCR iniciado"}
    except Exception as e:
        on_error(e)
        return {"ok": False, "message": str(e)}

_voice = None  # detector de voz do modo "OCR só quando houver voz"

def _apply_ocr_trigger():
    """Liga/desliga o detector de voz conforme a opção ocr.trigger."""
    global _voice
    want = _ocr_running and settings.get("ocr", "trigger", default="always") == "voice"
    if want and _voice is None:
        from gst.audio_capture.voice_detector import VoiceDetector
        dev = settings.get("audio", "device_name", default=None)
        _voice = VoiceDetector(device_name=dev, on_status=on_status)
        _voice.start()
    elif not want and _voice is not None:
        _voice.stop()
        _voice = None
    if ocr_pipeline is not None:
        ocr_pipeline.gate = _voice.active if _voice is not None else None

def cmd_ocr_stop():
    global _ocr_running
    if ocr_pipeline is not None:
        try:
            ocr_pipeline.stop()
        except Exception as e:
            on_error(e)
    _ocr_running = False
    _apply_ocr_trigger()
    if _overlay is not None and not _is_running():
        _overlay.hide()
    return {"ok": True, "message": "OCR parado"}

def cmd_ocr_status():
    return {
        "running": _ocr_running,
        "engines": available_engines(),
        "regions": region_manager.regions if region_manager else [],
    }

def cmd_ocr_add_region(name, x, y, w, h):
    global region_manager
    if region_manager is None:
        region_manager = RegionManager(settings)
    region_manager.add(name, x, y, w, h)
    return {"ok": True, "message": f"Região '{name}' adicionada"}

def cmd_ocr_remove_region(idx):
    global region_manager
    if region_manager is None:
        region_manager = RegionManager(settings)
    region_manager.remove(idx)
    return {"ok": True, "message": "Região removida"}

def cmd_ocr_list_regions():
    global region_manager
    if region_manager is None:
        region_manager = RegionManager(settings)
    return region_manager.regions

# ---------------- OCR commands ----------------
def _ensure_ocr():
    global ocr_engine, region_manager, ocr_pipeline, translator
    if region_manager is None:
        region_manager = RegionManager(settings)
    if ocr_engine is None:
        engines = available_engines()
        if not engines:
            return False
        engine_name = settings.get("ocr", "engine", default="rapidocr")
        if engine_name not in engines:
            engine_name = engines[0]
        ocr_engine = OCREngine(engine=engine_name)
    if translator is None and pipeline is not None and pipeline.translator is not None:
        translator = pipeline.translator  # mesmo modelo do áudio: não carrega outro
    if translator is None:
        try:
            from gst.translation.translator import NLLBTranslator
            translator = NLLBTranslator(
                model_name=settings.get("translation", "model_name", default="facebook/nllb-200-distilled-600M"),
                device=_translator_key()[1],
                target_lang=settings.get("translation", "target_language", default="pt"),
                models_path=settings.get("app", "models_path", default=None),
                on_status=on_status,
                on_error=on_error,
            )
        except Exception as e:
            on_error(e)
            return False
    if ocr_pipeline is None:
        ocr_pipeline = OCRPipeline(
            settings=settings,
            region_manager=region_manager,
            ocr_engine=ocr_engine,
            translator=translator,
            on_status=on_status,
            on_subtitle=on_subtitle,
            on_error=on_error,
        )
    return True

# Need a translator reference for OCR
translator = None

def main():
    global settings
    settings_path = sys.argv[1] if len(sys.argv) > 1 else None
    settings = Settings(path=settings_path)
    send({"event": "ready", "message": "Worker pronto"})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
        except json.JSONDecodeError:
            send({"error": "JSON inválido"})
            continue
        action = cmd.get("action")
        try:
            if action == "start":
                result = cmd_start(cmd.get("device_name"))
            elif action == "stop":
                result = cmd_stop()
            elif action == "status":
                result = cmd_get_status()
            elif action == "get_state":
                result = cmd_get_state()
            elif action == "set_option":
                result = cmd_set_option(cmd.get("section"), cmd.get("key"), cmd.get("value"))
            elif action == "set_source_language":
                result = cmd_set_source_language(cmd.get("lang"))
            elif action == "snapshot":
                result = cmd_snapshot()
            elif action == "overlay_preview":
                result = cmd_overlay_preview()
            elif action == "diag":
                result = cmd_diag()
            elif action == "list_devices":
                result = cmd_list_devices()
            elif action == "set_target_language":
                result = cmd_set_target_language(cmd.get("lang"))
            elif action == "set_whisper_model":
                result = cmd_set_whisper_model(cmd.get("model"))
            elif action == "ocr_start":
                result = cmd_ocr_start()
            elif action == "ocr_stop":
                result = cmd_ocr_stop()
            elif action == "ocr_status":
                result = cmd_ocr_status()
            elif action == "ocr_add_region":
                result = cmd_ocr_add_region(cmd.get("name", "region"), cmd.get("x", 0), cmd.get("y", 0), cmd.get("w", 100), cmd.get("h", 100))
            elif action == "ocr_remove_region":
                result = cmd_ocr_remove_region(cmd.get("idx", 0))
            elif action == "ocr_list_regions":
                result = cmd_ocr_list_regions()
            elif action == "quit":
                cmd_stop()
                send({"event": "quit", "message": "Encerrando"})
                break
            else:
                result = {"ok": False, "message": f"Ação desconhecida: {action}"}
            send({"result": result, "id": cmd.get("id")})
        except Exception as e:
            send({"result": {"ok": False, "message": str(e)}, "id": cmd.get("id"), "traceback": traceback.format_exc()})

if __name__ == "__main__":
    main()