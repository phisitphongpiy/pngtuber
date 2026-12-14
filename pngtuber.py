import sys
import os
import json
import math
import time
import numpy as np
import sounddevice as sd
from PyQt6.QtCore import Qt, QTimer, QRect, pyqtSignal, QObject
from PyQt6.QtGui import QPixmap, QPainter, QColor, QIcon
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QSlider, QFileDialog, QComboBox, QProgressBar,
    QCheckBox, QSizePolicy, QFrame, QSizeGrip, QGroupBox
)

# Resolve paths cleanly for both standard Python runs and PyInstaller .exe builds
if getattr(sys, "frozen", False):
    BASE_DIR = os.path.dirname(sys.executable)
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_PATH = os.path.join(BASE_DIR, "pngtuber_config.json")


def resource_path(relative_path: str) -> str:
    """Locate bundled assets (like icon.ico) inside PyInstaller's temp dir or locally."""
    base = getattr(sys, "_MEIPASS", BASE_DIR)
    return os.path.join(base, relative_path)


class AudioMonitor(QObject):
    """Background microphone stream emitting smoothed RMS volume."""
    volume_updated = pyqtSignal(float)

    def __init__(self):
        super().__init__()
        self.stream = None
        self.smoothed_rms = 0.0
        self.muted = False

    def start(self, device_index=None):
        self.stop()
        try:
            self.stream = sd.InputStream(
                device=device_index,
                channels=1,
                samplerate=44100,
                blocksize=1024,
                callback=self._audio_callback
            )
            self.stream.start()
        except Exception as e:
            print(f"[Audio Error] Could not open mic {device_index}: {e}")

    def stop(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None

    def _audio_callback(self, indata, frames, time_info, status):
        if self.muted:
            self.smoothed_rms = 0.0
            self.volume_updated.emit(0.0)
            return
        rms = float(np.sqrt(np.mean(np.square(indata))))
        alpha = 0.45 if rms > self.smoothed_rms else 0.20
        self.smoothed_rms = alpha * rms + (1.0 - alpha) * self.smoothed_rms
        self.volume_updated.emit(self.smoothed_rms)


class StageWindow(QWidget):
    """Scalable OBS capture window with proportional sprite rendering and live bounce."""
    window_closed = pyqtSignal()

    BG_COLORS = {
        "Chroma Green": "#00FF00",
        "Chroma Magenta": "#FF00FF",
        "Chroma Blue": "#0000FF",
        "Transparent (Frameless)": None,
    }

    def __init__(self):
        super().__init__()
        self.setWindowTitle("PNGTuber Stage (Capture in OBS)")
        self.resize(500, 500)
        self.setMinimumSize(140, 140)

        self.idle_pixmap = None
        self.speaking_pixmap = None
        self.is_speaking = False
        self.bg_mode = "Chroma Green"
        self._drag_pos = None

        # Bounce settings & live physics state
        self.bounce_enabled = True
        self.bounce_sensitivity = 1.0  # 0.1 to 2.5
        self.current_rms = 0.0
        self.trigger_threshold = 0.03
        self.bounce_phase = 0.0
        self.bounce_offset_y = 0.0
        self.scale_x = 1.0
        self.scale_y = 1.0

        # Corner resize grip (visible in frameless transparent mode)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch(1)
        self.size_grip = QSizeGrip(self)
        self.size_grip.hide()
        layout.addWidget(
            self.size_grip,
            0,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom
        )

        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self._update_animation)
        self.anim_timer.start(16)  # ~60 FPS

    def set_images(self, idle_path=None, speaking_path=None):
        if idle_path and os.path.exists(idle_path):
            self.idle_pixmap = QPixmap(idle_path)
        if speaking_path and os.path.exists(speaking_path):
            self.speaking_pixmap = QPixmap(speaking_path)
        self.update()

    def set_speaking(self, speaking: bool):
        if speaking != self.is_speaking:
            self.is_speaking = speaking
            if speaking and self.bounce_enabled and self.bounce_offset_y < 1.0:
                self.bounce_phase = 0.45
            self.update()

    def set_audio_level(self, rms: float, threshold: float):
        self.current_rms = rms
        self.trigger_threshold = max(0.001, threshold)

    def set_bounce_enabled(self, enabled: bool):
        self.bounce_enabled = enabled
        if not enabled:
            self.bounce_phase = 0.0
        self.update()

    def set_bounce_sensitivity(self, sensitivity: float):
        self.bounce_sensitivity = max(0.1, min(2.5, sensitivity))

    def set_bg_mode(self, mode: str):
        self.bg_mode = mode
        was_visible = self.isVisible()
        if was_visible:
            self.hide()

        if mode == "Transparent (Frameless)":
            self.setWindowFlags(
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            )
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
            self.size_grip.show()
        else:
            self.setWindowFlags(Qt.WindowType.Window)
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
            self.size_grip.hide()

        if was_visible:
            self.show()
        self.update()

    def _update_animation(self):
        needs_repaint = False

        if self.is_speaking and self.bounce_enabled:
            self.bounce_phase += 0.27
            loudness_ratio = self.current_rms / self.trigger_threshold
            voice_energy = min(1.8, 0.70 + loudness_ratio * 0.25)

            max_hop_px = self.height() * 0.055 * self.bounce_sensitivity * voice_energy
            target_y = min(self.height() * 0.14, abs(math.sin(self.bounce_phase)) * max_hop_px)

            self.bounce_offset_y += (target_y - self.bounce_offset_y) * 0.35

            norm_hop = self.bounce_offset_y / max(1.0, self.height())
            stretch = min(0.08, norm_hop * 0.55)
            self.scale_y = 1.0 + stretch
            self.scale_x = 1.0 - stretch * 0.45
            needs_repaint = True
        else:
            if self.bounce_offset_y > 0.2 or abs(self.scale_y - 1.0) > 0.001:
                self.bounce_offset_y *= 0.76
                if self.bounce_offset_y < 0.2:
                    self.bounce_offset_y = 0.0
                self.scale_x += (1.0 - self.scale_x) * 0.28
                self.scale_y += (1.0 - self.scale_y) * 0.28
                self.bounce_phase = 0.0
                needs_repaint = True

        if needs_repaint:
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        hex_color = self.BG_COLORS.get(self.bg_mode)
        if hex_color:
            painter.fillRect(self.rect(), QColor(hex_color))

        pixmap = (
            self.speaking_pixmap
            if (self.is_speaking and self.speaking_pixmap)
            else self.idle_pixmap
        )
        if not pixmap or pixmap.isNull():
            painter.setPen(QColor("#111111" if hex_color == "#00FF00" else "#FFFFFF"))
            painter.drawText(
                self.rect(),
                Qt.AlignmentFlag.AlignCenter,
                "Load Idle & Speaking PNGs\n(Resize window freely)"
            )
            return

        avail_w = max(1, int(self.width() * 0.84))
        avail_h = max(1, int(self.height() * 0.80))

        base_size = pixmap.size().scaled(
            avail_w,
            avail_h,
            Qt.AspectRatioMode.KeepAspectRatio
        )

        draw_w = max(1, int(base_size.width() * self.scale_x))
        draw_h = max(1, int(base_size.height() * self.scale_y))

        x = (self.width() - draw_w) // 2
        bottom_anchor = (self.height() + base_size.height()) // 2 + int(self.height() * 0.04)
        y = bottom_anchor - draw_h - int(self.bounce_offset_y)

        painter.drawPixmap(QRect(x, y, draw_w, draw_h), pixmap)

    def mousePressEvent(self, event):
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.bg_mode == "Transparent (Frameless)"
        ):
            self._drag_pos = (
                event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            )
            event.accept()

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def closeEvent(self, event):
        self.anim_timer.stop()
        self.window_closed.emit()
        event.accept()


