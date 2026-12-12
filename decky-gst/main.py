import os
import sys
import asyncio
import json
import subprocess
import threading
import traceback

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
if PLUGIN_DIR not in sys.path:
    sys.path.insert(0, PLUGIN_DIR)

# Decky SDK
try:
    import decky
    log = decky.logger
except Exception:
    import logging
    logging.basicConfig(level=logging.DEBUG)
    log = logging.getLogger("gst")
    decky = None

PYTHON_TARBALL = os.path.join(PLUGIN_DIR, "python3.11-portable.tar.gz")
PYTHON_DIR = os.path.join(PLUGIN_DIR, "python3.11-portable")
PYTHON_BIN = os.path.join(PYTHON_DIR, "python", "bin", "python3.11")
WORKER_SCRIPT = os.path.join(PLUGIN_DIR, "worker.py")

# Global worker process
_worker_proc = None
_worker_lock = threading.Lock()
_cmd_counter = 0
_pending = {}
_pending_lock = threading.Lock()
_reader_thread = None
_loop = None


def _extract_python():
    """Extract portable Python on first run."""
    if os.path.isfile(PYTHON_BIN):
        return True
    if not os.path.isfile(PYTHON_TARBALL):
        return False
    try:
        import tarfile
        with tarfile.open(PYTHON_TARBALL, "r:gz") as tar:
            tar.extractall(PLUGIN_DIR)
        # Fix permissions
        os.chmod(PYTHON_BIN, 0o755)
        for root, dirs, files in os.walk(os.path.join(PYTHON_DIR, "python", "bin")):
            for f in files:
                os.chmod(os.path.join(root, f), 0o755)
        log.info("Python portável extraído com sucesso")
        return os.path.isfile(PYTHON_BIN)
    except Exception as e:
        log.error("Falha ao extrair Python: %s", traceback.format_exc())
        return False


def _session_env():
    """Variáveis da sessão de jogo do usuário (o Decky roda como root, sem elas).

    Fonte confiável: /run/user/<uid>/gamescope-environment, escrito pelo próprio
    gamescope. NÃO copiar do processo do Steam: ele roda dentro do contêiner
    pressure-vessel, e os caminhos dele (/run/pressure-vessel/...) não existem
    fora -> o áudio falhava e o worker caía com 'free(): invalid size'."""
    uid = 1000
    try:
        import pwd
        uid = pwd.getpwnam((getattr(decky, "DECKY_USER", None) if decky else None) or "deck").pw_uid
    except Exception:
        pass
    runtime = f"/run/user/{uid}"
    env = {}
    try:
        with open(os.path.join(runtime, "gamescope-environment"), encoding="utf-8", errors="ignore") as f:
            for line in f:
                k, _, v = line.rstrip("\n").partition("=")
                if k in ("DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR") and v:
                    env[k] = v
    except Exception:
        log.info("gamescope-environment não encontrado (modo desktop?)")

    env.setdefault("XDG_RUNTIME_DIR", runtime)
    env.setdefault("DISPLAY", ":0")
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime}/bus")
    # Xwayland do gamescope não exige cookie; só passa XAUTHORITY se existir.
    xa = env.get("XAUTHORITY")
    if not xa or "pressure-vessel" in xa or not os.path.exists(xa):
        env.pop("XAUTHORITY", None)
        import glob
        cands = sorted(glob.glob(os.path.join(runtime, "xauth_*")), key=os.path.getmtime, reverse=True)
        if cands:
            env["XAUTHORITY"] = cands[0]
    pulse = os.path.join(runtime, "pulse", "native")
    if os.path.exists(pulse):
        env["PULSE_SERVER"] = f"unix:{pulse}"
    log.info("Ambiente da sessão: %s", {k: env.get(k) for k in ("DISPLAY", "XAUTHORITY", "PULSE_SERVER")})
    return env


def _kill_stale_workers():
    """Encerra workers órfãos de execuções anteriores do plugin."""
    me = os.getpid()
    for pid in os.listdir("/proc"):
        if not pid.isdigit() or int(pid) == me:
            continue
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                cmd = f.read().split(b"\0")
            if any(c.decode(errors="ignore") == WORKER_SCRIPT for c in cmd):
                if _worker_proc is not None and int(pid) == _worker_proc.pid:
                    continue
                os.kill(int(pid), 9)
                log.info("Worker órfão encerrado: %s", pid)
        except Exception:
            continue


_start_lock = threading.Lock()


def _deck_user():
    """(uid, gid, home, nome) do usuário da sessão (normalmente 'deck')."""
    try:
        import pwd
        name = (getattr(decky, "DECKY_USER", None) if decky else None) or "deck"
        pw = pwd.getpwnam(name)
        return pw.pw_uid, pw.pw_gid, pw.pw_dir, name
    except Exception:
        return None


def _give_to_user(path, uid, gid):
    """O worker roda como 'deck': ele precisa poder gravar config/regiões."""
    try:
        if os.path.isdir(path):
            os.chown(path, uid, gid)
            for root, dirs, files in os.walk(path):
                for n in dirs + files:
                    os.chown(os.path.join(root, n), uid, gid)
        elif os.path.exists(path):
            os.chown(path, uid, gid)
    except Exception:
        log.warning("chown falhou em %s: %s", path, traceback.format_exc())


