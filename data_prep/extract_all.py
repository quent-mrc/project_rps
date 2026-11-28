import cv2
import os
import glob

VIDEOS_DIR = "videos"
OUTPUT_DIR = "dataset_brut"
FRAME_STEP = 10   # 1 image extraite toutes les 10 frames (~2,5 photos/sec)
IMG_SIZE = 224    # Format carré standard pour PyTorch

def extract_video(video_path, dest_dir, class_name):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Erreur d'ouverture : {video_path}")
        return

    frame_count = 0
    saved_count = len(os.listdir(dest_dir))
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        if frame_count % FRAME_STEP == 0:
            h, w, _ = frame.shape
            min_dim = min(h, w)
            start_x = (w - min_dim) // 2
            start_y = (h - min_dim) // 2
            
            # Recadrage carré central + redimensionnement
            cropped = frame[start_y:start_y + min_dim, start_x:start_x + min_dim]
            resized = cv2.resize(cropped, (IMG_SIZE, IMG_SIZE))

            filename = os.path.join(dest_dir, f"{class_name}_{saved_count:04d}.jpg")
            cv2.imwrite(filename, resized)
            saved_count += 1

        frame_count += 1

    cap.release()
    print(f" -> {os.path.basename(video_path)} traité (Total dans '{class_name}' : {saved_count} images)")

# Traitement automatique de tous les sous-dossiers
os.makedirs(OUTPUT_DIR, exist_ok=True)

for class_name in os.listdir(VIDEOS_DIR):
    class_folder = os.path.join(VIDEOS_DIR, class_name)
    
    if os.path.isdir(class_folder):
        dest_dir = os.path.join(OUTPUT_DIR, class_name)
        os.makedirs(dest_dir, exist_ok=True)
        
        video_files = glob.glob(os.path.join(class_folder, "*.mp4")) + \
                      glob.glob(os.path.join(class_folder, "*.mov")) + \
                      glob.glob(os.path.join(class_folder, "*.mkv"))
        
        print(f"\nTraitement du dossier '{class_name}' ({len(video_files)} vidéos trouvées)...")
        for video_path in video_files:
            extract_video(video_path, dest_dir, class_name)

print("\nExtraction globale terminée dans 'dataset_brut/'.")