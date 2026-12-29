"""Run from backend with python scripts/download_pose_model.py."""
import shutil
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.computer_vision.pose_processor import ModelUnavailable, create_landmarker
from app.core.config import Settings

URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)


def setup_model(target: Path):
    try:
        with create_landmarker(target):
            print("Existing pose model loaded successfully. No download needed.")
            return
    except ModelUnavailable:
        pass

    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete_on_close=False) as temp:
        with urlopen(URL, timeout=30) as response:
            shutil.copyfileobj(response, temp)
        temp.close()
        candidate = Path(temp.name)
        with create_landmarker(candidate):
            pass
        candidate.replace(target)
    print("Pose Landmarker Lite downloaded and validated successfully.")


if __name__ == "__main__":
    try:
        setup_model(Settings().pose_model_path)
    except ModelUnavailable:
        sys.exit("Downloaded model could not be loaded. Check the model and MediaPipe installation.")
    except OSError as error:
        sys.exit(f"Model setup failed. Check network access and directory permissions. {error}")
