"""Original, royalty-free background tracks for Reels, synthesized from scratch with numpy.

Usage: python3 tools/music/gen.py OUT_DIR
Writes one mp3 per entry in TRACKS. File names start with a mood word (comedy, news, lofi, drama, upbeat)
so a draft's "music": "<mood>" still picks from that mood.
"""
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np

SR = 44100
LEN = 34.0  # seconds

NOTE = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6,
        "G": 7, "G#": 8, "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
SCALES = {
    "major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10], "dorian": [0, 2, 3, 5, 7, 9, 10],
    "mixo": [0, 2, 4, 5, 7, 9, 10], "harm": [0, 2, 3, 5, 7, 8, 11], "phryg": [0, 1, 3, 5, 7, 8, 10],
    "penta": [0, 2, 4, 7, 9, 12, 14], "mpenta": [0, 3, 5, 7, 10, 12, 15],
}


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


# ---------- instruments: each returns a mono numpy array for one note ----------

def env(n, a=0.005, d=0.1, s=0.7, r=0.05, length=None):
    t = np.arange(n) / SR
    length = length if length is not None else n / SR
    e = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    rel = np.clip((t - length) / max(r, 1e-4), 0, 1)
    return e * (1 - rel)


def additive(f, dur, harm, decay=0.0, bright=1.0, tail=0.3, vib=0.0, detune=0.0):
    n = int((dur + tail) * SR)
    t = np.arange(n) / SR
    ph = 2 * np.pi * f * t
    if vib:
        ph += vib * np.sin(2 * np.pi * 5.5 * t) * (t > 0.15)
    out = np.zeros(n)
    for k, amp in harm:
        if f * k > 15000:
            continue
        p = ph * k
        w = amp * np.exp(-decay * k ** bright * t) if decay else amp
        out += w * np.sin(p)
        if detune:
            out += w * np.sin(p * (1 + detune)) * 0.7
    return out, dur


def saw_h(nh=24):
    return [(k, 1 / k) for k in range(1, nh + 1)]


def sq_h(nh=24):
    return [(k, 1 / k) for k in range(1, nh + 1, 2)]


