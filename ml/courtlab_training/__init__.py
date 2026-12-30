"""Offline, participant-independent THETIS research."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
REPORT = ART / "training_reports"
MODELS = ART / "models"
FIGURES = ART / "figures"
SEED = 2026
VERSION = "1.0.0"
