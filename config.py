from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
MODEL_PATH = BASE_DIR / "models" / "mobilenetv2_rps_mp.pth"
STYLE_PATH = BASE_DIR / "ui" / "styles" / "theme.qss"

CLASS_NAMES = ["paper", "rock", "scissors"]

COUNTER_MOVES = {
    "rock": "PAPER",
    "paper": "SCISSORS",
    "scissors": "ROCK",
    "none": "---",
    "Incertain": "---",
}

PADDING = 1.3
CONFIDENCE_THRESHOLD = 0.65
SMOOTHING_WINDOW = 5

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]