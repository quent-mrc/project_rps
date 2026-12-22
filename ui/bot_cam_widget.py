import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

from ui.icons import svg_pixmap

MOVE_LABELS = {
    "rock": "PIERRE",
    "paper": "FEUILLE",
    "scissors": "CISEAUX",
}

BOT_THEMES = {
    "orange": ("Signal Orange", "#FF4D00", "#19120F"),
    "lime": ("Acid Lime", "#A3E635", "#13190D"),
    "ivory": ("Titanium", "#E4E4E7", "#17171A"),
    "crimson": ("Crimson", "#EF4444", "#1C1012"),
    "amber": ("Amber", "#F59E0B", "#1C160C"),
}

BOT_ACCESSORIES = [
    ("radar", "Capteur"),
    ("minimal", "Épuré"),
    ("fins", "Ailettes"),
    ("rig", "Casque"),
    ("ring", "Anneau"),
]

BOT_EYE_STYLES = [
    ("matrix", "Matrice"),
    ("aperture", "Optique"),
    ("bars", "Ondes"),
    ("dual", "Double"),
]


@dataclass
class BotConfig:
    name: str = "BOT"
    theme: str = "orange"
    accessory: str = "minimal"
    eye_style: str = "matrix"


class BotCamWidget(QWidget):
    """Affichage épuré de l'adversaire robotique (sans HUD caméra)."""

    def __init__(self, bot_config: BotConfig | None = None, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 320)

        self.bot_config = bot_config or BotConfig()
        self.state = "idle"
        self.countdown_text = ""
        self.countdown_step = 0
        self.bot_move: str | None = None
        self.bot_moves: list[str] = []
        self.kept_index: int | None = None

        self._t0 = time.perf_counter()
        self._state_t0 = self._t0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(16)
        self._anim_timer.timeout.connect(self.update)

    def apply_config(self, bot_config: BotConfig):
        self.bot_config = bot_config
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        self._anim_timer.start()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._anim_timer.stop()

    def set_idle(self):
        self.state = "idle"
        self.countdown_text = ""
        self.bot_move = None
        self.bot_moves = []
        self.kept_index = None
        self._state_t0 = time.perf_counter()
        self.update()

    def set_countdown(self, step: int, text: str):
        self.state = "countdown"
        self.countdown_step = step
        self.countdown_text = text
        self.bot_move = None
        self.bot_moves = []
        self.kept_index = None
        self._state_t0 = time.perf_counter()
        self.update()

    def set_result(self, outcome: str, bot_move: str):
        self.state = outcome
        self.bot_move = bot_move
        self.bot_moves = []
        self.kept_index = None
        self.countdown_text = ""
        self._state_t0 = time.perf_counter()
        self.update()

    def set_two_moves(self, moves: list[str]):
        self.state = "minus_choose"
        self.bot_move = None
        self.bot_moves = list(moves)
        self.kept_index = None
        self.countdown_text = ""
        self._state_t0 = time.perf_counter()
        self.update()

    def set_minus_result(self, outcome: str, moves: list[str], kept_index: int):
        self.state = outcome
        self.bot_move = None
        self.bot_moves = list(moves)
        self.kept_index = kept_index
        self.countdown_text = ""
        self._state_t0 = time.perf_counter()
        self.update()

    def _theme_colors(self) -> tuple[QColor, QColor]:
        _, accent_hex, bg_hex = BOT_THEMES.get(self.bot_config.theme, BOT_THEMES["orange"])
        return QColor(accent_hex), QColor(bg_hex)

    def _reaction_color(self, base_accent: QColor) -> QColor:
        if self.state == "win":
            return QColor("#EF4444")
        if self.state == "lose":
            return QColor("#22C55E")
        if self.state == "draw":
            return QColor("#F59E0B")
        return base_accent

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        t = time.perf_counter() - self._t0
        dt_state = time.perf_counter() - self._state_t0

        base_accent, bg_tint = self._theme_colors()
        face_accent = self._reaction_color(base_accent)

        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 14, 14)
        painter.setClipPath(clip_path)

        bg_grad = QRadialGradient(w * 0.5, h * 0.44, max(w, h) * 0.72)
        bg_grad.setColorAt(0.0, bg_tint)
        bg_grad.setColorAt(1.0, QColor("#09090B"))
        painter.fillRect(0, 0, w, h, bg_grad)

        cx = w * 0.5
        cy = h * 0.45
        scale = min(w, h) / 430.0

        bob_y = math.sin(t * 2.0) * 3.5 * scale
        shake_x = 0.0

        if self.state == "countdown":
            beat = math.exp(-dt_state * 7.5) * math.sin(dt_state * 14.0)
            bob_y = beat * 22.0 * scale
        elif self.state == "lose" and dt_state < 0.55:
            shake_x = math.sin(dt_state * 42.0) * 7.0 * scale * (1.0 - dt_state / 0.55)
        elif self.state == "win" and dt_state < 0.65:
            bob_y = -abs(math.sin(dt_state * 8.5)) * 12.0 * scale * (1.0 - dt_state / 0.65)

        self._draw_unit(painter, cx + shake_x, cy + bob_y, scale, t, base_accent, face_accent)
        self._draw_action_overlay(painter, w, h, scale, dt_state, face_accent)

        painter.setClipping(False)
        painter.setPen(QPen(QColor("#242429"), 1.2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 14, 14)
        painter.end()

    def _draw_unit(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        s: float,
        t: float,
        base_accent: QColor,
        face_accent: QColor,
    ):
        painter.setBrush(QColor("#18181B"))
        painter.setPen(QPen(QColor("#27272A"), 2 * s))
        painter.drawRoundedRect(QRectF(cx - 24 * s, cy + 48 * s, 48 * s, 24 * s), 4 * s, 4 * s)

        shoulder = QPolygonF([
            QPointF(cx - 82 * s, cy + 118 * s),
            QPointF(cx - 62 * s, cy + 68 * s),
            QPointF(cx + 62 * s, cy + 68 * s),
            QPointF(cx + 82 * s, cy + 118 * s),
        ])
        body_grad = QLinearGradient(cx, cy + 68 * s, cx, cy + 118 * s)
        body_grad.setColorAt(0.0, QColor("#202024"))
        body_grad.setColorAt(1.0, QColor("#121215"))
        painter.setBrush(body_grad)
        painter.setPen(QPen(QColor("#323238"), 2 * s))
        painter.drawPolygon(shoulder)

        self._draw_accessory(painter, cx, cy, s, t, base_accent)

        head_rect = QRectF(cx - 90 * s, cy - 66 * s, 180 * s, 116 * s)
        head_grad = QLinearGradient(cx, cy - 66 * s, cx, cy + 50 * s)
        head_grad.setColorAt(0.0, QColor("#242429"))
        head_grad.setColorAt(1.0, QColor("#16161A"))
        painter.setBrush(head_grad)
        painter.setPen(QPen(QColor("#3A3A42"), 2 * s))
        painter.drawRoundedRect(head_rect, 18 * s, 18 * s)

        oled_rect = QRectF(cx - 70 * s, cy - 48 * s, 140 * s, 80 * s)
        painter.setBrush(QColor("#060607"))
        painter.setPen(QPen(QColor("#2E2E35"), 1.5 * s))
        painter.drawRoundedRect(oled_rect, 10 * s, 10 * s)

        painter.setBrush(base_accent)
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(cx - 26 * s, cy - 66 * s, 52 * s, 3 * s))

        self._draw_oled_display(painter, cx, cy - 8 * s, s, t, face_accent)

    def _draw_accessory(self, painter: QPainter, cx: float, cy: float, s: float, t: float, accent: QColor):
        acc = self.bot_config.accessory
        if acc == "radar":
            painter.setBrush(QColor("#1A1A1E"))
            painter.setPen(QPen(QColor("#3F3F46"), 2 * s))
            painter.drawRoundedRect(QRectF(cx - 24 * s, cy - 86 * s, 48 * s, 20 * s), 4 * s, 4 * s)
            scan = math.sin(t * 3.0) * 14 * s
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(cx + scan - 6 * s, cy - 79 * s, 12 * s, 6 * s), 2 * s, 2 * s)
        elif acc == "fins":
            painter.setBrush(QColor("#1E1E24"))
            painter.setPen(QPen(accent, 1.8 * s))
            for side in (-1, 1):
                fin = QPolygonF([
                    QPointF(cx + side * 90 * s, cy - 46 * s),
                    QPointF(cx + side * 112 * s, cy - 64 * s),
                    QPointF(cx + side * 108 * s, cy - 10 * s),
                    QPointF(cx + side * 90 * s, cy - 4 * s),
                ])
                painter.drawPolygon(fin)
        elif acc == "rig":
            painter.setPen(QPen(QColor("#3F3F46"), 6 * s, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(cx - 100 * s, cy - 96 * s, 200 * s, 118 * s), 0, 180 * 16)
            painter.setBrush(QColor("#16161A"))
            painter.setPen(QPen(accent, 2 * s))
            painter.drawRoundedRect(QRectF(cx - 108 * s, cy - 34 * s, 18 * s, 52 * s), 5 * s, 5 * s)
            painter.drawRoundedRect(QRectF(cx + 90 * s, cy - 34 * s, 18 * s, 52 * s), 5 * s, 5 * s)
        elif acc == "ring":
            float_y = math.sin(t * 2.8) * 3 * s
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(accent, 3 * s))
            painter.drawEllipse(QRectF(cx - 44 * s, cy - 94 * s + float_y, 88 * s, 14 * s))

    def _draw_oled_display(self, painter: QPainter, cx: float, cy: float, s: float, t: float, accent: QColor):
        pen = QPen(accent, 3.6 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        if self.state == "win":
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for side in (-1, 1):
                ex = cx + side * 30 * s
                painter.drawLine(QPointF(ex - 10 * s, cy + 2 * s), QPointF(ex, cy - 11 * s))
                painter.drawLine(QPointF(ex, cy - 11 * s), QPointF(ex + 10 * s, cy + 2 * s))
            painter.drawLine(QPointF(cx - 16 * s, cy + 17 * s), QPointF(cx + 16 * s, cy + 17 * s))
            return

        if self.state == "lose":
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * 30 * s
                d = 9 * s
                painter.drawLine(QPointF(ex - d, cy - d - 3 * s), QPointF(ex + d, cy + d - 3 * s))
                painter.drawLine(QPointF(ex - d, cy + d - 3 * s), QPointF(ex + d, cy - d - 3 * s))
            return

        if self.state == "draw":
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * 30 * s
                painter.drawLine(QPointF(ex - 11 * s, cy - 6 * s), QPointF(ex + 11 * s, cy - 6 * s))
                painter.drawLine(QPointF(ex - 11 * s, cy + 4 * s), QPointF(ex + 11 * s, cy + 4 * s))
            return

        if self.state == "countdown":
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            eye_h = (10 + self.countdown_step * 4) * s
            for side in (-1, 1):
                ex = cx + side * 30 * s
                painter.drawRoundedRect(QRectF(ex - 14 * s, cy - eye_h / 2, 28 * s, eye_h), 4 * s, 4 * s)
            return

        style = self.bot_config.eye_style
        blink = (t % 4.5) > 4.35

        if style == "aperture":
            r_outer = 22 * s
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#27272A"), 2 * s))
            painter.drawEllipse(QPointF(cx, cy), r_outer + 5 * s, r_outer + 5 * s)
            painter.setPen(QPen(accent, 3 * s))
            painter.drawEllipse(QPointF(cx, cy), r_outer, r_outer)
            r_inner = (5.0 if blink else 9.5 + math.sin(t * 2.4) * 1.8) * s
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), r_inner, r_inner)
        elif style == "bars":
            n_bars = 9
            bar_w, gap = 7 * s, 6 * s
            x0 = cx - (n_bars * bar_w + (n_bars - 1) * gap) / 2
            painter.setPen(Qt.NoPen)
            painter.setBrush(accent)
            for i in range(n_bars):
                amp = 0.25 + 0.75 * abs(math.sin(t * 3.6 + i * 0.75))
                bh = max(6 * s, 42 * s * amp)
                painter.drawRoundedRect(QRectF(x0 + i * (bar_w + gap), cy - bh / 2, bar_w, bh), 2 * s, 2 * s)
        elif style == "dual":
            for side in (-1, 1):
                ex = cx + side * 30 * s
                eh = 4 * s if blink else 19 * s
                painter.setBrush(accent)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(QRectF(ex - 14 * s, cy - eh / 2, 28 * s, eh), 3 * s, 3 * s)
        else:
            cols, rows = 11, 5
            pitch = 10.0 * s
            x0 = cx - (cols - 1) * pitch / 2
            y0 = cy - (rows - 1) * pitch / 2
            dot_r = 2.5 * s
            painter.setPen(Qt.NoPen)
            lit = {(c, 2) for c in (2, 3, 7, 8)} if blink else {(c, r) for c in (2, 3, 7, 8) for r in (1, 2, 3)}
            for c in range(cols):
                for r in range(rows):
                    painter.setBrush(accent if (c, r) in lit else QColor("#1E1E22"))
                    painter.drawEllipse(QPointF(x0 + c * pitch, y0 + r * pitch), dot_r, dot_r)

    def _draw_action_overlay(self, painter: QPainter, w: int, h: int, s: float, dt_state: float, accent: QColor):
        if self.state == "countdown" and self.countdown_text:
            pop = 1.0 + 0.14 * math.exp(-dt_state * 9.0)
            txt_font = QFont("Segoe UI", max(20, int(30 * s * pop)), QFont.Black)
            painter.setFont(txt_font)
            painter.setPen(accent)
            painter.drawText(QRectF(0, h * 0.76, w, 58 * s), Qt.AlignCenter, self.countdown_text)

        elif len(self.bot_moves) == 2:
            gap = int(12 * s)
            badge_w = min(int((w - 44 - gap) / 2), int(196 * s))
            badge_h = int(54 * s)
            start_x = (w - (badge_w * 2 + gap)) / 2
            y = h - badge_h - 22 * s
            painter.setFont(QFont("Segoe UI", max(10, int(14 * s)), QFont.Bold))

            for idx, mv in enumerate(self.bot_moves):
                if mv not in MOVE_LABELS:
                    continue
                bx = start_x + idx * (badge_w + gap)
                rect = QRectF(bx, y, badge_w, badge_h)
                is_discarded = self.kept_index is not None and idx != self.kept_index
                if is_discarded:
                    painter.setBrush(QColor(11, 11, 12, 130))
                    painter.setPen(QPen(QColor("#27272A"), 1.2, Qt.DashLine))
                    painter.drawRoundedRect(rect, 10, 10)
                    icon_col, txt_col = "#52525B", QColor("#52525B")
                else:
                    painter.setBrush(QColor("#141418"))
                    painter.setPen(QPen(accent, 2.2 if self.kept_index == idx else 1.5))
                    painter.drawRoundedRect(rect, 10, 10)
                    icon_col, txt_col = accent.name(), QColor("#FAFAFA")

                icon_sz = max(16, int(20 * s))
                painter.drawPixmap(int(bx + 16 * s), int(y + (badge_h - icon_sz) / 2), svg_pixmap(mv, icon_col, icon_sz))
                painter.setPen(txt_col)
                painter.drawText(QRectF(bx + 42 * s, y, badge_w - 50 * s, badge_h), Qt.AlignVCenter | Qt.AlignLeft, MOVE_LABELS[mv])

        elif self.bot_move in MOVE_LABELS:
            slide_y = math.exp(-dt_state * 12.0) * 14.0 * s
            badge_w, badge_h = min(w - 40, int(230 * s)), int(56 * s)
            bx, y = (w - badge_w) / 2, h - badge_h - 22 * s + slide_y
            painter.setBrush(QColor("#141418"))
            painter.setPen(QPen(accent, 1.8))
            painter.drawRoundedRect(QRectF(bx, y, badge_w, badge_h), 10, 10)

            icon_sz = max(20, int(24 * s))
            painter.drawPixmap(int(bx + 24 * s), int(y + (badge_h - icon_sz) / 2), svg_pixmap(self.bot_move, accent.name(), icon_sz))
            painter.setFont(QFont("Segoe UI", max(13, int(17 * s)), QFont.Bold))
            painter.setPen(QColor("#FAFAFA"))
            painter.drawText(QRectF(bx + 56 * s, y, badge_w - 64 * s, badge_h), Qt.AlignVCenter | Qt.AlignLeft, MOVE_LABELS[self.bot_move])
