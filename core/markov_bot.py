import random
from collections import defaultdict

MOVES = ("rock", "paper", "scissors")
BEATS = {
    "rock": "paper",
    "paper": "scissors",
    "scissors": "rock",
}


class MarkovBot:
    """
    IA prédictive par chaînes de Markov multi-ordres avec facteur d'oubli.
    Verrouille son coup AVANT le 'MI !' (aucune triche).
    """

    def __init__(self, decay: float = 0.88):
        self.decay = decay
        self.reset()

    def reset(self):
        self.history: list[tuple[str, str]] = []  # (coup_joueur, coup_bot)
        self.freq: dict[str, float] = {m: 0.0 for m in MOVES}
        self.trans_p1: dict[str, dict[str, float]] = defaultdict(lambda: {m: 0.0 for m in MOVES})
        self.trans_p2: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: {m: 0.0 for m in MOVES})
        self.trans_pair: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: {m: 0.0 for m in MOVES})

    @property
    def rounds_seen(self) -> int:
        return len(self.history)

    def _update_row(self, row: dict[str, float], observed_move: str):
        for m in MOVES:
            row[m] *= self.decay
        row[observed_move] += 1.0

    def record_round(self, player_move: str, bot_move: str):
        """Enregistre le round terminé pour affiner les probabilités futures."""
        if player_move not in MOVES or bot_move not in MOVES:
            return

        self._update_row(self.freq, player_move)

        if len(self.history) >= 1:
            last_p, last_b = self.history[-1]
            self._update_row(self.trans_p1[last_p], player_move)
            self._update_row(self.trans_pair[(last_p, last_b)], player_move)

        if len(self.history) >= 2:
            prev_p, _ = self.history[-2]
            last_p, _ = self.history[-1]
            self._update_row(self.trans_p2[(prev_p, last_p)], player_move)

        self.history.append((player_move, bot_move))

    @staticmethod
    def _best_from_row(row: dict[str, float], min_weight: float = 1.4):
        total = sum(row.values())
        if total < min_weight:
            return None
        best_move = max(MOVES, key=lambda m: row[m])
        conf = row[best_move] / total
        if conf < 0.42:  # Trop uniforme : pas de vrai motif détecté
            return None
        return best_move, conf

    def predict_and_choose(self) -> tuple[str, str, float, str]:
        """
        Retourne (coup_du_bot, coup_joueur_prédit, confiance_0_a_1, raison).
        À appeler au début du round pour verrouiller le coup du bot.
        """
        candidates: list[tuple[dict[str, float], float, str]] = []

        if len(self.history) >= 2:
            prev_p, _ = self.history[-2]
            last_p, _ = self.history[-1]
            candidates.append((self.trans_p2[(prev_p, last_p)], 1.5, "séquence de 2 coups"))

        if len(self.history) >= 1:
            last_p, last_b = self.history[-1]
            candidates.append((self.trans_pair[(last_p, last_b)], 1.4, "réaction au dernier duel"))
            candidates.append((self.trans_p1[last_p], 1.5, "transition habituelle"))

        candidates.append((self.freq, 2.5, "biais global"))

        for row, min_w, reason in candidates:
            result = self._best_from_row(row, min_weight=min_w)
            if result is not None:
                predicted_player, conf = result
                return BEATS[predicted_player], predicted_player, conf, reason

        # Pas encore assez de données : choix aléatoire
        predicted_player = random.choice(MOVES)
        return BEATS[predicted_player], predicted_player, 1 / 3, "observation en cours"