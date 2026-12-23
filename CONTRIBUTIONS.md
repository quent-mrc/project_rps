# Individual Contributions — SHIFU-AI

Team: So Oyama, Sami Khelfa-Sahel, Quentin Maurice
Course: Introduction to Image Recognition AI & Robotics Lab (NCKU × NIT Kagawa), December 2026

| Member | Role | Main contributions | Presentation part |
|---|---|---|---|
| **So Oyama** | Data & evaluation | Recorded webcam sessions (rock / paper / scissors, both hands, varied angles and lighting); live edge-case testing; evaluation of the model versions; presentation assets | Problem framing, dataset, data governance (slides 1–4) |
| **Sami Khelfa-Sahel** | Vision & machine learning | Dataset pipeline (frame extraction, blur filter, MediaPipe hand crop, session split); MobileNetV2 fine-tuning on Google Colab; 3D skeleton finger-ratio rule and CNN + skeleton fusion; threshold calibration and evaluation script (`eval_geo.py`); live tests that drove versions V1 to V5 | Pipeline, model, evolution V1–V5, results, failure analysis (slides 5–10) |
| **Quentin Maurice** | Application & game AI | PySide6 desktop application with the vision engine in its own thread; integration of the inference engine (`rps_engine.py`); Psychologist mode (Markov chains, order 1 and 2); Minus One two-hand mode; French voice clips, countdown timing and sound effects; project repository | App and game modes, live demo, responsible AI, team, conclusion (slides 11–15) |

## A collective project

Everyone worked on every part of SHIFU-AI. The table above shows each member's main responsibility, not a strict division of the work:

- All three of us recorded data, ran live play tests and reported failure cases.
- Key design decisions (hand detection before classification, the 3D skeleton fusion, the split by recording session, the fair "Psychologist" AI) were discussed and agreed together.
- Model versions V1 to V5 came from this shared loop: test the game together, find what breaks, fix it, test again.
- The slides, the executive brief and the backup demo video were prepared by all three of us.
