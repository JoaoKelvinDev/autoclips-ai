"""Processo de render: ``python -m app.studio_art.brick.worker trabalho.json 0,3,5``. Um MP4 por plano, sem som."""

import json
import subprocess  # noqa: S404 - lista de argumentos, sem shell
import sys
from pathlib import Path

import numpy as np


def main() -> None:
    from app.studio_art.brick import audio  # noqa: PLC0415
    from app.studio_art.brick.film import Film  # noqa: PLC0415

    job = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    folder, size, fps = Path(job["folder"]), tuple(job["size"]), job["fps"]
    voice = np.load(folder / "voz.npy")
    film = Film(
        job["script"], job["timing"], size, fps=fps, voice=audio.envelope(voice), samples=job["samples"]
    )
    total = round(film.duration * fps)
    for i in (int(x) for x in sys.argv[2].split(",")):
        s = film.shots[i]
        film.open(i)
        last = i == len(film.shots) - 1
        frames = [
            f for f in range(total) if f / fps >= s["start"] - 1e-6 and (last or f / fps < s["end"] - 1e-6)
        ]
        args = [
            job["ffmpeg"],
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{size[0]}x{size[1]}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            str(folder / f"plano_{i:02d}.mp4"),
        ]
        with subprocess.Popen(args, stdin=subprocess.PIPE) as proc:  # noqa: S603
            for f in frames:
                t = f / fps
                proc.stdin.write(film.caption(film.frame(max(0.0, t - s["start"])), t).tobytes())
                print("q", flush=True)
        if proc.returncode:
            raise SystemExit(f"FFmpeg falhou no plano {i + 1}")


if __name__ == "__main__":
    main()
