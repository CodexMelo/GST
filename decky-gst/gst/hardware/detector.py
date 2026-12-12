"""Detecção de hardware: CPU, GPU/CUDA, RAM, recomendação de dispositivo."""
from __future__ import annotations

import copy
import platform
from functools import lru_cache

import psutil


@lru_cache(maxsize=1)
def _cpu_name() -> str:
    try:
        import cpuinfo  # type: ignore
        info = cpuinfo.get_cpu_info()
        return info.get("brand_raw") or platform.processor() or "CPU"
    except Exception:
        return platform.processor() or "CPU"


def _cpu_freq():
    try:
        f = psutil.cpu_freq()  # pode levantar exceção em alguns sistemas (ARM/VMs)
        return f.current if f else None
    except Exception:
        return None


def detect_cpu() -> dict:
    return {
        "name": _cpu_name(),
        "cores_physical": psutil.cpu_count(logical=False) or 1,
        "cores_logical": psutil.cpu_count(logical=True) or 1,
        "freq_mhz": _cpu_freq(),
    }


def detect_ram() -> dict:
    vm = psutil.virtual_memory()
    return {
        "total_gb": round(vm.total / (1024 ** 3), 2),
        "available_gb": round(vm.available / (1024 ** 3), 2),
        "percent_used": vm.percent,
    }


def detect_gpu() -> dict:
    """GPU não muda em tempo de execução: detecta uma vez (importar torch é lento)."""
    return copy.deepcopy(_detect_gpu_cached())


@lru_cache(maxsize=1)
def _detect_gpu_cached() -> dict:
    info = {
        "cuda_available": False,
        "device_count": 0,
        "devices": [],
        "cuda_version": None,
    }
    try:
        import torch
        info["cuda_available"] = bool(torch.cuda.is_available())
        info["device_count"] = torch.cuda.device_count() if info["cuda_available"] else 0
        if info["cuda_available"]:
            info["cuda_version"] = torch.version.cuda
            for i in range(info["device_count"]):
                props = torch.cuda.get_device_properties(i)
                info["devices"].append({
                    "index": i,
                    "name": props.name,
                    "vram_gb": round(props.total_memory / (1024 ** 3), 2),
                    "compute_capability": f"{props.major}.{props.minor}",
                })
    except Exception as e:
        info["error"] = str(e)
    return info


def recommend_device() -> dict:
    """Recomenda CPU/GPU e parâmetros de processamento."""
    gpu = detect_gpu()
    ram = detect_ram()
    rec = {"device": "cpu", "compute_type": "int8", "whisper_model": "base"}
    if gpu["cuda_available"] and gpu["devices"]:
        vram = gpu["devices"][0]["vram_gb"]
        if vram >= 8:
            rec = {"device": "cuda", "compute_type": "float16", "whisper_model": "medium"}
        elif vram >= 4:
            rec = {"device": "cuda", "compute_type": "float16", "whisper_model": "small"}
        else:
            rec = {"device": "cuda", "compute_type": "int8_float16", "whisper_model": "base"}
    else:
        if ram["total_gb"] >= 16:
            rec["whisper_model"] = "small"
        elif ram["total_gb"] >= 8:
            rec["whisper_model"] = "base"
        else:
            rec["whisper_model"] = "tiny"
    # translation model suggestion
    if gpu["cuda_available"]:
        rec["translation_device"] = "cuda"
    else:
        rec["translation_device"] = "cpu"
    return rec


def system_summary() -> dict:
    return {
        "cpu": detect_cpu(),
        "ram": detect_ram(),
        "gpu": detect_gpu(),
        "recommendation": recommend_device(),
        "platform": platform.platform(),
    }
