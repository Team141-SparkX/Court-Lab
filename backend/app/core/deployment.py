"""Single-worker production storage and request admission."""
import asyncio
from contextlib import asynccontextmanager, suppress
import logging
import re
from time import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse

from app.core.config import BACKEND_DIR

RUNTIME = BACKEND_DIR / "runtime"
FOLDERS = {
    "upload_dir": "uploads", "pose_output_dir": "poses", "overlay_output_dir": "overlays",
    "measurement_output_dir": "measurements", "phase_output_dir": "phases",
    "evaluation_output_dir": "evaluations", "analysis_output_dir": "analysis",
    "score_output_dir": "scores",
}
SESSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
TEMP = re.compile(r"tmp[a-z0-9_]{8}(?:[.]tmp)?")


def production_settings(settings):
    # Never derive deletion targets from user-configurable development paths.
    paths = {key: RUNTIME / name for key, name in FOLDERS.items()}
    if any(path.resolve() != path for path in [RUNTIME, *paths.values()]):
        raise ValueError("Production storage must not contain links")
    return settings.model_copy(update=paths)


def managed_files():
    for name in FOLDERS.values():
        folder = RUNTIME / name
        if not folder.is_dir() or folder.resolve() != folder:
            continue
        for path in folder.iterdir():
            if path.is_symlink() or path.is_junction():
                continue
            if path.is_dir() and SESSION.fullmatch(path.name):
                for child in path.iterdir():
                    if child.is_file() and not child.is_symlink() and (
                        re.fullmatch(r"(left|right)(-(unselected|[a-f0-9]{64}))?[.]json", child.name)
                        or TEMP.fullmatch(child.name)
                    ):
                        yield child, path.name
                with suppress(OSError):
                    path.rmdir()  # Only if empty.
            elif path.is_file():
                uid, _, suffix = path.name.partition(".")
                if SESSION.fullmatch(uid) and suffix in ("mp4", "json", "status.json", "result.json"):
                    yield path, uid
                elif TEMP.fullmatch(path.name):
                    yield path, None


def expire(seconds):
    cutoff = time() - seconds
    files = list(managed_files())
    # Retain the entire session until the newest generated artifact expires.
    recent = {uid for path, uid in files if uid and path.stat().st_mtime > cutoff}
    for path, uid in files:
        if uid not in recent and path.stat().st_mtime <= cutoff:
            path.unlink(missing_ok=True)
            if SESSION.fullmatch(path.parent.name):
                with suppress(OSError):
                    path.parent.rmdir()


class Demo:
    """ASGI calls include streaming responses and FastAPI background tasks."""

    def __init__(self, settings):
        self.settings = settings
        self.active = 0
        self.writing = False

    async def sweep(self, app):
        seconds = self.settings.retention_seconds
        while True:
            # No await between idle check and deletion on the one event loop.
            if not self.active and not app.state.analysis_jobs:
                try:
                    expire(seconds)
                except OSError:
                    logging.warning("Temporary session cleanup will retry")
            await asyncio.sleep(min(60, seconds))

    @asynccontextmanager
    async def lifespan(self, app):
        task = asyncio.create_task(self.sweep(app))
        try:
            yield
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    def middleware(self, app):
        async def guard(scope, receive, send):
            if scope["type"] != "http" or not scope["path"].startswith("/api/v1/"):
                return await app(scope, receive, send)
            write = scope["method"] == "POST"
            if write:
                headers = Headers(scope=scope)
                length = headers.get("content-length", "")
                limit = 65536  # JSON control messages or multipart framing.
                if scope["path"].rstrip("/") == "/api/v1/videos/upload":
                    limit += self.settings.max_video_size_mb * 1024 * 1024
                if not length.isascii() or not length.isdecimal() or len(length) > 12 or "transfer-encoding" in headers:
                    error = JSONResponse({"detail": "A fixed request length is required."}, 411)
                elif int(length) > limit:
                    error = JSONResponse({"detail": "Request exceeds the demo size limit."}, 413)
                elif self.writing:
                    error = JSONResponse({"detail": "Analysis busy. Please retry shortly."}, 429)
                else:
                    error = None
                if error:
                    return await error(scope, receive, send)
                self.writing = True

            async def private(message):
                if message["type"] == "http.response.start":
                    MutableHeaders(scope=message)["cache-control"] = "private, no-store"
                await send(message)

            self.active += 1
            try:
                await app(scope, receive, private)
            finally:
                self.active -= 1
                if write:
                    self.writing = False
        return guard
