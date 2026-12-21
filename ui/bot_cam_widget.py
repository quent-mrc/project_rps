import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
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
    "orange": ("Signal Orange", "#FF4D00", "#1E120D"),
    "lime": ("Acid Lime", "#A3E635", "#141D0B"),
    "ivory": ("Titanium Ivory", "#E4E4E7", "#1A1A1D"),
    "crimson": ("Crimson Red", "#EF4444", "#210F11"),
    "amber": ("Studio Amber", "#F59E0B", "#211809"),
}

BOT_ACCESSORIES = [
    ("radar", "Capteur Lidar"),
    ("minimal", "Chassis Pur"),
    ("fins", "Ailettes Tactiques"),
    ("rig", "Arceau Studio"),
    ("ring", "Anneau Optique"),
]

BOT_EYE_STYLES = [
    ("matrix", "Dot-Matrix"),
    ("aperture", "Optique Mono"),
    ("bars", "Oscilloscope"),
    ("dual", "Double Capteur"),
]


@dataclass
class BotConfig:
    name: str = "UNIT-01"
    theme: str = "orange"
    accessory: str = "radar"
    eye_style: str = "matrix"


class BotCamWidget(QWidget):
    """Flux caméra studio affichant une unité robotique industrielle animée."""

    def __init__(self, bot_config: BotConfig | None = None, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 320)

        self.bot_config = bot_config or BotConfig()
        self.state = "idle"  # idle | countdown | minus_choose | win | lose | draw | error
        self.countdown_text = ""
        self.countdown_step = 0
        self.bot_move: str | None = None
        self.bot_moves: list[str] = []
        self.kept_index: int | None = None
        self.status_banner = "EN VEILLE — APPUYEZ SUR ESPACE"

        self._t0 = time.perf_counter()
        self._state_t0 = self._t0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)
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
        self.status_banner = "EN VEILLE — APPUYEZ SUR ESPACE"
        self._state_t0 = time.perf_counter()
        self.update()

    def set_countdown(self, step: int, text: str):
        self.state = "countdown"
        self.countdown_step = step
        self.countdown_text = text
        self.bot_move = None
        self.bot_moves = []
        self.kept_index = None
        self.status_banner = "SYNCHRONISATION..."
        self._state_t0 = time.perf_counter()
        self.update()

    def set_result(self, outcome: str, bot_move: str, banner: str):
        self.state = outcome
        self.bot_move = bot_move
        self.bot_moves = []
        self.kept_index = None
        self.countdown_text = ""
        self.status_banner = banner
        self._state_t0 = time.perf_counter()
        self.update()

    def set_two_moves(self, moves: list[str], banner: str):
        self.state = "minus_choose"
        self.bot_move = None
        self.bot_moves = list(moves)
        self.kept_index = None
        self.countdown_text = ""
        self.status_banner = banner
        self._state_t0 = time.perf_counter()
        self.update()

    def set_minus_result(self, outcome: str, moves: list[str], kept_index: int, banner: str):
        self.state = outcome
        self.bot_move = None
        self.bot_moves = list(moves)
        self.kept_index = kept_index
        self.countdown_text = ""
        self.status_banner = banner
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

        # --- 1. Fond studio mat ---
        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 12, 12)
        painter.setClipPath(clip_path)

        bg_grad = QRadialGradient(w * 0.5, h * 0.42, max(w, h) * 0.72)
        bg_grad.setColorAt(0.0, bg_tint)
        bg_grad.setColorAt(1.0, QColor("#070708"))
        painter.fillRect(0, 0, w, h, bg_grad)

        # Grille architecturale ultra-discrète (points)
        painter.setPen(QPen(QColor(255, 255, 255, 16), 1.5))
        step = 28
        for x in range(step, w, step):
            for y in range(step, h, step):
                painter.drawPoint(x, y)

        # --- 2. Unité Robotique Industrielle ---
        cx = w * 0.5
        cy = h * 0.44
        scale = min(w, h) / 430.0

        bob_y = math.sin(t * 2.1) * 3.5 * scale
        shake_x = 0.0
        if self.state == "lose" and dt_state < 0.55:
            shake_x = math.sin(dt_state * 48.0) * 7.0 * scale * (1.0 - dt_state / 0.55)
        elif self.state == "win" and dt_state < 0.65:
            bob_y = -abs(math.sin(dt_state * 9.0)) * 10.0 * scale

        self._draw_hardware_unit(painter, cx + shake_x, cy + bob_y, scale, t, base_accent, face_accent)

        # --- 3. Overlay Coup / Compte à rebours ---
        self._draw_action_overlay(painter, w, h, scale, dt_state, face_accent)

        # --- 4. HUD Caméra technique ---
        self._draw_cam_hud(painter, w, h, t, base_accent)

        # Bordure externe 1px
        painter.setClipping(False)
        painter.setPen(QPen(QColor("#27272A"), 1.5))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 12, 12)
        painter.end()

    def _draw_hardware_unit(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        s: float,
        t: float,
        base_accent: QColor,
        face_accent: QColor,
    ):
        # Socle / Cou mécanique
        painter.setBrush(QColor("#18181B"))
        painter.setPen(QPen(QColor("#27272A"), 2 * s))
        painter.drawRoundedRect(QRectF(cx - 26 * s, cy + 48 * s, 52 * s, 26 * s), 4 * s, 4 * s)

        # Base épaules trapézoïdale
        shoulder = QPolygonF([
            QPointF(cx - 88 * s, cy + 124 * s),
            QPointF(cx - 66 * s, cy + 70 * s),
            QPointF(cx + 66 * s, cy + 70 * s),
            QPointF(cx + 88 * s, cy + 124 * s),
        ])
        body_grad = QLinearGradient(cx, cy + 70 * s, cx, cy + 124 * s)
        body_grad.setColorAt(0.0, QColor("#202024"))
        body_grad.setColorAt(1.0, QColor("#121215"))
        painter.setBrush(body_grad)
        painter.setPen(QPen(QColor("#323238"), 2 * s))
        painter.drawPolygon(shoulder)

        # Grilles de ventilation sur le torse
        painter.setPen(QPen(QColor("#3F3F46"), 2 * s, Qt.SolidLine, Qt.RoundCap))
        for i in range(-2, 3):
            vx = cx + i * 14 * s
            painter.drawLine(QPointF(vx, cy + 88 * s), QPointF(vx, cy + 104 * s))

        # Voyant statut châssis
        painter.setBrush(base_accent)
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx + 50 * s, cy + 88 * s), 3.5 * s, 3.5 * s)

        # Module supérieur / Accessoire
        self._draw_accessory(painter, cx, cy, s, t, base_accent)

        # Châssis principal (tête rectangulaire chanfreinée)
        head_rect = QRectF(cx - 94 * s, cy - 66 * s, 188 * s, 118 * s)
        head_grad = QLinearGradient(cx, cy - 66 * s, cx, cy + 52 * s)
        head_grad.setColorAt(0.0, QColor("#242429"))
        head_grad.setColorAt(1.0, QColor("#16161A"))
        painter.setBrush(head_grad)
        painter.setPen(QPen(QColor("#3A3A42"), 2 * s))
        painter.drawRoundedRect(head_rect, 16 * s, 16 * s)

        # Vis de fixation aux 4 coins du châssis
        painter.setBrush(QColor("#0B0B0C"))
        painter.setPen(QPen(QColor("#3F3F46"), 1 * s))
        for sx in (-82, 82):
            for sy in (-54, 40):
                painter.drawEllipse(QPointF(cx + sx * s, cy + sy * s), 3 * s, 3 * s)

        # Panneau OLED encastré
        oled_rect = QRectF(cx - 74 * s, cy - 48 * s, 148 * s, 82 * s)
        painter.setBrush(QColor("#050506"))
        painter.setPen(QPen(QColor("#2E2E35"), 1.8 * s))
        painter.drawRoundedRect(oled_rect, 8 * s, 8 * s)

        # Barre supérieure d'accent fine sur le boîtier
        painter.setBrush(base_accent)
        painter.setPen(Qt.NoPen)
        painter.drawRect(QRectF(cx - 32 * s, cy - 66 * s, 64 * s, 3 * s))

        # Affichage OLED (selon état & style choisi)
        self._draw_oled_display(painter, cx, cy - 7 * s, s, t, face_accent)

    def _draw_accessory(self, painter: QPainter, cx: float, cy: float, s: float, t: float, accent: QColor):
        acc = self.bot_config.accessory

        if acc == "radar":
            # Tourelle Lidar minimaliste
            painter.setBrush(QColor("#1A1A1E"))
            painter.setPen(QPen(QColor("#3F3F46"), 2 * s))
            painter.drawRoundedRect(QRectF(cx - 24 * s, cy - 86 * s, 48 * s, 20 * s), 4 * s, 4 * s)
            # Faisceau rotatif
            scan = math.sin(t * 3.2) * 14 * s
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(cx + scan - 6 * s, cy - 79 * s, 12 * s, 6 * s), 2 * s, 2 * s)

        elif acc == "fins":
            # Ailettes tactiques latérales
            painter.setBrush(QColor("#1E1E24"))
            painter.setPen(QPen(accent, 1.8 * s))
            for side in (-1, 1):
                fin = QPolygonF([
                    QPointF(cx + side * 94 * s, cy - 46 * s),
                    QPointF(cx + side * 116 * s, cy - 66 * s),
                    QPointF(cx + side * 112 * s, cy - 10 * s),
                    QPointF(cx + side * 94 * s, cy - 4 * s),
                ])
                painter.drawPolygon(fin)

        elif acc == "rig":
            # Arceau audio studio
            painter.setPen(QPen(QColor("#3F3F46"), 6 * s, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(cx - 104 * s, cy - 98 * s, 208 * s, 120 * s), 0, 180 * 16)
            painter.setBrush(QColor("#16161A"))
            painter.setPen(QPen(accent, 2 * s))
            painter.drawRoundedRect(QRectF(cx - 112 * s, cy - 34 * s, 18 * s, 54 * s), 5 * s, 5 * s)
            painter.drawRoundedRect(QRectF(cx + 94 * s, cy - 34 * s, 18 * s, 54 * s), 5 * s, 5 * s)

        elif acc == "ring":
            # Anneau optique flottant au-dessus du châssis
            float_y = math.sin(t * 2.8) * 3 * s
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(accent, 3 * s))
            painter.drawEllipse(QRectF(cx - 46 * s, cy - 96 * s + float_y, 92 * s, 14 * s))

    def _draw_oled_display(self, painter: QPainter, cx: float, cy: float, s: float, t: float, accent: QColor):
        # Réactions explicites (Win / Lose / Draw / Countdown)
        pen = QPen(accent, 3.6 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        if self.state == "win":
            # Chevrons de victoire ^ ^ + ligne basse
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for side in (-1, 1):
                ex = cx + side * 32 * s
                painter.drawLine(QPointF(ex - 11 * s, cy + 2 * s), QPointF(ex, cy - 12 * s))
                painter.drawLine(QPointF(ex, cy - 12 * s), QPointF(ex + 11 * s, cy + 2 * s))
            painter.drawLine(QPointF(cx - 18 * s, cy + 18 * s), QPointF(cx + 18 * s, cy + 18 * s))
            return

        if self.state == "lose":
            # Croix de défaillance X X
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * 32 * s
                d = 10 * s
                painter.drawLine(QPointF(ex - d, cy - d - 4 * s), QPointF(ex + d, cy + d - 4 * s))
                painter.drawLine(QPointF(ex - d, cy + d - 4 * s), QPointF(ex + d, cy - d - 4 * s))
            painter.setPen(QPen(QColor("#52525B"), 2 * s))
            painter.drawLine(QPointF(cx - 24 * s, cy + 18 * s), QPointF(cx + 24 * s, cy + 18 * s))
            return

        if self.state == "draw":
            # Lignes d'égalité = =
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * 32 * s
                painter.drawLine(QPointF(ex - 12 * s, cy - 8 * s), QPointF(ex + 12 * s, cy - 8 * s))
                painter.drawLine(QPointF(ex - 12 * s, cy + 2 * s), QPointF(ex + 12 * s, cy + 2 * s))
            return

        if self.state == "countdown":
            # Barre de progression pulsante de synchronisation
            pulse_w = (44 + (self.countdown_step * 24)) * s
            painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 45))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(cx - 58 * s, cy - 7 * s, 116 * s, 14 * s), 3 * s, 3 * s)
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(cx - 58 * s, cy - 7 * s, min(pulse_w, 116 * s), 14 * s), 3 * s, 3 * s)
            return

        # État Idle : selon la matrice choisie dans l'Atelier
        style = self.bot_config.eye_style
        blink = (t % 4.5) > 4.35

        if style == "aperture":
            # Optique mono-lentille (style caméra / Portal)
            r_outer = 24 * s
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#27272A"), 2 * s))
            painter.drawEllipse(QPointF(cx, cy), r_outer + 5 * s, r_outer + 5 * s)
            painter.setPen(QPen(accent, 3 * s))
            painter.drawEllipse(QPointF(cx, cy), r_outer, r_outer)
            r_inner = (5.0 if blink else 10.0 + math.sin(t * 2.5) * 2.0) * s
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy), r_inner, r_inner)

        elif style == "bars":
            # Oscilloscope audio réactif
            n_bars = 9
            bar_w = 7 * s
            gap = 6 * s
            total = n_bars * bar_w + (n_bars - 1) * gap
            x0 = cx - total / 2
            painter.setPen(Qt.NoPen)
            painter.setBrush(accent)
            for i in range(n_bars):
                amp = 0.25 + 0.75 * abs(math.sin(t * 3.8 + i * 0.75))
                bh = max(6 * s, 44 * s * amp)
                bx = x0 + i * (bar_w + gap)
                painter.drawRoundedRect(QRectF(bx, cy - bh / 2, bar_w, bh), 2 * s, 2 * s)

        elif style == "dual":
            # Double capteur géométrique
            for side in (-1, 1):
                ex = cx + side * 32 * s
                eh = 4 * s if blink else 20 * s
                painter.setBrush(accent)
                painter.setPen(Qt.NoPen)
                painter.drawRoundedRect(QRectF(ex - 14 * s, cy - eh / 2, 28 * s, eh), 3 * s, 3 * s)

        else:  # matrix (Dot-Matrix LED façon Nothing / Teenage Engineering)
            cols, rows = 11, 5
            pitch = 10.5 * s
            x0 = cx - (cols - 1) * pitch / 2
            y0 = cy - (rows - 1) * pitch / 2
            dot_r = 2.6 * s
            painter.setPen(Qt.NoPen)

            lit_coords = set()
            if blink:
                for c in (2, 3, 7, 8):
                    lit_coords.add((c, 2))
            else:
                for c in (2, 3, 7, 8):
                    for r in (1, 2, 3):
                        lit_coords.add((c, r))

            for c in range(cols):
                for r in range(rows):
                    px = x0 + c * pitch
                    py = y0 + r * pitch
                    if (c, r) in lit_coords:
                        painter.setBrush(accent)
                    else:
                        painter.setBrush(QColor("#1E1E22"))
                    painter.drawEllipse(QPointF(px, py), dot_r, dot_r)

    def _draw_action_overlay(self, painter: QPainter, w: int, h: int, s: float, dt_state: float, accent: QColor):
        if self.state == "countdown" and self.countdown_text:
            txt_font = QFont("Consolas", max(18, int(28 * s)), QFont.Black)
            painter.setFont(txt_font)
            painter.setPen(accent)
            painter.drawText(QRectF(0, h * 0.77, w, 54 * s), Qt.AlignCenter, self.countdown_text)

        elif len(self.bot_moves) == 2:
            gap = int(12 * s)
            badge_w = min(int((w - 44 - gap) / 2), int(205 * s))
            badge_h = int(58 * s)
            total_w = badge_w * 2 + gap
            start_x = (w - total_w) / 2
            y = h - badge_h - 20 * s

            move_font = QFont("Consolas", max(10, int(14 * s)), QFont.Bold)
            painter.setFont(move_font)

            for idx, mv in enumerate(self.bot_moves):
                if mv not in MOVE_LABELS:
                    continue
                bx = start_x + idx * (badge_w + gap)
                rect = QRectF(bx, y, badge_w, badge_h)

                is_discarded = self.kept_index is not None and idx != self.kept_index
                if is_discarded:
                    painter.setBrush(QColor(11, 11, 12, 140))
                    painter.setPen(QPen(QColor("#27272A"), 1.2, Qt.DashLine))
                    painter.drawRoundedRect(rect, 8, 8)
                    icon_col = "#52525B"
                    txt_col = QColor("#52525B")
                else:
                    painter.setBrush(QColor("#121215"))
                    border_w = 2.2 if self.kept_index == idx else 1.5
                    painter.setPen(QPen(accent, border_w))
                    painter.drawRoundedRect(rect, 8, 8)
                    icon_col = accent.name()
                    txt_col = QColor("#FAFAFA")

                icon_sz = max(16, int(20 * s))
                pm = svg_pixmap(mv, icon_col, icon_sz)
                painter.drawPixmap(int(bx + 16 * s), int(y + (badge_h - icon_sz) / 2), pm)

                painter.setPen(txt_col)
                painter.drawText(
                    QRectF(bx + 40 * s, y, badge_w - 48 * s, badge_h),
                    Qt.AlignVCenter | Qt.AlignLeft,
                    MOVE_LABELS[mv],
                )

        elif self.bot_move in MOVE_LABELS:
            badge_w = min(w - 40, int(250 * s))
            badge_h = int(60 * s)
            bx = (w - badge_w) / 2
            y = h - badge_h - 20 * s
            badge_rect = QRectF(bx, y, badge_w, badge_h)

            painter.setBrush(QColor("#121215"))
            painter.setPen(QPen(accent, 1.8))
            painter.drawRoundedRect(badge_rect, 8, 8)

            icon_sz = max(20, int(24 * s))
            pm = svg_pixmap(self.bot_move, accent.name(), icon_sz)
            painter.drawPixmap(int(bx + 26 * s), int(y + (badge_h - icon_sz) / 2), pm)

            move_font = QFont("Consolas", max(13, int(18 * s)), QFont.Bold)
            painter.setFont(move_font)
            painter.setPen(QColor("#FAFAFA"))
            painter.drawText(
                QRectF(bx + 56 * s, y, badge_w - 64 * s, badge_h),
                Qt.AlignVCenter | Qt.AlignLeft,
                MOVE_LABELS[self.bot_move],
            )

        else:
            info_font = QFont("Consolas", max(9, int(11 * s)), QFont.DemiBold)
            painter.setFont(info_font)
            painter.setPen(QColor("#71717A"))
            painter.drawText(QRectF(16, h - 42, w - 32, 28), Qt.AlignCenter, self.status_banner)

    def _draw_cam_hud(self, painter: QPainter, w: int, h: int, t: float, accent: QColor):
        bot_name = (self.bot_config.name.strip() or "UNIT-01").upper()[:12]
        hud_text = f"CAM 02 // {bot_name}"
        badge_w = max(164, 46 + len(hud_text) * 7)
        badge_rect = QRectF(14, 14, badge_w, 28)

        painter.setBrush(QColor(11, 11, 12, 215))
        painter.setPen(QPen(QColor("#27272A"), 1))
        painter.drawRoundedRect(badge_rect, 6, 6)

        dot_alpha = 255 if int(t * 2) % 2 == 0 else 70
        painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), dot_alpha))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(27, 28), 4, 4)

        hud_font = QFont("Consolas", 9, QFont.Bold)
        painter.setFont(hud_font)
        painter.setPen(QColor("#E4E4E7"))
        painter.drawText(QRectF(38, 14, badge_w - 24, 28), Qt.AlignVCenter | Qt.AlignLeft, hud_text)

        # Repères de viseur fins aux coins
        painter.setPen(QPen(QColor("#3F3F46"), 1.5))
        m, L = 14, 14
        painter.drawLine(m, h - m, m + L, h - m)
        painter.drawLine(m, h - m, m, h - m - L)
        painter.drawLine(w - m, m, w - m - L, m)
        painter.drawLine(w - m, m, w - m, m + L)
        painter.drawLine(w - m, h - m, w - m - L, h - m)
        painter.drawLine(w - m, h - m, w - m, h - m - L)