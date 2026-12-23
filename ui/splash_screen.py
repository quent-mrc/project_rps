from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget


class SplashScreen(QWidget):
    """Écran de chargement minimaliste sans logo (frameless, barre animée)."""

    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.SplashScreen | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(420, 170)

        self._status = "Loading application..."
        self._phase = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    def set_status(self, text: str):
        self._status = text
        self.update()

    def _tick(self):
        self._phase = (self._phase + 0.018) % 1.0
        self.update()

    def closeEvent(self, event):
        self._timer.stop()
        super().closeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()

        # Carte principale sombre aux bords arrondis
        rect = QRectF(1, 1, w - 2, h - 2)
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)

        painter.fillPath(path, QColor("#101012"))
        painter.setPen(QPen(QColor("#27272A"), 1.2))
        painter.drawPath(path)

        # Titre sobre (texte uniquement)
        title_font = QFont("Segoe UI", 20, QFont.Black)
        title_font.setLetterSpacing(QFont.AbsoluteSpacing, 3.5)
        painter.setFont(title_font)
        painter.setPen(QColor("#FAFAFA"))
        painter.drawText(QRectF(0, 34, w, 40), Qt.AlignCenter, "SHIFU-AI")

        # Message d'état
        status_font = QFont("Segoe UI", 10, QFont.Medium)
        painter.setFont(status_font)
        painter.setPen(QColor("#A1A1AA"))
        painter.drawText(QRectF(0, 82, w, 24), Qt.AlignCenter, self._status)

        # Barre de chargement fine animée
        bar_w, bar_h = 280, 4
        bx = (w - bar_w) / 2
        by = 122

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#222226"))
        painter.drawRoundedRect(QRectF(bx, by, bar_w, bar_h), 2, 2)

        # Segment orange qui glisse en continu
        seg_w = 96
        travel = bar_w + seg_w
        sx = bx - seg_w + self._phase * travel

        clip = QPainterPath()
        clip.addRoundedRect(QRectF(bx, by, bar_w, bar_h), 2, 2)
        painter.setClipPath(clip)
        painter.setBrush(QColor("#FF4D00"))
        painter.drawRoundedRect(QRectF(sx, by, seg_w, bar_h), 2, 2)

        painter.end()
