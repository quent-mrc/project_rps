import time
from collections import deque

import cv2
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models

from gesture_geo import geo_scores
from hand_crop import IMG_SIZE, HandCropper

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

SMOOTH_FRAMES = 5
CONF_THRESHOLD = 0.60
BOX_SMOOTH = 0.5
GEO_WEIGHT = 0.7
MODES = ("fusion", "cnn", "squelette")


def load_rps_model(path):
    ckpt = torch.load(path, map_location="cpu")
    if not (isinstance(ckpt, dict) and "state_dict" in ckpt and "class_names" in ckpt):
        raise ValueError(f"{path} n'est pas au format attendu (dict avec 'state_dict' et 'class_names')")
    class_names = list(ckpt["class_names"])
    model = models.mobilenet_v2(weights=None)
    model.classifier = nn.Sequential(nn.Dropout(0.3), nn.Linear(model.last_channel, len(class_names)))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, class_names


def preprocess(crop_bgr):
    rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return torch.from_numpy(((rgb - MEAN) / STD).transpose(2, 0, 1)).unsqueeze(0)


def fuse(cnn, geo, strength, mode="fusion"):
    if mode == "cnn" or geo is None:
        return cnn
    if mode == "squelette":
        return geo
    w = GEO_WEIGHT * strength
    return w * geo + (1 - w) * cnn


class RPSEngine:
    def __init__(self, weights="rps_mobilenetv2.pth", mode="fusion", max_hands=2):
        assert mode in MODES
        self.mode = mode
        self.model, self.class_names = load_rps_model(weights)
        self.cropper = HandCropper(mode="video", max_hands=max_hands)
        self.history = deque(maxlen=SMOOTH_FRAMES)
        self._box = None

        # Historiques indépendants pour le mode 2 mains (Minus One)
        self._multi_history = [deque(maxlen=SMOOTH_FRAMES), deque(maxlen=SMOOTH_FRAMES)]
        self._multi_boxes = [None, None]

        with torch.inference_mode():
            self.model(preprocess(np.zeros((IMG_SIZE, IMG_SIZE, 3), np.uint8)))

    def set_mode(self, mode):
        assert mode in MODES
        self.mode = mode
        self.reset_state()

    def reset_state(self):
        """Vide le lissage temporel pour supprimer l'inertie du poing pendant Shi-Fu."""
        self.history.clear()
        self._box = None
        for h in self._multi_history:
            h.clear()
        self._multi_boxes = [None, None]

    def process(self, frame_bgr):
        """Inférence classique sur 1 main."""
        t0 = time.perf_counter()
        pts = self.cropper.detect(frame_bgr)
        t1 = time.perf_counter()

        if pts is None:
            self.history.clear()
            self._box = None
            return {
                "label": "none",
                "confidence": 0.0,
                "probs": {c: 0.0 for c in self.class_names},
                "box": None,
                "landmarks_px": None,
                "fingers": None,
                "cut": False,
                "det_ms": (t1 - t0) * 1000,
                "inf_ms": 0.0,
            }

        b = np.array(HandCropper.box_from_points(pts, frame_bgr.shape), dtype=np.float32)
        self._box = b if self._box is None else BOX_SMOOTH * self._box + (1 - BOX_SMOOTH) * b
        x1, y1, x2, _ = self._box.round().astype(int)
        s = int(x2 - x1)
        box = (int(x1), int(y1), int(x1) + s, int(y1) + s)
        crop = HandCropper.crop(frame_bgr, box)
        if crop is None:
            return {
                "label": "none",
                "confidence": 0.0,
                "probs": {c: 0.0 for c in self.class_names},
                "box": None,
                "landmarks_px": None,
                "fingers": None,
                "cut": False,
                "det_ms": (t1 - t0) * 1000,
                "inf_ms": 0.0,
            }

        with torch.inference_mode():
            cnn = F.softmax(self.model(preprocess(crop)), dim=1)[0].numpy()
        world = self.cropper.last_world
        if world is not None:
            geo, strength, fingers = geo_scores(world, self.class_names)
        else:
            geo, strength, fingers = None, 0.0, None

        self.history.append(fuse(cnn, geo, strength, self.mode))
        avg = np.mean(self.history, axis=0)
        t2 = time.perf_counter()

        i = int(avg.argmax())
        conf = float(avg[i])
        return {
            "label": self.class_names[i] if conf >= CONF_THRESHOLD else "Incertain",
            "confidence": conf,
            "probs": {c: float(p) * 100 for c, p in zip(self.class_names, avg)},
            "box": box,
            "landmarks_px": pts,
            "fingers": fingers,
            "cut": HandCropper.is_cut(pts, frame_bgr.shape),
            "det_ms": (t1 - t0) * 1000,
            "inf_ms": (t2 - t1) * 1000,
        }

    def process_two_hands(self, frame_bgr):
        """Inférence batchée pour 0, 1 ou 2 mains (triées de gauche à droite)."""
        t0 = time.perf_counter()
        detected = self.cropper.detect_all(frame_bgr)[:2]
        t1 = time.perf_counter()

        if not detected:
            for i in range(2):
                self._multi_history[i].clear()
                self._multi_boxes[i] = None
            return {"hands": [], "det_ms": (t1 - t0) * 1000, "inf_ms": 0.0}

        if len(detected) == 1:
            self._multi_history[1].clear()
            self._multi_boxes[1] = None

        valid_entries = []
        tensors = []
        for idx, (pts, world) in enumerate(detected):
            b = np.array(HandCropper.box_from_points(pts, frame_bgr.shape), dtype=np.float32)
            prev = self._multi_boxes[idx]
            self._multi_boxes[idx] = b if prev is None else BOX_SMOOTH * prev + (1 - BOX_SMOOTH) * b
            x1, y1, x2, _ = self._multi_boxes[idx].round().astype(int)
            s = int(x2 - x1)
            box = (int(x1), int(y1), int(x1) + s, int(y1) + s)
            crop = HandCropper.crop(frame_bgr, box)
            if crop is None:
                continue
            valid_entries.append((idx, pts, world, box))
            tensors.append(preprocess(crop))

        if not tensors:
            return {"hands": [], "det_ms": (t1 - t0) * 1000, "inf_ms": 0.0}

        batch = torch.cat(tensors, dim=0)
        with torch.inference_mode():
            cnn_batch = F.softmax(self.model(batch), dim=1).numpy()

        hands_out = []
        for batch_i, (slot_idx, pts, world, box) in enumerate(valid_entries):
            cnn = cnn_batch[batch_i]
            if world is not None:
                geo, strength, fingers = geo_scores(world, self.class_names)
            else:
                geo, strength, fingers = None, 0.0, None

            self._multi_history[slot_idx].append(fuse(cnn, geo, strength, self.mode))
            avg = np.mean(self._multi_history[slot_idx], axis=0)
            best_i = int(avg.argmax())
            conf = float(avg[best_i])
            hands_out.append(
                {
                    "label": self.class_names[best_i] if conf >= CONF_THRESHOLD else "Incertain",
                    "confidence": conf,
                    "probs": {c: float(p) * 100 for c, p in zip(self.class_names, avg)},
                    "box": box,
                    "landmarks_px": pts,
                    "fingers": fingers,
                    "cut": HandCropper.is_cut(pts, frame_bgr.shape),
                }
            )

        t2 = time.perf_counter()
        return {
            "hands": hands_out,
            "det_ms": (t1 - t0) * 1000,
            "inf_ms": (t2 - t1) * 1000,
        }

    def close(self):
        self.cropper.close()
