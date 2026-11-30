"""Turn a finished post (one image or a carousel) into a 9:16 Reel MP4 with a music track baked in.

The Instagram API can't attach songs from Instagram's music library, so the audio is part of the video.
Tracks live in music/ (royalty-free / original). The editor can add tracks by replying to a reel with audio.
"""
import shutil
import subprocess
import tempfile
import zlib
from pathlib import Path
from PIL import Image, ImageFilter, ImageEnhance
from .config import ROOT

MUSIC = ROOT / "music"
W, H, FPS = 1080, 1920, 30
SINGLE_SECONDS = 9.0      # long enough to read a headline and the caption start
SLIDE_SECONDS = 3.5


def _ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def tracks():
    return sorted(p for p in MUSIC.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".aac", ".ogg", ".wav", ".opus"))


def pick_track(d):
    """Track for this draft: "music" field (file name or mood word like "comedy"), else rotate by id + music_index."""
    all_ = tracks()
    if not all_:
        return None
    want = (d.get("music") or "").strip().lower()
    if want:
        hits = [t for t in all_ if want in t.name.lower()]
        if hits:
            return hits[d.get("music_index", 0) % len(hits)]
    return all_[(zlib.crc32(d["id"].encode()) + d.get("music_index", 0)) % len(all_)]


def _frame(img_path, out_path):
    """Post centered on a 9:16 canvas over a blurred, darkened copy of itself."""
    im = Image.open(img_path).convert("RGB")
    bg = im.copy()
    s = max(W / bg.width, H / bg.height)
    bg = bg.resize((round(bg.width * s), round(bg.height * s)), Image.LANCZOS)
    l, t = (bg.width - W) // 2, (bg.height - H) // 2
    bg = bg.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(40))
    bg = ImageEnhance.Brightness(bg).enhance(0.55)
    fg = im.resize((W, round(im.height * W / im.width)), Image.LANCZOS)
    bg.paste(fg, (0, (H - fg.height) // 2))
    bg.save(out_path, "PNG")


def make(image_paths, out_path, track=None, start=0.0):
    """image_paths: one image or up to 10 slides. Returns out_path. track=None makes a silent video."""
    image_paths = [Path(p) for p in image_paths][:10]
    per = SINGLE_SECONDS if len(image_paths) == 1 else SLIDE_SECONDS
    total = per * len(image_paths)
    frames = int(per * FPS)
    ff = _ffmpeg()
    with tempfile.TemporaryDirectory() as tmp:
        inputs, chains = [], []
        for i, p in enumerate(image_paths):
            fp = Path(tmp) / f"f{i}.png"
            _frame(p, fp)
            inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{per}", "-i", str(fp)]
            # slow push-in; upscale first so the zoom doesn't wobble
            chains.append(f"[{i}:v]scale={W * 2}:{H * 2},zoompan=z='1+0.05*on/{frames}':d=1:"
                          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps={FPS},setsar=1[v{i}]")
        n = len(image_paths)
        chains.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0,format=yuv420p[v]")
        cmd = [ff, "-y", "-loglevel", "error", *inputs]
        maps = ["-map", "[v]"]
        if track:
            cmd += ["-ss", f"{start}", "-i", str(track)]
            chains.append(f"[{n}:a]atrim=0:{total},asetpts=PTS-STARTPTS,afade=t=in:d=0.2,"
                          f"afade=t=out:st={max(total - 1.2, 0)}:d=1.2,aresample=44100[a]")
            maps += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
        else:  # Instagram is happier with an audio stream present
            cmd += ["-f", "lavfi", "-t", f"{total}", "-i", "anullsrc=r=44100:cl=stereo"]
            maps += ["-map", f"{n}:a", "-c:a", "aac", "-b:a", "64k"]
        cmd += ["-filter_complex", ";".join(chains), *maps, "-t", f"{total}",
                "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-profile:v", "high", "-r", str(FPS),
                "-movflags", "+faststart", str(out_path)]
        subprocess.run(cmd, check=True)
    return out_path


def save_track(raw, name_hint):
    """Store an audio file the editor sent, converted to mp3, and return its path."""
    MUSIC.mkdir(exist_ok=True)
    stem = "".join(c for c in Path(name_hint).stem if c.isalnum() or c in "-_ ").strip().replace(" ", "-")[:40] \
        or "track"
    out = MUSIC / f"user-{stem}.mp3"
    k = 2
    while out.exists():
        out = MUSIC / f"user-{stem}-{k}.mp3"; k += 1
    with tempfile.NamedTemporaryFile(suffix=Path(name_hint).suffix or ".bin") as f:
        f.write(raw); f.flush()
        subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", f.name, "-vn", "-t", "90",
                        "-c:a", "libmp3lame", "-b:a", "160k", str(out)], check=True)
    return out


def mix_premade(video, out_path, track=None, start=0.0):
    """A reel made in advance (tools/reelfx) whose audio holds only sound effects: lay the song under them."""
    if not track:
        shutil.copyfile(video, out_path)
        return out_path
    probe = subprocess.run([_ffmpeg(), "-i", str(video)], capture_output=True, text=True).stderr
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", probe)
    total = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 15.0
    subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-i", str(video), "-ss", f"{start}", "-i", str(track),
                    "-filter_complex",
                    f"[1:a]atrim=0:{total},asetpts=PTS-STARTPTS,volume=0.55,afade=t=in:d=0.2,"
                    f"afade=t=out:st={max(total - 1.2, 0)}:d=1.2,aresample=44100[m];"
                    "[0:a]aresample=44100[s];[s][m]amix=inputs=2:duration=first:normalize=0[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", str(out_path)], check=True)
    return out_path
