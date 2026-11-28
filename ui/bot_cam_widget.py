import math
import time
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

MOVE_META = {
    "rock": ("✊", "PIERRE"),
    "paper": ("✋", "FEUILLE"),
    "scissors": ("✌️", "CISEAUX"),
}

BOT_THEMES = {
    "cyan": ("Cyber Cyan", "#38bdf8", "#0c2340"),
    "crimson": ("Crimson Fury", "#f43f5e", "#2f0e1c"),
    "matrix": ("Néon Matrix", "#10b981", "#092920"),
    "violet": ("Plasma Violet", "#a855f7", "#231138"),
    "gold": ("Or Impérial", "#f59e0b", "#2d1f09"),
}

BOT_ACCESSORIES = [
    ("antenna", "📡 Antenne"),
    ("crown", "👑 Couronne"),
    ("horns", "😈 Cornes"),
    ("headphones", "🎧 Casque"),
    ("halo", "✨ Auréole"),
]

BOT_EYE_STYLES = [
    ("classic", "Classique"),
    ("visor", "Cyclope"),
    ("pixel", "Pixel"),
    ("round", "Ronds"),
]


@dataclass
class BotConfig:
    name: str = "APEX-01"
    theme: str = "cyan"
    accessory: str = "antenna"
    eye_style: str = "classic"