def _start_worker(settings_path):
    with _start_lock:
        return _start_worker_locked(settings_path)


def _start_worker_locked(settings_path):
    global _worker_proc, _reader_thread
    if _worker_proc is not None and _worker_proc.poll() is None:
        return True
    _kill_stale_workers()
    if not _extract_python():
        return False
    env = os.environ.copy()
    env.update(_session_env())
    env["PYTHONPATH"] = PLUGIN_DIR
    env["PYTHONUNBUFFERED"] = "1"
    env["LD_LIBRARY_PATH"] = os.path.join(PYTHON_DIR, "python", "lib")
    env.pop("PYTHONHOME", None)
    # Roda o worker como o usuário da sessão (não root): o PipeWire/PulseAudio
    # e o X do modo jogo pertencem a ele; como root o áudio não aparece.
    user_kw = {}
    u = _deck_user() if hasattr(os, "getuid") and os.getuid() == 0 else None
    if u:
        uid, gid, home, name = u
        _give_to_user(os.path.dirname(settings_path), uid, gid)
        env.update({"HOME": home, "USER": name, "LOGNAME": name})
        user_kw = {"user": uid, "group": gid, "extra_groups": []}
    # stderr vai para arquivo: um PIPE nunca lido enche (barra de download dos
    # modelos, avisos do torch) e congela o worker.
    log_dir = (getattr(decky, "DECKY_PLUGIN_LOG_DIR", None) if decky else None) or PLUGIN_DIR
    os.makedirs(log_dir, exist_ok=True)
    err_file = open(os.path.join(log_dir, "worker.log"), "a", buffering=1)
    try:
        _worker_proc = subprocess.Popen(
            [PYTHON_BIN, WORKER_SCRIPT, settings_path],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=err_file,
            text=True,
            bufsize=1,
            env=env,
            cwd=PLUGIN_DIR,
            **user_kw,
        )
        log.info("Worker iniciado (pid %s, usuário %s)", _worker_proc.pid, user_kw.get("user", "atual"))
        _reader_thread = threading.Thread(target=_reader_loop, daemon=True)
        _reader_thread.start()
        return True
    except Exception as e:
        log.error("Falha ao iniciar worker: %s", traceback.format_exc())
        return False


def _reader_loop():
    global _worker_proc
    proc = _worker_proc
    if proc is None or proc.stdout is None:
        return
    for line in proc.stdout:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            log.warning("Worker output não-JSON: %s", line)
            continue
        # Handle events
        if "event" in obj:
            evt = obj["event"]
            if evt == "ready":
                log.info("Worker pronto")
            elif evt == "status":
                if _loop and decky:
                    asyncio.run_coroutine_threadsafe(
                        decky.emit("gst_status", {"status": obj.get("status", "running"), "message": obj.get("message", "")}),
                        _loop,
                    )
            elif evt == "subtitle":
                if _loop and decky:
                    asyncio.run_coroutine_threadsafe(
                        decky.emit("gst_subtitle", {"text": obj.get("text", "")}),
                        _loop,
                    )
            elif evt == "language":
                if _loop and decky:
                    asyncio.run_coroutine_threadsafe(
                        decky.emit("gst_language", {"lang": obj.get("lang", "")}),
                        _loop,
                    )
            elif evt == "error":
                if _loop and decky:
                    asyncio.run_coroutine_threadsafe(
                        decky.emit("gst_error", {"message": obj.get("message", "")}),
                        _loop,
                    )
            elif evt == "quit":
                log.info("Worker encerrado")
        elif "result" in obj:
            req_id = obj.get("id")
            with _pending_lock:
                fut = _pending.pop(req_id, None)
            if fut is not None and not fut.done():
                fut.set_result(obj["result"])
        elif "error" in obj and "result" not in obj:
            pass
    # stdout fechou: o worker terminou (ou caiu). Avisa a interface.
    code = proc.wait()
    with _pending_lock:
        for fut in list(_pending.values()):
            try:
                fut.set_result({"ok": False, "message": "Worker encerrado"})
            except Exception:
                pass
        _pending.clear()
    if code not in (0, None):
        log.error("Worker caiu (código %s). Veja worker.log", code)
        if _loop and decky:
            asyncio.run_coroutine_threadsafe(decky.emit("gst_status", {"status": "idle", "ocr_running": False,
                "message": f"O processo de legenda caiu (código {code}). Toque em Iniciar de novo."}), _loop)


