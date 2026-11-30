"""Add synthesized sound effects (pop, click, tick, whoosh, sting, boom) to a rendered reel.
usage: python sfx.py video.mp4 out.mp4   (reads video.sfx.json written by render.js)
The output carries only the effects; the bot mixes the music in (bot/reel.py), so the song can be swapped."""
import json, subprocess, sys
import numpy as np

SR = 44100
rng = np.random.default_rng(3)


def env(n, a, d):
    t = np.arange(n) / SR
    return np.minimum(t / max(a, 1e-4), 1) * np.exp(-t / d)


def tone(f0, f1, dur, a=0.002, d=0.05, kind="sine"):
    n = int(dur * SR); t = np.arange(n) / SR
    f = f0 + (f1 - f0) * t / dur
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) if kind == "sine" else np.sign(np.sin(ph)) * 0.5
    return x * env(n, a, d)


def noise(dur, d, lo=0.0):
    n = int(dur * SR)
    x = rng.uniform(-1, 1, n)
    if lo:
        x = x - np.convolve(x, np.ones(int(lo)) / lo, "same")
    return x * env(n, 0.002, d)


def make(kind):
    if kind == "pop":
        return 0.6 * tone(900, 1500, 0.09, d=0.025)
    if kind == "pop2":
        return 0.6 * tone(700, 1100, 0.12, d=0.04) + 0.4 * tone(1400, 1800, 0.12, d=0.03)
    if kind == "click":
        return 0.5 * noise(0.03, 0.004, lo=4) + 0.3 * tone(2000, 1800, 0.03, d=0.006)
    if kind == "tick":
        return 0.35 * tone(1800, 1800, 0.04, d=0.01)
    if kind == "whoosh":
        n = int(0.45 * SR); t = np.arange(n) / SR
        x = rng.uniform(-1, 1, n)
        x = np.convolve(x, np.ones(18) / 18, "same")
        return 0.9 * x * np.sin(np.pi * t / 0.45) ** 2
    if kind == "boom":
        x = 0.9 * tone(110, 40, 0.6, d=0.18)
        nz = noise(0.3, 0.05, lo=30); x[:len(nz)] += 0.3 * nz
        return x
    if kind == "sting":   # news-bulletin hit: low brass-ish chord + rising tone
        x = sum(tone(f, f, 1.2, a=0.01, d=0.45, kind="sq") for f in (147, 220, 294, 370)) * 0.35
        x[:int(0.25 * SR)] += 0.4 * tone(600, 1200, 0.25, d=0.2)
        x[:SR] += 0.5 * tone(70, 45, 1.0, d=0.3)
        return x
    raise ValueError(kind)


def main(video, out):
    meta = json.load(open(video.replace(".mp4", ".sfx.json")))
    n = int(meta["duration"] * SR) + SR
    buf = np.zeros(n)
    for e in meta["sfx"]:
        x = make(e["type"]); i = int(e["t"] * SR)
        buf[i:i + len(x)] += x[: n - i]
    buf = buf / max(1e-9, np.abs(buf).max()) * 0.7
    raw = (np.repeat(buf[:, None], 2, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "-",
                    "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
                    "-movflags", "+faststart", out], input=raw, check=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
