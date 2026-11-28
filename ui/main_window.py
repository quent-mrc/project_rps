import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

import config
from core.vision_worker import FrameResult, VisionWorker

MOVE_DISPLAY = {
    "rock": "✊ PIERRE",
    "paper": "✋ FEUILLE",
    "scissors": "✌️ CISEAUX",
    "ROCK": "✊ PIERRE",
    "PAPER": "✋ FEUILLE",
    "SCISSORS": "✌️ CISEAUX",
    "none": "En attente...",
    "Incertain": "🤔 ...",
    "---": "---",
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RPS AI Studio")
        self.setMinimumSize(1024, 640)

        self.current_mode = "impossible"
        self.last_label = "none"
        self.countdown_value = 0
        self.player_score = 0
        self.ai_score = 0

        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self._on_countdown_tick)

        self._build_ui()
        self._setup_shortcuts()
        self._start_vision()

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("F11"), self, self._toggle_fullscreen)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Barre latérale ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(260)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(20, 24, 20, 24)
        sb_layout.setSpacing(10)

        title = QLabel("RPS AI Studio")
        title.setObjectName("AppTitle")
        subtitle = QLabel("Pierre • Feuille • Ciseaux")
        subtitle.setObjectName("AppSubtitle")
        sb_layout.addWidget(title)
        sb_layout.addWidget(subtitle)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)

        modes = [
            ("impossible", "⚡  Mode Impossible"),
            ("duel", "⚔️  Mode Duel (3-2-1)"),
            ("labo", "🔬  Mode Labo / Debug"),
        ]
        for key, text in modes:
            btn = QPushButton(text)
            btn.setCheckable(True)
            btn.setProperty("class", "ModeBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, m=key: self._switch_mode(m))
            if key == self.current_mode:
                btn.setChecked(True)
            self.mode_group.addButton(btn)
            sb_layout.addWidget(btn)

        sb_layout.addStretch()

        # Contrôles Debug (masqués par défaut)
        self.chk_overlay = QCheckBox("Afficher squelette & box")
        self.chk_overlay.setChecked(True)
        self.chk_overlay.setVisible(False)
        self.chk_overlay.toggled.connect(self._toggle_overlay)
        sb_layout.addWidget(self.chk_overlay)

        self.lbl_latency = QLabel("Inf: -- ms | Total: -- ms")
        self.lbl_latency.setObjectName("LatencyLabel")
        self.lbl_latency.setVisible(False)
        sb_layout.addWidget(self.lbl_latency)

        root_layout.addWidget(sidebar)

        # --- Zone principale ---
        content = QWidget()
        content_layout = QHBoxLayout(content)
        content_layout.setContentsMargins(24, 24, 24, 24)
        content_layout.setSpacing(24)

        # Flux vidéo
        self.video_label = QLabel("Initialisation de la webcam...")
        self.video_label.setObjectName("VideoLabel")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        content_layout.addWidget(self.video_label, stretch=1)

        # Panneau droit à largeur FIXE (empêche tout décalage)
        right_container = QWidget()
        right_container.setFixedWidth(360)
        right_panel = QVBoxLayout(right_container)
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(20)

        # Carte Jeu
        card_game = QFrame()
        card_game.setObjectName("Card")
        cg_layout = QVBoxLayout(card_game)
        cg_layout.setSpacing(12)

        lbl_player_title = QLabel("TON COUP")
        lbl_player_title.setObjectName("CardTitle")
        self.lbl_player = QLabel("En attente...")
        self.lbl_player.setObjectName("PlayerLabel")

        lbl_ai_title = QLabel("COUP DE L'IA")
        lbl_ai_title.setObjectName("CardTitle")
        self.lbl_ai_move = QLabel("---")
        self.lbl_ai_move.setObjectName("BigMove")
        self.lbl_ai_move.setAlignment(Qt.AlignCenter)
        self.lbl_ai_move.setFixedHeight(100)

        self.lbl_status = QLabel("Montre ta main devant la caméra !")
        self.lbl_status.setObjectName("StatusLabel")
        self.lbl_status.setWordWrap(True)

        self.lbl_score = QLabel("Toi  0  —  0  IA")
        self.lbl_score.setObjectName("ScoreLabel")
        self.lbl_score.setAlignment(Qt.AlignCenter)
        self.lbl_score.setVisible(False)

        self.btn_duel = QPushButton("Lancer un round (3-2-1)")
        self.btn_duel.setObjectName("ActionBtn")
        self.btn_duel.setCursor(Qt.PointingHandCursor)
        self.btn_duel.clicked.connect(self._start_duel_round)
        self.btn_duel.setVisible(False)

        cg_layout.addWidget(lbl_player_title)
        cg_layout.addWidget(self.lbl_player)
        cg_layout.addWidget(lbl_ai_title)
        cg_layout.addWidget(self.lbl_ai_move)
        cg_layout.addWidget(self.lbl_status)
        cg_layout.addWidget(self.lbl_score)
        cg_layout.addWidget(self.btn_duel)
        right_panel.addWidget(card_game)

        # Carte Probabilités (masquée hors Mode Labo)
        self.card_probs = QFrame()
        self.card_probs.setObjectName("Card")
        self.card_probs.setVisible(False)
        cp_layout = QVBoxLayout(self.card_probs)
        cp_layout.setSpacing(6)

        lbl_probs_title = QLabel("CONFIANCE PAR CLASSE")
        lbl_probs_title.setObjectName("CardTitle")
        cp_layout.addWidget(lbl_probs_title)

        self.prob_bars: dict[str, QProgressBar] = {}
        for cls_name in config.CLASS_NAMES:
            lbl = QLabel(cls_name.capitalize())
            lbl.setObjectName("ProbLabel")
            cp_layout.addWidget(lbl)

            bar = QProgressBar()
            bar.setRange(0, 100)
            bar.setValue(0)
            cp_layout.addWidget(bar)
            self.prob_bars[cls_name] = bar

        right_panel.addWidget(self.card_probs)
        right_panel.addStretch()

        content_layout.addWidget(right_container)
        root_layout.addWidget(content, stretch=1)

    def _start_vision(self):
        self.worker = VisionWorker(self)
        self.worker.show_debug_overlay = False
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.error_occurred.connect(self._on_error)
        self.worker.start()

    def _toggle_overlay(self, checked: bool):
        if self.current_mode == "labo":
            self.worker.show_debug_overlay = checked

    def _switch_mode(self, mode: str):
        self.current_mode = mode
        self.countdown_timer.stop()

        is_labo = mode == "labo"
        is_duel = mode == "duel"

        self.btn_duel.setVisible(is_duel)
        self.lbl_score.setVisible(is_duel)
        self.card_probs.setVisible(is_labo)
        self.lbl_latency.setVisible(is_labo)
        self.chk_overlay.setVisible(is_labo)

        self.worker.show_debug_overlay = is_labo and self.chk_overlay.isChecked()

        if mode == "impossible":
            self.lbl_status.setText("Essaie de battre l'IA... si tu y arrives !")
        elif is_duel:
            self.lbl_ai_move.setText("---")
            self.lbl_status.setText("Clique sur « Lancer un round » pour jouer.")
        else:
            self.lbl_status.setText("Mode diagnostic : squelette, probabilités et latence.")

    def _start_duel_round(self):
        self.countdown_value = 3
        self.btn_duel.setEnabled(False)
        self.lbl_ai_move.setText("3...")
        self.lbl_status.setText("Prépare ton coup !")
        self.countdown_timer.start(800)

    def _on_countdown_tick(self):
        self.countdown_value -= 1
        if self.countdown_value > 0:
            self.lbl_ai_move.setText(f"{self.countdown_value}...")
        else:
            self.countdown_timer.stop()
            self.btn_duel.setEnabled(True)
            ai_move = random.choice(config.CLASS_NAMES)
            player_move = self.last_label
            self.lbl_ai_move.setText(MOVE_DISPLAY.get(ai_move, ai_move.upper()))

            if player_move not in config.CLASS_NAMES:
                self.lbl_status.setText("Main non reconnue au moment du SHOOT !")
            elif player_move == ai_move:
                self.lbl_status.setText("Égalité ! On remet ça ?")
            elif config.COUNTER_MOVES[player_move].lower() == ai_move:
                self.ai_score += 1
                self.lbl_status.setText("L'IA remporte ce round !")
            else:
                self.player_score += 1
                self.lbl_status.setText("Bien joué, tu gagnes ce round !")

            self.lbl_score.setText(f"Toi  {self.player_score}  —  {self.ai_score}  IA")

    def _on_frame_ready(self, res: FrameResult):
        self.last_label = res.label

        pixmap = QPixmap.fromImage(res.qimage).scaled(
            self.video_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.video_label.setPixmap(pixmap)

        display_player = MOVE_DISPLAY.get(res.label, res.label)
        if self.current_mode == "labo" and res.label != "none":
            self.lbl_player.setText(f"{display_player} ({res.confidence * 100:.0f}%)")
        else:
            self.lbl_player.setText(display_player)

        if self.current_mode == "labo":
            self.lbl_latency.setText(f"Inf: {res.inf_ms:.1f} ms | Total: {res.total_ms:.1f} ms")
            for name, val in res.probs.items():
                self.prob_bars[name].setValue(int(val))

        if self.current_mode in ("impossible", "labo"):
            move = config.COUNTER_MOVES.get(res.label, "---")
            self.lbl_ai_move.setText(MOVE_DISPLAY.get(move, move))

    def _on_error(self, message: str):
        QMessageBox.critical(self, "Erreur", message)

    def closeEvent(self, event):
        self.worker.stop()
        event.accept()