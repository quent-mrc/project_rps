# RPS AI Studio — Real-Time Rock-Paper-Scissors

A desktop application (**PySide6**) for real-time Rock-Paper-Scissors gesture recognition combining **MediaPipe HandLandmarker** (hand detection and skeleton tracking) and **MobileNetV2 / PyTorch** (classification).

---

## Features & Modes

- **Impossible Mode (Live)**: The AI continuously analyzes your hand and instantly displays the winning move thanks to low-latency inference.
- **Duel Mode (3-2-1)**: Interactive matches with a countdown, a random AI move on *SHOOT*, and score tracking.
- **Lab / Debug Mode**: Displays the MediaPipe hand skeleton, real-time probabilities for each class (`paper`, `rock`, `scissors`), and latency metrics (`Inf` / `Total`).
- **Multithreaded Architecture (`QThread`)**: Webcam capture and inference run in a dedicated thread (`VisionWorker`) to keep the UI completely smooth.

---

## Tech Stack

- **GUI**: PySide6 (Qt6) + QSS stylesheet (`ui/styles/theme.qss`)
- **Vision & Hand Detection**: OpenCV, MediaPipe Tasks (`HandLandmarker`)
- **Classification**: PyTorch, Torchvision (`MobileNetV2` fine-tuned on 3 classes)
- **Processing**: NumPy, Pillow, Hugging Face Hub (automatic download of `hand_landmarker.task` on first launch)

---

## Installation

### 1. Clone the repository
```bash
git clone [https://github.com/quent-mrc/project_rps.git](https://github.com/quent-mrc/project_rps.git)
cd project_rps
