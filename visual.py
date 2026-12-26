"""
visual.py
ASTUN's visual interface — a fullscreen black window with a centered
animated orb, live transcript, movie-style animated subtitles, and a
separate code-preview window shown during code-execution confirmations.

This module is PURE UI. It creates no QApplication and starts no
threads — it only defines widgets and reacts to signals sent from
elsewhere. main.py is responsible for creating QApplication and this
window on the main thread.
"""

import math
from PyQt5.QtWidgets import QWidget, QLabel, QVBoxLayout, QTextEdit
from PyQt5.QtCore import Qt, QTimer, QPointF, pyqtSignal
from PyQt5.QtGui import QPainter, QColor, QRadialGradient, QPen, QFont

STATE_COLORS = {
    "idle":      QColor(70, 130, 200),
    "listening": QColor(60, 220, 160),
    "thinking":  QColor(240, 180, 60),
    "speaking":  QColor(90, 170, 255),
    "shutdown":  QColor(60, 60, 60),
}

STATE_PULSE_SPEED = {
    "idle": 0.03,
    "listening": 0.09,
    "thinking": 0.12,
    "speaking": 0.07,
    "shutdown": 0.02,
}


class OrbWidget(QWidget):
    """The animated orb — no text, sized to fill its container."""

    def __init__(self):
        super().__init__()
        self.state = "idle"
        self.phase = 0.0
        self.rotation = 0.0
        self.setMinimumSize(300, 300)

        self.timer = QTimer()
        self.timer.timeout.connect(self.animate)
        self.timer.start(16)  # ~60 FPS — full animation now that Whisper runs on GPU

    def set_state(self, new_state: str):
        self.state = new_state

    def pause_animation(self):
        """Stops the redraw timer entirely. Kept available for future
        use (e.g. if VRAM contention ever becomes an issue running
        Whisper + Kokoro + Ollama together), but not called by default
        now that Whisper runs on GPU and no longer competes with the
        GUI thread for CPU."""
        self.timer.stop()

    def resume_animation(self):
        """Restarts the redraw timer at ~60 FPS."""
        self.timer.start(16)

    def animate(self):
        speed = STATE_PULSE_SPEED.get(self.state, 0.03)
        self.phase += speed
        self.rotation += 2 if self.state == "thinking" else 0.3
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        center = QPointF(w / 2, h / 2)
        base_color = STATE_COLORS.get(self.state, QColor(100, 100, 100))

        pulse = (math.sin(self.phase) + 1) / 2
        base_radius = min(w, h) * 0.22
        radius = base_radius + pulse * (base_radius * 0.25)

        glow = QRadialGradient(center, radius * 2.0)
        glow_color = QColor(base_color)
        glow_color.setAlpha(90)
        glow.setColorAt(0, glow_color)
        transparent = QColor(base_color)
        transparent.setAlpha(0)
        glow.setColorAt(1, transparent)
        painter.setBrush(glow)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(center, radius * 2.0, radius * 2.0)

        core_gradient = QRadialGradient(center, radius)
        core_gradient.setColorAt(0, base_color.lighter(150))
        core_gradient.setColorAt(1, base_color.darker(120))
        painter.setBrush(core_gradient)
        painter.drawEllipse(center, radius, radius)

        if self.state == "thinking":
            pen = QPen(base_color.lighter(180))
            pen.setWidth(3)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            ring_radius = radius + 25
            painter.drawArc(
                int(center.x() - ring_radius), int(center.y() - ring_radius),
                int(ring_radius * 2), int(ring_radius * 2),
                int(self.rotation * 16), 120 * 16
            )

        if self.state == "listening":
            ripple_radius = radius + (pulse * 35)
            ripple_color = QColor(base_color)
            ripple_color.setAlpha(int(120 * (1 - pulse)))
            pen = QPen(ripple_color)
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(center, ripple_radius, ripple_radius)


class CodePreviewWindow(QWidget):
    """
    A small, separate popup showing code ASTUN wants to run, for
    review during confirmation. Opens when a code confirmation begins,
    closes automatically once the user confirms or denies.
    """

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ASTUN — Code Review")
        self.setStyleSheet("background-color: #1e1e1e;")
        self.resize(600, 400)

        layout = QVBoxLayout()
        label = QLabel("ASTUN wants to run this code:")
        label.setStyleSheet("color: #cccccc; font-size: 14px;")

        self.code_display = QTextEdit()
        self.code_display.setReadOnly(True)
        self.code_display.setStyleSheet(
            "background-color: #111111; color: #7ee787; "
            "font-family: Consolas, monospace; font-size: 13px; border: none;"
        )

        layout.addWidget(label)
        layout.addWidget(self.code_display)
        self.setLayout(layout)

    def show_code(self, code: str):
        self.code_display.setPlainText(code)
        self.show()
        self.raise_()
        self.activateWindow()

    def hide_code(self):
        self.hide()