class BotCamWidget(QWidget):
    """Simule une webcam dédiée affichant un avatar robot personnalisable et animé."""

    def __init__(self, bot_config: BotConfig | None = None, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMinimumSize(320, 320)

        self.bot_config = bot_config or BotConfig()
        self.state = "idle"  # idle | countdown | win | lose | draw | error
        self.countdown_text = ""
        self.countdown_step = 0
        self.bot_move: str | None = None
        self.status_banner = "Appuie sur Espace ou clique pour jouer !"

        self._t0 = time.perf_counter()
        self._state_t0 = self._t0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)  # ~30 FPS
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
        self.status_banner = "Appuie sur Espace ou clique pour jouer !"
        self._state_t0 = time.perf_counter()
        self.update()

    def set_countdown(self, step: int, text: str):
        self.state = "countdown"
        self.countdown_step = step
        self.countdown_text = text
        self.bot_move = None
        self.status_banner = "Prépare ta main..."
        self._state_t0 = time.perf_counter()
        self.update()

    def set_result(self, outcome: str, bot_move: str, banner: str):
        """outcome: 'win' (bot gagne) | 'lose' (joueur gagne) | 'draw' | 'error'"""
        self.state = outcome
        self.bot_move = bot_move
        self.countdown_text = ""
        self.status_banner = banner
        self._state_t0 = time.perf_counter()
        self.update()

    def _theme_colors(self) -> tuple[QColor, QColor]:
        _, accent_hex, bg_hex = BOT_THEMES.get(self.bot_config.theme, BOT_THEMES["cyan"])
        return QColor(accent_hex), QColor(bg_hex)

    def _reaction_color(self, base_accent: QColor) -> QColor:
        if self.state == "win":
            return QColor("#f43f5e")
        if self.state == "lose":
            return QColor("#10b981")
        if self.state == "draw":
            return QColor("#f59e0b")
        return base_accent

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        t = time.perf_counter() - self._t0
        dt_state = time.perf_counter() - self._state_t0

        base_accent, bg_tint = self._theme_colors()
        reaction_accent = self._reaction_color(base_accent)

        # --- 1. Fond caméra arrondi ---
        clip_path = QPainterPath()
        clip_path.addRoundedRect(QRectF(1, 1, w - 2, h - 2), 18, 18)
        painter.setClipPath(clip_path)

        bg_grad = QRadialGradient(w * 0.5, h * 0.42, max(w, h) * 0.72)
        bg_grad.setColorAt(0.0, bg_tint)
        bg_grad.setColorAt(1.0, QColor("#020617"))
        painter.fillRect(0, 0, w, h, bg_grad)

        # Grille subtile teintée selon le thème du bot
        grid_color = QColor(base_accent)
        grid_color.setAlpha(18)
        painter.setPen(QPen(grid_color, 1))
        step = 34
        for x in range(0, w, step):
            painter.drawLine(x, 0, x, h)
        for y in range(0, h, step):
            painter.drawLine(0, y, w, y)

        # --- 2. Halo derrière l'avatar ---
        cx = w * 0.5
        cy = h * 0.45
        scale = min(w, h) / 420.0

        bob_y = math.sin(t * 2.6) * 6.0 * scale
        shake_x = 0.0
        if self.state == "lose" and dt_state < 0.6:
            shake_x = math.sin(dt_state * 45.0) * 8.0 * scale * (1.0 - dt_state / 0.6)
        elif self.state == "win" and dt_state < 0.8:
            bob_y = -abs(math.sin(dt_state * 10.0)) * 16.0 * scale

        halo_color = QColor(reaction_accent)
        halo_color.setAlpha(65)
        halo = QRadialGradient(cx + shake_x, cy + bob_y, 175 * scale)
        halo.setColorAt(0.0, halo_color)
        halo.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(QBrush(halo))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(cx + shake_x, cy + bob_y), 175 * scale, 175 * scale)

        # --- 3. Avatar Robot ---
        self._draw_robot(painter, cx + shake_x, cy + bob_y, scale, t, base_accent, reaction_accent)

        # --- 4. Poing animé ou Coup révélé ---
        self._draw_action_overlay(painter, w, h, scale, dt_state, reaction_accent)

        # --- 5. HUD Caméra ---
        self._draw_cam_hud(painter, w, h, t, base_accent)

        # Bordure externe
        painter.setClipping(False)
        border_col = QColor(base_accent)
        border_col.setAlpha(90)
        painter.setPen(QPen(border_col, 2))
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(QRectF(1, 1, w - 2, h - 2), 18, 18)
        painter.end()

    def _draw_robot(
        self,
        painter: QPainter,
        cx: float,
        cy: float,
        s: float,
        t: float,
        base_accent: QColor,
        face_accent: QColor,
    ):
        # Épaules / Torse
        torso_rect = QRectF(cx - 74 * s, cy + 56 * s, 148 * s, 72 * s)
        painter.setBrush(QColor("#1e293b"))
        painter.setPen(QPen(QColor("#334155"), 2.5 * s))
        painter.drawRoundedRect(torso_rect, 28 * s, 28 * s)

        # Barre lumineuse sur le torse
        painter.setBrush(base_accent)
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(cx - 22 * s, cy + 78 * s, 44 * s, 8 * s), 4 * s, 4 * s)

        # Accessoire (dessiné derrière / sur la tête)
        self._draw_accessory(painter, cx, cy, s, t, base_accent)

        # Oreilles / Capteurs latéraux (sauf si casque audio qui les remplace)
        if self.bot_config.accessory != "headphones":
            painter.setBrush(QColor("#0f172a"))
            painter.setPen(QPen(base_accent, 2 * s))
            painter.drawRoundedRect(QRectF(cx - 94 * s, cy - 22 * s, 16 * s, 44 * s), 6 * s, 6 * s)
            painter.drawRoundedRect(QRectF(cx + 78 * s, cy - 22 * s, 16 * s, 44 * s), 6 * s, 6 * s)

        # Tête
        head_rect = QRectF(cx - 80 * s, cy - 68 * s, 160 * s, 122 * s)
        painter.setBrush(QColor("#1e293b"))
        painter.setPen(QPen(QColor("#475569"), 3 * s))
        painter.drawRoundedRect(head_rect, 32 * s, 32 * s)

        # Visière (écran du visage)
        visor_rect = QRectF(cx - 64 * s, cy - 50 * s, 128 * s, 84 * s)
        painter.setBrush(QColor("#020617"))
        painter.setPen(QPen(base_accent, 2.2 * s))
        painter.drawRoundedRect(visor_rect, 20 * s, 20 * s)

        # Yeux & Bouche
        self._draw_eyes(painter, cx, cy - 12 * s, s, t, face_accent)
        self._draw_mouth(painter, cx, cy + 16 * s, s, face_accent)

    def _draw_accessory(self, painter: QPainter, cx: float, cy: float, s: float, t: float, accent: QColor):
        acc = self.bot_config.accessory

        if acc == "antenna":
            painter.setPen(QPen(QColor("#64748b"), 4 * s, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(QPointF(cx, cy - 68 * s), QPointF(cx, cy - 96 * s))
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            pulse = (8.0 + math.sin(t * 5.0) * 1.5) * s
            painter.drawEllipse(QPointF(cx, cy - 100 * s), pulse, pulse)

        elif acc == "crown":
            crown = QPolygonF([
                QPointF(cx - 42 * s, cy - 66 * s),
                QPointF(cx - 48 * s, cy - 104 * s),
                QPointF(cx - 20 * s, cy - 84 * s),
                QPointF(cx, cy - 112 * s),
                QPointF(cx + 20 * s, cy - 84 * s),
                QPointF(cx + 48 * s, cy - 104 * s),
                QPointF(cx + 42 * s, cy - 66 * s),
            ])
            painter.setBrush(QColor("#fbbf24"))
            painter.setPen(QPen(QColor("#b45309"), 2.5 * s, Qt.SolidLine, Qt.RoundJoin))
            painter.drawPolygon(crown)
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(cx, cy - 80 * s), 5 * s, 5 * s)

        elif acc == "horns":
            painter.setBrush(accent)
            painter.setPen(QPen(QColor("#0f172a"), 2 * s))
            for side in (-1, 1):
                horn = QPolygonF([
                    QPointF(cx + side * 42 * s, cy - 64 * s),
                    QPointF(cx + side * 72 * s, cy - 108 * s),
                    QPointF(cx + side * 66 * s, cy - 58 * s),
                ])
                painter.drawPolygon(horn)

        elif acc == "headphones":
            # Arceau au-dessus de la tête
            painter.setPen(QPen(QColor("#475569"), 8 * s, Qt.SolidLine, Qt.RoundCap))
            painter.setBrush(Qt.NoBrush)
            painter.drawArc(QRectF(cx - 88 * s, cy - 92 * s, 176 * s, 130 * s), 0, 180 * 16)
            # Écouteurs lumineux
            painter.setBrush(QColor("#0f172a"))
            painter.setPen(QPen(accent, 3 * s))
            painter.drawRoundedRect(QRectF(cx - 102 * s, cy - 30 * s, 24 * s, 56 * s), 10 * s, 10 * s)
            painter.drawRoundedRect(QRectF(cx + 78 * s, cy - 30 * s, 24 * s, 56 * s), 10 * s, 10 * s)

        elif acc == "halo":
            float_y = math.sin(t * 3.5) * 4 * s
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#fde047"), 5 * s))
            painter.drawEllipse(QRectF(cx - 48 * s, cy - 108 * s + float_y, 96 * s, 20 * s))

    def _draw_eyes(self, painter: QPainter, cx: float, ey: float, s: float, t: float, accent: QColor):
        eye_offset = 27 * s
        pen = QPen(accent, 4.5 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)

        if self.state == "win":
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            for side in (-1, 1):
                ex = cx + side * eye_offset
                path = QPainterPath()
                path.moveTo(ex - 12 * s, ey + 5 * s)
                path.quadTo(ex, ey - 14 * s, ex + 12 * s, ey + 5 * s)
                painter.drawPath(path)
            return

        if self.state == "lose":
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * eye_offset
                d = 9 * s
                painter.drawLine(QPointF(ex - d, ey - d), QPointF(ex + d, ey + d))
                painter.drawLine(QPointF(ex - d, ey + d), QPointF(ex + d, ey - d))
            return

        if self.state == "draw":
            painter.setPen(pen)
            for side in (-1, 1):
                ex = cx + side * eye_offset
                painter.drawLine(QPointF(ex - 12 * s, ey), QPointF(ex + 12 * s, ey))
            return

        if self.state == "countdown":
            painter.setBrush(accent)
            painter.setPen(Qt.NoPen)
            for side in (-1, 1):
                ex = cx + side * eye_offset
                painter.drawRoundedRect(QRectF(ex - 13 * s, ey - 7 * s, 26 * s, 14 * s), 5 * s, 5 * s)
            return

        # État Idle : selon le style choisi dans l'Atelier Bot
        blink = (t % 4.0) > 3.85
        style = self.bot_config.eye_style
        painter.setBrush(accent)
        painter.setPen(Qt.NoPen)

        if style == "visor":
            # Barre cyclope avec point qui scanne
            bar_h = 5 * s if blink else 16 * s
            painter.setBrush(QColor(accent.red(), accent.green(), accent.blue(), 80))
            painter.drawRoundedRect(QRectF(cx - 46 * s, ey - bar_h / 2, 92 * s, bar_h), 6 * s, 6 * s)
            scan_x = cx + math.sin(t * 2.5) * 30 * s
            painter.setBrush(accent)
            painter.drawRoundedRect(QRectF(scan_x - 14 * s, ey - bar_h / 2, 28 * s, bar_h), 6 * s, 6 * s)

        elif style == "pixel":
            eye_h = 4 * s if blink else 20 * s
            for side in (-1, 1):
                ex = cx + side * eye_offset
                painter.drawRect(QRectF(ex - 10 * s, ey - eye_h / 2, 20 * s, eye_h))

        elif style == "round":
            eye_h = 4 * s if blink else 24 * s
            for side in (-1, 1):
                ex = cx + side * eye_offset
                painter.drawEllipse(QRectF(ex - 12 * s, ey - eye_h / 2, 24 * s, eye_h))
                if not blink:
                    painter.setBrush(QColor("#ffffff"))
                    painter.drawEllipse(QPointF(ex - 4 * s, ey - 4 * s), 3.5 * s, 3.5 * s)
                    painter.setBrush(accent)

        else:  # classic
            eye_h = 4 * s if blink else 22 * s
            for side in (-1, 1):
                ex = cx + side * eye_offset
                painter.drawRoundedRect(QRectF(ex - 11 * s, ey - eye_h / 2, 22 * s, eye_h), 6 * s, 6 * s)

    def _draw_mouth(self, painter: QPainter, cx: float, my: float, s: float, accent: QColor):
        pen = QPen(accent, 3.2 * s, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)

        if self.state == "win":
            path = QPainterPath()
            path.moveTo(cx - 16 * s, my - 2 * s)
            path.quadTo(cx, my + 12 * s, cx + 16 * s, my - 2 * s)
            painter.drawPath(path)
        elif self.state == "lose":
            path = QPainterPath()
            path.moveTo(cx - 14 * s, my + 8 * s)
            path.quadTo(cx, my - 6 * s, cx + 14 * s, my + 8 * s)
            painter.drawPath(path)
        elif self.state == "countdown":
            painter.drawEllipse(QPointF(cx, my + 2 * s), 6 * s, 6 * s)
        else:
            painter.drawLine(QPointF(cx - 12 * s, my + 2 * s), QPointF(cx + 12 * s, my + 2 * s))

    def _draw_action_overlay(self, painter: QPainter, w: int, h: int, s: float, dt_state: float, accent: QColor):
        if self.state == "countdown" and self.countdown_text:
            beat_drop = math.sin(min(dt_state / 0.35, 1.0) * math.pi) * 26.0 * s
            fist_font = QFont("Segoe UI Emoji", int(46 * s))
            painter.setFont(fist_font)
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(QRectF(0, h * 0.62 - beat_drop, w, 75 * s), Qt.AlignCenter, "✊")

            txt_font = QFont("Segoe UI", int(30 * s), QFont.Black)
            painter.setFont(txt_font)
            painter.setPen(accent)
            painter.drawText(QRectF(0, h * 0.78, w, 52 * s), Qt.AlignCenter, self.countdown_text)

        elif self.bot_move in MOVE_META:
            icon, label = MOVE_META[self.bot_move]
            badge_w = min(w - 40, int(290 * s))
            badge_h = int(66 * s)
            badge_rect = QRectF((w - badge_w) / 2, h - badge_h - 22 * s, badge_w, badge_h)

            painter.setBrush(QColor(15, 23, 42, 235))
            painter.setPen(QPen(accent, 2))
            painter.drawRoundedRect(badge_rect, 14, 14)

            move_font = QFont("Segoe UI", int(22 * s), QFont.ExtraBold)
            painter.setFont(move_font)
            painter.setPen(QColor("#f8fafc"))
            painter.drawText(badge_rect, Qt.AlignCenter, f"{icon}  {label}")

        else:
            info_font = QFont("Segoe UI", max(11, int(13 * s)), QFont.DemiBold)
            painter.setFont(info_font)
            painter.setPen(QColor("#94a3b8"))
            painter.drawText(QRectF(16, h - 46, w - 32, 34), Qt.AlignCenter, self.status_banner)

    def _draw_cam_hud(self, painter: QPainter, w: int, h: int, t: float, accent: QColor):
        bot_name = (self.bot_config.name.strip() or "APEX-01").upper()[:12]
        hud_text = f"CAM 02 • {bot_name}"
        badge_w = max(160, 48 + len(hud_text) * 8)
        badge_rect = QRectF(16, 16, badge_w, 30)

        painter.setBrush(QColor(2, 6, 23, 200))
        painter.setPen(QPen(QColor("#1e293b"), 1))
        painter.drawRoundedRect(badge_rect, 8, 8)

        dot_alpha = 255 if int(t * 2) % 2 == 0 else 80
        painter.setBrush(QColor(239, 68, 68, dot_alpha))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(30, 31), 5, 5)

        hud_font = QFont("Consolas", 10, QFont.Bold)
        painter.setFont(hud_font)
        painter.setPen(QColor("#e2e8f0"))
        painter.drawText(QRectF(42, 16, badge_w - 28, 30), Qt.AlignVCenter | Qt.AlignLeft, hud_text)

        # Coins de viseur teintés
        corner_col = QColor(accent)
        corner_col.setAlpha(110)
        painter.setPen(QPen(corner_col, 2))
        m, L = 14, 16
        painter.drawLine(m, h - m, m + L, h - m)
        painter.drawLine(m, h - m, m, h - m - L)
        painter.drawLine(w - m, m, w - m - L, m)
        painter.drawLine(w - m, m, w - m, m + L)
        painter.drawLine(w - m, h - m, w - m - L, h - m)
        painter.drawLine(w - m, h - m, w - m, h - m - L)