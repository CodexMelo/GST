"""Legenda por cima do jogo no modo jogo do Steam Deck (gamescope).

Cria uma janela X11 transparente (visual de 32 bits) no Xwayland do Steam (:0)
marcada com o atom GAMESCOPE_EXTERNAL_OVERLAY: o gamescope a desenha por cima
do jogo, sem roubar foco nem toque (o mesmo recurso do MangoHud).

O texto é desenhado com Pillow e enviado com XPutImage. Tudo em uma thread só
(o Xlib não é thread-safe); show()/hide() só enfileiram pedidos.
"""
from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import queue
import threading
from typing import Optional

log = logging.getLogger(__name__)

SCREEN_W, SCREEN_H = 1280, 800
VP, UL = ctypes.c_void_p, ctypes.c_ulong

FONTS = [
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",  # latim + japonês/chinês/coreano
    "/usr/share/fonts/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]


class XVisualInfo(ctypes.Structure):
    _fields_ = [("visual", VP), ("visualid", UL), ("screen", ctypes.c_int), ("depth", ctypes.c_int),
                ("class_", ctypes.c_int), ("red_mask", UL), ("green_mask", UL), ("blue_mask", UL),
                ("colormap_size", ctypes.c_int), ("bits_per_rgb", ctypes.c_int)]


class XSetWindowAttributes(ctypes.Structure):
    _fields_ = [("background_pixmap", UL), ("background_pixel", UL), ("border_pixmap", UL),
                ("border_pixel", UL), ("bit_gravity", ctypes.c_int), ("win_gravity", ctypes.c_int),
                ("backing_store", ctypes.c_int), ("backing_planes", UL), ("backing_pixel", UL),
                ("save_under", ctypes.c_int), ("event_mask", ctypes.c_long),
                ("do_not_propagate_mask", ctypes.c_long), ("override_redirect", ctypes.c_int),
                ("colormap", UL), ("cursor", UL)]


def _load_x11():
    x = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    x.XOpenDisplay.restype = VP; x.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x.XDefaultRootWindow.restype = UL; x.XDefaultRootWindow.argtypes = [VP]
    x.XDefaultScreen.argtypes = [VP]
    x.XMatchVisualInfo.argtypes = [VP, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.POINTER(XVisualInfo)]
    x.XCreateColormap.restype = UL; x.XCreateColormap.argtypes = [VP, UL, VP, ctypes.c_int]
    x.XCreateWindow.restype = UL
    x.XCreateWindow.argtypes = [VP, UL, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint,
                                ctypes.c_int, ctypes.c_uint, VP, UL, ctypes.POINTER(XSetWindowAttributes)]
    x.XInternAtom.restype = UL; x.XInternAtom.argtypes = [VP, ctypes.c_char_p, ctypes.c_int]
    x.XChangeProperty.argtypes = [VP, UL, UL, UL, ctypes.c_int, ctypes.c_int, VP, ctypes.c_int]
    x.XMoveResizeWindow.argtypes = [VP, UL, ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
    x.XMapRaised.argtypes = [VP, UL]
    x.XUnmapWindow.argtypes = [VP, UL]
    x.XClearWindow.argtypes = [VP, UL]
    x.XDestroyWindow.argtypes = [VP, UL]
    x.XCloseDisplay.argtypes = [VP]
    x.XFlush.argtypes = [VP]
    x.XSync.argtypes = [VP, ctypes.c_int]
    x.XCreateGC.restype = VP; x.XCreateGC.argtypes = [VP, UL, UL, VP]
    x.XFreeGC.argtypes = [VP, VP]
    x.XCreateImage.restype = VP
    x.XCreateImage.argtypes = [VP, VP, ctypes.c_uint, ctypes.c_int, ctypes.c_int, VP,
                               ctypes.c_uint, ctypes.c_uint, ctypes.c_int, ctypes.c_int]
    x.XPutImage.argtypes = [VP, UL, VP, VP, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                            ctypes.c_uint, ctypes.c_uint]
    x.XFree.argtypes = [VP]
    return x


class DeckOverlay:
    def __init__(self, font_size: int = 26, position: str = "bottom",
                 opacity: float = 0.55, display: str = ":0"):
        self.font_size = int(font_size)
        self.position = position
        self.opacity = float(opacity)
        self.display_name = display
        self._q: "queue.Queue[tuple]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._fonts = {}

    # ---------------- API (qualquer thread) ----------------
    def start(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._run, daemon=True, name="DeckOverlay")
            self._thread.start()

    def show(self, text: str):
        self.start()
        self._q.put(("text", text or ""))

    def hide(self):
        self._q.put(("text", ""))

    def configure(self, font_size=None, position=None, opacity=None):
        self._q.put(("cfg", font_size, position, opacity))

    def close(self):
        self._q.put(("quit",))

    # ---------------- desenho ----------------
    def _font(self, size):
        from PIL import ImageFont
        if size not in self._fonts:
            f = None
            for path in FONTS:
                if os.path.exists(path):
                    try:
                        f = ImageFont.truetype(path, size)
                        break
                    except Exception:
                        continue
            self._fonts[size] = f or ImageFont.load_default()
        return self._fonts[size]

    def _wrap(self, draw, text, font, max_w):
        lines = []
        for para in text.split("\n"):
            words, cur = para.split(), ""
            for w in words:
                test = (cur + " " + w).strip()
                if draw.textlength(test, font=font) <= max_w or not cur:
                    cur = test
                else:
                    lines.append(cur)
                    cur = w
            if cur:
                lines.append(cur)
        return lines

    def _render(self, text):
        """Retorna (largura, altura, bytes BGRA pré-multiplicados)."""
        from PIL import Image, ImageChops, ImageDraw
        pad_x, pad_y = 18, 10
        max_text_w = SCREEN_W - 80 - pad_x * 2
        max_h = int(SCREEN_H * 0.40)  # nunca cobre mais que 40% da tela
        probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        # Texto longo (diálogos de 300-400+ caracteres): diminui a letra até caber.
        size = self.font_size
        while True:
            font = self._font(size)
            gap = int(size * 0.25)
            lines = self._wrap(probe, text, font, max_text_w)
            if not lines:
                return None
            asc, desc = font.getmetrics()
            line_h = asc + desc
            total = len(lines) * line_h + (len(lines) - 1) * gap + pad_y * 2
            if total <= max_h or size <= 14:
                break
            size -= 2
        if total > max_h:  # muito longo mesmo na menor letra: mostra o final
            fit = max(1, (max_h - pad_y * 2 + gap) // (line_h + gap))
            lines = ["…" + lines[-fit][:]] + lines[-fit + 1:] if fit > 1 else ["…" + lines[-1]]
        text_w = max(int(probe.textlength(l, font=font)) for l in lines)
        w = min(SCREEN_W - 40, text_w + pad_x * 2)
        h = len(lines) * line_h + (len(lines) - 1) * gap + pad_y * 2
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        dr = ImageDraw.Draw(img)
        dr.rounded_rectangle((0, 0, w - 1, h - 1), 12, fill=(0, 0, 0, int(255 * self.opacity)))
        y = pad_y
        for l in lines:
            dr.text((w // 2, y), l, font=font, fill=(255, 255, 255, 255), anchor="ma",
                    stroke_width=2, stroke_fill=(0, 0, 0, 255))
            y += line_h + gap
        r, g, b, a = img.split()
        pm = [ImageChops.multiply(c, a) for c in (b, g, r)]
        return w, h, Image.merge("RGBA", (*pm, a)).tobytes()

    # ---------------- thread do X ----------------
    def _run(self):
        try:
            x = _load_x11()
            d = x.XOpenDisplay(self.display_name.encode())
            if not d:
                raise RuntimeError(f"não abriu o display {self.display_name}")
            root = x.XDefaultRootWindow(d)
            vi = XVisualInfo()
            if not x.XMatchVisualInfo(d, x.XDefaultScreen(d), 32, 4, ctypes.byref(vi)):
                raise RuntimeError("sem visual de 32 bits (transparência)")
            attrs = XSetWindowAttributes()
            attrs.colormap = x.XCreateColormap(d, root, vi.visual, 0)
            attrs.border_pixel = 0
            attrs.background_pixel = 0
            attrs.override_redirect = 1
            mask = (1 << 1) | (1 << 3) | (1 << 9) | (1 << 13)
            # Tela inteira e transparente: o gamescope desenha janelas de overlay
            # a partir do canto (0,0) e ignora a posição delas (por isso a legenda
            # ficava sempre em cima). A caixa é desenhada DENTRO da janela, em (px, py).
            win = x.XCreateWindow(d, root, 0, 0, SCREEN_W, SCREEN_H, 0, vi.depth, 1,
                                  vi.visual, mask, ctypes.byref(attrs))
            one = (ctypes.c_uint32 * 1)(1)
            x.XChangeProperty(d, win, x.XInternAtom(d, b"GAMESCOPE_EXTERNAL_OVERLAY", 0),
                              6, 32, 0, ctypes.cast(one, VP), 1)  # 6 = XA_CARDINAL
            gc = x.XCreateGC(d, win, 0, None)
        except Exception as e:
            log.error("Overlay indisponível: %s", e)
            return

        mapped = False
        frame = None  # (ximage, buffer, w, h, px, py)
        text = ""
        expires = 0.0
        import time as _time
        while True:
            try:
                msg = self._q.get(timeout=0.5)
            except queue.Empty:
                msg = None
            # segurança: nenhuma legenda fica presa na tela (jogo fechou, OCR parou...)
            if msg is None and text and _time.monotonic() > expires:
                msg = ("text", "")
            if msg is not None:
                if msg[0] == "quit":
                    break
                if msg[0] == "cfg":
                    _, fs, pos, op = msg
                    if fs:
                        self.font_size = int(fs)
                    if pos:
                        self.position = pos
                    if op is not None:
                        self.opacity = float(op)
                if msg[0] == "text":
                    text = msg[1]
                # só desenha o pedido mais recente
                while not self._q.empty():
                    nxt = self._q.get_nowait()
                    if nxt[0] == "quit":
                        msg = nxt
                        break
                    if nxt[0] == "text":
                        text = nxt[1]
                if msg[0] == "quit":
                    break
                # tempo de leitura: 5 s + 70 ms por caractere, até 20 s
                expires = _time.monotonic() + min(20.0, 5.0 + 0.07 * len(text))
                try:
                    r = self._render(text) if text.strip() else None
                except Exception:
                    log.exception("Falha ao desenhar legenda")
                    r = None
                if frame is not None:
                    x.XFree(frame[0])  # só a estrutura; os pixels são do Python
                if r is None:
                    frame = None
                    if mapped:
                        x.XUnmapWindow(d, win)
                        mapped = False
                else:
                    w, h, data = r
                    buf = ctypes.create_string_buffer(data, len(data))
                    xi = x.XCreateImage(d, vi.visual, 32, 2, 0, ctypes.cast(buf, VP), w, h, 32, 0)
                    px = (SCREEN_W - w) // 2
                    py = 24 if self.position == "top" else SCREEN_H - h - 24
                    frame = (xi, buf, w, h, px, py)  # buf precisa continuar vivo
                    if not mapped:
                        x.XMapRaised(d, win)
                        mapped = True
                    x.XClearWindow(d, win)  # apaga a caixa anterior (fundo transparente)
            # redesenha periodicamente (o gamescope pode descartar o conteúdo)
            if frame is not None:
                xi, _buf, w, h, px, py = frame
                x.XPutImage(d, win, gc, xi, 0, 0, px, py, w, h)
                x.XFlush(d)
        try:
            x.XDestroyWindow(d, win)
            x.XCloseDisplay(d)
        except Exception:
            pass
