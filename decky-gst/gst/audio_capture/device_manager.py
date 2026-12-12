"""Gerenciamento de dispositivos de áudio (saídas) - cross-platform.

O `soundcard` é importado de forma preguiçosa: em máquinas sem a biblioteca de
áudio do sistema (PulseAudio/WASAPI) o app ainda abre e mostra o erro no log,
em vez de falhar na importação.
"""
from __future__ import annotations

import logging
import platform
from typing import Dict, List, Optional

log = logging.getLogger(__name__)
_sc_module = None
_sc_failed = 0.0


def _sc():
    """Retorna o módulo soundcard ou None se indisponível.
    Se falhar (ex.: PipeWire ainda não pronto), tenta de novo após 5 s."""
    global _sc_module, _sc_failed, _sc_error
    import time
    if _sc_module is not None:
        return _sc_module
    if _sc_failed and time.time() - _sc_failed < 5:
        return None
    try:
        import soundcard
        _sc_module = soundcard
        _sc_error = None
    except Exception as e:  # ImportError, OSError (libpulse ausente), etc.
        _sc_error = f"{type(e).__name__}: {e}"
        _sc_failed = time.time()
        log.warning("soundcard indisponível: %s", e)
    return _sc_module


def is_linux() -> bool:
    return platform.system() == "Linux"


DEFAULT_DEVICE = "Saída padrão (automático)"
_sc_error = None


def last_error() -> Optional[str]:
    """Motivo de o soundcard não carregar (para o Diagnóstico)."""
    return _sc_error


def _monitor_microphones() -> list:
    """Monitores = loopback do que sai no alto-falante/fone (o som do jogo).
    No soundcard eles só aparecem com include_loopback=True."""
    sc = _sc()
    out = []
    if sc is None:
        return out
    try:
        for mic in sc.all_microphones(include_loopback=True):
            if getattr(mic, "isloopback", False) or "monitor" in (mic.name or "").lower() \
                    or str(getattr(mic, "id", "")).endswith(".monitor"):
                out.append(mic)
    except Exception:
        log.exception("Falha ao listar monitores de áudio")
    return out


def _default_monitor():
    """Monitor da saída atual (troca sozinho entre alto-falante, fone e bluetooth)."""
    sc = _sc()
    if sc is None:
        return None
    try:
        sp = sc.default_speaker()
        mons = _monitor_microphones()
        for m in mons:
            if str(m.id) == f"{sp.id}.monitor":
                return m
        for m in mons:
            if str(sp.id) in str(m.id) or (sp.name and sp.name in (m.name or "")):
                return m
        return mons[0] if mons else None
    except Exception:
        log.exception("Falha ao achar o monitor da saída padrão")
        mons = _monitor_microphones()
        return mons[0] if mons else None


def list_output_devices() -> List[Dict]:
    sc = _sc()
    out: List[Dict] = []
    if sc is None:
        return out
    try:
        if is_linux():
            # No Linux, capturamos de "monitor sources" (loopback do sink)
            mons = _monitor_microphones()
            if mons:
                out.append({"id": "@default", "name": DEFAULT_DEVICE, "channels": 2, "is_monitor": True})
            for mic in mons:
                out.append({"id": mic.id, "name": mic.name, "channels": mic.channels, "is_monitor": True})
        else:
            for sp in sc.all_speakers():
                out.append({"id": sp.id, "name": sp.name, "channels": sp.channels, "is_monitor": False})
    except Exception:
        log.exception("Falha ao listar dispositivos de saída")
    return out


def get_capture_microphone(device_name: Optional[str] = None):
    """Retorna um objeto soundcard pronto para gravar (loopback)."""
    sc = _sc()
    if sc is None:
        return None
    if is_linux():
        if device_name and device_name != DEFAULT_DEVICE:
            for mic in _monitor_microphones():
                if mic.name == device_name:
                    return mic
            log.warning("Dispositivo '%s' não encontrado; usando a saída padrão.", device_name)
        # Nunca cai para o microfone de verdade: gravaria a sala, não o jogo.
        return _default_monitor()
    sp = get_speaker(device_name)
    if sp is None:
        return None
    try:
        return sc.get_microphone(id=sp.id, include_loopback=True)
    except Exception:
        log.exception("Falha ao abrir loopback de %s", getattr(sp, "name", "?"))
        return None


def get_speaker(name: Optional[str] = None):
    sc = _sc()
    if sc is None:
        return None
    if name:
        for sp in sc.all_speakers():
            if sp.name == name:
                return sp
        log.warning("Dispositivo '%s' não encontrado; usando o padrão.", name)
    try:
        return sc.default_speaker()
    except Exception:
        sps = sc.all_speakers()
        return sps[0] if sps else None


def default_device_name() -> Optional[str]:
    devs = list_output_devices()
    return devs[0]["name"] if devs else None
