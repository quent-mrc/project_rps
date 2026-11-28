import time
from collections import deque
from dataclasses import dataclass

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from huggingface_hub import hf_hub_download
import numpy as np
import torch
import torch.nn as nn
from PIL import Image
from torchvision import models, transforms
from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

import config


@dataclass
class FrameResult:
    qimage: QImage
    label: str
    confidence: float
    probs: dict[str, float]
    inf_ms: float
    total_ms: float


class VisionWorker(QThread):
    frame_ready = Signal(object)  # Émet un FrameResult
    error_occurred = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._running = False
        self.show_debug_overlay = True
        self.confidence_threshold = config.CONFIDENCE_THRESHOLD
        self.show_debug_overlay = False

    def stop(self):
        self._running = False
        self.wait()

    @staticmethod
    def _load_model(device: torch.device):
        model = models.mobilenet_v2(weights=None)
        model.classifier[1] = nn.Linear(model.last_channel, len(config.CLASS_NAMES))
        model.load_state_dict(torch.load(str(config.MODEL_PATH), map_location=device))
        model.to(device)
        model.eval()
        return model

    @staticmethod
    def _draw_skeleton(image_bgr, hand_landmarks):
        h, w, _ = image_bgr.shape
        pts = [(int(lm.x * w), int(lm.y * h)) for lm in hand_landmarks]
        for start_idx, end_idx in config.HAND_CONNECTIONS:
            cv2.line(image_bgr, pts[start_idx], pts[end_idx], (0, 255, 0), 3)
        for x, y in pts:
            cv2.circle(image_bgr, (x, y), 5, (0, 0, 255), -1)

    @staticmethod
    def _get_bbox(frame_shape, hand_landmarks):
        h, w, _ = frame_shape
        xs = [lm.x * w for lm in hand_landmarks]
        ys = [lm.y * h for lm in hand_landmarks]
        cx = (min(xs) + max(xs)) / 2.0
        cy = (min(ys) + max(ys)) / 2.0
        side = max(max(xs) - min(xs), max(ys) - min(ys)) * config.PADDING

        x1 = max(0, int(cx - side / 2))
        y1 = max(0, int(cy - side / 2))
        x2 = min(w, int(cx + side / 2))
        y2 = min(h, int(cy + side / 2))

        if (x2 - x1) < 20 or (y2 - y1) < 20:
            return None
        return x1, y1, x2, y2

    def run(self):
        if not config.MODEL_PATH.exists():
            self.error_occurred.emit(f"Modèle introuvable : {config.MODEL_PATH}")
            return

        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        model = self._load_model(device)

        hand_model_path = hf_hub_download(
            repo_id="litert-community/MediaPipe-HandLandmarker-Full",
            filename="hand_landmarker.task",
        )
        detector = vision.HandLandmarker.create_from_options(
            vision.HandLandmarkerOptions(
                base_options=python.BaseOptions(model_asset_path=hand_model_path),
                num_hands=1,
                min_hand_detection_confidence=0.6,
            )
        )

        preprocess = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
        ])

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            self.error_occurred.emit("Impossible d'ouvrir la webcam.")
            detector.close()
            return

        probs_history = deque(maxlen=config.SMOOTHING_WINDOW)
        self._running = True

        while self._running:
            loop_start = time.perf_counter()
            ret, frame = cap.read()
            if not ret:
                continue

            frame = cv2.flip(frame, 1)
            display_frame = frame.copy()
            frame_rgb_raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb_raw)
            result = detector.detect(mp_image)

            stable_label = "none"
            conf_val = 0.0
            inf_ms = 0.0
            probs_dict = {name: 0.0 for name in config.CLASS_NAMES}

            if result.hand_landmarks:
                landmarks = result.hand_landmarks[0]
                bbox = self._get_bbox(frame.shape, landmarks)

                if bbox is not None:
                    self._draw_skeleton(frame, landmarks)
                    x1, y1, x2, y2 = bbox
                    crop_rgb = cv2.cvtColor(frame[y1:y2, x1:x2], cv2.COLOR_BGR2RGB)

                    input_tensor = preprocess(Image.fromarray(crop_rgb)).unsqueeze(0).to(device)

                    inf_start = time.perf_counter()
                    with torch.no_grad():
                        outputs = model(input_tensor)
                        probs = torch.softmax(outputs, dim=1)[0]
                    inf_ms = (time.perf_counter() - inf_start) * 1000

                    probs_history.append(probs.cpu().numpy())
                    avg_probs = np.mean(probs_history, axis=0)

                    pred_idx = int(np.argmax(avg_probs))
                    conf_val = float(avg_probs[pred_idx])
                    probs_dict = {
                        name: float(avg_probs[i]) * 100
                        for i, name in enumerate(config.CLASS_NAMES)
                    }

                    stable_label = (
                        config.CLASS_NAMES[pred_idx]
                        if conf_val >= self.confidence_threshold
                        else "Incertain"
                    )

                    if self.show_debug_overlay:
                        display_frame = frame
                        color = (0, 255, 0) if stable_label != "Incertain" else (0, 165, 255)
                        cv2.rectangle(display_frame, (x1, y1), (x2, y2), color, 2)
            else:
                probs_history.clear()

            total_ms = (time.perf_counter() - loop_start) * 1000

            rgb_disp = cv2.cvtColor(display_frame, cv2.COLOR_BGR2RGB)
            h, w, ch = rgb_disp.shape
            qimg = QImage(rgb_disp.data, w, h, ch * w, QImage.Format_RGB888).copy()

            self.frame_ready.emit(
                FrameResult(qimg, stable_label, conf_val, probs_dict, inf_ms, total_ms)
            )

        detector.close()
        cap.release()