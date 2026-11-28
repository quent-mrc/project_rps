import random
import shutil
from pathlib import Path

# ==========================================
# CONFIGURATION
# ==========================================
SOURCE_DIR = Path("dataset")
OUTPUT_DIR = Path("dataset_split_v2")
BLOCK_SIZE = 20          # 20 frames consécutives restent ensemble
TRAIN_RATIO = 0.70
VAL_RATIO = 0.15
SEED = 42

EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
# ==========================================


def split_by_blocks():
    if not SOURCE_DIR.exists():
        print(f"Erreur : le dossier '{SOURCE_DIR}' est introuvable.")
        return

    random.seed(SEED)
    if OUTPUT_DIR.exists():
        shutil.rmtree(OUTPUT_DIR)

    classes = sorted([d for d in SOURCE_DIR.iterdir() if d.is_dir()])
    if not classes:
        print(f"Aucun sous-dossier trouvé dans '{SOURCE_DIR}'.")
        return

    for class_dir in classes:
        class_name = class_dir.name
        images = sorted([
            f for f in class_dir.iterdir()
            if f.is_file() and f.suffix.lower() in EXTENSIONS
        ])

        if not images:
            print(f"[Attention] Aucune image trouvée dans '{class_name}'.")
            continue

        # Regrouper en blocs chronologiques de BLOCK_SIZE images
        blocks = [images[i:i + BLOCK_SIZE] for i in range(0, len(images), BLOCK_SIZE)]
        random.shuffle(blocks)

        n_blocks = len(blocks)
        train_end = int(n_blocks * TRAIN_RATIO)
        val_end = train_end + int(n_blocks * VAL_RATIO)

        splits = {
            "train": [img for b in blocks[:train_end] for img in b],
            "val":   [img for b in blocks[train_end:val_end] for img in b],
            "test":  [img for b in blocks[val_end:] for img in b],
        }

        for split_name, files in splits.items():
            target_dir = OUTPUT_DIR / split_name / class_name
            target_dir.mkdir(parents=True, exist_ok=True)
            for img_path in files:
                shutil.copy2(img_path, target_dir / img_path.name)

        print(
            f"{class_name:10s} | train: {len(splits['train']):4d} | "
            f"val: {len(splits['val']):4d} | test: {len(splits['test']):4d}"
        )

    print(f"\nTerminé ! Compresse '{OUTPUT_DIR}' en .zip et ré-entraîne sur Colab.")


if __name__ == "__main__":
    split_by_blocks()