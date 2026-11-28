import random

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

import config
from core.sound_manager import SoundManager
from core.vision_worker import FrameResult, VisionWorker
from ui.bot_cam_widget import (
    BOT_ACCESSORIES,
    BOT_EYE_STYLES,
    BOT_THEMES,
    BotCamWidget,
    BotConfig,
)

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

SHIFUMI_STEPS = [
    (1, "SHI...", "Chi", "tick"),
    (2, "FU...", "Fou", "tick"),
    (3, "MI !", "Mi !", "shoot"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SHIFU-AI • Arena")
        self.setMinimumSize(1080, 680)

        self.current_mode = "duel"
        self.last_label = "none"
        self.shifumi_index = 0
        self.round_active = False
        self.player_score = 0
        self.ai_score = 0

        self.bot_config = BotConfig()
        self.sound = SoundManager(self)

        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self._on_countdown_tick)

        self._build_ui()
        self._setup_shortcuts()
        self._start_vision()
        self._switch_mode("duel", play_sfx=False)

    def _setup_shortcuts(self):
        QShortcut(QKeySequence("F11"), self, self._toggle_fullscreen)
        QShortcut(QKeySequence(Qt.Key_Space), self, self._on_space_pressed)

    def _toggle_fullscreen(self):
        self.sound.play("click")
        if self.isFullScreen():
            self.showMaximized()
        else:
            self.showFullScreen()

    def _on_space_pressed(self):
        if self.current_mode == "duel" and not self.round_active:
            self._start_shifumi_round()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Barre latérale ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(264)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(20, 26, 20, 22)
        sb_layout.setSpacing(10)

        title = QLabel("SHIFU-AI")
        title.setObjectName("AppTitle")
        subtitle = QLabel("NEURAL ARENA")
        subtitle.setObjectName("AppSubtitle")
        sb_layout.addWidget(title)
        sb_layout.addWidget(subtitle)

        divider = QFrame()
        divider.setObjectName("SidebarDivider")
        sb_layout.addWidget(divider)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)

        modes = [
            ("duel", "⚔️  Arène Shi-Fu-Mi"),
            ("atelier", "🎨  Atelier Bot"),
            ("impossible", "⚡  Mode Live (Continu)"),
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

        # Contrôles Debug (masqués hors Mode Labo)
        self.chk_overlay = QCheckBox("Afficher squelette & box")
        self.chk_overlay.setChecked(True)
        self.chk_overlay.setVisible(False)
        self.chk_overlay.setCursor(Qt.PointingHandCursor)
        self.chk_overlay.toggled.connect(self._toggle_overlay)
        sb_layout.addWidget(self.chk_overlay)

        self.lbl_latency = QLabel("Inf: -- ms | Total: -- ms")
        self.lbl_latency.setObjectName("LatencyLabel")
        self.lbl_latency.setVisible(False)
        sb_layout.addWidget(self.lbl_latency)

        # Contrôle Son global
        self.btn_sound_global = QPushButton("🔊  Sons & Voix : ON")
        self.btn_sound_global.setObjectName("SoundFooterBtn")
        self.btn_sound_global.setCursor(Qt.PointingHandCursor)
        self.btn_sound_global.clicked.connect(self._toggle_sound)
        sb_layout.addWidget(self.btn_sound_global)

        root_layout.addWidget(sidebar)

        # --- Pages principales ---
        # 0 = Classique (Live/Labo), 1 = Arène Shi-Fu-Mi, 2 = Atelier Bot
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_classic_page())
        self.pages.addWidget(self._build_shifumi_page())
        self.pages.addWidget(self._build_atelier_page())
        root_layout.addWidget(self.pages, stretch=1)

    def _build_classic_page(self) -> QWidget:
        page = QWidget()
        content_layout = QHBoxLayout(page)
        content_layout.setContentsMargins(24, 24, 24, 24)
        content_layout.setSpacing(24)

        self.video_label = QLabel("Initialisation de la webcam...")
        self.video_label.setObjectName("VideoLabel")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        content_layout.addWidget(self.video_label, stretch=1)

        right_container = QWidget()
        right_container.setFixedWidth(360)
        right_panel = QVBoxLayout(right_container)
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(20)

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

        self.lbl_status = QLabel("L'IA lit ta main en continu et contre instantanément.")
        self.lbl_status.setObjectName("StatusLabel")
        self.lbl_status.setWordWrap(True)

        cg_layout.addWidget(lbl_player_title)
        cg_layout.addWidget(self.lbl_player)
        cg_layout.addWidget(lbl_ai_title)
        cg_layout.addWidget(self.lbl_ai_move)
        cg_layout.addWidget(self.lbl_status)
        right_panel.addWidget(card_game)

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
        return page

    def _build_shifumi_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(18)

        # Barre supérieure : Scores & Bandeau résultat
        top_bar = QFrame()
        top_bar.setObjectName("ArenaTopBar")
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setSpacing(18)

        self.lbl_arena_player_score = QLabel("TOI  0")
        self.lbl_arena_player_score.setObjectName("ArenaScorePlayer")

        vs_badge = QLabel("VS")
        vs_badge.setObjectName("VsBadge")
        vs_badge.setAlignment(Qt.AlignCenter)

        self.lbl_arena_bot_score = QLabel(f"0  {self.bot_config.name}")
        self.lbl_arena_bot_score.setObjectName("ArenaScoreBot")

        self.lbl_arena_banner = QLabel("Essaie de battre le Bot au Shi-Fu-Mi !")
        self.lbl_arena_banner.setObjectName("ArenaResultBanner")
        self.lbl_arena_banner.setAlignment(Qt.AlignRight | Qt.AlignVCenter)

        tb_layout.addWidget(self.lbl_arena_player_score)
        tb_layout.addWidget(vs_badge)
        tb_layout.addWidget(self.lbl_arena_bot_score)
        tb_layout.addStretch()
        tb_layout.addWidget(self.lbl_arena_banner)
        layout.addWidget(top_bar)

        # Split-Screen : Caméra Joueur | Caméra Bot
        cams_layout = QHBoxLayout()
        cams_layout.setSpacing(20)

        player_col = QVBoxLayout()
        player_col.setSpacing(8)
        self.lbl_player_cam_header = QLabel("TA CAMÉRA  •  En attente...")
        self.lbl_player_cam_header.setObjectName("CamHeader")
        self.arena_video_label = QLabel("Initialisation de la webcam...")
        self.arena_video_label.setObjectName("VideoLabel")
        self.arena_video_label.setAlignment(Qt.AlignCenter)
        self.arena_video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        player_col.addWidget(self.lbl_player_cam_header)
        player_col.addWidget(self.arena_video_label, stretch=1)

        bot_col = QVBoxLayout()
        bot_col.setSpacing(8)
        self.lbl_bot_cam_header = QLabel(f"CAMÉRA DU BOT  •  {self.bot_config.name}")
        self.lbl_bot_cam_header.setObjectName("CamHeader")
        self.bot_cam = BotCamWidget(self.bot_config)
        bot_col.addWidget(self.lbl_bot_cam_header)
        bot_col.addWidget(self.bot_cam, stretch=1)

        cams_layout.addLayout(player_col, stretch=1)
        cams_layout.addLayout(bot_col, stretch=1)
        layout.addLayout(cams_layout, stretch=1)

        # Barre inférieure : Boutons d'action
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(14)

        self.btn_shifumi = QPushButton("✊  Lancer Shi-Fu-Mi !  (Espace)")
        self.btn_shifumi.setObjectName("ActionBtn")
        self.btn_shifumi.setCursor(Qt.PointingHandCursor)
        self.btn_shifumi.setFixedHeight(54)
        self.btn_shifumi.clicked.connect(self._start_shifumi_round)

        self.chk_impossible = QCheckBox("IA Impossible")
        self.chk_impossible.setChecked(True)
        self.chk_impossible.setCursor(Qt.PointingHandCursor)
        self.chk_impossible.toggled.connect(lambda: self.sound.play("toggle"))

        self.btn_reset_score = QPushButton("↺  Reset score")
        self.btn_reset_score.setObjectName("ResetBtn")
        self.btn_reset_score.setCursor(Qt.PointingHandCursor)
        self.btn_reset_score.setFixedHeight(54)
        self.btn_reset_score.clicked.connect(self._reset_score)

        bottom_bar.addWidget(self.btn_shifumi, stretch=3)
        bottom_bar.addWidget(self.chk_impossible)
        bottom_bar.addWidget(self.btn_reset_score)
        layout.addLayout(bottom_bar)

        return page

    def _build_atelier_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(24)

        # --- Colonne gauche : Aperçu en direct + Test d'émotions ---
        preview_col = QVBoxLayout()
        preview_col.setSpacing(14)

        preview_header = QLabel("APERÇU EN DIRECT")
        preview_header.setObjectName("CamHeader")
        self.preview_bot_cam = BotCamWidget(self.bot_config)
        preview_col.addWidget(preview_header)
        preview_col.addWidget(self.preview_bot_cam, stretch=1)

        # Boutons pour tester les expressions du bot
        test_bar = QHBoxLayout()
        test_bar.setSpacing(10)
        emotions = [
            ("😐 Neutre", lambda: self.preview_bot_cam.set_idle()),
            ("😈 Victoire", lambda: self.preview_bot_cam.set_result("win", "rock", "Victoire !")),
            ("😵 Défaite", lambda: self.preview_bot_cam.set_result("lose", "scissors", "Oh non...")),
            ("🤝 Égalité", lambda: self.preview_bot_cam.set_result("draw", "paper", "Égalité !")),
        ]
        for text, action in emotions:
            btn = QPushButton(text)
            btn.setObjectName("ResetBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, fn=action: self._preview_emotion(fn))
            test_bar.addWidget(btn)
        preview_col.addLayout(test_bar)

        layout.addLayout(preview_col, stretch=1)

        # --- Colonne droite : Panneau de personnalisation ---
        controls_container = QWidget()
        controls_container.setFixedWidth(420)
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(16)

        # Carte Nom du Bot
        card_name = QFrame()
        card_name.setObjectName("Card")
        cn_layout = QVBoxLayout(card_name)
        cn_layout.setSpacing(8)
        lbl_name = QLabel("NOM DU BOT")
        lbl_name.setObjectName("CardTitle")
        self.input_bot_name = QLineEdit(self.bot_config.name)
        self.input_bot_name.setObjectName("BotNameInput")
        self.input_bot_name.setMaxLength(12)
        self.input_bot_name.setPlaceholderText("Ex: APEX-01")
        self.input_bot_name.textChanged.connect(self._on_bot_name_changed)
        cn_layout.addWidget(lbl_name)
        cn_layout.addWidget(self.input_bot_name)
        controls_layout.addWidget(card_name)

        # Carte Couleur Néon
        card_theme = QFrame()
        card_theme.setObjectName("Card")
        ct_layout = QVBoxLayout(card_theme)
        ct_layout.setSpacing(10)
        lbl_theme = QLabel("COULEUR NÉON")
        lbl_theme.setObjectName("CardTitle")
        ct_layout.addWidget(lbl_theme)

        theme_grid = QGridLayout()
        theme_grid.setSpacing(8)
        self.theme_group = QButtonGroup(self)
        self.theme_group.setExclusive(True)
        for idx, (key, (label, _, _)) in enumerate(BOT_THEMES.items()):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "OptionChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setChecked(key == self.bot_config.theme)
            btn.clicked.connect(lambda checked, k=key: self._set_bot_theme(k))
            self.theme_group.addButton(btn)
            theme_grid.addWidget(btn, idx // 2, idx % 2)
        ct_layout.addLayout(theme_grid)
        controls_layout.addWidget(card_theme)

        # Carte Accessoire
        card_acc = QFrame()
        card_acc.setObjectName("Card")
        ca_layout = QVBoxLayout(card_acc)
        ca_layout.setSpacing(10)
        lbl_acc = QLabel("ACCESSOIRE")
        lbl_acc.setObjectName("CardTitle")
        ca_layout.addWidget(lbl_acc)

        acc_grid = QGridLayout()
        acc_grid.setSpacing(8)
        self.acc_group = QButtonGroup(self)
        self.acc_group.setExclusive(True)
        for idx, (key, label) in enumerate(BOT_ACCESSORIES):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "OptionChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setChecked(key == self.bot_config.accessory)
            btn.clicked.connect(lambda checked, k=key: self._set_bot_accessory(k))
            self.acc_group.addButton(btn)
            acc_grid.addWidget(btn, idx // 2, idx % 2)
        ca_layout.addLayout(acc_grid)
        controls_layout.addWidget(card_acc)

        # Carte Style des yeux
        card_eyes = QFrame()
        card_eyes.setObjectName("Card")
        ce_layout = QVBoxLayout(card_eyes)
        ce_layout.setSpacing(10)
        lbl_eyes = QLabel("STYLE DES YEUX")
        lbl_eyes.setObjectName("CardTitle")
        ce_layout.addWidget(lbl_eyes)

        eyes_grid = QGridLayout()
        eyes_grid.setSpacing(8)
        self.eyes_group = QButtonGroup(self)
        self.eyes_group.setExclusive(True)
        for idx, (key, label) in enumerate(BOT_EYE_STYLES):
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "OptionChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setChecked(key == self.bot_config.eye_style)
            btn.clicked.connect(lambda checked, k=key: self._set_bot_eyes(k))
            self.eyes_group.addButton(btn)
            eyes_grid.addWidget(btn, idx // 2, idx % 2)
        ce_layout.addLayout(eyes_grid)
        controls_layout.addWidget(card_eyes)

        controls_layout.addStretch()
        layout.addWidget(controls_container)
        return page

    # --- Personnalisation du Bot ---
    def _preview_emotion(self, fn):
        self.sound.play("click")
        fn()

    def _on_bot_name_changed(self, text: str):
        self.bot_config.name = text.strip() or "APEX-01"
        self._sync_bot_config(play_sfx=False)

    def _set_bot_theme(self, theme_key: str):
        self.bot_config.theme = theme_key
        self._sync_bot_config()

    def _set_bot_accessory(self, acc_key: str):
        self.bot_config.accessory = acc_key
        self._sync_bot_config()

    def _set_bot_eyes(self, eye_key: str):
        self.bot_config.eye_style = eye_key
        self._sync_bot_config()

    def _sync_bot_config(self, play_sfx: bool = True):
        if play_sfx:
            self.sound.play("customize")
        self.bot_cam.apply_config(self.bot_config)
        self.preview_bot_cam.apply_config(self.bot_config)
        bot_name = self.bot_config.name.upper()
        self.lbl_bot_cam_header.setText(f"CAMÉRA DU BOT  •  {bot_name}")
        self._update_score_labels()

    # --- Vision & Contrôles ---
    def _start_vision(self):
        self.worker = VisionWorker(self)
        self.worker.show_debug_overlay = False
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.error_occurred.connect(self._on_error)
        self.worker.start()

    def _toggle_overlay(self, checked: bool):
        self.sound.play("toggle")
        if self.current_mode == "labo":
            self.worker.show_debug_overlay = checked

    def _toggle_sound(self):
        self.sound.enabled = not self.sound.enabled
        if self.sound.enabled:
            self.sound.play("toggle")
            self.btn_sound_global.setText("🔊  Sons & Voix : ON")
        else:
            self.btn_sound_global.setText("🔇  Sons & Voix : OFF")

    def _switch_mode(self, mode: str, play_sfx: bool = True):
        if play_sfx:
            self.sound.play("switch")

        self.current_mode = mode
        self.countdown_timer.stop()
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        is_labo = mode == "labo"
        if mode == "duel":
            self.pages.setCurrentIndex(1)
        elif mode == "atelier":
            self.pages.setCurrentIndex(2)
        else:
            self.pages.setCurrentIndex(0)

        self.card_probs.setVisible(is_labo)
        self.lbl_latency.setVisible(is_labo)
        self.chk_overlay.setVisible(is_labo)

        self.worker.show_debug_overlay = is_labo and self.chk_overlay.isChecked()

        if mode == "impossible":
            self.lbl_status.setText("L'IA lit ta main en continu et contre instantanément.")
        elif mode == "duel":
            self.bot_cam.set_idle()
            self.lbl_arena_banner.setText("Essaie de battre le Bot au Shi-Fu-Mi !")
        elif mode == "labo":
            self.lbl_status.setText("Mode diagnostic : squelette, probabilités et latence.")

    def _reset_score(self):
        self.sound.play("reset")
        self.player_score = 0
        self.ai_score = 0
        self._update_score_labels()
        self.bot_cam.set_idle()
        self.lbl_arena_banner.setText("Score remis à zéro !")

    def _update_score_labels(self):
        bot_name = self.bot_config.name.upper()
        self.lbl_arena_player_score.setText(f"TOI  {self.player_score}")
        self.lbl_arena_bot_score.setText(f"{self.ai_score}  {bot_name}")

    # --- Boucle de jeu Shi-Fu-Mi ---
    def _start_shifumi_round(self):
        self.sound.play("click")
        self.round_active = True
        self.btn_shifumi.setEnabled(False)
        self.shifumi_index = 0

        self._play_shifumi_step(0)
        self.countdown_timer.start(750)

    def _play_shifumi_step(self, index: int):
        step_num, display_txt, spoken_txt, sfx_name = SHIFUMI_STEPS[index]
        self.bot_cam.set_countdown(step_num, display_txt)
        self.lbl_arena_banner.setText(display_txt)
        self.sound.play(sfx_name)
        self.sound.speak(spoken_txt)

    def _on_countdown_tick(self):
        self.shifumi_index += 1
        if self.shifumi_index < len(SHIFUMI_STEPS):
            self._play_shifumi_step(self.shifumi_index)
            if self.shifumi_index == len(SHIFUMI_STEPS) - 1:
                self.countdown_timer.stop()
                QTimer.singleShot(350, self._finish_shifumi_round)
        else:
            self.countdown_timer.stop()
            self._finish_shifumi_round()

    def _finish_shifumi_round(self):
        if self.current_mode != "duel":
            return
        self.round_active = False
        self.btn_shifumi.setEnabled(True)
        self._resolve_shifumi_round()

    def _resolve_shifumi_round(self):
        player_move = self.last_label

        if player_move not in config.CLASS_NAMES:
            banner = "⚠️ Main non reconnue au moment du MI !"
            self.lbl_arena_banner.setText(banner)
            self.bot_cam.set_result("error", "", banner)
            self.sound.play("error")
            return

        if self.chk_impossible.isChecked():
            ai_move = config.COUNTER_MOVES[player_move].lower()
        else:
            ai_move = random.choice(config.CLASS_NAMES)

        bot_name = self.bot_config.name.upper()
        if player_move == ai_move:
            banner = "🤝 ÉGALITÉ !"
            self.bot_cam.set_result("draw", ai_move, banner)
            self.sound.play("draw")
        elif config.COUNTER_MOVES[player_move].lower() == ai_move:
            self.ai_score += 1
            banner = f"😈 {bot_name} T'A CONTRÉ !" if self.chk_impossible.isChecked() else f"🤖 {bot_name} GAGNE !"
            self.bot_cam.set_result("win", ai_move, banner)
            self.sound.play("bot_win")
        else:
            self.player_score += 1
            banner = "🎉 TU GAGNES CE ROUND !"
            self.bot_cam.set_result("lose", ai_move, banner)
            self.sound.play("player_win")

        self.lbl_arena_banner.setText(banner)
        self._update_score_labels()

    # --- Mise à jour vidéo ---
    def _on_frame_ready(self, res: FrameResult):
        self.last_label = res.label
        display_player = MOVE_DISPLAY.get(res.label, res.label)

        if self.current_mode == "atelier":
            return

        if self.current_mode == "duel":
            pixmap = QPixmap.fromImage(res.qimage).scaled(
                self.arena_video_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.arena_video_label.setPixmap(pixmap)
            cut_hint = "  •  ⚠️ Main trop près du bord" if res.cut else ""
            self.lbl_player_cam_header.setText(f"TA CAMÉRA  •  {display_player}{cut_hint}")
            return

        pixmap = QPixmap.fromImage(res.qimage).scaled(
            self.video_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.video_label.setPixmap(pixmap)

        if self.current_mode == "labo" and res.label != "none":
            self.lbl_player.setText(f"{display_player} ({res.confidence * 100:.0f}%)")
        else:
            self.lbl_player.setText(display_player)

        if self.current_mode == "labo":
            self.lbl_latency.setText(f"Inf: {res.inf_ms:.1f} ms | Total: {res.total_ms:.1f} ms")
            for name, val in res.probs.items():
                self.prob_bars[name].setValue(int(val))

        move = config.COUNTER_MOVES.get(res.label, "---")
        self.lbl_ai_move.setText(MOVE_DISPLAY.get(move, move))

    def _on_error(self, message: str):
        QMessageBox.critical(self, "Erreur", message)

    def closeEvent(self, event):
        self.worker.stop()
        event.accept()