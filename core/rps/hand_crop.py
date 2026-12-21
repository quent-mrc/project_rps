import ssl
import time
import urllib.request
from pathlib import Path

import cv2
import numpy as np

try:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision
except ImportError as e:
    raise SystemExit("MediaPipe n'est pas installé : lance pip install mediapipe") from e

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/latest/hand_landmarker.task"
)
MODEL_PATH = Path(__file__).resolve().with_name("hand_landmarker.task")

IMG_SIZE = 224
MARGIN = 0.25
DETECT_PAD = 0.25


def ensure_model():
    if MODEL_PATH.exists() and MODEL_PATH.stat().st_size > 1_000_000:
        return MODEL_PATH
    print("Téléchargement du détecteur de main (une seule fois)...")
    try:
        urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
    except Exception:
        try:
            ctx = ssl._create_unverified_context()
            with urllib.request.urlopen(MODEL_URL, context=ctx) as r, open(MODEL_PATH, "wb") as f:
                f.write(r.read())
        except Exception as e:
            MODEL_PATH.unlink(missing_ok=True)
            raise SystemExit(
                "Échec du téléchargement. Télécharge-le à la main :\n"
                f"  curl -L -o hand_landmarker.task {MODEL_URL}"
            ) from e
    return MODEL_PATH


class HandCropper:
    """
    mode="image" : images indépendantes
    mode="video" : flux webcam (timestamps croissants)
    max_hands    : 1 ou 2 mains simultanées
    """

    def __init__(self, mode="video", min_conf=0.5, max_hands=1):
        opts = vision.HandLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_buffer=ensure_model().read_bytes()),
            running_mode=vision.RunningMode.VIDEO if mode == "video" else vision.RunningMode.IMAGE,
            num_hands=max_hands,
            min_hand_detection_confidence=min_conf,
            min_hand_presence_confidence=min_conf,
            min_tracking_confidence=min_conf,
        )
        self.mode = mode
        self.max_hands = max_hands
        self.last_world = None
        self.landmarker = vision.HandLandmarker.create_from_options(opts)
        self._t0 = time.perf_counter()
        self._last_ts = -1

    def detect_all(self, frame_bgr):
        """Retourne une liste de (pts_21x2, world_21x3 | None) triée de gauche à droite."""
        h, w = frame_bgr.shape[:2]
        pad = int(DETECT_PAD * max(h, w)) if self.mode == "image" else 0
        img = cv2.copyMakeBorder(frame_bgr, pad, pad, pad, pad, cv2.BORDER_REPLICATE) if pad else frame_bgr
        rgb = np.ascontiguousarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))
        mp_img = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        if self.mode == "video":
            ts = int((time.perf_counter() - self._t0) * 1000)
            ts = max(ts, self._last_ts + 1)
            self._last_ts = ts
            res = self.landmarker.detect_for_video(mp_img, ts)
        else:
            res = self.landmarker.detect(mp_img)

        if not res.hand_landmarks:
            self.last_world = None
            return []

        ph, pw = img.shape[:2]
        hands = []
        for idx, lms in enumerate(res.hand_landmarks):
            pts = np.array([[lm.x * pw - pad, lm.y * ph - pad] for lm in lms], dtype=np.float32)
            world = None
            if res.hand_world_landmarks and idx < len(res.hand_world_landmarks):
                world = np.array(
                    [[lm.x, lm.y, lm.z] for lm in res.hand_world_landmarks[idx]],
                    dtype=np.float32,
                )
            hands.append((pts, world))

        # Tri gauche -> droite sur l'écran
        hands.sort(key=lambda item: float(item[0][:, 0].mean()))
        self.last_world = hands[0][1]
        return hands

    def detect(self, frame_bgr):
        """Retourne les 21 points de la main principale (array 21x2), ou None."""
        hands = self.detect_all(frame_bgr)
        if not hands:
            return None
        return hands[0][0]

    @staticmethod
    def box_from_points(pts, frame_shape):
        h, w = frame_shape[:2]
        x_min, y_min = pts.min(axis=0)
        x_max, y_max = pts.max(axis=0)
        cx, cy = (x_min + x_max) / 2, (y_min + y_max) / 2
        side = max(x_max - x_min, y_max - y_min) * (1 + 2 * MARGIN)
        side = max(min(side, max(h, w)), 32)
        s = int(round(side))
        x1, y1 = int(round(cx - side / 2)), int(round(cy - side / 2))
        return x1, y1, x1 + s, y1 + s

    @staticmethod
    def is_cut(pts, frame_shape, border=0.01):
        h, w = frame_shape[:2]
        x, y = pts[:, 0], pts[:, 1]
        return bool(
            (x < border * w).any()
            or (x > (1 - border) * w).any()
            or (y < border * h).any()
            or (y > (1 - border) * h).any()
        )

    @staticmethod
    def crop(frame_bgr, box):
        h, w = frame_bgr.shape[:2]
        x1, y1, x2, y2 = box
        pl, pt, pr, pb = max(0, -x1), max(0, -y1), max(0, x2 - w), max(0, y2 - h)
        if pl or pt or pr or pb:
            frame_bgr = cv2.copyMakeBorder(frame_bgr, pt, pb, pl, pr, cv2.BORDER_REPLICATE)
            x1, x2, y1, y2 = x1 + pl, x2 + pl, y1 + pt, y2 + pt
        roi = frame_bgr[y1:y2, x1:x2]
        if roi.size == 0:
            return None
        interp = cv2.INTER_AREA if roi.shape[0] > IMG_SIZE else cv2.INTER_LINEAR
        return cv2.resize(roi, (IMG_SIZE, IMG_SIZE), interpolation=interp)

    def __call__(self, frame_bgr):
        pts = self.detect(frame_bgr)
        if pts is None:
            return None, None, None
        box = self.box_from_points(pts, frame_bgr.shape)
        return self.crop(frame_bgr, box), box, pts

    def close(self):
        self.landmarker.close()


def sharpness(img):
    return cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()