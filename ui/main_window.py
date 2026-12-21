import random

from PySide6.QtCore import QSize, Qt, QTimer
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
from core.markov_bot import MarkovBot
from core.sound_manager import SoundManager
from core.vision_worker import FrameResult, VisionWorker
from ui.bot_cam_widget import (
    BOT_ACCESSORIES,
    BOT_EYE_STYLES,
    BOT_THEMES,
    BotCamWidget,
    BotConfig,
)
from ui.icons import svg_icon

MOVE_DISPLAY = {
    "rock": "PIERRE",
    "paper": "FEUILLE",
    "scissors": "CISEAUX",
    "ROCK": "PIERRE",
    "PAPER": "FEUILLE",
    "SCISSORS": "CISEAUX",
    "none": "EN ATTENTE",
    "Incertain": "INCERTAIN",
    "---": "—",
}

SHIFUMI_STEPS = [
    (1, "SHI...", "Chi", "tick"),
    (2, "FU...", "Fou", "tick"),
    (3, "MI !", "Mi !", "shoot"),
]

MINUS_ONE_STEPS = [
    (1, "MINUS...", "Minus", "tick"),
    (2, "ONE !", "One !", "shoot"),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SHIFU-AI // Arena")
        self.setMinimumSize(1080, 680)

        self.current_mode = "duel"
        self.last_label = "none"
        self.last_hands: list[dict] = []
        self.shifumi_index = 0
        self.round_active = False
        self._round_id = 0
        self.player_score = 0
        self.ai_score = 0

        self.bot_config = BotConfig()
        self.markov_bot = MarkovBot()
        self.ai_strategy = "impossible"  # impossible | psychologue | random
        self._locked_bot_move: str | None = None
        self._locked_prediction: str | None = None
        self._locked_conf: float = 0.0
        self._locked_reason: str = ""

        # État spécifique au mode Minus One (2 mains)
        self._minus_phase = 1
        self._minus_player_moves: list[str] = []
        self._minus_bot_moves: list[str] = []
        self._minus_locked_bot_idx: int = 0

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
        if self.current_mode in ("duel", "minus_one") and not self.round_active:
            self._start_arena_round()

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # --- Barre latérale ---
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(252)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(18, 24, 18, 20)
        sb_layout.setSpacing(6)

        title = QLabel("SHIFU-AI")
        title.setObjectName("BrandMark")
        subtitle = QLabel("VISION SYSTEM // V2")
        subtitle.setObjectName("BrandSub")
        sb_layout.addWidget(title)
        sb_layout.addWidget(subtitle)

        divider = QFrame()
        divider.setObjectName("SidebarDivider")
        sb_layout.addWidget(divider)

        sec_play = QLabel("MODES DE JEU")
        sec_play.setObjectName("SidebarSection")
        sb_layout.addWidget(sec_play)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)

        play_modes = [
            ("duel", "Arène Shi-Fu-Mi", "arena"),
            ("minus_one", "Minus One (2 mains)", "minus_one"),
            ("atelier", "Atelier Unité", "atelier"),
        ]
        for key, text, icon_name in play_modes:
            sb_layout.addWidget(self._create_nav_button(key, text, icon_name))

        sec_sys = QLabel("DIAGNOSTIC")
        sec_sys.setObjectName("SidebarSection")
        sb_layout.addWidget(sec_sys)

        sys_modes = [
            ("impossible", "Flux Continu", "live"),
            ("labo", "Labo & Métriques", "labo"),
        ]
        for key, text, icon_name in sys_modes:
            sb_layout.addWidget(self._create_nav_button(key, text, icon_name))

        sb_layout.addStretch()

        self.chk_overlay = QCheckBox("Overlay squelette & box")
        self.chk_overlay.setChecked(True)
        self.chk_overlay.setVisible(False)
        self.chk_overlay.setCursor(Qt.PointingHandCursor)
        self.chk_overlay.toggled.connect(self._toggle_overlay)
        sb_layout.addWidget(self.chk_overlay)

        self.lbl_latency = QLabel("INF -- ms | TOT -- ms")
        self.lbl_latency.setObjectName("LatencyLabel")
        self.lbl_latency.setVisible(False)
        sb_layout.addWidget(self.lbl_latency)

        self.btn_sound_global = QPushButton("  Audio & Voix : ON")
        self.btn_sound_global.setObjectName("SoundFooterBtn")
        self.btn_sound_global.setIcon(svg_icon("volume_on", "#FF4D00", "#FF4D00", 16))
        self.btn_sound_global.setIconSize(QSize(16, 16))
        self.btn_sound_global.setCursor(Qt.PointingHandCursor)
        self.btn_sound_global.clicked.connect(self._toggle_sound)
        sb_layout.addWidget(self.btn_sound_global)

        root_layout.addWidget(sidebar)

        # 0 = Classique (Live/Labo), 1 = Arène (Shi-Fu-Mi + Minus One), 2 = Atelier
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_classic_page())
        self.pages.addWidget(self._build_shifumi_page())
        self.pages.addWidget(self._build_atelier_page())
        root_layout.addWidget(self.pages, stretch=1)

    def _create_nav_button(self, key: str, text: str, icon_name: str) -> QPushButton:
        btn = QPushButton(f"  {text}")
        btn.setCheckable(True)
        btn.setProperty("class", "ModeBtn")
        btn.setIcon(svg_icon(icon_name, "#71717A", "#FF4D00", 17))
        btn.setIconSize(QSize(17, 17))
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda checked, m=key: self._switch_mode(m))
        if key == self.current_mode:
            btn.setChecked(True)
        self.mode_group.addButton(btn)
        return btn

    def _build_classic_page(self) -> QWidget:
        page = QWidget()
        content_layout = QHBoxLayout(page)
        content_layout.setContentsMargins(24, 24, 24, 24)
        content_layout.setSpacing(20)

        self.video_label = QLabel("Initialisation de la caméra...")
        self.video_label.setObjectName("VideoLabel")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        content_layout.addWidget(self.video_label, stretch=1)

        right_container = QWidget()
        right_container.setFixedWidth(340)
        right_panel = QVBoxLayout(right_container)
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(16)

        card_game = QFrame()
        card_game.setObjectName("Card")
        cg_layout = QVBoxLayout(card_game)
        cg_layout.setSpacing(10)

        lbl_player_title = QLabel("GESTE DÉTECTÉ")
        lbl_player_title.setObjectName("CardTitle")
        self.lbl_player = QLabel("EN ATTENTE")
        self.lbl_player.setObjectName("PlayerLabel")

        lbl_ai_title = QLabel("RÉPONSE OPTIMALE")
        lbl_ai_title.setObjectName("CardTitle")
        self.lbl_ai_move = QLabel("—")
        self.lbl_ai_move.setObjectName("BigMove")
        self.lbl_ai_move.setAlignment(Qt.AlignCenter)
        self.lbl_ai_move.setFixedHeight(94)

        self.lbl_status = QLabel("Lecture continue et contre-mesure en temps réel.")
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

        lbl_probs_title = QLabel("PROBABILITÉS FUSIONNÉES")
        lbl_probs_title.setObjectName("CardTitle")
        cp_layout.addWidget(lbl_probs_title)

        self.prob_bars: dict[str, QProgressBar] = {}
        for cls_name in config.CLASS_NAMES:
            lbl = QLabel(MOVE_DISPLAY.get(cls_name, cls_name.upper()))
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
        layout.setSpacing(16)

        # Barre supérieure : Scores & Statut
        top_bar = QFrame()
        top_bar.setObjectName("ArenaTopBar")
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setSpacing(16)

        self.lbl_arena_player_score = QLabel("JOUEUR  0")
        self.lbl_arena_player_score.setObjectName("ArenaScorePlayer")

        vs_badge = QLabel("VS")
        vs_badge.setObjectName("VsBadge")
        vs_badge.setAlignment(Qt.AlignCenter)

        self.lbl_arena_bot_score = QLabel(f"0  {self.bot_config.name}")
        self.lbl_arena_bot_score.setObjectName("ArenaScoreBot")

        self.lbl_arena_banner = QLabel("Prêt pour le duel.")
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
        cams_layout.setSpacing(18)

        player_col = QVBoxLayout()
        player_col.setSpacing(8)
        self.lbl_player_cam_header = QLabel("CAM 01 // JOUEUR  —  EN ATTENTE")
        self.lbl_player_cam_header.setObjectName("CamHeader")
        self.arena_video_label = QLabel("Initialisation de la caméra...")
        self.arena_video_label.setObjectName("VideoLabel")
        self.arena_video_label.setAlignment(Qt.AlignCenter)
        self.arena_video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        player_col.addWidget(self.lbl_player_cam_header)
        player_col.addWidget(self.arena_video_label, stretch=1)

        bot_col = QVBoxLayout()
        bot_col.setSpacing(8)
        self.lbl_bot_cam_header = QLabel(f"CAM 02 // {self.bot_config.name}")
        self.lbl_bot_cam_header.setObjectName("CamHeader")
        self.bot_cam = BotCamWidget(self.bot_config)
        bot_col.addWidget(self.lbl_bot_cam_header)
        bot_col.addWidget(self.bot_cam, stretch=1)

        cams_layout.addLayout(player_col, stretch=1)
        cams_layout.addLayout(bot_col, stretch=1)
        layout.addLayout(cams_layout, stretch=1)

        # Bandeau télémétrie (Psychologue / Minus One)
        self.lbl_psych_info = QLabel("")
        self.lbl_psych_info.setObjectName("PsychInfoBar")
        self.lbl_psych_info.setVisible(False)
        layout.addWidget(self.lbl_psych_info)

        # Barre inférieure : Action + Sélecteur de stratégie
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.btn_shifumi = QPushButton("  LANCER LE ROUND  (ESPACE)")
        self.btn_shifumi.setObjectName("ActionBtn")
        self.btn_shifumi.setIcon(svg_icon("play", "#FAFAFA", "#FAFAFA", 16))
        self.btn_shifumi.setIconSize(QSize(16, 16))
        self.btn_shifumi.setCursor(Qt.PointingHandCursor)
        self.btn_shifumi.setFixedHeight(48)
        self.btn_shifumi.clicked.connect(self._start_arena_round)
        bottom_bar.addWidget(self.btn_shifumi, stretch=3)

        self.strategy_group = QButtonGroup(self)
        self.strategy_group.setExclusive(True)
        strategies = [
            ("impossible", "Impossible", "impossible"),
            ("psychologue", "Psychologue", "psychologue"),
            ("random", "Aléatoire", "random"),
        ]
        for key, label, icon_name in strategies:
            btn = QPushButton(f"  {label}")
            btn.setCheckable(True)
            btn.setProperty("class", "OptionChip")
            btn.setIcon(svg_icon(icon_name, "#71717A", "#FF4D00", 15))
            btn.setIconSize(QSize(15, 15))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(48)
            btn.setChecked(key == self.ai_strategy)
            btn.clicked.connect(lambda checked, s=key: self._set_ai_strategy(s))
            self.strategy_group.addButton(btn)
            bottom_bar.addWidget(btn)

        self.btn_reset_score = QPushButton("  Reset")
        self.btn_reset_score.setObjectName("ResetBtn")
        self.btn_reset_score.setIcon(svg_icon("reset", "#A1A1AA", "#FAFAFA", 15))
        self.btn_reset_score.setIconSize(QSize(15, 15))
        self.btn_reset_score.setCursor(Qt.PointingHandCursor)
        self.btn_reset_score.setFixedHeight(48)
        self.btn_reset_score.clicked.connect(self._reset_score)
        bottom_bar.addWidget(self.btn_reset_score)

        layout.addLayout(bottom_bar)
        return page

    def _build_atelier_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)

        preview_col = QVBoxLayout()
        preview_col.setSpacing(12)

        preview_header = QLabel("APERÇU MATÉRIEL // TEMPS RÉEL")
        preview_header.setObjectName("CamHeader")
        self.preview_bot_cam = BotCamWidget(self.bot_config)
        preview_col.addWidget(preview_header)
        preview_col.addWidget(self.preview_bot_cam, stretch=1)

        test_bar = QHBoxLayout()
        test_bar.setSpacing(8)
        emotions = [
            ("Veille", "idle", lambda: self.preview_bot_cam.set_idle()),
            ("Victoire", "win", lambda: self.preview_bot_cam.set_result("win", "rock", "VICTOIRE")),
            ("Défaite", "lose", lambda: self.preview_bot_cam.set_result("lose", "scissors", "DÉFAITE")),
            ("Égalité", "draw", lambda: self.preview_bot_cam.set_result("draw", "paper", "ÉGALITÉ")),
        ]
        for text, icon_name, action in emotions:
            btn = QPushButton(f"  {text}")
            btn.setObjectName("ResetBtn")
            btn.setIcon(svg_icon(icon_name, "#A1A1AA", "#FAFAFA", 14))
            btn.setIconSize(QSize(14, 14))
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, fn=action: self._preview_emotion(fn))
            test_bar.addWidget(btn)
        preview_col.addLayout(test_bar)

        layout.addLayout(preview_col, stretch=1)

        controls_container = QWidget()
        controls_container.setFixedWidth(400)
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(14)

        card_name = QFrame()
        card_name.setObjectName("Card")
        cn_layout = QVBoxLayout(card_name)
        cn_layout.setSpacing(8)
        lbl_name = QLabel("IDENTIFIANT UNITÉ")
        lbl_name.setObjectName("CardTitle")
        self.input_bot_name = QLineEdit(self.bot_config.name)
        self.input_bot_name.setObjectName("BotNameInput")
        self.input_bot_name.setMaxLength(12)
        self.input_bot_name.setPlaceholderText("EX: UNIT-01")
        self.input_bot_name.textChanged.connect(self._on_bot_name_changed)
        cn_layout.addWidget(lbl_name)
        cn_layout.addWidget(self.input_bot_name)
        controls_layout.addWidget(card_name)

        card_theme = QFrame()
        card_theme.setObjectName("Card")
        ct_layout = QVBoxLayout(card_theme)
        ct_layout.setSpacing(10)
        lbl_theme = QLabel("FINITION & ACCENT")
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

        card_acc = QFrame()
        card_acc.setObjectName("Card")
        ca_layout = QVBoxLayout(card_acc)
        ca_layout.setSpacing(10)
        lbl_acc = QLabel("MODULE SUPÉRIEUR")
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

        card_eyes = QFrame()
        card_eyes.setObjectName("Card")
        ce_layout = QVBoxLayout(card_eyes)
        ce_layout.setSpacing(10)
        lbl_eyes = QLabel("AFFICHAGE OLED")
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
        self.bot_config.name = text.strip() or "UNIT-01"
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
        self.lbl_bot_cam_header.setText(f"CAM 02 // {bot_name}")
        self._update_score_labels()

    # --- Vision & Contrôles ---
    def _start_vision(self):
        self.worker = VisionWorker(self)
        self.worker.show_debug_overlay = False
        self.worker.multi_hand_mode = False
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
            self.btn_sound_global.setText("  Audio & Voix : ON")
            self.btn_sound_global.setIcon(svg_icon("volume_on", "#FF4D00", "#FF4D00", 16))
        else:
            self.btn_sound_global.setText("  Audio & Voix : OFF")
            self.btn_sound_global.setIcon(svg_icon("volume_off", "#71717A", "#71717A", 16))

    def _refresh_info_bar(self):
        if self.current_mode == "minus_one":
            self.lbl_psych_info.setVisible(True)
            if self.ai_strategy == "impossible":
                self.lbl_psych_info.setText(
                    "MINUS ONE [IMPOSSIBLE] // Montrez 2 mains sur MI, puis retirez-en une sur MINUS ONE."
                )
            else:
                self.lbl_psych_info.setText(
                    "MINUS ONE [FAIR] // Montrez 2 mains sur MI, observez l'unité, puis retirez 1 main."
                )
        elif self.current_mode == "duel" and self.ai_strategy == "psychologue":
            self.lbl_psych_info.setVisible(True)
            self.lbl_psych_info.setText(
                f"MARKOV // Mémoire active : {self.markov_bot.rounds_seen} coup(s) analysé(s)"
            )
        else:
            self.lbl_psych_info.setVisible(False)

    def _set_ai_strategy(self, strategy: str):
        self.sound.play("toggle")
        self.ai_strategy = strategy
        self._refresh_info_bar()

    def _switch_mode(self, mode: str, play_sfx: bool = True):
        if play_sfx:
            self.sound.play("switch")

        self._round_id += 1
        self.current_mode = mode
        self.countdown_timer.stop()
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        is_labo = mode == "labo"
        is_minus = mode == "minus_one"

        if mode in ("duel", "minus_one"):
            self.pages.setCurrentIndex(1)
        elif mode == "atelier":
            self.pages.setCurrentIndex(2)
        else:
            self.pages.setCurrentIndex(0)

        self.card_probs.setVisible(is_labo)
        self.lbl_latency.setVisible(is_labo)
        self.chk_overlay.setVisible(is_labo)

        self.worker.show_debug_overlay = is_labo and self.chk_overlay.isChecked()
        self.worker.multi_hand_mode = is_minus

        if mode == "impossible":
            self.lbl_status.setText("Lecture continue et contre-mesure en temps réel.")
        elif mode == "duel":
            self.bot_cam.set_idle()
            self.btn_shifumi.setText("  LANCER SHI-FU-MI  (ESPACE)")
            self.lbl_arena_banner.setText("Prêt pour le duel.")
        elif is_minus:
            self.bot_cam.set_idle()
            self.btn_shifumi.setText("  LANCER MINUS ONE  (ESPACE)")
            self.lbl_arena_banner.setText("Présentez 2 mains sur MI, puis retirez-en une.")
        elif mode == "labo":
            self.lbl_status.setText("Diagnostic : squelette MediaPipe, probabilités fusionnées et latence.")

        self._refresh_info_bar()

    def _reset_score(self):
        self.sound.play("reset")
        self.player_score = 0
        self.ai_score = 0
        self.markov_bot.reset()
        self._update_score_labels()
        self.bot_cam.set_idle()
        self.lbl_arena_banner.setText("Scores et mémoire réinitialisés.")
        self._refresh_info_bar()

    def _update_score_labels(self):
        bot_name = self.bot_config.name.upper()
        self.lbl_arena_player_score.setText(f"JOUEUR  {self.player_score}")
        self.lbl_arena_bot_score.setText(f"{self.ai_score}  {bot_name}")

    # --- Boucle de jeu ---
    def _start_arena_round(self):
        self.sound.play("click")
        self._round_id += 1
        self.round_active = True
        self.btn_shifumi.setEnabled(False)
        self.shifumi_index = 0
        self._minus_phase = 1

        if self.current_mode == "duel" and self.ai_strategy == "psychologue":
            (
                self._locked_bot_move,
                self._locked_prediction,
                self._locked_conf,
                self._locked_reason,
            ) = self.markov_bot.predict_and_choose()
            self.lbl_psych_info.setText(
                f"VERROUILLÉ // Coup choisi AVANT MI (mémoire : {self.markov_bot.rounds_seen} coups)"
            )
        elif self.current_mode == "minus_one" and self.ai_strategy != "impossible":
            self._minus_bot_moves = random.sample(config.CLASS_NAMES, 2)
            self.lbl_psych_info.setText("VERROUILLÉ // Les 2 coups de l'unité sont fixés avant MI.")

        self._play_step(SHIFUMI_STEPS, 0)
        self.countdown_timer.start(750)

    def _play_step(self, steps, index: int):
        step_num, display_txt, spoken_txt, sfx_name = steps[index]
        self.bot_cam.set_countdown(step_num, display_txt)
        self.lbl_arena_banner.setText(display_txt)
        self.sound.play(sfx_name)
        self.sound.speak(spoken_txt)

    def _on_countdown_tick(self):
        self.shifumi_index += 1
        rid = self._round_id

        if self.current_mode == "duel":
            if self.shifumi_index < len(SHIFUMI_STEPS):
                self._play_step(SHIFUMI_STEPS, self.shifumi_index)
                if self.shifumi_index == len(SHIFUMI_STEPS) - 1:
                    self.countdown_timer.stop()
                    QTimer.singleShot(350, lambda: self._finish_duel_round(rid))
            return

        if self._minus_phase == 1:
            if self.shifumi_index < len(SHIFUMI_STEPS):
                self._play_step(SHIFUMI_STEPS, self.shifumi_index)
                if self.shifumi_index == len(SHIFUMI_STEPS) - 1:
                    self.countdown_timer.stop()
                    QTimer.singleShot(420, lambda: self._resolve_minus_phase1(rid))
        else:
            if self.shifumi_index < len(MINUS_ONE_STEPS):
                self._play_step(MINUS_ONE_STEPS, self.shifumi_index)
                if self.shifumi_index == len(MINUS_ONE_STEPS) - 1:
                    self.countdown_timer.stop()
                    QTimer.singleShot(500, lambda: self._resolve_minus_phase2(rid))

    def _finish_duel_round(self, rid: int):
        if rid != self._round_id or self.current_mode != "duel":
            return
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        player_move = self.last_label
        if player_move not in config.CLASS_NAMES:
            banner = "ERREUR // Main non détectée sur MI."
            self.lbl_arena_banner.setText(banner)
            self.bot_cam.set_result("error", "", banner)
            self.sound.play("error")
            return

        if self.ai_strategy == "impossible":
            ai_move = config.COUNTER_MOVES[player_move].lower()
        elif self.ai_strategy == "psychologue":
            ai_move = self._locked_bot_move or random.choice(config.CLASS_NAMES)
            self.markov_bot.record_round(player_move, ai_move)
            pred_txt = MOVE_DISPLAY.get(self._locked_prediction, "?")
            hit = "PRÉDICTION EXACTE" if self._locked_prediction == player_move else "AJUSTEMENT MODÈLE"
            self.lbl_psych_info.setText(
                f"MARKOV // Prédit : {pred_txt} ({self._locked_conf * 100:.0f}% • {self._locked_reason}) — {hit}"
            )
        else:
            ai_move = random.choice(config.CLASS_NAMES)

        bot_name = self.bot_config.name.upper()
        if player_move == ai_move:
            banner = "ÉGALITÉ"
            self.bot_cam.set_result("draw", ai_move, banner)
            self.sound.play("draw")
        elif config.COUNTER_MOVES[player_move].lower() == ai_move:
            self.ai_score += 1
            if self.ai_strategy == "impossible":
                banner = f"{bot_name} // CONTRE INSTANTANÉ"
            elif self.ai_strategy == "psychologue":
                banner = f"{bot_name} // PRÉDICTION VALIDÉE"
            else:
                banner = f"{bot_name} REMPORTE LE ROUND"
            self.bot_cam.set_result("win", ai_move, banner)
            self.sound.play("bot_win")
        else:
            self.player_score += 1
            banner = "JOUEUR REMPORTE LE ROUND"
            self.bot_cam.set_result("lose", ai_move, banner)
            self.sound.play("player_win")

        self.lbl_arena_banner.setText(banner)
        self._update_score_labels()

    # --- Minus One ---
    def _resolve_minus_phase1(self, rid: int):
        if rid != self._round_id or self.current_mode != "minus_one":
            return

        valid_moves = [h["label"] for h in self.last_hands if h["label"] in config.CLASS_NAMES]
        if len(valid_moves) < 2:
            self.round_active = False
            self.btn_shifumi.setEnabled(True)
            banner = "ERREUR // 2 mains requises sur MI."
            self.lbl_arena_banner.setText(banner)
            self.bot_cam.set_result("error", "", banner)
            self.sound.play("error")
            return

        self._minus_player_moves = valid_moves[:2]

        if self.ai_strategy == "impossible":
            m0 = config.COUNTER_MOVES[self._minus_player_moves[0]].lower()
            m1 = config.COUNTER_MOVES[self._minus_player_moves[1]].lower()
            if m0 == m1:
                others = [c for c in config.CLASS_NAMES if c != m0]
                m1 = random.choice(others)
            self._minus_bot_moves = [m0, m1]
            random.shuffle(self._minus_bot_moves)
        else:
            self._minus_locked_bot_idx = self._pick_fair_minus_choice(
                self._minus_bot_moves, self._minus_player_moves
            )

        p_txt = " + ".join(MOVE_DISPLAY[m] for m in self._minus_player_moves)
        self.lbl_arena_banner.setText("PHASE 2 // Retirez 1 main sur MINUS ONE.")
        self.lbl_psych_info.setText(f"MAINS DÉTECTÉES : {p_txt}  //  Préparez votre choix...")
        self.bot_cam.set_two_moves(self._minus_bot_moves, "CHOIX EN COURS")
        self.sound.play("customize")

        QTimer.singleShot(1400, lambda: self._start_minus_phase2(rid))

    @staticmethod
    def _pick_fair_minus_choice(bot_moves: list[str], player_moves: list[str]) -> int:
        scores = []
        for bm in bot_moves:
            s = 0
            for pm in player_moves:
                if config.COUNTER_MOVES[pm].lower() == bm:
                    s += 1
                elif config.COUNTER_MOVES[bm].lower() == pm:
                    s -= 1
            scores.append(s)
        if scores[0] > scores[1]:
            return 0
        if scores[1] > scores[0]:
            return 1
        return random.choice([0, 1])

    def _start_minus_phase2(self, rid: int):
        if rid != self._round_id or self.current_mode != "minus_one":
            return
        self._minus_phase = 2
        self.shifumi_index = 0
        self._play_step(MINUS_ONE_STEPS, 0)
        self.countdown_timer.start(650)

    def _resolve_minus_phase2(self, rid: int):
        if rid != self._round_id or self.current_mode != "minus_one":
            return
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        valid_moves = [h["label"] for h in self.last_hands if h["label"] in config.CLASS_NAMES]
        if len(valid_moves) == 0:
            banner = "ERREUR // Aucune main détectée sur MINUS ONE."
            self.lbl_arena_banner.setText(banner)
            self.bot_cam.set_result("error", "", banner)
            self.sound.play("error")
            return
        if len(valid_moves) >= 2:
            banner = "ERREUR // Retirez une de vos deux mains."
            self.lbl_arena_banner.setText(banner)
            self.bot_cam.set_result("error", "", banner)
            self.sound.play("error")
            return

        kept_player = valid_moves[0]
        cheated = kept_player not in self._minus_player_moves

        if self.ai_strategy == "impossible":
            winning_move = config.COUNTER_MOVES[kept_player].lower()
            if winning_move in self._minus_bot_moves:
                bot_idx = self._minus_bot_moves.index(winning_move)
            else:
                bot_idx = self._pick_fair_minus_choice(self._minus_bot_moves, [kept_player])
        else:
            bot_idx = self._minus_locked_bot_idx

        ai_move = self._minus_bot_moves[bot_idx]
        bot_name = self.bot_config.name.upper()

        if cheated:
            self.lbl_psych_info.setText(
                f"ANOMALIE // Changement de geste détecté ({MOVE_DISPLAY[kept_player]}) entre MI et MINUS ONE."
            )
        else:
            self.lbl_psych_info.setText(
                f"RÉSULTAT // JOUEUR : {MOVE_DISPLAY[kept_player]}  VS  {bot_name} : {MOVE_DISPLAY[ai_move]}"
            )

        if kept_player == ai_move:
            banner = "ÉGALITÉ"
            self.bot_cam.set_minus_result("draw", self._minus_bot_moves, bot_idx, banner)
            self.sound.play("draw")
        elif config.COUNTER_MOVES[kept_player].lower() == ai_move:
            self.ai_score += 1
            banner = f"{bot_name} REMPORTE LE MINUS ONE"
            self.bot_cam.set_minus_result("win", self._minus_bot_moves, bot_idx, banner)
            self.sound.play("bot_win")
        else:
            self.player_score += 1
            banner = "JOUEUR REMPORTE LE MINUS ONE"
            self.bot_cam.set_minus_result("lose", self._minus_bot_moves, bot_idx, banner)
            self.sound.play("player_win")

        self.lbl_arena_banner.setText(banner)
        self._update_score_labels()

    # --- Mise à jour vidéo ---
    def _on_frame_ready(self, res: FrameResult):
        self.last_label = res.label
        self.last_hands = res.hands
        display_player = MOVE_DISPLAY.get(res.label, res.label)

        if self.current_mode == "atelier":
            return

        if self.current_mode in ("duel", "minus_one"):
            pixmap = QPixmap.fromImage(res.qimage).scaled(
                self.arena_video_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.arena_video_label.setPixmap(pixmap)
            cut_hint = "  [HORS CADRE]" if res.cut else ""

            if self.current_mode == "minus_one":
                if not res.hands:
                    hands_txt = "0/2 MAINS"
                else:
                    parts = [MOVE_DISPLAY.get(h["label"], h["label"]) for h in res.hands]
                    hands_txt = f"{len(res.hands)}/2 MAINS : " + " + ".join(parts)
                self.lbl_player_cam_header.setText(f"CAM 01 // JOUEUR  —  {hands_txt}{cut_hint}")
            else:
                self.lbl_player_cam_header.setText(f"CAM 01 // JOUEUR  —  {display_player}{cut_hint}")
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
            self.lbl_latency.setText(f"INF {res.inf_ms:.1f} ms | TOT {res.total_ms:.1f} ms")
            for name, val in res.probs.items():
                self.prob_bars[name].setValue(int(val))

        move = config.COUNTER_MOVES.get(res.label, "---")
        self.lbl_ai_move.setText(MOVE_DISPLAY.get(move, move))

    def _on_error(self, message: str):
        QMessageBox.critical(self, "Erreur", message)

    def closeEvent(self, event):
        self.worker.stop()
        event.accept()