def _send_cmd(action, params=None, timeout=30):
    global _worker_proc, _cmd_counter
    if _worker_proc is None or _worker_proc.poll() is not None:
        return {"ok": False, "message": "Worker não está rodando"}
    with _pending_lock:
        _cmd_counter += 1
        req_id = _cmd_counter
    # roda numa thread (asyncio.to_thread): sincroniza com threading.Event
    result_container = {"result": None}
    event = threading.Event()

    def on_result(res):
        result_container["result"] = res
        event.set()

    with _pending_lock:
        _pending[req_id] = type("F", (), {"set_result": lambda self, r: on_result(r), "done": lambda self: event.is_set()})()

    cmd = {"action": action, "id": req_id}
    if params:
        cmd.update(params)
    try:
        _worker_proc.stdin.write(json.dumps(cmd) + "\n")
        _worker_proc.stdin.flush()
    except Exception as e:
        return {"ok": False, "message": f"Erro ao enviar comando: {e}"}

    event.wait(timeout=timeout)
    if result_container["result"] is None:
        return {"ok": False, "message": "Timeout aguardando resposta do worker"}
    return result_container["result"]


async def _cmd(action, params=None, timeout=30):
    return await asyncio.to_thread(_send_cmd, action, params, timeout)


async def _ensure_worker(settings_path):
    return await asyncio.to_thread(_start_worker, settings_path)


class Plugin:
    def __init__(self):
        self.settings_path = None
        self._status = "idle"
        self._last_subtitle = ""
        self._last_lang = ""
        self._last_error = None

    async def _main(self):
        global _loop
        _loop = asyncio.get_event_loop()
        settings_dir = getattr(decky, "DECKY_PLUGIN_SETTINGS_DIR", None) if decky else None
        if not settings_dir:
            settings_dir = os.path.join(os.path.expanduser("~"), ".config", "gst")
        os.makedirs(settings_dir, exist_ok=True)
        self.settings_path = os.path.join(settings_dir, "config.json")
        log.info("GST plugin iniciado. Config: %s", self.settings_path)
        if decky:
            await decky.emit("gst_status", {"status": "idle", "message": "Pronto"})

    async def _unload(self):
        await self.stop_capture()
        # Quit worker
        try:
            await _cmd("quit", timeout=5)
        except Exception:
            pass
        if _worker_proc is not None:
            try:
                _worker_proc.terminate()
            except Exception:
                pass
        log.info("GST plugin descarregado.")

    async def _uninstall(self):
        pass

    async def _migration(self):
        pass

    # ---------------- RPCs ----------------
    async def _call(self, action, params=None, default=None, timeout=30, ensure=True):
        """Garante o worker (se pedido) e envia o comando sem travar o Decky."""
        if ensure:
            if not await _ensure_worker(self.settings_path):
                msg = "Falha ao iniciar o worker (Python portátil). Veja worker.log"
                if decky:
                    await decky.emit("gst_error", {"message": msg})
                return default if default is not None else {"ok": False, "message": msg}
        elif _worker_proc is None or _worker_proc.poll() is not None:
            return default
        res = await _cmd(action, params, timeout)
        if default is not None and not isinstance(res, type(default)):
            return default
        return res

    async def get_state(self):
        """Tudo o que a interface precisa ao abrir (o painel desmonta ao fechar)."""
        return await self._call("get_state", default={
            "running": False, "ocr_running": False, "status": "", "last_subtitle": "",
            "last_lang": "", "device_name": None, "whisper_model": "base",
            "target_language": "pt", "regions": [], "toast_subtitles": True,
        })

    async def get_status(self):
        return await self._call("status", ensure=False, default={"running": False, "status": "idle"})

    async def list_audio_devices(self):
        return await self._call("list_devices", default=[])

    async def start_capture(self, device_name=None):
        params = {"device_name": device_name} if device_name else None
        return await self._call("start", params, timeout=300)

    async def stop_capture(self):
        return await self._call("stop", ensure=False, default={"ok": True, "message": "Parado"})

    async def set_target_language(self, lang):
        return await self._call("set_target_language", {"lang": lang})

    async def set_source_language(self, lang):
        return await self._call("set_source_language", {"lang": lang})

    async def set_whisper_model(self, model):
        return await self._call("set_whisper_model", {"model": model})

    async def set_option(self, section, key, value):
        return await self._call("set_option", {"section": section, "key": key, "value": value})

    # ---------------- OCR RPCs ----------------
    async def ocr_start(self):
        # a primeira vez carrega o modelo de tradução: pode demorar
        return await self._call("ocr_start", timeout=300)

    async def ocr_stop(self):
        return await self._call("ocr_stop", ensure=False, default={"ok": True, "message": "OCR parado"})

    async def ocr_status(self):
        return await self._call("ocr_status", default={"running": False, "engines": [], "regions": []})

    async def ocr_add_region(self, name, x, y, w, h):
        return await self._call("ocr_add_region", {"name": name, "x": x, "y": y, "w": w, "h": h})

    async def ocr_remove_region(self, idx):
        return await self._call("ocr_remove_region", {"idx": idx})

    async def ocr_list_regions(self):
        return await self._call("ocr_list_regions", default=[])

    async def snapshot(self):
        return await self._call("snapshot", timeout=30)

    async def overlay_preview(self):
        return await self._call("overlay_preview")

    async def diagnose(self):
        """Testa imports, áudio e captura de tela dentro do worker."""
        return await self._call("diag", timeout=120, default={"ok": False, "lines": ["Sem resposta do worker"]})
