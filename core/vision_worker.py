import sys
import time
from dataclasses import dataclass, field

import cv2
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

import config

if str(config.RPS_DIR) not in sys.path:
    sys.path.insert(0, str(config.RPS_DIR))

from rps_engine import RPSEngine  # noqa: E402


@dataclass
class FrameResult:
    qimage: QImage
    label: str
    confidence: float
    probs: dict[str, float]
    inf_ms: float
    total_ms: float
    cut: bool = False
    hands: list[dict] = field(default_factory=list)


class VisionWorker(QThread):
    frame_ready = Signal(object)
    error_occurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = False
        self.show_debug_overlay = False
        self.multi_hand_mode = False
        self.detection_active = True
        self._reset_requested = False

    def stop(self):
        self._running = False
        self.wait()

    def set_detection_active(self, active: bool):
        if active and not self.detection_active:
            self._reset_requested = True
        self.detection_active = active

    @staticmethod
    def _draw_skeleton(image_bgr, landmarks_px):
        pts = [(int(x), int(y)) for x, y in landmarks_px]
        for start_idx, end_idx in config.HAND_CONNECTIONS:
            cv2.line(image_bgr, pts[start_idx], pts[end_idx], (0, 255, 0), 3)
        for x, y in pts:
            cv2.circle(image_bgr, (x, y), 5, (0, 0, 255), -1)

    @staticmethod
    def _open_camera():
        cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not cap.isOpened():
            cap.release()
            cap = cv2.VideoCapture(0)
        return cap

    def run(self):
        if not config.MODEL_PATH.exists():
            self.error_occurred.emit(f"Modèle introuvable : {config.MODEL_PATH}")
            return

        try:
            engine = RPSEngine(str(config.MODEL_PATH), mode="fusion", max_hands=2)
        except Exception as exc:
            self.error_occurred.emit(f"Erreur au chargement du moteur IA : {exc}")
            return

        cap = self._open_camera()
        if not cap.isOpened():
            self.error_occurred.emit("Impossible d'ouvrir la webcam.")
            engine.close()
            return

        self._running = True
        try:
            while self._running:
                t0 = time.perf_counter()
                ret, frame = cap.read()
                if not ret:
                    continue

                frame = cv2.flip(frame, 1)
                display = frame.copy()

                if not self.detection_active:
                    # Caméra assombrie + IA en pause pendant Shi-Fu (alpha=0.0 pour noir complet)
                    dimmed = cv2.convertScaleAbs(frame, alpha=0.15, beta=0)
                    rgb_disp = cv2.cvtColor(dimmed, cv2.COLOR_BGR2RGB)
                    h, w, ch = rgb_disp.shape
                    qimg = QImage(rgb_disp.data, w, h, ch * w, QImage.Format_RGB888).copy()
                    self.frame_ready.emit(
                        FrameResult(
                            qimage=qimg,
                            label="none",
                            confidence=0.0,
                            probs={c: 0.0 for c in config.CLASS_NAMES},
                            inf_ms=0.0,
                            total_ms=(time.perf_counter() - t0) * 1000,
                            cut=False,
                            hands=[],
                        )
                    )
                    continue

                if self._reset_requested:
                    engine.reset_state()
                    self._reset_requested = False

                if self.multi_hand_mode:
                    res = engine.process_two_hands(frame)
                    hands = res["hands"]
                    if self.show_debug_overlay:
                        for h_res in hands:
                            x1, y1, x2, y2 = h_res["box"]
                            color = (0, 255, 0) if h_res["label"] != "Incertain" else (0, 165, 255)
                            cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
                            if h_res["landmarks_px"] is not None:
                                self._draw_skeleton(display, h_res["landmarks_px"])

                    total_ms = (time.perf_counter() - t0) * 1000
                    rgb_disp = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
                    h, w, ch = rgb_disp.shape
                    qimg = QImage(rgb_disp.data, w, h, ch * w, QImage.Format_RGB888).copy()

                    primary_label = hands[0]["label"] if len(hands) == 1 else "none"
                    primary_conf = hands[0]["confidence"] if len(hands) == 1 else 0.0
                    any_cut = any(h_res["cut"] for h_res in hands)

                    self.frame_ready.emit(
                        FrameResult(
                            qimage=qimg,
                            label=primary_label,
                            confidence=primary_conf,
                            probs={c: 0.0 for c in config.CLASS_NAMES},
                            inf_ms=res["det_ms"] + res["inf_ms"],
                            total_ms=total_ms,
                            cut=any_cut,
                            hands=hands,
                        )
                    )
                else:
                    res = engine.process(frame)
                    if self.show_debug_overlay and res["box"] is not None:
                        x1, y1, x2, y2 = res["box"]
                        color = (0, 255, 0) if res["label"] != "Incertain" else (0, 165, 255)
                        cv2.rectangle(display, (x1, y1), (x2, y2), color, 2)
                        if res["landmarks_px"] is not None:
                            self._draw_skeleton(display, res["landmarks_px"])

                    total_ms = (time.perf_counter() - t0) * 1000
                    rgb_disp = cv2.cvtColor(display, cv2.COLOR_BGR2RGB)
                    h, w, ch = rgb_disp.shape
                    qimg = QImage(rgb_disp.data, w, h, ch * w, QImage.Format_RGB888).copy()

                    self.frame_ready.emit(
                        FrameResult(
                            qimage=qimg,
                            label=res["label"],
                            confidence=res["confidence"],
                            probs=res["probs"],
                            inf_ms=res["det_ms"] + res["inf_ms"],
                            total_ms=total_ms,
                            cut=res["cut"],
                            hands=[],
                        )
                    )
        finally:
            cap.release()
            engine.close()
