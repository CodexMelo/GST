"""Captura de tela no modo jogo do Steam Deck (gamescope).

No gamescope, XGetImage na janela raiz falha com BadMatch (erro 8): é o que o
`mss` faz. Mas o gamescope é um compositor X (Composite), então cada janela tem
o próprio conteúdo e XGetImage *na janela do jogo* funciona.

Este módulo usa só ctypes + libX11 (já presente no SteamOS):
  - procura a janela do jogo nos Xwayland do gamescope (:0, :1, :2)
  - captura a região pedida, convertendo das coordenadas da tela do Deck
    (1280x800) para o tamanho real da janela do jogo.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import threading
import time
from typing import Optional, Tuple

import numpy as np

log = logging.getLogger(__name__)

SCREEN_W, SCREEN_H = 1280, 800
ZPixmap = 2
AllPlanes = 0xFFFFFFFF
IsViewable = 2
SKIP_CLASSES = ("steam", "steamwebhelper", "gamescope", "mangoapp", "xwaylandvideobridge")

Window = ctypes.c_ulong


class XErrorEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("display", ctypes.c_void_p),
                ("resourceid", ctypes.c_ulong), ("serial", ctypes.c_ulong),
                ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                ("minor_code", ctypes.c_ubyte)]


class XWindowAttributes(ctypes.Structure):
    _fields_ = [("x", ctypes.c_int), ("y", ctypes.c_int),
                ("width", ctypes.c_int), ("height", ctypes.c_int),
                ("border_width", ctypes.c_int), ("depth", ctypes.c_int),
                ("visual", ctypes.c_void_p), ("root", Window),
                ("class_", ctypes.c_int), ("bit_gravity", ctypes.c_int),
                ("win_gravity", ctypes.c_int), ("backing_store", ctypes.c_int),
                ("backing_planes", ctypes.c_ulong), ("backing_pixel", ctypes.c_ulong),
                ("save_under", ctypes.c_int), ("colormap", ctypes.c_ulong),
                ("map_installed", ctypes.c_int), ("map_state", ctypes.c_int),
                ("all_event_masks", ctypes.c_long), ("your_event_mask", ctypes.c_long),
                ("do_not_propagate_mask", ctypes.c_long), ("override_redirect", ctypes.c_int),
                ("screen", ctypes.c_void_p)]


class XImage(ctypes.Structure):
    _fields_ = [("width", ctypes.c_int), ("height", ctypes.c_int),
                ("xoffset", ctypes.c_int), ("format", ctypes.c_int),
                ("data", ctypes.c_void_p), ("byte_order", ctypes.c_int),
                ("bitmap_unit", ctypes.c_int), ("bitmap_bit_order", ctypes.c_int),
                ("bitmap_pad", ctypes.c_int), ("depth", ctypes.c_int),
                ("bytes_per_line", ctypes.c_int), ("bits_per_pixel", ctypes.c_int),
                ("red_mask", ctypes.c_ulong), ("green_mask", ctypes.c_ulong),
                ("blue_mask", ctypes.c_ulong)]


class XClassHint(ctypes.Structure):
    # c_void_p (não c_char_p): c_char_p devolve uma CÓPIA em bytes e o XFree
    # nela corrompe a memória ("free(): invalid size").
    _fields_ = [("res_name", ctypes.c_void_p), ("res_class", ctypes.c_void_p)]


_ERR_HANDLER_T = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent))


class X11WindowGrabber:
    """Captura regiões da janela do jogo. Seguro para chamar de uma thread só."""

    def __init__(self):
        name = ctypes.util.find_library("X11") or "libX11.so.6"
        x = ctypes.CDLL(name)
        x.XOpenDisplay.argtypes = [ctypes.c_char_p]
        x.XOpenDisplay.restype = ctypes.c_void_p
        x.XCloseDisplay.argtypes = [ctypes.c_void_p]
        x.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
        x.XDefaultRootWindow.restype = Window
        x.XQueryTree.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(Window), ctypes.POINTER(Window),
                                 ctypes.POINTER(ctypes.POINTER(Window)), ctypes.POINTER(ctypes.c_uint)]
        x.XGetWindowAttributes.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(XWindowAttributes)]
        x.XGetClassHint.argtypes = [ctypes.c_void_p, Window, ctypes.POINTER(XClassHint)]
        x.XGetImage.argtypes = [ctypes.c_void_p, Window, ctypes.c_int, ctypes.c_int,
                                ctypes.c_uint, ctypes.c_uint, ctypes.c_ulong, ctypes.c_int]
        x.XGetImage.restype = ctypes.POINTER(XImage)
        x.XDestroyImage.argtypes = [ctypes.POINTER(XImage)]
        x.XFree.argtypes = [ctypes.c_void_p]
        x.XSync.argtypes = [ctypes.c_void_p, ctypes.c_int]
        x.XSetErrorHandler.argtypes = [_ERR_HANDLER_T]
        x.XSetErrorHandler.restype = ctypes.c_void_p
        self.x = x
        self._last_error = 0
        # O handler padrão do Xlib ENCERRA o processo num erro; este só anota.
        self._handler = _ERR_HANDLER_T(self._on_error)
        x.XSetErrorHandler(self._handler)
        self._displays = {}  # nome -> ponteiro
        self._target: Optional[Tuple[str, int, int, int]] = None  # (display, janela, w, h)
        self._target_time = 0.0
        self._lock = threading.Lock()

    def _on_error(self, _dpy, ev):
        self._last_error = ev.contents.error_code if ev else -1
        return 0

    # ---------- displays / janelas ----------
    def _display(self, name: str):
        d = self._displays.get(name)
        if d is None:
            d = self.x.XOpenDisplay(name.encode())
            if d:
                self._displays[name] = d
        return d

    def _candidates(self):
        names = []
        env = os.environ.get("DISPLAY")
        if env:
            names.append(env)
        for n in (":1", ":0", ":2"):
            if n not in names:
                names.append(n)
        return names

    def _wm_class(self, dpy, win) -> str:
        hint = XClassHint()
        if not self.x.XGetClassHint(dpy, win, ctypes.byref(hint)):
            return ""
        parts = []
        for ptr in (hint.res_name, hint.res_class):
            if ptr:
                parts.append(ctypes.string_at(ptr).decode(errors="ignore"))
                self.x.XFree(ptr)
        return " ".join(parts).lower()

    def _walk(self, dpy, win, depth, found):
        root, parent = Window(), Window()
        children = ctypes.POINTER(Window)()
        n = ctypes.c_uint()
        if not self.x.XQueryTree(dpy, win, ctypes.byref(root), ctypes.byref(parent),
                                 ctypes.byref(children), ctypes.byref(n)):
            return
        try:
            for i in range(n.value):
                w = children[i]
                attr = XWindowAttributes()
                if not self.x.XGetWindowAttributes(dpy, w, ctypes.byref(attr)):
                    continue
                if attr.map_state == IsViewable and attr.width >= 320 and attr.height >= 200:
                    cls = self._wm_class(dpy, w)
                    if not set(cls.split()) & set(SKIP_CLASSES):  # palavra exata: 'steam_app_*' passa
                        found.append((attr.width * attr.height, w, attr.width, attr.height, cls))
                if depth < 2:
                    self._walk(dpy, w, depth + 1, found)
        finally:
            if children:
                self.x.XFree(ctypes.cast(children, ctypes.c_void_p))

    def find_game_window(self):
        """Janela do jogo. Prioridade: classe 'steam_app_*' (o Steam marca assim
        todo jogo), depois qualquer janela com classe que não seja do Steam.
        Janelas sem classe (internas do gamescope, ficam pretas) são ignoradas."""
        best = None
        for name in self._candidates():
            dpy = self._display(name)
            if not dpy:
                continue
            found = []
            self._walk(dpy, self.x.XDefaultRootWindow(dpy), 0, found)
            for area, w, ww, hh, cls in found:
                if not cls.strip():
                    continue
                score = (1 if "steam_app_" in cls else 0, area)
                if best is None or score > best[0]:
                    best = (score, name, w, ww, hh, cls)
        if best is None:
            return None
        _, name, w, ww, hh, cls = best
        log.info("Janela do jogo: display %s, janela 0x%x, %dx%d (%s)", name, w, ww, hh, cls)
        return name, w, ww, hh

    def describe(self) -> str:
        t = self.find_game_window()
        if not t:
            return "nenhuma janela de jogo encontrada (abra um jogo)"
        return f"janela {t[2]}x{t[3]} no display {t[0]}"

    # ---------- captura ----------
    def grab(self, x: int, y: int, w: int, h: int) -> Optional[np.ndarray]:
        """Região em coordenadas da tela do Deck (1280x800). Retorna RGB."""
        with self._lock:
            now = time.time()
            if self._target is None or now - self._target_time > 3.0:
                self._target = self.find_game_window()
                self._target_time = now
            if self._target is None:
                raise RuntimeError("Nenhuma janela de jogo encontrada (abra um jogo)")
            name, win, ww, wh = self._target
            dpy = self._display(name)
            # O gamescope encaixa o jogo na tela mantendo a proporção (ex.: 16:9
            # numa tela 16:10 ganha faixas pretas em cima/embaixo). Converte a
            # região da tela do Deck para pixels da janela do jogo.
            scale = min(SCREEN_W / ww, SCREEN_H / wh)
            ox = (SCREEN_W - ww * scale) / 2
            oy = (SCREEN_H - wh * scale) / 2
            x0 = max(0, min(ww - 1, int((x - ox) / scale)))
            y0 = max(0, min(wh - 1, int((y - oy) / scale)))
            x1 = max(x0 + 1, min(ww, int((x + w - ox) / scale)))
            y1 = max(y0 + 1, min(wh, int((y + h - oy) / scale)))
            gx, gy, gw, gh = x0, y0, x1 - x0, y1 - y0

            self._last_error = 0
            img = self.x.XGetImage(dpy, win, gx, gy, gw, gh, AllPlanes, ZPixmap)
            self.x.XSync(dpy, 0)
            if not img or self._last_error:
                err = self._last_error
                if img:
                    self.x.XDestroyImage(img)
                self._target = None  # janela pode ter mudado; procura de novo
                raise RuntimeError(f"Falha ao capturar a janela do jogo (X11 erro {err})")
            try:
                im = img.contents
                if im.bits_per_pixel != 32:
                    raise RuntimeError(f"Formato de imagem não suportado ({im.bits_per_pixel} bpp)")
                size = im.bytes_per_line * im.height
                buf = ctypes.string_at(im.data, size)
                arr = np.frombuffer(buf, dtype=np.uint8).reshape(im.height, im.bytes_per_line // 4, 4)
                return arr[:, : im.width, 2::-1].copy()  # BGRX -> RGB (igual ao caminho do mss)
            finally:
                self.x.XDestroyImage(img)


_grabber: Optional[X11WindowGrabber] = None
_grabber_failed = False


def get_grabber() -> Optional[X11WindowGrabber]:
    global _grabber, _grabber_failed
    if _grabber is None and not _grabber_failed:
        try:
            _grabber = X11WindowGrabber()
        except Exception as e:
            _grabber_failed = True
            log.warning("Captura X11 indisponível: %s", e)
    return _grabber
