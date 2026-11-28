import tempfile
import wave
from pathlib import Path

import numpy as np
from PySide6.QtCore import QLocale, QObject, QUrl
from PySide6.QtMultimedia import QSoundEffect

try:
    from PySide6.QtTextToSpeech import QTextToSpeech
except ImportError:
    QTextToSpeech = None


class SoundManager(QObject):
    """Gère les effets sonores (jeu + UI) et la voix 'Chi - Fou - Mi !'."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = True
        self._effects: dict[str, QSoundEffect] = {}
        self._tts = None

        self._init_sfx()
        self._init_tts()

    def _init_tts(self):
        if QTextToSpeech is None:
            return
        try:
            self._tts = QTextToSpeech(self)
            self._tts.setLocale(QLocale(QLocale.French, QLocale.France))
            self._tts.setRate(0.25)
            self._tts.setPitch(0.1)
            self._tts.setVolume(0.95)
        except Exception:
            self._tts = None

    def _init_sfx(self):
        sfx_dir = Path(tempfile.gettempdir()) / "shifu_ai_sfx_v2"
        sfx_dir.mkdir(exist_ok=True)

        # (fréquence Hz, durée s, volume)
        recipes = {
            # --- SFX Interface ---
            "click": [(760, 0.032, 0.28), (980, 0.025, 0.20)],
            "switch": [(480, 0.04, 0.24), (720, 0.055, 0.26)],
            "toggle": [(620, 0.035, 0.25)],
            "customize": [(660, 0.045, 0.24), (880, 0.045, 0.26), (1175, 0.08, 0.28)],
            "reset": [(520, 0.05, 0.24), (360, 0.08, 0.24)],
            # --- SFX Jeu ---
            "tick": [(520, 0.08, 0.36)],
            "shoot": [(880, 0.14, 0.46)],
            "bot_win": [(523, 0.09, 0.35), (659, 0.09, 0.35), (784, 0.18, 0.40)],
            "player_win": [(440, 0.09, 0.35), (554, 0.09, 0.35), (659, 0.09, 0.35), (880, 0.22, 0.40)],
            "draw": [(440, 0.09, 0.30), (440, 0.12, 0.30)],
            "error": [(220, 0.12, 0.35), (170, 0.18, 0.35)],
        }

        for name, notes in recipes.items():
            wav_path = sfx_dir / f"{name}.wav"
            self._generate_wav(wav_path, notes)
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(wav_path)))
            effect.setVolume(0.75)
            self._effects[name] = effect

    @staticmethod
    def _generate_wav(path: Path, notes: list[tuple[float, float, float]], sr: int = 44100):
        chunks = []
        for freq, duration, amp in notes:
            n = int(sr * duration)
            t = np.linspace(0, duration, n, endpoint=False)
            signal = (0.8 * np.sin(2 * np.pi * freq * t) + 0.2 * np.sin(4 * np.pi * freq * t)) * amp
            fade = max(1, int(sr * 0.008))
            envelope = np.ones(n)
            envelope[:fade] = np.linspace(0, 1, fade)
            envelope[-fade:] = np.linspace(1, 0, fade)
            chunks.append(signal * envelope)

        audio = np.concatenate(chunks)
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)

        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())

    def play(self, name: str):
        if not self.enabled:
            return
        effect = self._effects.get(name)
        if effect is not None:
            effect.play()

    def speak(self, text: str):
        if not self.enabled or self._tts is None:
            return
        self._tts.stop()
        self._tts.say(text)