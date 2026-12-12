"""Overlay transparente de legendas sobre o jogo."""
from __future__ import annotations

from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QWidget


class OverlayWindow(QWidget):
    PAD_X = 18
    PAD_Y = 8

    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings
        self._text = ""
        self._font_size = 24
        self._max_lines = 2
        self._text_color = QColor("#FFFFFF")
        self._outline_color = QColor("#000000")
        self._bg_color = QColor(0, 0, 0, 128)
        self._position = "bottom"
        self._x = None
        self._y = None
        self._enabled = True
        self._font = QFont("Segoe UI", self._font_size, QFont.Bold)

        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowTransparentForInput
        )
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self._apply_settings()
        self._position_window()
        self.hide()
        # Exclui o overlay da captura de tela (Windows 10 2004+) para evitar que o OCR leia a própria legenda
        self._exclude_from_capture()

    def _exclude_from_capture(self) -> None:
        import platform
        if platform.system() != "Windows":
            return
        try:
            import ctypes
            hwnd = int(self.winId())
            ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x00000011)
        except Exception:
            pass

    def _apply_settings(self) -> None:
        if not self.settings:
            return
        try:
            ov = self.settings.get("overlay")
            self._font_size = int(ov.get("font_size", self._font_size))
            self._max_lines = max(1, int(ov.get("max_lines", 2)))
            self._text_color = QColor(ov.get("text_color", "#FFFFFF"))
            self._outline_color = QColor(ov.get("outline_color", "#000000"))
            c = QColor(ov.get("background_color", "#000000"))
            c.setAlphaF(float(ov.get("background_alpha", 0.5)))
            self._bg_color = c
            self._position = ov.get("position", "bottom")
            self._x = ov.get("x")
            self._y = ov.get("y")
            self._enabled = bool(ov.get("enabled", True))
            self._font = QFont("Segoe UI", self._font_size, QFont.Bold)
        except Exception:
            pass

    def set_text(self, text: str) -> None:
        self._text = text or ""
        self._position_window()
        if self._enabled and self._text:
            self.show()
        else:
            self.hide()
        self.update()

    def toggle(self) -> None:
        self._enabled = not self._enabled
        if self.settings:
            try:
                self.settings.set("overlay", "enabled", value=self._enabled)
            except Exception:
                pass
        if not self._enabled:
            self.hide()
        elif self._text:
            self.show()
        self.update()

    def update_settings(self, settings) -> None:
        self.settings = settings
        self._apply_settings()
        self._position_window()
        self.update()

    def _screen_rect(self):
        app = QApplication.instance()
        if app and app.primaryScreen():
            return app.primaryScreen().geometry()
        from PySide6.QtCore import QRect
        return QRect(0, 0, 1920, 1080)

    def _position_window(self) -> None:
        sr = self._screen_rect()
        # altura suficiente para max_lines linhas (antes fixa em 3 linhas)
        h = max(60, int(self._font_size * 1.7 * max(self._max_lines, 2)) + 2 * self.PAD_Y + 8)
        w = sr.width()
        if self._position == "top":
            y = sr.y() + 40
        elif self._position == "custom" and self._x is not None and self._y is not None:
            self.setGeometry(int(self._x), int(self._y), w, h)
            return
        else:
            y = sr.y() + sr.height() - h - 60
        self.setGeometry(sr.x(), y, w, h)

    def paintEvent(self, event) -> None:
        if not self._text or not self._enabled:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.TextAntialiasing)
        font = self._font
        fm = QFontMetrics(font)
        lines = self._text.split("\n")
        line_h = fm.height()
        total_h = line_h * len(lines)
        text_w = max(fm.horizontalAdvance(ln) for ln in lines)

        # fundo só atrás do texto (antes cobria a tela inteira em largura)
        box_w, box_h = text_w + 2 * self.PAD_X, total_h + 2 * self.PAD_Y
        box = QRectF((self.width() - box_w) / 2, (self.height() - box_h) / 2, box_w, box_h)
        bg = QPainterPath()
        bg.addRoundedRect(box, 10, 10)
        painter.fillPath(bg, self._bg_color)

        # contorno: um único stroke por linha (antes eram 24 drawText por linha)
        pen = QPen(self._outline_color, max(3, self._font_size // 6), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        y0 = box.top() + self.PAD_Y + fm.ascent()
        for i, line in enumerate(lines):
            x = (self.width() - fm.horizontalAdvance(line)) / 2
            path = QPainterPath()
            path.addText(x, y0 + i * line_h, font, line)
            painter.strokePath(path, pen)
            painter.fillPath(path, self._text_color)
        painter.end()
