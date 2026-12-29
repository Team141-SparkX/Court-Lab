import re
from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, PositiveInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_ENV = BACKEND_DIR.parent / ".env"
DEV_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_ENV, env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    app_name: str = "CourtLab API"
    app_env: Literal["development", "testing", "production"] = "development"
    debug: bool = False
    database_url: str = "sqlite:///./data/courtlab.db"
    frontend_url: str = DEV_ORIGINS[0]
    max_video_size_mb: PositiveInt = 50
    upload_dir: Path = Field(default=BACKEND_DIR / "uploads", exclude=True)
    max_video_duration_seconds: PositiveInt = 30

    pose_model_path: Path = Field(default=Path("models/pose_landmarker_lite.task"), exclude=True)

    pose_output_dir: Path = Field(default=Path("outputs/poses"), exclude=True)
    pose_target_fps: PositiveInt = Field(default=10, exclude=True)
    max_concurrent_pose_analyses: PositiveInt = Field(default=1, exclude=True)

    overlay_output_dir: Path = Field(default=Path("outputs/overlays"), exclude=True)
    pose_min_visibility: float = Field(default=0.5, ge=0, le=1, exclude=True)
    overlay_interpolation_enabled: bool = Field(default=True, exclude=True)
    max_concurrent_overlay_jobs: PositiveInt = Field(default=1, exclude=True)

    @field_validator("upload_dir", "pose_model_path", "pose_output_dir", "overlay_output_dir")
    @classmethod
    def resolve_backend_path(cls, value: Path) -> Path:
        return (BACKEND_DIR / value).resolve()

    @model_validator(mode="after")
    def separate_outputs(self) -> "Settings":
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
