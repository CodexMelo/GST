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
_sc_failed = False


def _sc():
    """Retorna o módulo soundcard ou None se indisponível."""
    global _sc_module, _sc_failed
    if _sc_module is not None or _sc_failed:
        return _sc_module
    try:
        import soundcard
        _sc_module = soundcard
    except Exception as e:  # ImportError, OSError (libpulse ausente), etc.
        _sc_failed = True
        log.warning("soundcard indisponível: %s", e)
    return _sc_module


def is_linux() -> bool:
    return platform.system() == "Linux"


def _monitor_microphones() -> list:
    sc = _sc()
    out = []
    if sc is None:
        return out
    try:
        for mic in sc.all_microphones():
            if "monitor" in (mic.name or "").lower():
                out.append(mic)
    except Exception:
        log.exception("Falha ao listar monitores de áudio")
    return out


def list_output_devices() -> List[Dict]:
    sc = _sc()
    out: List[Dict] = []
    if sc is None:
        return out
    try:
        if is_linux():
            # No Linux, capturamos de "monitor sources" (loopback do sink)
            for mic in _monitor_microphones():
                out.append({"id": mic.id, "name": mic.name, "channels": mic.channels, "is_monitor": True})
            if not out:
                for sp in sc.all_speakers():
                    out.append({"id": sp.id, "name": sp.name, "channels": sp.channels, "is_monitor": False})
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
        if device_name:
            for mic in sc.all_microphones():
                if mic.name == device_name:
                    return mic
        mons = _monitor_microphones()
        if mons:
            return mons[0]
        mics = sc.all_microphones()
        return mics[0] if mics else None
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
