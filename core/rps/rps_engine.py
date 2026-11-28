"""
rps_engine.py - Moteur d'inférence Pierre-Feuille-Ciseaux, à appeler depuis core/vision_worker.py.

Reproduit EXACTEMENT le mode FUSION de live_rps.py :
  détection MediaPipe -> carré serré autour de la main -> MobileNetV2 (apparence)
  + squelette 3D (doigts tendus/repliés) -> fusion -> lissage sur 5 frames.

Fichiers requis dans le même dossier (ou importables) :
  hand_crop.py, gesture_geo.py, hand_landmarker.task, rps_mobilenetv2.pth

Utilisation minimale (dans le thread du worker) :
    engine = RPSEngine("rps_mobilenetv2.pth")      # à créer DANS le thread qui l'utilise
    frame = cv2.flip(frame, 1)                      # miroir, AVANT tout
    r = engine.process(frame)                       # frame PROPRE (rien de dessiné dessus)
    # ... puis dessiner sur une COPIE : r["box"], r["landmarks_px"]
    engine.close()
"""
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

SMOOTH_FRAMES = 5        # moyenne des probabilités sur les 5 dernières frames
CONF_THRESHOLD = 0.60    # en dessous -> "Incertain"
BOX_SMOOTH = 0.5         # lissage du carré entre deux frames (stabilité visuelle et du crop)
GEO_WEIGHT = 0.7         # poids max du squelette dans la fusion
MODES = ("fusion", "cnn", "squelette")


def load_rps_model(path):
    """Le .pth est un dict {'state_dict', 'class_names', 'n_unfrozen'} (pas un state_dict nu)."""
    ckpt = torch.load(path, map_location="cpu")
    if not (isinstance(ckpt, dict) and "state_dict" in ckpt and "class_names" in ckpt):
        raise ValueError(f"{path} n'est pas au format attendu (dict avec 'state_dict' et 'class_names')")
    class_names = list(ckpt["class_names"])            # ['paper', 'rock', 'scissors']
    model = models.mobilenet_v2(weights=None)
    model.classifier = nn.Sequential(nn.Dropout(0.3), nn.Linear(model.last_channel, len(class_names)))
    model.load_state_dict(ckpt["state_dict"])
    model.eval()
    return model, class_names


def preprocess(crop_bgr):
    """Crop 224x224 BGR uint8 -> tenseur (1,3,224,224) RGB normalisé ImageNet."""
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
    def __init__(self, weights="rps_mobilenetv2.pth", mode="fusion"):
        assert mode in MODES
        self.mode = mode
        self.model, self.class_names = load_rps_model(weights)
        self.cropper = HandCropper(mode="video")       # suivi entre frames : timestamps croissants
        self.history = deque(maxlen=SMOOTH_FRAMES)
        self._box = None
        with torch.inference_mode():                   # échauffement (1re inférence lente)
            self.model(preprocess(np.zeros((IMG_SIZE, IMG_SIZE, 3), np.uint8)))

    def set_mode(self, mode):
        assert mode in MODES
        self.mode = mode
        self.history.clear()

    def process(self, frame_bgr):
        """
        frame_bgr : frame OpenCV BGR, DÉJÀ en miroir, SANS aucun dessin.
        Retourne un dict :
          label        : 'paper' | 'rock' | 'scissors' | 'Incertain' | 'none' (pas de main)
          confidence   : float 0..1 (probabilité lissée de la classe la plus probable)
          probs        : {classe: pourcentage 0..100} (lissé)
          box          : (x1, y1, x2, y2) du carré autour de la main (peut dépasser de l'image) ou None
          landmarks_px : array (21, 2) des points de la main en pixels, pour dessiner le squelette, ou None
          fingers      : {'index','majeur','annulaire','auriculaire': 0..1} (1 = tendu) ou None
          cut          : True si la main touche un bord de l'image
          det_ms, inf_ms : temps de détection MediaPipe / CNN + squelette + fusion
        """
        t0 = time.perf_counter()
        pts = self.cropper.detect(frame_bgr)
        t1 = time.perf_counter()

        if pts is None:
            self.history.clear()
            self._box = None
            return {"label": "none", "confidence": 0.0, "probs": {c: 0.0 for c in self.class_names},
                    "box": None, "landmarks_px": None, "fingers": None, "cut": False,
                    "det_ms": (t1 - t0) * 1000, "inf_ms": 0.0}

        b = np.array(HandCropper.box_from_points(pts, frame_bgr.shape), dtype=np.float32)
        self._box = b if self._box is None else BOX_SMOOTH * self._box + (1 - BOX_SMOOTH) * b
        x1, y1, x2, _ = self._box.round().astype(int)
        s = int(x2 - x1)
        box = (int(x1), int(y1), int(x1) + s, int(y1) + s)
        crop = HandCropper.crop(frame_bgr, box)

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
        return {"label": self.class_names[i] if conf >= CONF_THRESHOLD else "Incertain",
                "confidence": conf,
                "probs": {c: float(p) * 100 for c, p in zip(self.class_names, avg)},
                "box": box, "landmarks_px": pts, "fingers": fingers,
                "cut": HandCropper.is_cut(pts, frame_bgr.shape),
                "det_ms": (t1 - t0) * 1000, "inf_ms": (t2 - t1) * 1000}

    def close(self):
        self.cropper.close()
