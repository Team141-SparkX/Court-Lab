import os
import subprocess
from contextlib import contextmanager
from math import isclose
from pathlib import Path

import imageio_ffmpeg

from app.computer_vision.video_processor import extract_metadata


class EncoderUnavailable(Exception):
    pass


def find_encoder():
    try:
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        result = subprocess.run(
            [exe, "-hide_banner", "-encoders"], capture_output=True, timeout=15, check=True
        )
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise EncoderUnavailable from error
    if b" libx264 " not in result.stdout:
        raise EncoderUnavailable
    return exe


@contextmanager
def encode_mp4(path: Path, source, signature: str):
    """Stream raw OpenCV frames to one silent, fast-start MP4."""
    command = [
        find_encoder(), "-nostdin", "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-video_size", f"{source.width}x{source.height}",
        "-framerate", str(source.fps), "-i", "pipe:0",
        "-an", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2:0:0",
        "-c:v", "libx264", "-threads", os.getenv("COURTLAB_ENCODER_THREADS", "2"), "-preset", "veryfast", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-metadata", f"comment={signature}", "-f", "mp4", str(path),
    ]
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    ) as process:
        try:
            yield process.stdin
            process.stdin.close()
            if process.wait(timeout=60):
                raise RuntimeError("Encoding failed")
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()


def matches_signature(path: Path, signature: str) -> bool:
    """Read the fast-start movie metadata, never the encoded video payload."""
    with path.open("rb") as file:
        while header := file.read(8):
            size = int.from_bytes(header[:4], "big")
            if size < 8 or header[4:] == b"mdat":
                return False
            if header[4:] == b"moov":
                if size > 16_777_216:
                    return False
                metadata = file.read(size - 8)
                return (
                    len(metadata) == size - 8
                    and b"avcC" in metadata
                    and signature.encode() in metadata
                )
            file.seek(size - 8, 1)
    return False


def verify_output(path, source, signature):
    result = extract_metadata(path, source.duration_seconds + 1)
    if (
        result["width"] != source.width + source.width % 2
        or result["height"] != source.height + source.height % 2
        or result["frame_count"] != source.frame_count
        or not isclose(result["fps"], source.fps, rel_tol=0.0001)
        or not matches_signature(path, signature)
    ):
        raise RuntimeError("Invalid encoded video")
    return result
