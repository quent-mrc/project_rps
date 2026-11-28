from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
RPS_DIR = BASE_DIR / "core" / "rps"
MODEL_PATH = RPS_DIR / "rps_mobilenetv2.pth"
STYLE_PATH = BASE_DIR / "ui" / "styles" / "theme.qss"

CLASS_NAMES = ["paper", "rock", "scissors"]

COUNTER_MOVES = {
    "rock": "PAPER",
    "paper": "SCISSORS",
    "scissors": "ROCK",
    "none": "---",
    "Incertain": "---",
}

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20),
]