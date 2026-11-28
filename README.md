# RPS AI Studio — Rock-Paper-Scissors en Temps Réel

Application desktop (**PySide6**) de reconnaissance de gestes Pierre-Feuille-Ciseaux en temps réel combinant **MediaPipe HandLandmarker** (détection et squelette de la main) et **MobileNetV2 / PyTorch** (classification).

---

## Fonctionnalités & Modes

- **Mode Impossible (Live)** : l'IA analyse la main en continu et affiche instantanément le coup gagnant grâce à une faible latence d'inférence.
- **Mode Duel (3-2-1)** : parties interactives avec compte à rebours, coup aléatoire de l'IA au moment du *SHOOT* et suivi du score.
- **Mode Labo / Debug** : affichage du squelette MediaPipe, probabilités en temps réel pour chaque classe (`paper`, `rock`, `scissors`) et mesure de la latence (`Inf` / `Total`).
- **Architecture multithreadée (`QThread`)** : la capture webcam et l'inférence tournent dans un thread dédié (`VisionWorker`) pour garder l'interface parfaitement fluide.

---

## Stack technique

- **Interface graphique** : PySide6 (Qt6) + feuille de style QSS (`ui/styles/theme.qss`)
- **Vision & détection de main** : OpenCV, MediaPipe Tasks (`HandLandmarker`)
- **Classification** : PyTorch, Torchvision (`MobileNetV2` fine-tuné sur 3 classes)
- **Traitement** : NumPy, Pillow, Hugging Face Hub (téléchargement automatique de `hand_landmarker.task` au premier lancement)

---

## Installation

### 1. Cloner le dépôt
```bash
git clone [https://github.com/quent-mrc/project_rps.git](https://github.com/quent-mrc/project_rps.git)
cd project_rps
```

### 2. Créer et activer l'environnement virtuel
```bash
python -m venv .venv
```

- **Windows (CMD)** :
  ```cmd
  .venv\Scripts\activate.bat
  ```
- **Windows (PowerShell)** :
  ```powershell
  .\.venv\Scripts\Activate.ps1
  ```
- **Windows (Git Bash) / Linux / macOS** :
  ```bash
  source .venv/Scripts/activate   # Git Bash
  source .venv/bin/activate       # Linux / macOS
  ```

### 3. Installer les dépendances
```bash
pip install -r requirements.txt
```

---

## Lancement

Assurez-vous que le modèle entraîné `mobilenetv2_rps_mp.pth` est bien présent dans `models/`, puis lancez :

```bash
python main.py
```

*(Au tout premier lancement, `hand_landmarker.task` est téléchargé automatiquement via `huggingface_hub`.)*

---

## Structure du projet

```text
project_rps/
├── main.py                      # Point d'entrée de l'application
├── config.py                    # Paramètres globaux (chemins, seuils, classes)
├── requirements.txt             # Dépendances Python
├── core/
│   ├── __init__.py
│   └── vision_worker.py         # Thread webcam + MediaPipe + inférence MobileNetV2
├── ui/
│   ├── __init__.py
│   ├── main_window.py           # Fenêtre principale et logique des 3 modes
│   └── styles/
│       └── theme.qss            # Feuille de style Qt (thème sombre)
├── models/
│   └── mobilenetv2_rps_mp.pth   # Poids du modèle MobileNetV2 entraîné
└── data_prep/                   # Scripts de préparation du dataset et prototype OpenCV
    ├── extract_all.py
    ├── split_block.py
    └── live_rps_mediapipe.py
```

---

## Configuration rapide

Les paramètres principaux sont centralisés dans `config.py` :
- `CONFIDENCE_THRESHOLD` (`0.65`) : seuil minimal de confiance pour valider une prédiction.
- `SMOOTHING_WINDOW` (`5`) : nombre de frames utilisées pour lisser les probabilités.
- `PADDING` (`1.3`) : marge appliquée autour de la boîte englobante de la main avant classification.