class AstunWindow(QWidget):
    """
    The main window. Exposes Qt slots that the worker thread's signals
    connect to — this is the ONLY safe way to update GUI state from
    another thread.
    """

    # Emitted when the user requests the window/app close (e.g. Escape key)
    window_closed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ASTUN")
        self.setStyleSheet("background-color: black;")
        self.showMaximized()

        self.orb = OrbWidget()

        self.user_label = QLabel("")
        self.user_label.setAlignment(Qt.AlignCenter)
        self.user_label.setTextFormat(Qt.PlainText)
        self.user_label.setStyleSheet("color: #888888; font-size: 20px;")
        self.user_label.setFont(QFont("Segoe UI", 14))
        self.user_label.setWordWrap(True)

        self.astun_label = QLabel("")
        self.astun_label.setAlignment(Qt.AlignCenter)
        self.astun_label.setTextFormat(Qt.PlainText)
        self.astun_label.setStyleSheet("color: #E6F0FF; font-size: 26px; font-weight: 500;")
        self.astun_label.setFont(QFont("Segoe UI", 18))
        self.astun_label.setWordWrap(True)

        self.code_window = CodePreviewWindow()

        layout = QVBoxLayout()
        layout.addStretch(2)
        layout.addWidget(self.orb, stretch=4)
        layout.addSpacing(30)
        layout.addWidget(self.user_label)
        layout.addSpacing(10)
        layout.addWidget(self.astun_label)
        layout.addStretch(2)
        layout.setContentsMargins(80, 40, 80, 80)
        self.setLayout(layout)

        # ---- Subtitle animation state ----
        self._subtitle_chunks = []
        self._subtitle_chunk_index = 0
        self._subtitle_timer = QTimer()
        self._subtitle_timer.timeout.connect(self._advance_subtitle)

    # ---- Slots: safe to connect to signals emitted from any thread ----

    def set_state(self, state: str):
        self.orb.set_state(state)

    def pause_orb(self):
        """Freezes the orb's animation. Not called by default anymore
        now that Whisper runs on GPU, but kept available if needed."""
        self.orb.pause_animation()

    def resume_orb(self):
        """Resumes the orb's animation."""
        self.orb.resume_animation()

    def show_user_text(self, text: str):
        self.user_label.setText(f"You: {text}" if text else "")

    def show_astun_text(self, text: str):
        """
        Displays ASTUN's response as movie-style subtitles — split into
        screen-sized chunks, each shown fully at once and replaced by
        the next, rather than growing one word at a time.
        """
        self._subtitle_timer.stop()

        if not text:
            self.astun_label.setText("")
            return

        self._subtitle_chunks = self._split_into_chunks(text, max_chars=110)
        self._subtitle_chunk_index = 0

        if self._subtitle_chunks:
            self.astun_label.setText(self._subtitle_chunks[0])
            self._subtitle_chunk_index = 1
            if len(self._subtitle_chunks) > 1:
                self._subtitle_timer.start(2200)  # time each chunk stays on screen

    def _split_into_chunks(self, text: str, max_chars: int = 110) -> list:
        """Splits text into readable, screen-sized subtitle chunks, breaking at word boundaries."""
        words = text.split()
        chunks = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if len(candidate) > max_chars and current:
                chunks.append(current)
                current = word
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks

    def _advance_subtitle(self):
        if self._subtitle_chunk_index >= len(self._subtitle_chunks):
            self._subtitle_timer.stop()
            return

        self.astun_label.setText(self._subtitle_chunks[self._subtitle_chunk_index])
        self._subtitle_chunk_index += 1

        if self._subtitle_chunk_index >= len(self._subtitle_chunks):
            self._subtitle_timer.stop()

    def show_code(self, code: str):
        """Opens the code-preview window showing the given code."""
        self.code_window.show_code(code)

    def hide_code(self):
        """Closes the code-preview window."""
        self.code_window.hide_code()

    def closeEvent(self, event):
        self.window_closed.emit()
        self.code_window.close()
        event.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.window_closed.emit()
            self.close()