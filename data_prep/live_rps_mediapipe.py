import time
from collections import deque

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

# ==========================================
# CONFIGURATION
# ==========================================
MODEL_PATH = "mobilenetv2_rps_mp.pth"
CLASS_NAMES = ["paper", "rock", "scissors"]

COUNTER_MOVES = {
    "rock": "PAPER",
    "paper": "SCISSORS",
    "scissors": "ROCK",
    "none": "---",
}

PADDING = 1.3
CONFIDENCE_THRESHOLD = 0.65
SMOOTHING_WINDOW = 5

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (0, 17), (17, 18), (18, 19), (19, 20)
]
# ==========================================


def load_model(model_path: str, num_classes: int, device: torch.device):
    model = models.mobilenet_v2(weights=None)
    model.classifier[1] = nn.Linear(model.last_channel, num_classes)
    model.load_state_dict(torch.load(model_path, map_location=device))
    model.to(device)
    model.eval()
    return model


def draw_hand_skeleton(image_bgr, hand_landmarks):
    h, w, _ = image_bgr.shape
    pts = [(int(lm.x * w), int(lm.y * h)) for lm in hand_landmarks]

    for start_idx, end_idx in HAND_CONNECTIONS:
        cv2.line(image_bgr, pts[start_idx], pts[end_idx], (0, 255, 0), 3)

    for x, y in pts:
        cv2.circle(image_bgr, (x, y), 5, (0, 0, 255), -1)


def get_hand_bbox(frame_shape, hand_landmarks, padding=1.3):
    h, w, _ = frame_shape
    xs = [lm.x * w for lm in hand_landmarks]
    ys = [lm.y * h for lm in hand_landmarks]

    x_min, x_max = min(xs), max(xs)
    y_min, y_max = min(ys), max(ys)

    cx = (x_min + x_max) / 2.0
    cy = (y_min + y_max) / 2.0
    side = max(x_max - x_min, y_max - y_min) * padding

    x1 = max(0, int(cx - side / 2))
    y1 = max(0, int(cy - side / 2))
    x2 = min(w, int(cx + side / 2))
    y2 = min(h, int(cy + side / 2))

    if (x2 - x1) < 20 or (y2 - y1) < 20:
        return None
    return x1, y1, x2, y2


def main():
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Chargement du modèle sur : {device}")
    model = load_model(MODEL_PATH, len(CLASS_NAMES), device)

    hand_model_path = hf_hub_download(
        repo_id="litert-community/MediaPipe-HandLandmarker-Full",
        filename="hand_landmarker.task",
    )

    base_options = python.BaseOptions(model_asset_path=hand_model_path)
    options = vision.HandLandmarkerOptions(
        base_options=base_options,
        num_hands=1,
        min_hand_detection_confidence=0.6,
    )
    detector = vision.HandLandmarker.create_from_options(options)

    preprocess = transforms.Compose([
        transforms.Resize((224, 224)),
        transforms.ToTensor(),
        transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
    ])

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        print("Erreur : impossible d'ouvrir la webcam.")
        return

    probs_history = deque(maxlen=SMOOTHING_WINDOW)
    print("Appuie sur 'q' pour quitter.")

    while True:
        loop_start = time.perf_counter()
        ret, frame = cap.read()
        if not ret:
            break

        frame = cv2.flip(frame, 1)
        h, w, _ = frame.shape
        frame_rgb_raw = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

        # 1. Détection de la main avec MediaPipe Tasks
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=frame_rgb_raw)
        result = detector.detect(mp_image)

        stable_label = "none"
        conf_val = 0.0
        inf_ms = 0.0
        probs_list = [0.0] * len(CLASS_NAMES)

        if result.hand_landmarks:
            landmarks = result.hand_landmarks[0]
            bbox = get_hand_bbox(frame.shape, landmarks, PADDING)

            if bbox is not None:
                # 2. Dessiner le squelette sur frame puis recadrer
                draw_hand_skeleton(frame, landmarks)
                x1, y1, x2, y2 = bbox
                crop_bgr = frame[y1:y2, x1:x2]
                crop_rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)

                # 3. Classification du crop avec MobileNetV2
                input_tensor = preprocess(Image.fromarray(crop_rgb)).unsqueeze(0).to(device)

                inf_start = time.perf_counter()
                with torch.no_grad():
                    outputs = model(input_tensor)
                    probs = torch.softmax(outputs, dim=1)[0]
                inf_ms = (time.perf_counter() - inf_start) * 1000

                # 4. Lissage par moyenne des probabilités
                probs_history.append(probs.cpu().numpy())
                avg_probs = np.mean(probs_history, axis=0)

                pred_idx = int(np.argmax(avg_probs))
                conf_val = float(avg_probs[pred_idx])
                probs_list = avg_probs * 100

                if conf_val >= CONFIDENCE_THRESHOLD:
                    stable_label = CLASS_NAMES[pred_idx]
                else:
                    stable_label = "Incertain"

                box_color = (0, 255, 0) if stable_label != "Incertain" else (0, 165, 255)
                cv2.rectangle(frame, (x1, y1), (x2, y2), box_color, 2)
        else:
            probs_history.clear()

        counter_move = COUNTER_MOVES.get(stable_label, "---")
        total_ms = (time.perf_counter() - loop_start) * 1000

        # Affichage HUD
        label_color = (0, 255, 0) if stable_label not in ("Incertain", "none") else (0, 165, 255)
        cv2.putText(frame, f"Joueur : {stable_label} ({conf_val*100:.1f}%)", (20, 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.9, label_color, 2)
        cv2.putText(frame, f"IA joue : {counter_move}", (20, 85),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 0), 3)

        for i, name in enumerate(CLASS_NAMES):
            cv2.putText(frame, f"{name}: {probs_list[i]:.1f}%", (20, 140 + i * 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 0), 2)

        cv2.putText(frame, f"Inf: {inf_ms:.1f} ms | Total: {total_ms:.1f} ms", (20, h - 20),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200, 200, 200), 2)

        cv2.imshow("Rock-Paper-Scissors Real-Time AI (Skeleton + MobileNetV2)", frame)

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    detector.close()
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()