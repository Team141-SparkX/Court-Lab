import re
from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, PositiveInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.schemas.scoring import Policy as ScoringPolicy

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_ENV = BACKEND_DIR.parent / ".env"
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173", "http://127.0.0.1:3000")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV, env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    app_name: str = "CourtLab API"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    retention_seconds: PositiveInt = Field(default=3600, exclude=True)
    database_url: str = "sqlite:///./data/courtlab.db"
    frontend_url: str = DEV_ORIGINS[0]
    max_video_size_mb: PositiveInt = 50
    upload_dir: Path = Field(default=BACKEND_DIR / "uploads", exclude=True)
    max_video_duration_seconds: PositiveInt = 30

    analysis_output_dir: Path = Field(default=Path("outputs/analysis"), exclude=True)
    ml_enabled: bool = Field(default=False, exclude=True)
    ml_model_path: Path = Field(default=Path("../ml/artifacts/models/forehand_classifier.joblib"), exclude=True)

    pose_model_path: Path = Field(default=Path("models/pose_landmarker_lite.task"), exclude=True)

    pose_output_dir: Path = Field(default=Path("outputs/poses"), exclude=True)
    pose_target_fps: PositiveInt = Field(default=10, exclude=True)
    max_concurrent_pose_analyses: PositiveInt = Field(default=1, exclude=True)

    overlay_output_dir: Path = Field(default=Path("outputs/overlays"), exclude=True)
    pose_min_visibility: float = Field(default=0.5, ge=0, le=1, exclude=True)
    overlay_interpolation_enabled: bool = Field(default=True, exclude=True)
    max_concurrent_overlay_jobs: PositiveInt = Field(default=1, exclude=True)

    measurement_output_dir: Path = Field(default=Path("outputs/measurements"), exclude=True)
    measurement_min_visibility: float = Field(default=0.6, ge=0, le=1, exclude=True)
    measurement_min_separation_ratio: float = Field(default=0.025, gt=0, le=1, exclude=True)
    measurement_max_wrist_gap_ms: PositiveInt = Field(default=200, exclude=True)

    reference_profile_dir: Path = Field(default=Path("reference_profiles"), exclude=True)
    score_output_dir: Path = Field(default=Path("outputs/scores"), exclude=True)
    scoring_policy: ScoringPolicy = Field(default_factory=ScoringPolicy, exclude=True)

    evaluation_output_dir: Path = Field(default=Path("outputs/evaluations"), exclude=True)
    evaluation_min_coverage: float = Field(default=0.6, ge=0, le=1, exclude=True)
    evaluation_min_frames: int = Field(default=3, ge=3, exclude=True)
    evaluation_min_duration_ms: PositiveInt = Field(default=80, exclude=True)
    evaluation_min_phase_reliability: float = Field(default=0.35, ge=0, le=1, exclude=True)
    evaluation_max_interpolation: float = Field(default=0.2, ge=0, le=1, exclude=True)
    evaluation_angle_tolerance: float = Field(default=3, ge=0, allow_inf_nan=False, exclude=True)
    phase_output_dir: Path = Field(default=Path("outputs/phases"), exclude=True)
    phase_smoothing_ms: PositiveInt = Field(default=65, le=500, exclude=True)
    phase_max_gap_ms: PositiveInt = Field(default=150, le=300, exclude=True)
    phase_min_speed: float = Field(default=1.8, gt=0, allow_inf_nan=False, exclude=True)
    phase_min_amplitude: float = Field(default=0.65, gt=0, allow_inf_nan=False, exclude=True)
    phase_min_sustain_ms: PositiveInt = Field(default=75, exclude=True)
    phase_stable_ms: PositiveInt = Field(default=120, exclude=True)
    phase_competition_ratio: float = Field(default=0.78, gt=0, le=1, exclude=True)

    @field_validator(
        "upload_dir", "pose_model_path", "pose_output_dir", "overlay_output_dir",
        "measurement_output_dir", "phase_output_dir", "evaluation_output_dir", "score_output_dir",
        "reference_profile_dir", "analysis_output_dir", "ml_model_path",
    )
    @classmethod
    def resolve_backend_path(cls, value: Path) -> Path:
        return (BACKEND_DIR / value).resolve()

    @model_validator(mode="after")
    def separate_outputs(self) -> "Settings":
        sources = (self.upload_dir, self.measurement_output_dir, self.pose_output_dir,
                   self.phase_output_dir, self.overlay_output_dir, self.evaluation_output_dir)
        if self.analysis_output_dir in (*sources, self.score_output_dir, self.reference_profile_dir):
            raise ValueError("Keep combined analysis separate from its inputs")
        if (self.score_output_dir in sources or self.reference_profile_dir in sources
                or self.score_output_dir == self.reference_profile_dir):
            raise ValueError("Scoring storage must be separate from reference and analysis inputs")
        if self.evaluation_output_dir in (self.phase_output_dir, self.pose_output_dir,
                                           self.measurement_output_dir, self.upload_dir, self.overlay_output_dir):
            raise ValueError("Evaluation storage must be separate from inputs")
        if self.measurement_output_dir == self.pose_output_dir:
            raise ValueError("Measurement storage must be separate from poses")
        if self.overlay_output_dir == self.upload_dir:
            raise ValueError("Overlay storage must be separate from uploads")
        return self

    @field_validator("frontend_url")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        # Check the raw input before URL parsing can remove paths like /../.
        if not re.fullmatch(r"https?://[^/\\?#@*%\s]+/?", value, re.IGNORECASE):
            raise ValueError("Use an HTTP or HTTPS origin with no credentials or path")
        return str(AnyHttpUrl(value)).rstrip("/")

    @model_validator(mode="after")
    def check_production_origin(self) -> "Settings":
        if self.app_env == "production":
            host = AnyHttpUrl(self.frontend_url).host.strip("[]").rstrip(".")
            try:
                address = ip_address(host)
            except ValueError:
                local = host == "localhost" or host.endswith(".localhost")
            else:
                if address.version == 6 and address.ipv4_mapped:
                    address = address.ipv4_mapped
                local = address.is_loopback or address.is_unspecified
            if local:
                raise ValueError("Production requires a non-local frontend origin")
        return self

    @property
    def cors_origins(self) -> list[str]:
        origins = [self.frontend_url]
        if self.app_env == "development":
            origins.extend(origin for origin in DEV_ORIGINS if origin != self.frontend_url)
        return origins