def tri_h(nh=12):
    return [(k, ((-1) ** ((k - 1) // 2)) / k ** 2) for k in range(1, nh + 1, 2)]


def inst(name, f, dur):
    if name == "pluck":
        x, d = additive(f, dur, saw_h(18), decay=1.8, bright=1.1, tail=0.4)
        return x * env(len(x), 0.002, 0.35, 0.0, 0.1, d)
    if name == "pizz":
        x, d = additive(f, min(dur, 0.18), saw_h(14), decay=6, bright=1.0, tail=0.25)
        return x * env(len(x), 0.002, 0.12, 0.0, 0.08, d)
    if name == "marimba":
        x, d = additive(f, dur, [(1, 1), (3.93, 0.35), (9.2, 0.1)], decay=6, bright=0.8, tail=0.5)
        return x * env(len(x), 0.001, 0.3, 0.0, 0.2, d)
    if name == "bell":
        x, d = additive(f, dur, [(1, 1), (2.76, 0.5), (5.4, 0.25), (8.9, 0.12)], decay=2.2, bright=0.7, tail=1.0)
        return x * env(len(x), 0.001, 0.8, 0.0, 0.5, d)
    if name == "epiano":
        x, d = additive(f, dur, [(1, 1), (2, 0.4), (3, 0.15), (14, 0.05)], decay=1.5, bright=0.9, tail=0.5)
        trem = 1 + 0.15 * np.sin(2 * np.pi * 4.5 * np.arange(len(x)) / SR)
        return x * trem * env(len(x), 0.003, 0.9, 0.3, 0.3, d)
    if name == "piano":
        x, d = additive(f, dur, [(k, 1 / k ** 1.3) for k in range(1, 12)], decay=1.4, bright=1.0, tail=0.6)
        return x * env(len(x), 0.002, 0.6, 0.15, 0.3, d)
    if name == "pad":
        x, d = additive(f, dur, saw_h(10), tail=0.8, detune=0.004)
        return x * env(len(x), 0.4, 1.0, 0.8, 0.7, d) * 0.6
    if name == "strings":
        x, d = additive(f, dur, saw_h(14), tail=0.4, detune=0.003, vib=0.6)
        return x * env(len(x), 0.08, 0.5, 0.85, 0.3, d) * 0.6
    if name == "stab":
        x, d = additive(f, min(dur, 0.22), saw_h(16), tail=0.1, detune=0.005)
        return x * env(len(x), 0.004, 0.08, 0.5, 0.06, d)
    if name == "organ":
        x, d = additive(f, dur, [(1, 1), (2, 0.6), (3, 0.4), (4, 0.25), (6, 0.15), (8, 0.1)], tail=0.1)
        return x * env(len(x), 0.01, 0.2, 0.9, 0.06, d) * 0.6
    if name == "lead":
        x, d = additive(f, dur, sq_h(15), tail=0.15, vib=0.5)
        return x * env(len(x), 0.01, 0.2, 0.7, 0.1, d) * 0.6
    if name == "whistle":
        x, d = additive(f, dur, [(1, 1), (2, 0.05)], tail=0.15, vib=1.0)
        return x * env(len(x), 0.04, 0.2, 0.8, 0.1, d)
    if name == "brass":
        x, d = additive(f, dur, saw_h(12), tail=0.15, vib=0.3)
        return x * env(len(x), 0.05, 0.25, 0.75, 0.1, d) * 0.7
    if name == "chip":
        x, d = additive(f, dur, sq_h(21), tail=0.03)
        return x * env(len(x), 0.002, 0.08, 0.6, 0.02, d) * 0.5
    if name == "bass":
        x, d = additive(f, dur, [(1, 1), (2, 0.35), (3, 0.12)], tail=0.08)
        return x * env(len(x), 0.005, 0.3, 0.6, 0.06, d)
    if name == "synthbass":
        x, d = additive(f, dur, saw_h(10), decay=2.5, bright=0.8, tail=0.08)
        return x * env(len(x), 0.004, 0.25, 0.5, 0.05, d) * 0.8
    if name == "tuba":
        x, d = additive(f, min(dur, 0.3), [(1, 1), (2, 0.5), (3, 0.3), (4, 0.1)], tail=0.1)
        return x * env(len(x), 0.02, 0.12, 0.5, 0.08, d)
    if name == "drone":
        x, d = additive(f, dur, saw_h(8), tail=1.0, detune=0.006)
        return x * env(len(x), 1.0, 2.0, 0.8, 1.0, d) * 0.5
    raise ValueError(name)


# ---------- drums ----------

RNG = np.random.default_rng(7)


def drum(kind):
    if kind == "kick":
        n = int(0.35 * SR); t = np.arange(n) / SR
        f = 45 + 110 * np.exp(-t * 30)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 1.2
    if kind == "snare":
        n = int(0.25 * SR); t = np.arange(n) / SR
        return (RNG.standard_normal(n) * np.exp(-t * 18) * 0.5 + np.sin(2 * np.pi * 185 * t) * np.exp(-t * 25) * 0.6)
    if kind == "clap":
        n = int(0.22 * SR); t = np.arange(n) / SR
        e = sum(np.exp(-np.clip(t - o, 0, None) * 60) * (t >= o) for o in (0, 0.01, 0.022))
        return RNG.standard_normal(n) * e * 0.35
    if kind in ("hat", "ohat", "shaker"):
        dur = {"hat": 0.05, "ohat": 0.25, "shaker": 0.08}[kind]
        n = int(dur * SR); t = np.arange(n) / SR
        x = np.diff(RNG.standard_normal(n + 1))
        a = 0.12 if kind != "shaker" else 0.08
        att = np.minimum(1, t / 0.01) if kind == "shaker" else 1
        return x * np.exp(-t * (8 if kind == "ohat" else 60)) * a * att
    if kind == "tom":
        n = int(0.5 * SR); t = np.arange(n) / SR
        f = 80 + 60 * np.exp(-t * 12)
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6)
    if kind == "timp":
        n = int(1.2 * SR); t = np.arange(n) / SR
        return (np.sin(2 * np.pi * 73 * t) + 0.5 * np.sin(2 * np.pi * 110 * t)) * np.exp(-t * 2.5) * 0.9 \
            + RNG.standard_normal(n) * np.exp(-t * 40) * 0.2
    if kind == "rim":
        n = int(0.06 * SR); t = np.arange(n) / SR
        return np.sin(2 * np.pi * 1700 * t) * np.exp(-t * 90) * 0.5
    if kind == "cow":
        n = int(0.2 * SR); t = np.arange(n) / SR
        return (np.sign(np.sin(2 * np.pi * 540 * t)) + np.sign(np.sin(2 * np.pi * 800 * t))) * np.exp(-t * 18) * 0.1
    if kind == "taiko":
        n = int(0.8 * SR); t = np.arange(n) / SR
        f = 55 + 40 * np.exp(-t * 20)
        return (np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 5) + RNG.standard_normal(n) * np.exp(-t * 50) * 0.3) * 1.2
    raise ValueError(kind)


DRUM_CACHE = {}


# ---------- mixing helpers ----------

class Mix:
    def __init__(self):
        self.n = int((LEN + 2) * SR)
        self.L = np.zeros(self.n)
        self.R = np.zeros(self.n)

    def add(self, x, t, gain=1.0, pan=0.0):
        i = int(t * SR)
        if i >= self.n:
            return
        x = x[: self.n - i] * gain
        self.L[i:i + len(x)] += x * np.sqrt((1 - pan) / 2)
        self.R[i:i + len(x)] += x * np.sqrt((1 + pan) / 2)


def lowpass(x, cutoff):
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(X, len(x))


def reverb(x, amount=0.25, size=1.0):
    n = int(SR * 1.8 * size)
    t = np.arange(n) / SR
    ir = RNG.standard_normal(n) * np.exp(-t * 3.2 / size)
    ir = lowpass(ir, 5000)
    ir /= np.sqrt(np.sum(ir ** 2))
    m = len(x) + n
    nfft = 1 << (m - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(ir, nfft), nfft)[: len(x)]
    return x + amount * wet


# ---------- composition ----------

def chord_notes(root_midi, scale, degree, size=3, inv=0):
    sc = SCALES[scale]
    notes = []
    for k in range(size):
        idx = degree + 2 * k
        notes.append(root_midi + sc[idx % 7] + 12 * (idx // 7))
    for _ in range(inv):
        notes = notes[1:] + [notes[0] + 12]
    return notes


def make_track(spec, seed):
    rng = np.random.default_rng(seed)
    bpm = spec["bpm"]; beat = 60 / bpm
    swing = spec.get("swing", 0.0)
    root = 48 + NOTE[spec["key"]]
    scale = spec["scale"]
    prog = spec["prog"]          # list of scale degrees (0-based), one per bar
    bars = int(LEN / (4 * beat)) + 1
    mix = Mix()

    def at(bar, step16):
        s = step16
        off = swing * beat / 4 if (s % 2 == 1) else 0
        return bar * 4 * beat + s * beat / 4 + off

    # melody motif per section, regenerated for B section
    def motif(length16, density):
        sc = SCALES[scale] if len(SCALES[scale]) == 7 else SCALES[scale]
        steps = []
        pos = rng.integers(0, 5)
        for s in range(length16):
            if rng.random() < density:
                pos = int(np.clip(pos + rng.choice([-2, -1, -1, 0, 1, 1, 2, 3]), -2, 9))
                steps.append((s, pos))
        return steps

    motifA = motif(32, spec.get("mel_density", 0.4))
    motifB = motif(32, spec.get("mel_density", 0.4) * 0.8)
    mel_inst = spec.get("lead")
    mel_oct = spec.get("lead_oct", 2)

    for bar in range(bars):
        deg = prog[bar % len(prog)]
        section_b = (bar // 4) % 4 == 2       # A A B A
        intro = bar < spec.get("intro", 1)
        # chords
        ch = spec.get("chords")
        if ch:
            notes = chord_notes(root + 12 * spec.get("chord_oct", 1), scale, deg, spec.get("chord_size", 3),
                                spec.get("inv", 0))
            rhythm = spec.get("chord_rhythm", [0])
            for s in rhythm:
                dur = spec.get("chord_len", 4 * beat / max(1, len(rhythm)))
                for i, m in enumerate(notes):
                    mix.add(inst(ch, hz(m), dur), at(bar, s), spec.get("chord_gain", 0.12), pan=(i - 1) * 0.35)
        # arpeggio
        arp = spec.get("arp")
        if arp and not intro:
            notes = chord_notes(root + 12 * spec.get("arp_oct", 2), scale, deg, 4)
            pat = spec.get("arp_pat", [0, 1, 2, 3, 2, 1, 0, 1])
            step = spec.get("arp_step", 2)
            for k, s in enumerate(range(0, 16, step)):
                m = notes[pat[k % len(pat)] % len(notes)]
                mix.add(inst(arp, hz(m), step * beat / 4), at(bar, s), spec.get("arp_gain", 0.1),
                        pan=0.4 * np.sin(k))
        # bass
        b = spec.get("bass")
        if b:
            bn = root - 12 + SCALES[scale][deg % 7] + 12 * (deg // 7)
            for s, octv in spec.get("bass_pat", [(0, 0), (8, 0)]):
                if octv == "5":
                    m = bn + 7
                else:
                    m = bn + 12 * octv
                mix.add(inst(b, hz(m), spec.get("bass_len", 2 * beat)), at(bar, s), spec.get("bass_gain", 0.35))
        # melody (2-bar motif)
        if mel_inst and not intro:
            mot = motifB if section_b else motifA
            half = bar % 2
            sc = SCALES[scale]
            for s, p in mot:
                if (s // 16) != half:
                    continue
                m = root + 12 * mel_oct + sc[p % 7] + 12 * (p // 7)
                ln = spec.get("lead_len", beat / 2)
                mix.add(inst(mel_inst, hz(m), ln), at(bar, s % 16), spec.get("lead_gain", 0.15), pan=0.1)
        # drums
        for kind, pattern, gain in spec.get("drums", []):
            if intro and kind not in spec.get("intro_drums", ("hat", "shaker", "rim")):
                continue
            if kind not in DRUM_CACHE:
                DRUM_CACHE[kind] = drum(kind)
            for s, ch_ in enumerate(pattern):
                if ch_ == "x" or (ch_ == "?" and rng.random() < 0.5):
                    pan = 0.3 if kind in ("hat", "ohat", "shaker") else 0
                    vel = gain * (0.85 + 0.3 * rng.random())
                    mix.add(DRUM_CACHE[kind], at(bar, s), vel, pan)

    L, R = mix.L, mix.R
    if spec.get("lofi"):
        L, R = lowpass(L, 3200), lowpass(R, 3200)
        n = len(L)
        crackle = (RNG.random(n) < 0.0006) * RNG.standard_normal(n) * 0.15 + RNG.standard_normal(n) * 0.004
        wob = 1 + 0.004 * np.sin(2 * np.pi * 0.4 * np.arange(n) / SR)
        L, R = L * wob + crackle, R * wob + crackle
    rv = spec.get("reverb", 0.2)
    L, R = reverb(L, rv), reverb(R, rv * 1.05)
    n = int(LEN * SR)
    L, R = L[:n], R[:n]
    fade = np.ones(n)
    fi, fo = int(0.3 * SR), int(2.5 * SR)
    fade[:fi] = np.linspace(0, 1, fi)
    fade[-fo:] = np.linspace(1, 0, fo)
    st = np.stack([L * fade, R * fade], 1)
    st = np.tanh(st / (np.max(np.abs(st)) + 1e-9) * 1.2)  # gentle soft limit
    st /= np.max(np.abs(st)) / 0.95
    return st


FOUR = "x...x...x...x..."
BACK = "....x.......x..."
H8 = "x.x.x.x.x.x.x.x."
H16 = "xxxxxxxxxxxxxxxx"
OFF = "..x...x...x...x."

TRACKS = {
    # ---- comedy ----
    "comedy-tiptoe": dict(bpm=104, key="F", scale="major", prog=[0, 3, 4, 0], lead="pizz", lead_oct=2, mel_density=0.35,
                          bass="tuba", bass_pat=[(0, 0), (4, "5"), (8, 0), (12, "5")], bass_len=0.25,
                          drums=[("rim", "....x.......x...", 0.5)], reverb=0.15),
    "comedy-bassoon-walk": dict(bpm=92, key="Bb", scale="mixo", prog=[0, 0, 3, 4], lead="marimba", mel_density=0.45,
                                bass="tuba", bass_pat=[(0, 0), (4, 0), (8, "5"), (12, 0)], bass_len=0.3,
                                chords="pizz", chord_rhythm=[2, 6, 10, 14], chord_gain=0.07,
                                drums=[("shaker", H8, 0.6)]),
    "comedy-silly-march": dict(bpm=118, key="G", scale="major", prog=[0, 4, 0, 3, 0, 4, 1, 4], lead="whistle", lead_oct=3,
                               mel_density=0.3, lead_len=0.25, bass="tuba", bass_pat=[(0, 0), (8, "5")], bass_len=0.3,
                               chords="brass", chord_rhythm=[4, 12], chord_len=0.15, chord_gain=0.06,
                               drums=[("snare", "x.xxx...x.x.x...", 0.25), ("kick", "x.......x.......", 0.5)]),
    "comedy-oops": dict(bpm=96, key="C", scale="major", prog=[0, 5, 3, 4], lead="bell", lead_oct=2, mel_density=0.25,
                        bass="bass", bass_pat=[(0, 0), (6, 0), (8, "5")], bass_len=0.3,
                        chords="pizz", chord_rhythm=[0, 4, 8, 12], chord_gain=0.06,
                        drums=[("cow", "..x.......x.....", 0.6), ("rim", "....x.......x..x", 0.4)]),
    "comedy-cartoon-chase": dict(bpm=152, key="D", scale="dorian", prog=[0, 0, 6, 3], lead="chip", lead_oct=2,
                                 mel_density=0.6, lead_len=0.1, bass="synthbass",
                                 bass_pat=[(s, 0 if s % 4 == 0 else 1) for s in range(0, 16, 2)], bass_len=0.12,
                                 drums=[("kick", FOUR, 0.6), ("snare", BACK, 0.35), ("hat", H8, 0.6)]),
    "comedy-awkward-pause": dict(bpm=80, key="E", scale="minor", prog=[0, 5, 3, 4], lead="pizz", lead_oct=2,
                                 mel_density=0.2, bass="tuba", bass_pat=[(0, 0), (8, "5")], bass_len=0.25,
                                 chords="marimba", chord_rhythm=[6, 14], chord_gain=0.05,
                                 drums=[("rim", "x.......x.......", 0.3)], reverb=0.3),
    # ---- news ----
    "news-breaking": dict(bpm=120, key="D", scale="minor", prog=[0, 0, 5, 6], chords="stab", chord_rhythm=[0, 3, 6, 10],
                          chord_gain=0.09, bass="synthbass", bass_pat=[(s, 0) for s in range(0, 16, 2)], bass_len=0.12,
                          arp="pluck", arp_step=1, arp_oct=2, arp_gain=0.05,
                          drums=[("kick", FOUR, 0.6), ("timp", "x...............", 0.4), ("hat", H16, 0.35)]),
    "news-top-of-hour": dict(bpm=112, key="A", scale="minor", prog=[0, 5, 2, 6], chords="strings", chord_rhythm=[0],
                             chord_gain=0.08, arp="pizz", arp_step=1, arp_pat=[0, 2, 1, 2, 3, 2, 1, 2], arp_gain=0.08,
                             bass="bass", bass_pat=[(0, 0), (8, 0)], bass_len=0.9, lead="bell", lead_oct=2,
                             mel_density=0.15, drums=[("tom", "x.......x.x.....", 0.4), ("hat", H8, 0.3)]),
    "news-ticker": dict(bpm=128, key="E", scale="phryg", prog=[0, 1, 0, 6], arp="chip", arp_step=1, arp_oct=3,
                        arp_pat=[0, 0, 2, 0, 3, 0, 2, 1], arp_gain=0.05, bass="synthbass",
                        bass_pat=[(s, 0) for s in range(0, 16, 4)], bass_len=0.3,
                        chords="pad", chord_rhythm=[0], chord_gain=0.06,
                        drums=[("kick", FOUR, 0.6), ("clap", BACK, 0.5), ("hat", OFF, 0.5)]),
    "news-studio-desk": dict(bpm=100, key="C", scale="minor", prog=[0, 3, 5, 4], chords="piano", chord_rhythm=[0, 6, 10],
                             chord_gain=0.07, bass="bass", bass_pat=[(0, 0), (10, 0)], bass_len=0.5, lead="strings",
                             lead_oct=2, mel_density=0.12, lead_len=0.8,
                             drums=[("kick", "x.........x.....", 0.5), ("snare", BACK, 0.3), ("hat", H8, 0.3)]),
    "news-urgent-pulse": dict(bpm=138, key="F", scale="harm", prog=[0, 0, 5, 4], arp="stab", arp_step=2,
                              arp_pat=[0, 0, 1, 0, 2, 0, 1, 0], arp_gain=0.05, bass="synthbass",
                              bass_pat=[(s, 0) for s in range(0, 16, 2)], bass_len=0.1,
                              chords="strings", chord_rhythm=[0], chord_gain=0.06,
                              drums=[("timp", "x.......x.......", 0.35), ("hat", H16, 0.25), ("kick", FOUR, 0.4)]),
    # ---- lofi ----
    "lofi-rainy-window": dict(bpm=76, key="F", scale="dorian", prog=[1, 4, 0, 5], chords="epiano", chord_size=4,
                              chord_rhythm=[0, 10], chord_gain=0.08, bass="bass", bass_pat=[(0, 0), (11, 0)], bass_len=0.6,
                              lead="epiano", lead_oct=3, mel_density=0.15, swing=0.33, lofi=True,
                              drums=[("kick", "x......x..x.....", 0.6), ("snare", BACK, 0.35), ("hat", H8, 0.35)]),
    "lofi-late-bus": dict(bpm=82, key="Eb", scale="major", prog=[1, 4, 0, 0], chords="piano", chord_size=4, inv=1,
                          chord_rhythm=[0, 7], chord_gain=0.07, bass="bass", bass_pat=[(0, 0), (8, 0), (14, 0)],
                          bass_len=0.4, swing=0.3, lofi=True, lead="whistle", lead_oct=3, mel_density=0.12, lead_gain=0.06,
                          drums=[("kick", "x.........x.....", 0.6), ("snare", BACK, 0.3), ("shaker", H8, 0.5)]),
    "lofi-coffee-break": dict(bpm=88, key="A", scale="minor", prog=[0, 3, 6, 2], chords="epiano", chord_size=4,
                              chord_rhythm=[0, 3, 10], chord_gain=0.06, bass="bass", bass_pat=[(0, 0), (7, 0)],
                              bass_len=0.5, swing=0.28, lofi=True, arp="marimba", arp_step=4, arp_oct=3, arp_gain=0.05,
                              drums=[("kick", "x.....x...x.....", 0.6), ("rim", BACK, 0.5), ("hat", H8, 0.3)]),
    "lofi-sunday-nap": dict(bpm=70, key="D", scale="major", prog=[0, 5, 3, 4], chords="pad", chord_size=4,
                            chord_rhythm=[0], chord_gain=0.07, bass="bass", bass_pat=[(0, 0), (12, 0)], bass_len=0.8,
                            lead="bell", lead_oct=3, mel_density=0.12, swing=0.3, lofi=True, reverb=0.35,
                            drums=[("kick", "x.........x.....", 0.5), ("snare", BACK, 0.25), ("shaker", H8, 0.4)]),
    "lofi-tape-hiss": dict(bpm=84, key="G", scale="dorian", prog=[0, 3, 0, 4], chords="organ", chord_size=4,
                           chord_rhythm=[0, 8], chord_gain=0.05, bass="bass", bass_pat=[(0, 0), (6, 0), (10, 0)],
                           bass_len=0.3, lead="epiano", lead_oct=2, mel_density=0.2, swing=0.33, lofi=True,
                           drums=[("kick", "x..x......x.....", 0.6), ("clap", BACK, 0.35), ("hat", H8, 0.3)]),
    # ---- drama ----
    "drama-verdict": dict(bpm=70, key="C", scale="harm", prog=[0, 5, 3, 4], chords="strings", chord_rhythm=[0],
                          chord_gain=0.1, chord_oct=0, bass="drone", bass_pat=[(0, 0)], bass_len=3.4,
                          drums=[("taiko", "x.......x...x...", 0.6), ("timp", "x...............", 0.4)],
                          lead="brass", lead_oct=1, mel_density=0.1, lead_len=1.0, reverb=0.4),
    "drama-countdown": dict(bpm=124, key="B", scale="minor", prog=[0, 0, 5, 5, 3, 3, 4, 4], arp="pizz", arp_step=1,
                            arp_pat=[0, 0, 0, 1], arp_oct=1, arp_gain=0.1, chords="strings", chord_rhythm=[0],
                            chord_gain=0.06, bass="bass", bass_pat=[(0, 0)], bass_len=1.8,
                            drums=[("tom", "x.......x..x....", 0.5), ("hat", "x.x.x.x.x.x.x.x.", 0.2)], reverb=0.3),
    "drama-suspense": dict(bpm=60, key="F#", scale="phryg", prog=[0, 1, 0, 6], chords="drone", chord_rhythm=[0],
                           chord_gain=0.08, chord_oct=0, lead="bell", lead_oct=2, mel_density=0.1, reverb=0.5,
                           bass="bass", bass_pat=[(0, 0)], bass_len=3.5,
                           drums=[("timp", "x...............", 0.3), ("rim", "......x.........", 0.25)]),
    "drama-standoff": dict(bpm=90, key="D", scale="harm", prog=[0, 0, 4, 4], lead="whistle", lead_oct=2, mel_density=0.15,
                           lead_len=1.0, chords="pluck", chord_rhythm=[0, 3, 6], chord_gain=0.06,
                           bass="bass", bass_pat=[(0, 0), (6, 0)], bass_len=0.4,
                           drums=[("taiko", "x.....x.........", 0.5), ("shaker", "x.x.x.x.x.x.x.x.", 0.3)], reverb=0.45),
    # ---- upbeat ----
    "upbeat-sunny-mall": dict(bpm=118, key="E", scale="major", prog=[0, 4, 5, 3], chords="pluck", chord_rhythm=[2, 6, 10, 14],
                              chord_gain=0.07, bass="synthbass", bass_pat=[(0, 0), (6, 0), (8, 0), (14, 0)], bass_len=0.2,
                              lead="marimba", lead_oct=2, mel_density=0.4,
                              drums=[("kick", FOUR, 0.6), ("clap", BACK, 0.45), ("hat", OFF, 0.5)]),
    "upbeat-weekend": dict(bpm=124, key="A", scale="mixo", prog=[0, 6, 3, 0], chords="organ", chord_rhythm=[2, 6, 10, 14],
                           chord_len=0.15, chord_gain=0.07, bass="bass", bass_pat=[(0, 0), (4, 1), (8, 0), (12, 1)],
                           bass_len=0.2, lead="brass", lead_oct=2, mel_density=0.25, lead_len=0.3,
                           drums=[("kick", FOUR, 0.6), ("snare", BACK, 0.35), ("hat", H8, 0.4), ("ohat", "..x...x...x...x.", 0.25)]),
    "upbeat-handclap": dict(bpm=110, key="G", scale="major", prog=[0, 3, 0, 4], chords="piano", chord_rhythm=[0, 3, 6, 10, 12],
                            chord_gain=0.06, bass="bass", bass_pat=[(0, 0), (3, 0), (8, 0), (11, 0)], bass_len=0.25,
                            lead="whistle", lead_oct=3, mel_density=0.3, lead_gain=0.08,
                            drums=[("kick", "x.....x.x.......", 0.6), ("clap", BACK, 0.6), ("shaker", H16, 0.35)]),
    "upbeat-arcade": dict(bpm=140, key="C", scale="major", prog=[0, 5, 3, 4], arp="chip", arp_step=1, arp_oct=2, arp_gain=0.05,
                          bass="chip", bass_pat=[(s, 0 if s % 4 == 0 else 1) for s in range(0, 16, 2)], bass_len=0.1,
                          bass_gain=0.15, lead="chip", lead_oct=3, mel_density=0.45, lead_len=0.12, lead_gain=0.08,
                          drums=[("kick", FOUR, 0.6), ("snare", BACK, 0.3), ("hat", H8, 0.35)]),
    "upbeat-summer-pop": dict(bpm=102, key="F", scale="major", prog=[0, 2, 5, 3], chords="pad", chord_size=4, chord_rhythm=[0],
                              chord_gain=0.06, arp="pluck", arp_step=2, arp_oct=2, arp_gain=0.07, bass="synthbass",
                              bass_pat=[(0, 0), (3, 0), (6, 0), (10, 0), (12, 1)], bass_len=0.18, lead="bell", lead_oct=2,
                              mel_density=0.25, swing=0.15,
                              drums=[("kick", "x..x..x...x.....", 0.6), ("snare", BACK, 0.4), ("hat", H8, 0.35)]),
}


def write_mp3(st, path):
    wav = path.with_suffix(".wav")
    pcm = (st * 32767).astype(np.int16)
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", "loudnorm=I=-15.5:TP=-1.5:LRA=11", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "160k",
                    str(path)], check=True)
    wav.unlink()


if __name__ == "__main__":
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    only = sys.argv[2:]
    for i, (name, spec) in enumerate(TRACKS.items()):
        if only and name not in only:
            continue
        st = make_track(spec, seed=1000 + i)
        write_mp3(st, out / f"{name}.mp3")
        print(name)