class ControlDeck(QWidget):
    """Scalable, responsive control panel for livestreaming & podcasts."""

    def __init__(self, stage: StageWindow):
        super().__init__()
        self.stage = stage
        self.audio = AudioMonitor()

        self.idle_path = ""
        self.speaking_path = ""
        self.threshold = 0.03
        self.hold_duration = 0.30
        self.last_spoke_time = 0.0
        self._closing = False

        self._init_ui()
        self._populate_mics()
        self._load_config()

        self.mic_combo.currentIndexChanged.connect(self._start_selected_mic)
        self.bg_combo.currentTextChanged.connect(self._on_bg_changed)
        self.audio.volume_updated.connect(self._on_volume)
        self.stage.window_closed.connect(self.close)

        self._start_selected_mic()

        self.state_timer = QTimer(self)
        self.state_timer.timeout.connect(self._check_hold_release)
        self.state_timer.start(30)

    def _init_ui(self):
        self.setWindowTitle("PNGTuber Control Deck")
        self.resize(450, 440)
        self.setMinimumSize(280, 340)

        root = QVBoxLayout(self)
        root.setSpacing(10)

        # 1. Image pickers
        img_row = QHBoxLayout()
        self.btn_idle = QPushButton("Load Idle PNG")
        self.btn_speak = QPushButton("Load Speaking PNG")
        for btn in (self.btn_idle, self.btn_speak):
            btn.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            btn.setMinimumHeight(38)
        self.btn_idle.clicked.connect(lambda: self._pick_image("idle"))
        self.btn_speak.clicked.connect(lambda: self._pick_image("speaking"))
        img_row.addWidget(self.btn_idle)
        img_row.addWidget(self.btn_speak)
        root.addLayout(img_row)

        # 2. Microphone & Audio Settings Group
        audio_box = QGroupBox("Audio Settings")
        audio_layout = QVBoxLayout(audio_box)

        mic_row = QHBoxLayout()
        mic_row.addWidget(QLabel("Mic:"))
        self.mic_combo = QComboBox()
        self.mic_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.btn_mute = QPushButton("Mute")
        self.btn_mute.setCheckable(True)
        self.btn_mute.toggled.connect(self._on_mute_toggled)
        mic_row.addWidget(self.mic_combo)
        mic_row.addWidget(self.btn_mute)
        audio_layout.addLayout(mic_row)

        self.vol_bar = QProgressBar()
        self.vol_bar.setRange(0, 1000)
        self.vol_bar.setTextVisible(False)
        self.vol_bar.setMinimumHeight(14)
        audio_layout.addWidget(self.vol_bar)

        thresh_row = QHBoxLayout()
        self.thresh_label = QLabel("Threshold: 3.0%")
        self.thresh_label.setMinimumWidth(115)
        self.thresh_slider = QSlider(Qt.Orientation.Horizontal)
        self.thresh_slider.setRange(1, 300)
        self.thresh_slider.setValue(30)
        self.thresh_slider.valueChanged.connect(self._on_threshold_changed)
        self.thresh_slider.sliderReleased.connect(self._save_config)
        thresh_row.addWidget(self.thresh_label)
        thresh_row.addWidget(self.thresh_slider)
        audio_layout.addLayout(thresh_row)

        hold_row = QHBoxLayout()
        self.hold_label = QLabel("Hold: 300 ms")
        self.hold_label.setMinimumWidth(115)
        self.hold_slider = QSlider(Qt.Orientation.Horizontal)
        self.hold_slider.setRange(50, 1000)
        self.hold_slider.setValue(300)
        self.hold_slider.valueChanged.connect(self._on_hold_changed)
        self.hold_slider.sliderReleased.connect(self._save_config)
        hold_row.addWidget(self.hold_label)
        hold_row.addWidget(self.hold_slider)
        audio_layout.addLayout(hold_row)

        root.addWidget(audio_box)

        # 3. Bounce & Stage Settings Group
        stage_box = QGroupBox("Bounce & Stage Settings")
        stage_layout = QVBoxLayout(stage_box)

        bounce_toggle_row = QHBoxLayout()
        self.chk_bounce = QCheckBox("Enable Bouncy Motion While Speaking")
        self.chk_bounce.setChecked(True)
        self.chk_bounce.toggled.connect(self._on_bounce_toggled)
        bounce_toggle_row.addWidget(self.chk_bounce)
        stage_layout.addLayout(bounce_toggle_row)

        bounce_sens_row = QHBoxLayout()
        self.bounce_label = QLabel("Bounce Sens: 100%")
        self.bounce_label.setMinimumWidth(115)
        self.bounce_slider = QSlider(Qt.Orientation.Horizontal)
        self.bounce_slider.setRange(10, 250)
        self.bounce_slider.setValue(100)
        self.bounce_slider.valueChanged.connect(self._on_bounce_sens_changed)
        self.bounce_slider.sliderReleased.connect(self._save_config)
        bounce_sens_row.addWidget(self.bounce_label)
        bounce_sens_row.addWidget(self.bounce_slider)
        stage_layout.addLayout(bounce_sens_row)

        bg_row = QHBoxLayout()
        bg_row.addWidget(QLabel("Background:"))
        self.bg_combo = QComboBox()
        self.bg_combo.addItems(list(StageWindow.BG_COLORS.keys()))
        self.bg_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        bg_row.addWidget(self.bg_combo)
        stage_layout.addLayout(bg_row)

        root.addWidget(stage_box)

        # 4. Live state badge
        self.status_badge = QLabel("STATE: IDLE")
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_badge.setFrameStyle(QFrame.Shape.StyledPanel)
        self.status_badge.setMinimumHeight(34)
        self.status_badge.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        root.addWidget(self.status_badge)

        root.addStretch(1)

    def _populate_mics(self):
        self.mic_combo.clear()
        for idx, dev in enumerate(sd.query_devices()):
            if dev["max_input_channels"] > 0:
                self.mic_combo.addItem(dev["name"], idx)

    def _start_selected_mic(self):
        if self.mic_combo.count() == 0:
            return
        dev_idx = self.mic_combo.currentData()
        self.audio.start(dev_idx)
        self._save_config()

    def _pick_image(self, mode: str):
        path, _ = QFileDialog.getOpenFileName(
            self, f"Select {mode.title()} Image", "", "Images (*.png *.webp *.jpg *.jpeg)"
        )
        if not path:
            return
        if mode == "idle":
            self.idle_path = path
            self.btn_idle.setText(f"Idle: {os.path.basename(path)}")
            self.stage.set_images(idle_path=path)
        else:
            self.speaking_path = path
            self.btn_speak.setText(f"Speak: {os.path.basename(path)}")
            self.stage.set_images(speaking_path=path)
        self._save_config()

    def _on_threshold_changed(self, val: int):
        self.threshold = val / 1000.0
        self.thresh_label.setText(f"Threshold: {val / 10.0:.1f}%")

    def _on_hold_changed(self, val: int):
        self.hold_duration = val / 1000.0
        self.hold_label.setText(f"Hold: {val} ms")

    def _on_bounce_toggled(self, checked: bool):
        self.stage.set_bounce_enabled(checked)
        self.bounce_slider.setEnabled(checked)
        self.bounce_label.setEnabled(checked)
        self._save_config()

    def _on_bounce_sens_changed(self, val: int):
        self.bounce_label.setText(f"Bounce Sens: {val}%")
        self.stage.set_bounce_sensitivity(val / 100.0)

    def _on_bg_changed(self, mode: str):
        self.stage.set_bg_mode(mode)
        self._save_config()

    def _on_mute_toggled(self, muted: bool):
        self.audio.muted = muted
        self.btn_mute.setText("Unmute" if muted else "Mute")
        if muted:
            self.stage.set_speaking(False)
            self.stage.set_audio_level(0.0, self.threshold)
            self.status_badge.setText("STATE: MUTED")
            self.status_badge.setStyleSheet("background-color: #c62828; color: white; font-weight: bold;")
        else:
            self.status_badge.setText("STATE: IDLE")
            self.status_badge.setStyleSheet("")

    def _on_volume(self, rms: float):
        self.vol_bar.setValue(min(1000, int(rms * 3000)))
        if self.audio.muted:
            return
        self.stage.set_audio_level(rms, self.threshold)
        if rms >= self.threshold:
            self.last_spoke_time = time.monotonic()
            if not self.stage.is_speaking:
                self.stage.set_speaking(True)
                self.status_badge.setText("STATE: SPEAKING")
                self.status_badge.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold;")

    def _check_hold_release(self):
        if self.audio.muted:
            return
        if self.stage.is_speaking:
            if (time.monotonic() - self.last_spoke_time) > self.hold_duration:
                self.stage.set_speaking(False)
                self.status_badge.setText("STATE: IDLE")
                self.status_badge.setStyleSheet("")

    def _save_config(self):
        data = {
            "idle_path": self.idle_path,
            "speaking_path": self.speaking_path,
            "mic_name": self.mic_combo.currentText(),
            "threshold_slider": self.thresh_slider.value(),
            "hold_slider": self.hold_slider.value(),
            "bg_mode": self.bg_combo.currentText(),
            "bounce_enabled": self.chk_bounce.isChecked(),
            "bounce_sensitivity": self.bounce_slider.value(),
        }
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    def _load_config(self):
        if not os.path.exists(CONFIG_PATH):
            return
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return

        if data.get("idle_path") and os.path.exists(data["idle_path"]):
            self.idle_path = data["idle_path"]
            self.btn_idle.setText(f"Idle: {os.path.basename(self.idle_path)}")
            self.stage.set_images(idle_path=self.idle_path)

        if data.get("speaking_path") and os.path.exists(data["speaking_path"]):
            self.speaking_path = data["speaking_path"]
            self.btn_speak.setText(f"Speak: {os.path.basename(self.speaking_path)}")
            self.stage.set_images(speaking_path=self.speaking_path)

        saved_mic = data.get("mic_name", "")
        mic_idx = self.mic_combo.findText(saved_mic)
        if mic_idx >= 0:
            self.mic_combo.setCurrentIndex(mic_idx)

        if "threshold_slider" in data:
            self.thresh_slider.setValue(int(data["threshold_slider"]))
        if "hold_slider" in data:
            self.hold_slider.setValue(int(data["hold_slider"]))
        if data.get("bg_mode") in StageWindow.BG_COLORS:
            self.bg_combo.setCurrentText(data["bg_mode"])
            self.stage.set_bg_mode(data["bg_mode"])

        bounce_on = data.get("bounce_enabled", data.get("bounce", True))
        self.chk_bounce.setChecked(bool(bounce_on))
        self.stage.set_bounce_enabled(bool(bounce_on))
        self.bounce_slider.setEnabled(bool(bounce_on))
        self.bounce_label.setEnabled(bool(bounce_on))

        if "bounce_sensitivity" in data:
            val = int(data["bounce_sensitivity"])
            self.bounce_slider.setValue(val)
            self.stage.set_bounce_sensitivity(val / 100.0)

    def closeEvent(self, event):
        if self._closing:
            event.accept()
            return
        self._closing = True
        self._save_config()
        self.state_timer.stop()
        self.audio.stop()
        if self.stage.isVisible():
            self.stage.close()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    icon_file = resource_path("icon.ico")
    if os.path.exists(icon_file):
        app.setWindowIcon(QIcon(icon_file))

    stage_win = StageWindow()
    deck_win = ControlDeck(stage_win)

    stage_win.show()
    deck_win.show()
    sys.exit(app.exec())