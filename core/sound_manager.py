import asyncio
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np
from PySide6.QtCore import QLocale, QObject, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect

try:
    import edge_tts
except ImportError:
    edge_tts = None

try:
    from PySide6.QtTextToSpeech import QTextToSpeech
except ImportError:
    QTextToSpeech = None

# Voix neurale française naturelle (alternative féminine : "fr-FR-DeniseNeural")
NEURAL_VOICE = "fr-FR-HenriNeural"

# (texte prononcé, débit, intonation montante)
VOICE_CLIPS = {
    "chi": ("Chi...", "+5%", "-4Hz"),
    "fou": ("Fou...", "+10%", "+6Hz"),
    "mi": ("Mi !", "+18%", "+18Hz"),
    "minus": ("Minus...", "+8%", "-2Hz"),
    "one": ("One !", "+16%", "+14Hz"),
}


class SoundManager(QObject):
    """Voix neurale naturelle (mise en cache) + SFX percussifs doux."""

    _voices_ready = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.enabled = True
        self._effects: dict[str, QSoundEffect] = {}
        self._voice_players: dict[str, QMediaPlayer] = {}
        self._voice_outputs: dict[str, QAudioOutput] = {}
        self._tts = None

        self._voice_dir = Path(__file__).resolve().parent.parent / "assets" / "voice"
        self._voice_dir.mkdir(parents=True, exist_ok=True)
        self._voice_paths = {k: self._voice_dir / f"{k}.mp3" for k in VOICE_CLIPS}

        self._voices_ready.connect(self._load_voice_players)
        self._init_sfx()
        self._init_fallback_tts()
        self._prepare_neural_voices()

    def _init_fallback_tts(self):
        if QTextToSpeech is None:
            return
        try:
            self._tts = QTextToSpeech(self)
            self._tts.setLocale(QLocale(QLocale.French, QLocale.France))
            self._tts.setRate(0.20)
            self._tts.setVolume(0.90)
        except Exception:
            self._tts = None

    def _prepare_neural_voices(self):
        missing = [k for k, p in self._voice_paths.items() if not p.exists() or p.stat().st_size == 0]
        if not missing:
            self._load_voice_players()
            return
        if edge_tts is None:
            return

        def _worker():
            async def _generate():
                for key in missing:
                    text, rate, pitch = VOICE_CLIPS[key]
                    comm = edge_tts.Communicate(text, voice=NEURAL_VOICE, rate=rate, pitch=pitch)
                    await comm.save(str(self._voice_paths[key]))

            try:
                asyncio.run(_generate())
                self._voices_ready.emit()
            except Exception:
                pass  # Fallback automatique sur QTextToSpeech si hors-ligne

        threading.Thread(target=_worker, daemon=True).start()

    def _load_voice_players(self):
        for key, path in self._voice_paths.items():
            if key in self._voice_players:
                continue
            if path.exists() and path.stat().st_size > 0:
                audio_out = QAudioOutput(self)
                audio_out.setVolume(0.95)
                player = QMediaPlayer(self)
                player.setAudioOutput(audio_out)
                player.setSource(QUrl.fromLocalFile(str(path)))
                self._voice_outputs[key] = audio_out
                self._voice_players[key] = player

    def _init_sfx(self):
        sfx_dir = Path(tempfile.gettempdir()) / "shifu_ai_sfx_v3"
        sfx_dir.mkdir(exist_ok=True)

        sr = 44100
        generators = {
            "click": lambda: self._drum_hit(340, 180, 0.045, 0.22, sr),
            "switch": lambda: self._drum_hit(280, 420, 0.055, 0.20, sr),
            "toggle": lambda: self._drum_hit(420, 260, 0.04, 0.18, sr),
            "customize": lambda: self._chord([523.25, 659.25], 0.11, 0.20, sr),
            "reset": lambda: self._drum_hit(300, 140, 0.08, 0.22, sr),
            "tick": lambda: self._drum_hit(230, 110, 0.10, 0.34, sr),
            "shoot": lambda: self._snap_hit(sr),
            "bot_win": lambda: self._arpeggio([392.0, 493.88, 587.33], 0.085, 0.28, sr),
            "player_win": lambda: self._arpeggio([523.25, 659.25, 783.99, 1046.5], 0.08, 0.30, sr),
            "draw": lambda: self._chord([392.0, 523.25], 0.18, 0.24, sr),
            "error": lambda: self._arpeggio([246.94, 196.0], 0.10, 0.26, sr),
        }

        for name, make_audio in generators.items():
            wav_path = sfx_dir / f"{name}.wav"
            self._write_wav(wav_path, make_audio(), sr)
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(wav_path)))
            effect.setVolume(0.70)
            self._effects[name] = effect

    @staticmethod
    def _drum_hit(f_start: float, f_end: float, duration: float, amp: float, sr: int) -> np.ndarray:
        n = int(sr * duration)
        t = np.linspace(0, duration, n, endpoint=False)
        freqs = f_end + (f_start - f_end) * np.exp(-t * 38.0)
        phase = 2.0 * np.pi * np.cumsum(freqs) / sr
        env = np.exp(-t * (6.5 / duration))
        attack = np.minimum(1.0, t / 0.004)
        return np.sin(phase) * env * attack * amp

    @staticmethod
    def _snap_hit(sr: int) -> np.ndarray:
        duration = 0.14
        n = int(sr * duration)
        t = np.linspace(0, duration, n, endpoint=False)
        body = SoundManager._drum_hit(400, 145, duration, 0.32, sr)
        rng = np.random.default_rng(42)
        noise = rng.normal(0.0, 1.0, n)
        noise = np.convolve(noise, np.ones(6) / 6.0, mode="same")
        snap = noise * np.exp(-t * 48.0) * 0.18
        return body + snap

    @staticmethod
    def _chord(freqs: list[float], duration: float, amp: float, sr: int) -> np.ndarray:
        n = int(sr * duration)
        t = np.linspace(0, duration, n, endpoint=False)
        sig = np.zeros(n)
        for f in freqs:
            sig += np.sin(2.0 * np.pi * f * t) + 0.15 * np.sin(4.0 * np.pi * f * t)
        sig /= max(1, len(freqs))
        env = np.exp(-t * (4.0 / duration)) * np.minimum(1.0, t / 0.008)
        return sig * env * amp

    @staticmethod
    def _arpeggio(freqs: list[float], step_dur: float, amp: float, sr: int) -> np.ndarray:
        chunks = [SoundManager._chord([f], step_dur * 1.4, amp, sr) for f in freqs]
        step_n = int(sr * step_dur)
        total_n = step_n * (len(freqs) - 1) + len(chunks[-1])
        out = np.zeros(total_n)
        for i, ch in enumerate(chunks):
            start = i * step_n
            out[start : start + len(ch)] += ch
        return out

    @staticmethod
    def _write_wav(path: Path, audio: np.ndarray, sr: int):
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

    def play_voice(self, key: str):
        if not self.enabled:
            return
        player = self._voice_players.get(key)
        if player is not None:
            for p in self._voice_players.values():
                p.stop()
            player.setPosition(0)
            player.play()
            return

        # Fallback si hors-ligne ou edge-tts non installé
        if self._tts is not None and key in VOICE_CLIPS:
            self._tts.stop()
            self._tts.say(VOICE_CLIPS[key][0])
