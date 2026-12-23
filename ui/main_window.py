import random

from PySide6.QtCore import QSize, Qt, QTimer, Signal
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
    "rock": "Rock",
    "paper": "Paper",
    "scissors": "Scissors",
    "ROCK": "ROCK",
    "PAPER": "PAPER",
    "SCISSORS": "SCISSORS",
    "none": "Waiting",
    "Incertain": "Uncertain",
    "Uncertain": "Uncertain",
    "---": "—",
}

# (step, displayed text, sfx key, delay ms)
RPS_STEPS = [
    (1, "Rock...", "tick", 480),
    (2, "Paper...", "tick", 480),
    (3, "Scissors...", "tick", 460),
    (4, "Shoot!", "shoot", 320),
]

MINUS_ONE_STEPS = [
    (1, "Minus...", "tick", 540),
    (2, "One!", "shoot", 450),
]


class MainWindow(QMainWindow):
    ready = Signal()

    def __init__(self):
        super().__init__()
        self.setWindowTitle("SHIFU-AI")
        self.setMinimumSize(1020, 640)

        self._emitted_ready = False
        self.current_mode = "duel"
        self.last_label = "none"
        self.last_hands: list[dict] = []
        self.round_active = False
        self._round_id = 0
        self.player_score = 0
        self.ai_score = 0

        self.bot_config = BotConfig()
        self.markov_bot = MarkovBot()
        self.ai_strategy = "impossible"
        self._locked_bot_move: str | None = None
        self._locked_prediction: str | None = None
        self._locked_conf: float = 0.0

        self._minus_player_moves: list[str] = []
        self._minus_bot_moves: list[str] = []
        self._minus_locked_bot_idx: int = 0

        self.sound = SoundManager(self)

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

        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(200)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 22, 14, 18)
        sb_layout.setSpacing(6)

        title = QLabel("SHIFU-AI")
        title.setObjectName("BrandMark")
        sb_layout.addWidget(title)

        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)

        modes = [
            ("duel", "Arena", "arena"),
            ("minus_one", "Minus One", "minus_one"),
            ("atelier", "Bot Studio", "atelier"),
            ("impossible", "Live", "live"),
            ("labo", "Lab", "labo"),
        ]
        for key, text, icon_name in modes:
            sb_layout.addWidget(self._create_nav_button(key, text, icon_name))

        sb_layout.addStretch()

        self.chk_overlay = QCheckBox("Skeleton & box")
        self.chk_overlay.setChecked(True)
        self.chk_overlay.setVisible(False)
        self.chk_overlay.setCursor(Qt.PointingHandCursor)
        self.chk_overlay.toggled.connect(self._toggle_overlay)
        sb_layout.addWidget(self.chk_overlay)

        self.lbl_latency = QLabel("Inf -- ms | Tot -- ms")
        self.lbl_latency.setObjectName("LatencyLabel")
        self.lbl_latency.setVisible(False)
        sb_layout.addWidget(self.lbl_latency)

        self.btn_sound_global = QPushButton("  Sound: ON")
        self.btn_sound_global.setObjectName("SoundFooterBtn")
        self.btn_sound_global.setIcon(svg_icon("volume_on", "#FF4D00", "#FF4D00", 15))
        self.btn_sound_global.setIconSize(QSize(15, 15))
        self.btn_sound_global.setCursor(Qt.PointingHandCursor)
        self.btn_sound_global.clicked.connect(self._toggle_sound)
        sb_layout.addWidget(self.btn_sound_global)

        root_layout.addWidget(sidebar)

        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_classic_page())
        self.pages.addWidget(self._build_arena_page())
        self.pages.addWidget(self._build_studio_page())
        root_layout.addWidget(self.pages, stretch=1)

    def _create_nav_button(self, key: str, text: str, icon_name: str) -> QPushButton:
        btn = QPushButton(f"  {text}")
        btn.setCheckable(True)
        btn.setProperty("class", "ModeBtn")
        btn.setIcon(svg_icon(icon_name, "#71717A", "#FF4D00", 16))
        btn.setIconSize(QSize(16, 16))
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

        self.video_label = QLabel("Initializing camera...")
        self.video_label.setObjectName("VideoLabel")
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        content_layout.addWidget(self.video_label, stretch=1)

        right_container = QWidget()
        right_container.setFixedWidth(300)
        right_panel = QVBoxLayout(right_container)
        right_panel.setContentsMargins(0, 0, 0, 0)
        right_panel.setSpacing(16)

        card_game = QFrame()
        card_game.setObjectName("Card")
        cg_layout = QVBoxLayout(card_game)
        cg_layout.setSpacing(10)

        lbl_player_title = QLabel("YOUR MOVE")
        lbl_player_title.setObjectName("CardTitle")
        self.lbl_player = QLabel("Waiting")
        self.lbl_player.setObjectName("PlayerLabel")

        lbl_ai_title = QLabel("AI COUNTER")
        lbl_ai_title.setObjectName("CardTitle")
        self.lbl_ai_move = QLabel("—")
        self.lbl_ai_move.setObjectName("BigMove")
        self.lbl_ai_move.setAlignment(Qt.AlignCenter)
        self.lbl_ai_move.setFixedHeight(88)

        cg_layout.addWidget(lbl_player_title)
        cg_layout.addWidget(self.lbl_player)
        cg_layout.addWidget(lbl_ai_title)
        cg_layout.addWidget(self.lbl_ai_move)
        right_panel.addWidget(card_game)

        self.card_probs = QFrame()
        self.card_probs.setObjectName("Card")
        self.card_probs.setVisible(False)
        cp_layout = QVBoxLayout(self.card_probs)
        cp_layout.setSpacing(6)

        lbl_probs_title = QLabel("CONFIDENCE")
        lbl_probs_title.setObjectName("CardTitle")
        cp_layout.addWidget(lbl_probs_title)

        self.prob_bars: dict[str, QProgressBar] = {}
        for cls_name in config.CLASS_NAMES:
            lbl = QLabel(MOVE_DISPLAY.get(cls_name, cls_name))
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

    def _build_arena_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        header_layout = QVBoxLayout()
        header_layout.setSpacing(4)

        self.lbl_arena_score = QLabel(f"YOU  0  —  0  {self.bot_config.name}")
        self.lbl_arena_score.setObjectName("ArenaScore")
        self.lbl_arena_score.setAlignment(Qt.AlignCenter)

        self.lbl_arena_banner = QLabel("Press Space to play")
        self.lbl_arena_banner.setObjectName("ArenaResultBanner")
        self.lbl_arena_banner.setAlignment(Qt.AlignCenter)

        header_layout.addWidget(self.lbl_arena_score)
        header_layout.addWidget(self.lbl_arena_banner)
        layout.addLayout(header_layout)

        cams_layout = QHBoxLayout()
        cams_layout.setSpacing(18)

        self.arena_video_label = QLabel("Initializing camera...")
        self.arena_video_label.setObjectName("VideoLabel")
        self.arena_video_label.setAlignment(Qt.AlignCenter)
        self.arena_video_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

        self.bot_cam = BotCamWidget(self.bot_config)

        cams_layout.addWidget(self.arena_video_label, stretch=1)
        cams_layout.addWidget(self.bot_cam, stretch=1)
        layout.addLayout(cams_layout, stretch=1)

        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(12)

        self.btn_shifumi = QPushButton("  Play  (Space)")
        self.btn_shifumi.setObjectName("ActionBtn")
        self.btn_shifumi.setIcon(svg_icon("play", "#FAFAFA", "#FAFAFA", 15))
        self.btn_shifumi.setIconSize(QSize(15, 15))
        self.btn_shifumi.setCursor(Qt.PointingHandCursor)
        self.btn_shifumi.setFixedHeight(46)
        self.btn_shifumi.clicked.connect(self._start_arena_round)
        bottom_bar.addWidget(self.btn_shifumi, stretch=2)

        strat_frame = QFrame()
        strat_frame.setObjectName("StrategyGroupFrame")
        strat_layout = QHBoxLayout(strat_frame)
        strat_layout.setContentsMargins(4, 4, 4, 4)
        strat_layout.setSpacing(4)

        self.strategy_group = QButtonGroup(self)
        self.strategy_group.setExclusive(True)
        for key, label in [("impossible", "Impossible"), ("psychologue", "Psychologist"), ("random", "Random")]:
            btn = QPushButton(label)
            btn.setCheckable(True)
            btn.setProperty("class", "OptionChip")
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(36)
            btn.setChecked(key == self.ai_strategy)
            btn.clicked.connect(lambda checked, s=key: self._set_ai_strategy(s))
            self.strategy_group.addButton(btn)
            strat_layout.addWidget(btn)

        bottom_bar.addWidget(strat_frame)

        self.btn_reset_score = QPushButton()
        self.btn_reset_score.setObjectName("ResetBtn")
        self.btn_reset_score.setToolTip("Reset score")
        self.btn_reset_score.setIcon(svg_icon("reset", "#A1A1AA", "#FAFAFA", 16))
        self.btn_reset_score.setIconSize(QSize(16, 16))
        self.btn_reset_score.setCursor(Qt.PointingHandCursor)
        self.btn_reset_score.setFixedSize(46, 46)
        self.btn_reset_score.clicked.connect(self._reset_score)
        bottom_bar.addWidget(self.btn_reset_score)

        layout.addLayout(bottom_bar)
        return page

    def _build_studio_page(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(20)

        preview_col = QVBoxLayout()
        preview_col.setSpacing(12)
        self.preview_bot_cam = BotCamWidget(self.bot_config)
        preview_col.addWidget(self.preview_bot_cam, stretch=1)

        test_bar = QHBoxLayout()
        test_bar.setSpacing(8)
        emotions = [
            ("Idle", lambda: self.preview_bot_cam.set_idle()),
            ("Win", lambda: self.preview_bot_cam.set_result("win", "rock")),
            ("Loss", lambda: self.preview_bot_cam.set_result("lose", "scissors")),
            ("Draw", lambda: self.preview_bot_cam.set_result("draw", "paper")),
        ]
        for text, action in emotions:
            btn = QPushButton(text)
            btn.setObjectName("ResetBtn")
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda checked, fn=action: self._preview_emotion(fn))
            test_bar.addWidget(btn)
        preview_col.addLayout(test_bar)
        layout.addLayout(preview_col, stretch=1)

        controls_container = QWidget()
        controls_container.setFixedWidth(340)
        controls_layout = QVBoxLayout(controls_container)
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(14)

        card_name = QFrame()
        card_name.setObjectName("Card")
        cn_layout = QVBoxLayout(card_name)
        cn_layout.setSpacing(8)
        lbl_name = QLabel("NAME")
        lbl_name.setObjectName("CardTitle")
        self.input_bot_name = QLineEdit(self.bot_config.name)
        self.input_bot_name.setObjectName("BotNameInput")
        self.input_bot_name.setMaxLength(12)
        self.input_bot_name.textChanged.connect(self._on_bot_name_changed)
        cn_layout.addWidget(lbl_name)
        cn_layout.addWidget(self.input_bot_name)
        controls_layout.addWidget(card_name)

        card_theme = QFrame()
        card_theme.setObjectName("Card")
        ct_layout = QVBoxLayout(card_theme)
        ct_layout.setSpacing(8)
        lbl_theme = QLabel("COLOR")
        lbl_theme.setObjectName("CardTitle")
        ct_layout.addWidget(lbl_theme)
        theme_grid = QGridLayout()
        theme_grid.setSpacing(6)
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
        ca_layout.setSpacing(8)
        lbl_acc = QLabel("MODULE")
        lbl_acc.setObjectName("CardTitle")
        ca_layout.addWidget(lbl_acc)
        acc_grid = QGridLayout()
        acc_grid.setSpacing(6)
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
        ce_layout.setSpacing(8)
        lbl_eyes = QLabel("DISPLAY")
        lbl_eyes.setObjectName("CardTitle")
        ce_layout.addWidget(lbl_eyes)
        eyes_grid = QGridLayout()
        eyes_grid.setSpacing(6)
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

    # --- Bot Customization ---
    def _preview_emotion(self, fn):
        self.sound.play("click")
        fn()

    def _on_bot_name_changed(self, text: str):
        self.bot_config.name = text.strip() or "BOT"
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
        self._update_score_labels()

    # --- Vision & Navigation ---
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
            self.btn_sound_global.setText("  Sound: ON")
            self.btn_sound_global.setIcon(svg_icon("volume_on", "#FF4D00", "#FF4D00", 15))
        else:
            self.btn_sound_global.setText("  Sound: OFF")
            self.btn_sound_global.setIcon(svg_icon("volume_off", "#71717A", "#71717A", 15))

    def _set_ai_strategy(self, strategy: str):
        self.sound.play("toggle")
        self.ai_strategy = strategy
        if strategy == "psychologue":
            self.lbl_arena_banner.setText("Bot learns your patterns and plays fair")
        elif strategy == "impossible":
            self.lbl_arena_banner.setText("Impossible mode")
        else:
            self.lbl_arena_banner.setText("Random mode")

    def _switch_mode(self, mode: str, play_sfx: bool = True):
        if play_sfx:
            self.sound.play("switch")

        self._round_id += 1
        self.current_mode = mode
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
        self.worker.set_detection_active(True)

        if mode == "duel":
            self.bot_cam.set_idle()
            self.btn_shifumi.setText("  Play  (Space)")
            self.lbl_arena_banner.setText("Press Space to play")
        elif is_minus:
            self.bot_cam.set_idle()
            self.btn_shifumi.setText("  Play Minus One  (Space)")
            self.lbl_arena_banner.setText("Show 2 hands on Shoot!, then withdraw one")

    def _reset_score(self):
        self.sound.play("reset")
        self._round_id += 1
        self.round_active = False
        self.btn_shifumi.setEnabled(True)
        self.worker.set_detection_active(True)
        self.player_score = 0
        self.ai_score = 0
        self.markov_bot.reset()
        self._update_score_labels()
        self.bot_cam.set_idle()
        self.lbl_arena_banner.setText("Score reset")

    def _update_score_labels(self):
        bot_name = self.bot_config.name.upper()
        self.lbl_arena_score.setText(f"YOU  {self.player_score}  —  {self.ai_score}  {bot_name}")

    # --- Game Loop ---
    def _enable_detection_if_round(self, rid: int):
        if rid == self._round_id:
            self.worker.set_detection_active(True)

    def _start_arena_round(self):
        self.sound.play("click")
        self._round_id += 1
        rid = self._round_id
        self.round_active = True
        self.btn_shifumi.setEnabled(False)

        if self.current_mode == "duel" and self.ai_strategy == "psychologue":
            self._locked_bot_move, self._locked_prediction, self._locked_conf, _ = (
                self.markov_bot.predict_and_choose()
            )
        elif self.current_mode == "minus_one" and self.ai_strategy != "impossible":
            self._minus_bot_moves = random.sample(config.CLASS_NAMES, 2)

        # Pause AI and dim camera during countdown to prevent fist inertia
        self.worker.set_detection_active(False)

        on_done = (
            (lambda: self._finish_duel_round(rid))
            if self.current_mode == "duel"
            else (lambda: self._resolve_minus_phase1(rid))
        )
        self._run_sequence(rid, RPS_STEPS, 0, on_done)

    def _run_sequence(self, rid: int, steps, index: int, on_done):
        if rid != self._round_id:
            return
        step_num, display_txt, sfx_name, delay_ms = steps[index]
        self.bot_cam.set_countdown(step_num, display_txt)
        self.lbl_arena_banner.setText(display_txt)
        self.sound.play(sfx_name)

        # Wake camera and flush smoothing buffer 120 ms before "Shoot!" / "One!"
        if index == len(steps) - 2:
            wake_delay = max(0, delay_ms - 120)
            QTimer.singleShot(wake_delay, lambda: self._enable_detection_if_round(rid))

        if index + 1 < len(steps):
            QTimer.singleShot(delay_ms, lambda: self._run_sequence(rid, steps, index + 1, on_done))
        else:
            QTimer.singleShot(delay_ms, on_done)

    def _finish_duel_round(self, rid: int):
        if rid != self._round_id or self.current_mode != "duel":
            return
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        player_move = self.last_label
        if player_move not in config.CLASS_NAMES:
            self.lbl_arena_banner.setText("No hand detected, try again")
            self.bot_cam.set_result("error", "")
            self.sound.play("error")
            return

        if self.ai_strategy == "impossible":
            ai_move = config.COUNTER_MOVES[player_move].lower()
        elif self.ai_strategy == "psychologue":
            ai_move = self._locked_bot_move or random.choice(config.CLASS_NAMES)
            self.markov_bot.record_round(player_move, ai_move)
        else:
            ai_move = random.choice(config.CLASS_NAMES)

        bot_name = self.bot_config.name
        if player_move == ai_move:
            banner = "Draw!"
            self.bot_cam.set_result("draw", ai_move)
            self.sound.play("draw")
        elif config.COUNTER_MOVES[player_move].lower() == ai_move:
            self.ai_score += 1
            if self.ai_strategy == "psychologue":
                banner = f"{bot_name} read you ({self._locked_conf * 100:.0f}%)"
            else:
                banner = f"{bot_name} wins this round"
            self.bot_cam.set_result("win", ai_move)
            self.sound.play("bot_win")
        else:
            self.player_score += 1
            banner = "You win this round!"
            self.bot_cam.set_result("lose", ai_move)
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
            self.lbl_arena_banner.setText("Show both hands clearly on Shoot!")
            self.bot_cam.set_result("error", "")
            self.sound.play("error")
            return

        self._minus_player_moves = valid_moves[:2]

        if self.ai_strategy == "impossible":
            m0 = config.COUNTER_MOVES[self._minus_player_moves[0]].lower()
            m1 = config.COUNTER_MOVES[self._minus_player_moves[1]].lower()
            if m0 == m1:
                m1 = random.choice([c for c in config.CLASS_NAMES if c != m0])
            self._minus_bot_moves = [m0, m1]
            random.shuffle(self._minus_bot_moves)
        else:
            self._minus_locked_bot_idx = self._pick_fair_minus_choice(
                self._minus_bot_moves, self._minus_player_moves
            )

        self.lbl_arena_banner.setText("Get ready to withdraw one hand...")
        self.bot_cam.set_two_moves(self._minus_bot_moves)
        self.sound.play("customize")

        def _start_phase2():
            if rid != self._round_id:
                return
            self.worker.set_detection_active(False)
            self._run_sequence(rid, MINUS_ONE_STEPS, 0, lambda: self._resolve_minus_phase2(rid))

        QTimer.singleShot(1250, _start_phase2)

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

    def _resolve_minus_phase2(self, rid: int):
        if rid != self._round_id or self.current_mode != "minus_one":
            return
        self.round_active = False
        self.btn_shifumi.setEnabled(True)

        valid_moves = [h["label"] for h in self.last_hands if h["label"] in config.CLASS_NAMES]
        if len(valid_moves) != 1:
            msg = "No hand detected" if not valid_moves else "Withdraw one of your two hands"
            self.lbl_arena_banner.setText(msg)
            self.bot_cam.set_result("error", "")
            self.sound.play("error")
            return

        kept_player = valid_moves[0]
        if self.ai_strategy == "impossible":
            winning_move = config.COUNTER_MOVES[kept_player].lower()
            if winning_move in self._minus_bot_moves:
                bot_idx = self._minus_bot_moves.index(winning_move)
            else:
                bot_idx = self._pick_fair_minus_choice(self._minus_bot_moves, [kept_player])
        else:
            bot_idx = self._minus_locked_bot_idx

        ai_move = self._minus_bot_moves[bot_idx]
        bot_name = self.bot_config.name

        if kept_player == ai_move:
            banner = "Draw!"
            self.bot_cam.set_minus_result("draw", self._minus_bot_moves, bot_idx)
            self.sound.play("draw")
        elif config.COUNTER_MOVES[kept_player].lower() == ai_move:
            self.ai_score += 1
            banner = f"{bot_name} wins!"
            self.bot_cam.set_minus_result("win", self._minus_bot_moves, bot_idx)
            self.sound.play("bot_win")
        else:
            self.player_score += 1
            banner = "You win!"
            self.bot_cam.set_minus_result("lose", self._minus_bot_moves, bot_idx)
            self.sound.play("player_win")

        self.lbl_arena_banner.setText(banner)
        self._update_score_labels()

    # --- Video Update ---
    def _on_frame_ready(self, res: FrameResult):
        if not self._emitted_ready:
            self._emitted_ready = True
            self.ready.emit()

        self.last_label = res.label
        self.last_hands = res.hands

        if self.current_mode == "atelier":
            return

        if self.current_mode in ("duel", "minus_one"):
            pixmap = QPixmap.fromImage(res.qimage).scaled(
                self.arena_video_label.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.arena_video_label.setPixmap(pixmap)
            return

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
            self.lbl_latency.setText(f"Inf {res.inf_ms:.1f} ms | Tot {res.total_ms:.1f} ms")
            for name, val in res.probs.items():
                self.prob_bars[name].setValue(int(val))

        move = config.COUNTER_MOVES.get(res.label, "---")
        self.lbl_ai_move.setText(MOVE_DISPLAY.get(move, move))

    def _on_error(self, message: str):
        if not self._emitted_ready:
            self._emitted_ready = True
            self.ready.emit()
        QMessageBox.critical(self, "Error", message)

    def closeEvent(self, event):
        self.worker.stop()
        event.accept()
