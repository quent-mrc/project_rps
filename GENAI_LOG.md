# Generative AI Usage Log — SHIFU-AI

We used generative AI as a technical assistant to speed up boilerplate coding, debugging. All project framing, experimental design, data collection, live testing, UX direction, feature selection, and final validation were carried out by the team. Every suggestion from AI tools was run, tested live, and either refined or rejected based on our own observations.

## Log

| Date | Tool | What we asked for help with | What the team did |
|---|---|---|---|
| 2026-11-04 | Claude | Drafting the capture and split scripts from our specification | Designed the recording protocol, recorded every image, tuned the blur threshold, and verified that no session appeared in two splits |
| 2026-11-11 | Claude | Debugging the Colab training notebook (optimizer reset, class order) | Ran all training on Colab, compared versions, and identified in live tests that "rock" was never recognised |
| 2026-11-18 | Claude | Implementing MediaPipe hand cropping and the 3D finger-ratio rule (V3–V5) | Identified failure cases live (distance, face in frame, side-view paper), recorded targeted sessions, calibrated thresholds on our validation set, and chose the fusion strategy |
| 2026-12-2 | Claude | Packaging the model into an inference engine (`rps_engine.py`) | Integrated the engine into the desktop app, verified parity with standalone tests, and validated CPU latency |
| 2026-12-2 | Gemini | Scaffolding the PySide6 desktop app, custom SVG icons, and SFX pipeline | Directed the visual overhaul (replaced generic styling/emojis with a minimal studio interface, removed HUD clutter), designed the Bot Studio customization workflow, and tested all UI interactions locally |
| 2026-12-9 | Gemini | Implementing the Markov "Psychologist" bot and 2-hand Minus One mode | Selected the game modes to build, defined the fairness rule (move locked before "Shoot!"), validated 2-hand detection live, and iterated on usability |
| 2026-12-9 | Gemini | Debugging live gameplay timing and countdown detection | Diagnosed countdown fist inertia during live playtesting, proposed pausing detection during "Rock, Paper, Scissors…" until just before "Shoot!" with a smoothing buffer reset, and tuned the rhythm in live play |

## What AI did not do

- **No data generation or labelling:** every image in the dataset comes from our own webcam recordings.
- **No fabricated metrics:** all accuracy, error, and latency figures come from our own runs.
- **No autonomous design decisions:** we drove every architectural and UX choice, tested each change in live gameplay, and rejected or reworked suggestions that did not hold up in practice.
