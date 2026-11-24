"""Encode ordered RGB frames to a movie, replacing the output only on success."""
from itertools import chain
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess

from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image


def write_movie(path, images, fps=20, quality="fine"):
    path = Path(path)
    codec = {".avi": "mjpeg", ".mp4": "libx264", ".ogv": "libtheora"}.get(path.suffix.lower())
    if not codec or not 0 < fps <= 1000:
        raise ValueError("use .avi, .mp4 or .ogv and a frame rate in (0, 1000]")
    images = iter(images)
    first = next(images, None)
    if first is None:
        raise ValueError("movie needs at least one frame")
    width, height = first.size
    level = {"coarse": 0, "medium": 1, "fine": 2}[quality]
    settings = {"mjpeg": ["-q:v", str((12, 6, 2)[level])],
                "libx264": ["-crf", str((32, 24, 17)[level])],
                "libtheora": ["-q:v", str((2, 6, 10)[level])]}
    with TemporaryDirectory(dir=path.parent) as tmp:
        dest = Path(tmp) / path.name
        cmd = [get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-f", "rawvideo",
               "-pixel_format", "rgb24", "-video_size", f"{width}x{height}", "-framerate",
               str(fps), "-i", "pipe:0", "-an", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
               "-threads", "1", "-c:v", codec, *settings[codec], str(dest)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
            try:
                for image in chain((first,), images):
                    if image.size != (width, height):
                        raise ValueError("all movie frames must have the same dimensions")
                    process.stdin.write(image.convert("RGB").tobytes())
                process.stdin.close()
            except BaseException:
                process.kill()
                raise
            if process.wait():
                raise ValueError("FFmpeg could not encode the movie")
        dest.replace(path)


def image_movie(path, inputs, **options):
    def frames():
        for source in inputs:
            with Image.open(source) as image:
                yield image.convert("RGB")
    write_movie(path, frames(), **options)
