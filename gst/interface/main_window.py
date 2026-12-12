"""Interface principal do GST."""
from __future__ import annotations

import logging
import threading
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox,
    QSpinBox, QDoubleSpinBox, QSlider, QLineEdit, QTextEdit, QGroupBox,
    QFormLayout, QTabWidget, QTableWidget, QTableWidgetItem, QMessageBox,
    QCheckBox, QFileDialog, QApplication, QSystemTrayIcon, QMenu, QStyle,
)

from ..settings.settings import Settings
from ..database.db import Database
from ..hardware.detector import system_summary, recommend_device
from ..audio_capture.device_manager import list_output_devices
from ..overlay.overlay_window import OverlayWindow
from ..pipeline import Pipeline
from ..hotkeys import GlobalHotkeys
from ..ocr.region import RegionManager, RegionSelector
from ..ocr.ocr_engine import OCREngine, available_engines
from ..ocr.ocr_pipeline import OCRPipeline

log = logging.getLogger(__name__)


class MainWindow(QWidget):
    status_signal = Signal(str)
    language_signal = Signal(str)
    subtitle_signal = Signal(str)
    error_signal = Signal(str)
    hardware_signal = Signal(dict)
    hotkey_signal = Signal(str)
    overlay_visibility_signal = Signal(bool)

    def __init__(self, settings: Settings, db: Database, app: QApplication):
        super().__init__()
        self.settings = settings
        self.db = db
        self.app = app
        self.setWindowTitle("Game Subtitle Translator (GST)")
        self.resize(900, 700)

        self.overlay = OverlayWindow(settings)
        self.pipeline = Pipeline(
            settings=settings,
            db=db,
            on_status=lambda m: self.status_signal.emit(m),
            on_language=lambda m: self.language_signal.emit(m),
            on_subtitle=lambda m: self.subtitle_signal.emit(m),
            on_error=lambda e: self.error_signal.emit(str(e)),
        )

        self.region_manager = RegionManager(settings)
        self.ocr_engine = None
        self.ocr_pipeline = None

        self.status_signal.connect(self._set_status)
        self.language_signal.connect(self._set_language)
        self.subtitle_signal.connect(self._set_subtitle)
        self.error_signal.connect(self._set_error)
        self.overlay_visibility_signal.connect(lambda v: self.overlay.setVisible(v))
        self.hardware_signal.connect(self._apply_hardware)
        self.hotkey_signal.connect(self._on_hotkey)

        self._build_ui()
        self._load_devices()
        self._refresh_hardware()
        self._refresh_regions()
        self._setup_hotkeys()
        self._setup_tray()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._refresh_hardware)
        self._timer.start(3000)

        # initial history
        self._refresh_history()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # --- Controle tab ---
        control = QWidget()
        cl = QVBoxLayout(control)

        # device selection
        dev_group = QGroupBox("Áudio")
        dg = QFormLayout(dev_group)
        self.device_combo = QComboBox()
        dg.addRow("Dispositivo de saída:", self.device_combo)
        cl.addWidget(dev_group)

        # recognition
        rec_group = QGroupBox("Reconhecimento")
        rg = QFormLayout(rec_group)
        self.whisper_combo = QComboBox()
        self.whisper_combo.addItems(["tiny", "base", "small", "medium", "large-v3"])
        self.whisper_combo.setCurrentText(self.settings.get("recognition", "whisper_model", default="base"))
        rg.addRow("Modelo Whisper:", self.whisper_combo)
        self.src_lang_combo = QComboBox()
        self.src_lang_combo.addItems(["auto", "en", "ja", "ko", "zh", "es", "fr", "de", "it", "ru", "pt"])
        self.src_lang_combo.setCurrentText(self.settings.get("recognition", "source_language", default="auto"))
        rg.addRow("Idioma origem:", self.src_lang_combo)
        self.tgt_lang_combo = QComboBox()
        self.tgt_lang_combo.addItems(["pt", "en", "es", "fr", "de", "it", "ru", "ja", "ko", "zh"])
        self.tgt_lang_combo.setCurrentText(self.settings.get("translation", "target_language", default="pt"))
        rg.addRow("Idioma destino:", self.tgt_lang_combo)

        self.min_sec_spin = QDoubleSpinBox()
        self.min_sec_spin.setRange(0.5, 5.0)
        self.min_sec_spin.setSingleStep(0.5)
        self.min_sec_spin.setValue(self.settings.get("recognition", "min_seconds", default=1.5))
        rg.addRow("Mín. segundos fala:", self.min_sec_spin)

        self.max_sec_spin = QDoubleSpinBox()
        self.max_sec_spin.setRange(2.0, 15.0)
        self.max_sec_spin.setSingleStep(0.5)
        self.max_sec_spin.setValue(self.settings.get("recognition", "max_seconds", default=5.0))
        rg.addRow("Máx. segundos fala:", self.max_sec_spin)

        self.silence_rms_spin = QDoubleSpinBox()
        self.silence_rms_spin.setRange(0.005, 0.1)
        self.silence_rms_spin.setSingleStep(0.005)
        self.silence_rms_spin.setDecimals(3)
        self.silence_rms_spin.setValue(self.settings.get("recognition", "silence_rms", default=0.015))
        rg.addRow("Limiar de silêncio (RMS):", self.silence_rms_spin)
        cl.addWidget(rec_group)

        # status
        status_group = QGroupBox("Status")
        sg = QFormLayout(status_group)
        self.status_label = QLabel("Parado")
        sg.addRow("Estado:", self.status_label)
        self.detected_lang_label = QLabel("-")
        sg.addRow("Idioma detectado:", self.detected_lang_label)
        self.last_subtitle_label = QLabel("-")
        self.last_subtitle_label.setWordWrap(True)
        sg.addRow("Última legenda:", self.last_subtitle_label)
        cl.addWidget(status_group)

        # hardware
        hw_group = QGroupBox("Hardware")
        hg = QFormLayout(hw_group)
        self.cpu_label = QLabel("-")
        hg.addRow("CPU:", self.cpu_label)
        self.ram_label = QLabel("-")
        hg.addRow("RAM:", self.ram_label)
        self.gpu_label = QLabel("-")
        hg.addRow("GPU:", self.gpu_label)
        cl.addWidget(hw_group)

        # buttons
        btn_row = QHBoxLayout()
        self.start_btn = QPushButton("Iniciar captura")
        self.start_btn.clicked.connect(self.start_capture)
        btn_row.addWidget(self.start_btn)
        self.stop_btn = QPushButton("Interromper captura")
        self.stop_btn.clicked.connect(self.stop_capture)
        self.stop_btn.setEnabled(False)
        btn_row.addWidget(self.stop_btn)
        cl.addLayout(btn_row)

        tabs.addTab(control, "Controle")

        # --- Overlay tab ---
        ov_tab = QWidget()
        ov_l = QFormLayout(ov_tab)
        self.font_size_spin = QSpinBox()
        self.font_size_spin.setRange(10, 60)
        self.font_size_spin.setValue(self.settings.get("overlay", "font_size", default=24))
        self.font_size_spin.valueChanged.connect(self._apply_overlay_settings)
        ov_l.addRow("Tamanho da fonte:", self.font_size_spin)

        self.pos_combo = QComboBox()
        self.pos_combo.addItems(["bottom", "top", "custom"])
        self.pos_combo.setCurrentText(self.settings.get("overlay", "position", default="bottom"))
        self.pos_combo.currentTextChanged.connect(self._apply_overlay_settings)
        ov_l.addRow("Posição:", self.pos_combo)

        self.duration_spin = QSpinBox()
        self.duration_spin.setRange(1000, 15000)
        self.duration_spin.setSingleStep(500)
        self.duration_spin.setValue(self.settings.get("overlay", "duration_ms", default=4000))
        self.duration_spin.valueChanged.connect(self._apply_overlay_settings)
        ov_l.addRow("Duração (ms):", self.duration_spin)

        self.bg_alpha_slider = QSlider(Qt.Horizontal)
        self.bg_alpha_slider.setRange(0, 100)
        self.bg_alpha_slider.setValue(int(self.settings.get("overlay", "background_alpha", default=0.5) * 100))
        self.bg_alpha_slider.valueChanged.connect(self._apply_overlay_settings)
        ov_l.addRow("Opacidade fundo:", self.bg_alpha_slider)

        self.toggle_overlay_btn = QPushButton("Ativar/Desativar overlay (atalho)")
        self.toggle_overlay_btn.clicked.connect(self.overlay.toggle)
        ov_l.addRow(self.toggle_overlay_btn)

        self.hide_main_cb = QCheckBox("Ocultar interface principal ao iniciar")
        self.hide_main_cb.setChecked(self.settings.get("app", "hide_main_window", default=False))
        ov_l.addRow(self.hide_main_cb)

        tabs.addTab(ov_tab, "Overlay")

        # --- OCR tab ---
        ocr_tab = QWidget()
        ocr_l = QVBoxLayout(ocr_tab)
        self.ocr_enable_cb = QCheckBox("Ativar OCR")
        self.ocr_enable_cb.setChecked(self.settings.get("ocr", "enabled", default=False))
        ocr_l.addWidget(self.ocr_enable_cb)

        ocr_form = QFormLayout()
        self.ocr_engine_combo = QComboBox()
        self.ocr_engine_combo.addItems(available_engines() or ["rapidocr"])
        self.ocr_engine_combo.setCurrentText(self.settings.get("ocr", "engine", default="rapidocr"))
        ocr_form.addRow("Engine OCR:", self.ocr_engine_combo)

        self.ocr_interval_spin = QDoubleSpinBox()
        self.ocr_interval_spin.setRange(0.1, 1.0)
        self.ocr_interval_spin.setSingleStep(0.1)
        self.ocr_interval_spin.setValue(self.settings.get("ocr", "interval", default=0.5))
        ocr_form.addRow("Intervalo (s):", self.ocr_interval_spin)

        self.ocr_conf_spin = QDoubleSpinBox()
        self.ocr_conf_spin.setRange(0.1, 1.0)
        self.ocr_conf_spin.setSingleStep(0.1)
        self.ocr_conf_spin.setValue(self.settings.get("ocr", "min_confidence", default=0.4))
        ocr_form.addRow("Confiança mín.:", self.ocr_conf_spin)

        self.ocr_minchars_spin = QSpinBox()
        self.ocr_minchars_spin.setRange(1, 20)
        self.ocr_minchars_spin.setValue(self.settings.get("ocr", "min_chars", default=2))
        ocr_form.addRow("Mín. caracteres:", self.ocr_minchars_spin)

        self.ocr_srclang_combo = QComboBox()
        self.ocr_srclang_combo.addItems(["auto", "ja", "en", "ko", "zh", "es", "fr", "de", "ru", "pt"])
        self.ocr_srclang_combo.setCurrentText(self.settings.get("ocr", "source_language", default="auto"))
        ocr_form.addRow("Idioma origem OCR:", self.ocr_srclang_combo)
        ocr_l.addLayout(ocr_form)

        self.region_table = QTableWidget(0, 5)
        self.region_table.setHorizontalHeaderLabels(["Nome", "X", "Y", "W", "H"])
        ocr_l.addWidget(self.region_table)

        rbtn = QHBoxLayout()
        self.add_region_btn = QPushButton("Selecionar região")
        self.add_region_btn.clicked.connect(self._add_region)
        rbtn.addWidget(self.add_region_btn)
        self.remove_region_btn = QPushButton("Remover")
        self.remove_region_btn.clicked.connect(self._remove_region)
        rbtn.addWidget(self.remove_region_btn)
        self.toggle_region_btn = QPushButton("Ativar/Desativar")
        self.toggle_region_btn.clicked.connect(self._toggle_region)
        rbtn.addWidget(self.toggle_region_btn)
        ocr_l.addLayout(rbtn)

        self.ocr_latency_label = QLabel("Latência OCR: -")
        ocr_l.addWidget(self.ocr_latency_label)
        self.ocr_last_label = QLabel("Último OCR: -")
        self.ocr_last_label.setWordWrap(True)
        ocr_l.addWidget(self.ocr_last_label)

        tabs.addTab(ocr_tab, "OCR")

        # --- Histórico tab ---
        hist_tab = QWidget()
        hl = QVBoxLayout(hist_tab)
        self.history_table = QTableWidget(0, 4)
        self.history_table.setHorizontalHeaderLabels(["Hora", "Origem", "Tradução", "Idioma"])
        hl.addWidget(self.history_table)
        hbtn = QHBoxLayout()
        refresh_btn = QPushButton("Atualizar")
        refresh_btn.clicked.connect(self._refresh_history)
        hbtn.addWidget(refresh_btn)
        clear_btn = QPushButton("Limpar histórico")
        clear_btn.clicked.connect(self._clear_history)
        hbtn.addWidget(clear_btn)
        hl.addLayout(hbtn)
        tabs.addTab(hist_tab, "Histórico")

        # --- Config tab ---
        cfg_tab = QWidget()
        cfl = QFormLayout(cfg_tab)
        self.trans_model_combo = QComboBox()
        self.trans_model_combo.addItems([
            "facebook/nllb-200-distilled-600M",
            "facebook/nllb-200-1.3B",
        ])
        self.trans_model_combo.setCurrentText(self.settings.get("translation", "model_name", default="facebook/nllb-200-distilled-600M"))
        cfl.addRow("Modelo de tradução:", self.trans_model_combo)

        self.beam_spin = QSpinBox()
        self.beam_spin.setRange(1, 5)
        self.beam_spin.setValue(self.settings.get("translation", "beam_size", default=1))
        cfl.addRow("Beam size (qualidade):", self.beam_spin)

        self.models_path_edit = QLineEdit(self.settings.get("app", "models_path", default="") or "")
        cfl.addRow("Caminho dos modelos:", self.models_path_edit)
        browse_btn = QPushButton("Procurar")
        browse_btn.clicked.connect(self._browse_models)
        cfl.addRow("", browse_btn)
        self.autostart_cb = QCheckBox("Inicialização automática")
        self.autostart_cb.setChecked(self.settings.get("app", "autostart", default=False))
        cfl.addRow(self.autostart_cb)
        save_cfg_btn = QPushButton("Salvar configurações")
        save_cfg_btn.clicked.connect(self._save_settings)
        cfl.addRow(save_cfg_btn)
        tabs.addTab(cfg_tab, "Configurações")

        # error log
        self.error_log = QTextEdit()
        self.error_log.setReadOnly(True)
        self.error_log.setMaximumHeight(120)
        layout.addWidget(QLabel("Log:"))
        layout.addWidget(self.error_log)

    def _load_devices(self) -> None:
        self.device_combo.clear()
        devs = list_output_devices()
        for d in devs:
            self.device_combo.addItem(d["name"], d["id"])
        cur = self.settings.get("audio", "device_name", default=None)
        if cur:
            idx = self.device_combo.findText(cur)
            if idx >= 0:
                self.device_combo.setCurrentIndex(idx)

    def _refresh_hardware(self) -> None:
        # a 1ª chamada importa o torch (lento): roda fora da thread da GUI
        def work():
            try:
                self.hardware_signal.emit(system_summary())
            except Exception as e:
                self.hardware_signal.emit({"error": str(e)})
        threading.Thread(target=work, daemon=True, name="HwProbe").start()

    def _apply_hardware(self, s: dict) -> None:
        if "error" in s:
            self.gpu_label.setText(f"Erro: {s['error']}")
            return
        cpu, ram, gpu = s["cpu"], s["ram"], s["gpu"]
        self.cpu_label.setText(f"{cpu['name']} ({cpu['cores_physical']}c/{cpu['cores_logical']}t)")
        self.ram_label.setText(f"{ram['available_gb']}/{ram['total_gb']} GB ({ram['percent_used']}%)")
        if gpu["cuda_available"] and gpu["devices"]:
            d = gpu["devices"][0]
            self.gpu_label.setText(f"CUDA {gpu['cuda_version']} - {d['name']} ({d['vram_gb']} GB)")
        else:
            self.gpu_label.setText("Sem CUDA (CPU)")

    def start_capture(self) -> None:
        if self.pipeline.is_running:
            return
        # grava as seleções em memória e salva uma única vez
        self.settings.set("audio", "device_name", value=self.device_combo.currentText(), save=False)
        self.settings.set("recognition", "whisper_model", value=self.whisper_combo.currentText(), save=False)
        self.settings.set("recognition", "source_language", value=self.src_lang_combo.currentText(), save=False)
        self.settings.set("recognition", "min_seconds", value=self.min_sec_spin.value(), save=False)
        self.settings.set("recognition", "max_seconds", value=self.max_sec_spin.value(), save=False)
        self.settings.set("recognition", "silence_rms", value=self.silence_rms_spin.value(), save=False)
        self.settings.set("translation", "target_language", value=self.tgt_lang_combo.currentText(), save=False)
        self.settings.set("translation", "model_name", value=self.trans_model_combo.currentText(), save=False)
        self.settings.set("translation", "beam_size", value=self.beam_spin.value(), save=False)
        self.settings.set("app", "models_path", value=self.models_path_edit.text().strip() or None, save=False)
        self.settings.set("app", "hide_main_window", value=self.hide_main_cb.isChecked(), save=False)
        self._apply_overlay_settings()
        self._save_settings(silent=True)

        self.start_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.status_label.setText("Iniciando...")
        try:
            self.pipeline.start()
        except Exception as e:
            self._set_error(str(e))
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            return
        self._refresh_regions()
        self._start_ocr()

        if self.hide_main_cb.isChecked():
            self.hide()

    def stop_capture(self) -> None:
        try:
            self.pipeline.stop()
        except Exception as e:
            self._set_error(str(e))
        self._stop_ocr()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status_label.setText("Parado")

    def _set_status(self, msg: str) -> None:
        self.status_label.setText(msg)

    def _set_language(self, lang: str) -> None:
        self.detected_lang_label.setText(lang or "-")

    def _set_subtitle(self, text: str) -> None:
        self.last_subtitle_label.setText(text or "-")
        self.overlay.set_text(text)

    def _set_error(self, msg: str) -> None:
        log.error("%s", msg)
        self.error_log.append(f"[{time.strftime('%H:%M:%S')}] {msg}")

    def _apply_overlay_settings(self) -> None:
        self.settings.set("overlay", "font_size", value=self.font_size_spin.value(), save=False)
        self.settings.set("overlay", "position", value=self.pos_combo.currentText(), save=False)
        self.settings.set("overlay", "duration_ms", value=self.duration_spin.value(), save=False)
        self.settings.set("overlay", "background_alpha", value=self.bg_alpha_slider.value() / 100.0, save=False)
        self.overlay.update_settings(self.settings)
        if self.pipeline.subtitle_engine:  # vale também com a captura rodando
            self.pipeline.subtitle_engine.set_duration(self.duration_spin.value())

    def _save_settings(self, silent: bool = False) -> None:
        self.settings.set("app", "autostart", value=self.autostart_cb.isChecked(), save=False)
        self.settings.set("app", "hide_main_window", value=self.hide_main_cb.isChecked(), save=False)
        self.settings.set("app", "models_path", value=self.models_path_edit.text().strip() or None, save=False)
        self.settings.set("translation", "model_name", value=self.trans_model_combo.currentText(), save=False)
        self.settings.set("translation", "beam_size", value=self.beam_spin.value(), save=False)
        self.settings.save()
        if not silent:
            QMessageBox.information(self, "GST", "Configurações salvas.")

    def _browse_models(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Selecionar pasta de modelos")
        if d:
            self.models_path_edit.setText(d)

    def _refresh_history(self) -> None:
        try:
            rows = self.db.recent_history(200)
        except Exception:
            rows = []
        self.history_table.setRowCount(0)
        for r in rows:
            i = self.history_table.rowCount()
            self.history_table.insertRow(i)
            ts = time.strftime("%H:%M:%S", time.localtime(r.get("ts", 0)))
            self.history_table.setItem(i, 0, QTableWidgetItem(ts))
            self.history_table.setItem(i, 1, QTableWidgetItem(str(r.get("source_text", ""))[:80]))
            self.history_table.setItem(i, 2, QTableWidgetItem(str(r.get("translated_text", ""))[:80]))
            self.history_table.setItem(i, 3, QTableWidgetItem(str(r.get("source_lang", ""))))

    def _clear_history(self) -> None:
        try:
            self.db.clear_history()
        except Exception:
            pass
        self._refresh_history()

    def _setup_hotkeys(self) -> None:
        hk = self.settings.get("hotkeys", default={})
        seqs = {
            "toggle": hk.get("toggle_overlay", "Ctrl+Shift+O"),
            "start": hk.get("start_capture", "Ctrl+Shift+S"),
            "stop": hk.get("stop_capture", "Ctrl+Shift+X"),
        }
        self._global_hotkeys = None
        if self.settings.get("app", "global_hotkeys", default=True):
            gh = GlobalHotkeys({seq: (lambda n=name: self.hotkey_signal.emit(n)) for name, seq in seqs.items()})
            if gh.start():
                self._global_hotkeys = gh
        if self._global_hotkeys is None:
            # fallback: só funcionam com esta janela em foco
            QShortcut(QKeySequence(seqs["toggle"]), self, activated=self.overlay.toggle)
            QShortcut(QKeySequence(seqs["start"]), self, activated=self.start_capture)
            QShortcut(QKeySequence(seqs["stop"]), self, activated=self.stop_capture)

    def _on_hotkey(self, name: str) -> None:
        {"toggle": self.overlay.toggle, "start": self.start_capture, "stop": self.stop_capture}[name]()

    def _setup_tray(self) -> None:
        """Bandeja: sem ela, com 'ocultar interface' ativo não havia como fechar o app."""
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(self.style().standardIcon(QStyle.SP_MediaPlay), self)
        menu = QMenu()
        menu.addAction("Mostrar janela", lambda: (self.show(), self.raise_()))
        menu.addAction("Ativar/Desativar overlay", self.overlay.toggle)
        menu.addAction("Iniciar captura", self.start_capture)
        menu.addAction("Interromper captura", self.stop_capture)
        menu.addSeparator()
        menu.addAction("Sair", self.close)
        tray.setContextMenu(menu)
        tray.setToolTip("Game Subtitle Translator")
        tray.activated.connect(lambda r: self.show() if r == QSystemTrayIcon.Trigger else None)
        tray.show()
        self._tray_menu = menu
        self.tray = tray

    def _refresh_regions(self) -> None:
        self.region_table.setRowCount(0)
        for r in self.region_manager.regions:
            i = self.region_table.rowCount()
            self.region_table.insertRow(i)
            self.region_table.setItem(i, 0, QTableWidgetItem(str(r.get("name", ""))))
            self.region_table.setItem(i, 1, QTableWidgetItem(str(r.get("x", 0))))
            self.region_table.setItem(i, 2, QTableWidgetItem(str(r.get("y", 0))))
            self.region_table.setItem(i, 3, QTableWidgetItem(str(r.get("w", 0))))
            self.region_table.setItem(i, 4, QTableWidgetItem(str(r.get("h", 0))))

    def _add_region(self) -> None:
        self._selector = RegionSelector()
        self._selector.region_selected.connect(self._on_region_selected)
        self._selector.showFullScreen()

    def _on_region_selected(self, x, y, w, h) -> None:
        name = f"Região {len(self.region_manager.regions) + 1}"
        self.region_manager.add(name, x, y, w, h)
        self._refresh_regions()

    def _remove_region(self) -> None:
        row = self.region_table.currentRow()
        if row >= 0:
            self.region_manager.remove(row)
            self._refresh_regions()

    def _toggle_region(self) -> None:
        row = self.region_table.currentRow()
        if row >= 0:
            self.region_manager.toggle(row)
            self._refresh_regions()

    def _start_ocr(self) -> None:
        if not self.ocr_enable_cb.isChecked():
            return
        if self.ocr_engine is None:
            self.ocr_engine = OCREngine(
                engine=self.ocr_engine_combo.currentText(),
                on_status=lambda m: self.status_signal.emit(m),
                on_error=lambda e: self.error_signal.emit(str(e)),
            )
        self.settings.set("ocr", "engine", value=self.ocr_engine_combo.currentText(), save=False)
        self.settings.set("ocr", "interval", value=self.ocr_interval_spin.value(), save=False)
        self.settings.set("ocr", "min_confidence", value=self.ocr_conf_spin.value(), save=False)
        self.settings.set("ocr", "min_chars", value=self.ocr_minchars_spin.value(), save=False)
        self.settings.set("ocr", "source_language", value=self.ocr_srclang_combo.currentText(), save=False)
        self.settings.set("ocr", "enabled", value=True, save=False)

        translator = self.pipeline.translator
        if translator is None:
            from ..translation.translator import NLLBTranslator
            translator = NLLBTranslator(
                model_name=self.settings.get("translation", "model_name", default="facebook/nllb-200-distilled-600M"),
                device=self.settings.get("translation", "device", default=None),
                max_length=self.settings.get("translation", "max_length", default=256),
                models_path=self.settings.get("app", "models_path", default=None),
                target_lang=self.settings.get("translation", "target_language", default="pt"),
                beam_size=self.settings.get("translation", "beam_size", default=1),
                on_status=lambda m: self.status_signal.emit(m),
                on_error=lambda e: self.error_signal.emit(str(e)),
            )

        self.ocr_pipeline = OCRPipeline(
            settings=self.settings,
            region_manager=self.region_manager,
            ocr_engine=self.ocr_engine,
            translator=translator,
            on_status=lambda m: self.status_signal.emit(m),
            on_error=lambda e: self.error_signal.emit(str(e)),
            on_latency=lambda dt: self.ocr_latency_label.setText(f"Latência OCR: {dt*1000:.0f} ms"),
            on_text=lambda src, tr: self.ocr_last_label.setText(f"Último OCR: {src}"),
            on_subtitle=lambda t: self.subtitle_signal.emit(t),
            on_overlay_visibility=lambda v: self.overlay_visibility_signal.emit(v),
        )
        self.ocr_pipeline.start()

    def _stop_ocr(self) -> None:
        if self.ocr_pipeline is not None:
            self.ocr_pipeline.stop()
            self.ocr_pipeline = None

    def closeEvent(self, event) -> None:
        try:
            if self._global_hotkeys:
                self._global_hotkeys.stop()
            self.pipeline.stop()
        except Exception:
            log.exception("Erro ao encerrar pipeline")
        self._stop_ocr()
        self.settings.save()
        self.overlay.close()
        if self.tray:
            self.tray.hide()
        self.db.close()
        event.accept()
        self.app.quit()  # janela oculta + bandeja não encerraria sozinho
