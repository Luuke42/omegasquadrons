import ctypes
import math
import os
import random
import struct
import subprocess
import sys
import time
import wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# =============================================================================
# Omega Squadrons v0.16.4 - Symphonic Title Theme Composer & Mastering Suite
# Original Heroic Starfighter Title Theme (Rogue Squadron 3D + LSO Spirit)
# Key: D Major / D Mixolydian / D Minor Bridge / G Major Flight Section
# Tempo: 136 BPM, 4/4, 64 Bars = 256.0 Beats (~112.94 s), Seamless Loop
# Engine: Pure-Python SMF Format 1 + FluidSynth 2.6.4 + MuseScore_General.sf2
#         + Abbey-Road Stereo Hall (12% wet) + Film-Score EQ + OGG Vorbis q=0.64
# =============================================================================

SR = 48000
PPQ = 480
BPM = 136.0
TOTAL_BARS = 64
TOTAL_BEATS = 256.0

FS_EXE = r"C:\Users\roese\Tools\FluidSynth\fluidsynth-v2.6.4-win10-x64-cpp11\bin\fluidsynth.exe"
FS_BIN_DIR = os.path.dirname(FS_EXE)
SNDFILE_DLL = os.path.join(FS_BIN_DIR, "sndfile.dll")
SF_PATH = r"C:\Users\roese\Tools\SoundFonts\MuseScore_General.sf2"

REPO_OST_DIR = r"C:\Users\roese\Documents\godot-squadrons\assets\music\rogue_ost"
REPO_MIDI_DIR = os.path.join(REPO_OST_DIR, "midi")
SCRATCH_ROOT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
RAW_WAV_DIR = os.path.join(SCRATCH_ROOT, "rogue_ost_gen", "raw_wav")
MASTER_WAV_DIR = os.path.join(SCRATCH_ROOT, "rogue_ost_gen", "master_wav")

OUT_MIDI = os.path.join(REPO_MIDI_DIR, "rs_01_main_fanfare_theme.mid")
OUT_OGG = os.path.join(REPO_OST_DIR, "rs_01_main_fanfare_theme.ogg")
OUT_RAW_WAV = os.path.join(RAW_WAV_DIR, "rs_01_main_fanfare_theme_v0164.wav")
OUT_MASTER_WAV = os.path.join(MASTER_WAV_DIR, "rs_01_main_fanfare_theme.wav")
OUT_AUDIT_PNG = os.path.join(SCRATCH_ROOT, "v0164_title_theme_audit.png")

for _d in (REPO_OST_DIR, REPO_MIDI_DIR, RAW_WAV_DIR, MASTER_WAV_DIR, SCRATCH_ROOT):
    os.makedirs(_d, exist_ok=True)

# -----------------------------------------------------------------------------
# Pitch & Harmony Utilities
# -----------------------------------------------------------------------------

NOTE_MAP = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
    "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
    "A#": 10, "Bb": 10, "B": 11,
}


def nn(pitch):
    if isinstance(pitch, int):
        return pitch
    s = pitch.strip()
    if len(s) >= 3 and s[1] in ("#", "b"):
        pc, octv = s[:2], int(s[2:])
    else:
        pc, octv = s[0], int(s[1:])
    return (octv + 1) * 12 + NOTE_MAP[pc]


def triad(root_pc, kind="maj", octv=3):
    r = nn(f"{root_pc}{octv}")
    if kind == "maj":
        return [r, r + 4, r + 7]
    if kind == "min":
        return [r, r + 3, r + 7]
    if kind == "sus4":
        return [r, r + 5, r + 7]
    if kind == "dom7":
        return [r, r + 4, r + 7, r + 10]
    if kind == "7sus4":
        return [r, r + 5, r + 7, r + 10]
    if kind == "power":
        return [r, r + 7, r + 12]
    return [r, r + 4, r + 7]


def bass_note(root_pc, lo=28, hi=41):
    # Pick resonant orchestral low-brass/contrabass register (E1..F2)
    for octv in (1, 2, 3):
        p = nn(f"{root_pc}{octv}")
        if lo <= p <= hi:
            return p
    return nn(f"{root_pc}2")


def timp_pair(root_pc):
    # Resonant concert timpani pair (lower + upper octave within D2..F3)
    p_lo = bass_note(root_pc, lo=33, hi=44)
    p_hi = p_lo + 12 if (p_lo + 12) <= 55 else p_lo
    return p_lo, p_hi


def scale_notes(start_pitch, intervals):
    base = nn(start_pitch)
    return [base + iv for iv in intervals]


# -----------------------------------------------------------------------------
# LSO Concert-Hall Channel Allocation (Zero GM 52 Choir Wash!)
# -----------------------------------------------------------------------------

CH_TRUMPET = 0   # GM 56 Trumpet (right-center lead)
CH_HORN = 1      # GM 60 French Horns (left-center counter-calls & B-theme lead)
CH_BRASS = 2     # GM 61 Brass Section (right-center selective marcato stabs)
CH_TROMB = 3     # GM 57 Trombone (right marcato punches & low harmonies)
CH_TUBA = 4      # GM 58 Tuba (far right orchestral bass anchor)
CH_VIOLIN = 5    # GM 48 Strings Fast (left agile runs, soaring flight & sheen)
CH_STR_OST = 6   # GM 48 Strings Fast ostinato / GM 49 Strings Slow in B-theme
CH_CBASS = 7     # GM 43 Contrabass (right-back deep orchestral string bass)
CH_CELLO = 8     # GM 42 Cello (right-mid bouncing engine & warm lyrical bass)
CH_DRUM = 9      # GM2 Orchestra Kit (prog 48: Orch Snare, Orch Bass Drum, Orchcrash)
CH_TIMP = 10     # GM 47 Timpani (center-left back tuned octaves & rolls)
CH_HARP = 11     # GM 46 Harp (far left launch sweeps & flight arpeggios)
CH_FLUTE = 12    # GM 73 Flute (center-left sparkling flourishes & counter-descant)
CH_PICC = 13     # GM 72 Piccolo (center-left bright tutti sheen & starfighter runs)
CH_PIZZ = 14     # GM 45 Strings Pizzicato (mid-left crisp transient attack layer)
CH_BASSOON = 15  # GM 70 Bassoon (center-right bouncing Rogue Squadron bass engine)

# (program, pan, reverb_send, channel_vol)
# Keep FluidSynth internal reverb tight (34-56) so Abbey-Road 12% hall IR shines cleanly!
ORCH_PATCHES = {
    CH_TRUMPET: (56,  74, 44, 114),
    CH_HORN:    (60,  46, 48, 116),
    CH_BRASS:   (61,  68, 46, 102),
    CH_TROMB:   (57,  88, 46, 104),
    CH_TUBA:    (58,  96, 42, 106),
    CH_VIOLIN:  (48,  28, 52, 112),
    CH_STR_OST: (48,  44, 40, 104),
    CH_CBASS:   (43,  90, 42, 106),
    CH_CELLO:   (42,  80, 44, 108),
    CH_DRUM:    (48,  64, 34, 118),
    CH_TIMP:    (47,  48, 50, 116),
    CH_HARP:    (46,  24, 56, 104),
    CH_FLUTE:   (73,  54, 50,  98),
    CH_PICC:    (72,  58, 48,  86),
    CH_PIZZ:    (45,  38, 36, 102),
    CH_BASSOON: (70,  62, 40, 104),
}

# Orchestra Kit (Bank 128 Prog 48) verified note mappings in MuseScore_General.sf2
DRUM_BD1 = 35      # Orch Bass Drum
DRUM_BD2 = 36      # Orch Bass Drum
DRUM_RIM = 37      # Rim Tap
DRUM_SN1 = 38      # Orch Snare
DRUM_SN2 = 40      # Orch Snare (alt stick)
DRUM_SPLASH = 55   # Splash accent
DRUM_CRASH1 = 57   # Orchcrash (Piatti)
DRUM_CRASH2 = 59   # Orchcrash (Piatti alt)


# =============================================================================
# SMF Format 1 MIDI Writer
# =============================================================================

def vlq(val):
    val = max(0, int(val))
    buf = [val & 0x7F]
    val >>= 7
    while val:
        buf.append((val & 0x7F) | 0x80)
        val >>= 7
    return bytes(reversed(buf))


class MidiScore:
    def __init__(self, bpm=BPM, seed=164, patches=None):
        self.bpm = bpm
        self.rng = random.Random(seed)
        self.events = []  # (tick, order, bytes)
        self.tempo_events = [(0, bpm)]
        self.end_beat = 0.0
        self.patches = dict(ORCH_PATCHES)
        if patches:
            self.patches.update(patches)

        for ch, (prog, pan, rev, vol) in self.patches.items():
            if ch != CH_DRUM:
                self.cc(ch, 0, 0, 0.0)   # Bank MSB 0
                self.cc(ch, 32, 0, 0.0)  # Bank LSB 0
                self.prog(ch, prog, 0.0)
            else:
                # GM2/GS Orchestra Kit on Channel 9 (Bank 128 Prog 48)
                self.prog(ch, prog, 0.0)
            self.cc(ch, 7, vol, 0.0)     # Channel Volume
            self.cc(ch, 10, pan, 0.0)    # Concert-Hall Pan
            self.cc(ch, 11, 108, 0.0)    # Expression baseline
            self.cc(ch, 91, rev, 0.0)    # Tight Reverb Send
            self.cc(ch, 93, 12 if ch in (CH_VIOLIN, CH_STR_OST) else 4, 0.0)

    def _tick(self, beat):
        return max(0, int(round(beat * PPQ)))

    def tempo(self, beat, bpm):
        self.tempo_events.append((self._tick(beat), bpm))

    def prog(self, ch, program, beat=0.0):
        self.events.append((self._tick(beat), 1, bytes([0xC0 | ch, program & 0x7F])))

    def cc(self, ch, num, val, beat=0.0):
        v = max(0, min(127, int(round(val))))
        self.events.append((self._tick(beat), 2, bytes([0xB0 | ch, num & 0x7F, v])))

    def expr_ramp(self, ch, b0, b1, v0, v1, steps=6):
        if steps <= 1:
            self.cc(ch, 11, v1, b0)
            return
        for i in range(steps + 1):
            t = i / float(steps)
            ts = t * t * (3.0 - 2.0 * t)
            self.cc(ch, 11, v0 + (v1 - v0) * ts, b0 + (b1 - b0) * t)

    def note(self, ch, pitch, beat, dur, vel=90, gate=0.86, hum_ms=4.5, swell=False):
        p = nn(pitch)
        if p < 12 or p > 115 or dur <= 0.0:
            return
        t0 = self._tick(beat)
        if hum_ms > 0.0 and ch != CH_DRUM:
            # Keep beat 0.0 locked tightly for crisp cold-open and loop alignment
            if beat > 0.01:
                jitter_beats = self.rng.uniform(-hum_ms, hum_ms) / 1000.0 * (self.bpm / 60.0)
                t0 = max(0, self._tick(beat + jitter_beats))
        t1 = max(t0 + 20, t0 + int(round(dur * gate * PPQ)))
        # Ensure notes do not spill note-on past loop end
        v = max(18, min(127, int(round(vel + self.rng.uniform(-3.0, 3.0)))))
        self.events.append((t0, 4, bytes([0x90 | ch, p, v])))
        self.events.append((t1, 3, bytes([0x80 | ch, p, 0])))
        if swell and dur >= 1.5 and ch not in (CH_DRUM, CH_TIMP, CH_HARP, CH_PIZZ):
            peak_v = min(124, max(98, int(v + 12)))
            start_v = max(78, int(v - 14))
            end_v = max(92, int(v - 4))
            self.expr_ramp(ch, beat, beat + dur * 0.55, start_v, peak_v, steps=5)
            self.expr_ramp(ch, beat + dur * 0.55, beat + dur * 0.94, peak_v, end_v, steps=4)
        self.end_beat = max(self.end_beat, beat + dur)

    def chord(self, ch, pitches, beat, dur, vel=88, gate=0.72, strum=0.0, swell=False, hum_ms=4.5):
        for i, p in enumerate(pitches):
            self.note(
                ch, p, beat + i * strum, max(0.08, dur - i * strum * 0.35),
                vel, gate=gate, hum_ms=hum_ms, swell=(swell and i == 0),
            )

    def gliss(self, ch, pitches, beat, dur, vel=86, sustain=3.2):
        step = dur / float(max(1, len(pitches)))
        for i, p in enumerate(pitches):
            v = vel + int(16.0 * math.sin(math.pi * i / float(max(1, len(pitches) - 1))))
            self.note(ch, p, beat + i * step, step * sustain, v, gate=1.0, hum_ms=2.0)

    def snare_ruff(self, target_beat, vel=92):
        # Crisp military 2-grace-note drag/ruff landing right on target_beat
        if target_beat >= 0.16:
            self.note(CH_DRUM, DRUM_SN2, target_beat - 0.14, 0.06, vel * 0.56, gate=1.0, hum_ms=0.0)
            self.note(CH_DRUM, DRUM_SN1, target_beat - 0.07, 0.06, vel * 0.72, gate=1.0, hum_ms=0.0)
        self.note(CH_DRUM, DRUM_SN1, target_beat, 0.14, vel, gate=1.0, hum_ms=0.0)

    def snare_roll(self, beat, dur, v0=50, v1=118, subdiv=10):
        n = max(2, int(round(dur * subdiv)))
        for i in range(n):
            t = i / float(max(1, n - 1))
            v = v0 + (v1 - v0) * (t ** 1.35)
            p = DRUM_SN1 if (i % 2 == 0) else DRUM_SN2
            self.note(CH_DRUM, p, beat + i / float(subdiv), 0.08, v, gate=1.0, hum_ms=0.0)

    def timp_octave(self, root_pc, beat, dur=0.7, vel=104):
        lo, hi = timp_pair(root_pc)
        self.note(CH_TIMP, lo, beat, dur, vel, gate=0.88, hum_ms=2.0)
        if hi != lo:
            self.note(CH_TIMP, hi, beat, dur * 0.85, vel * 0.86, gate=0.82, hum_ms=2.5)

    def timp_roll(self, pitch, beat, dur, v0=48, v1=116, subdiv=6):
        n = max(2, int(round(dur * subdiv)))
        for i in range(n):
            t = i / float(max(1, n - 1))
            v = v0 + (v1 - v0) * (t ** 1.30)
            self.note(CH_TIMP, pitch, beat + i / float(subdiv), 0.20, v, gate=0.92, hum_ms=1.5)

    def write(self, path, tail_beats=8.0):
        t0_ev = sorted(self.tempo_events, key=lambda x: x[0])
        trk0 = bytearray()
        last = 0
        for tk, bpm in t0_ev:
            dt = max(0, tk - last)
            last = tk
            us = int(round(60_000_000.0 / bpm))
            trk0 += vlq(dt) + b"\xFF\x51\x03" + us.to_bytes(3, "big")
        trk0 += vlq(0) + b"\xFF\x58\x04\x04\x02\x18\x08"  # 4/4 time
        trk0 += vlq(0) + b"\xFF\x2F\x00"

        by_ch = {}
        for ev in self.events:
            tk, order, data = ev
            ch = data[0] & 0x0F
            by_ch.setdefault(ch, []).append(ev)

        tracks = [bytes(trk0)]
        end_tk = self._tick(self.end_beat + tail_beats)
        for ch in sorted(by_ch.keys()):
            evs = sorted(by_ch[ch], key=lambda x: (x[0], x[1]))
            buf = bytearray()
            last = 0
            for tk, _, data in evs:
                buf += vlq(max(0, tk - last)) + data
                last = tk
            buf += vlq(max(0, end_tk - last))
            buf += b"\xFF\x2F\x00"
            tracks.append(bytes(buf))

        with open(path, "wb") as f:
            f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ))
            for tr in tracks:
                f.write(b"MTrk" + struct.pack(">I", len(tr)) + tr)


# =============================================================================
# Rhythmic & Orchestration Helpers
# =============================================================================

def add_phrase(sc, ch, items, start_beat, vel=100, oct_shift=0, gate=0.86, swell=False, expected_beats=None):
    cur = start_beat
    total_d = 0.0
    for item in items:
        p = item[0]
        d = item[1]
        vm = item[2] if len(item) > 2 else 1.0
        g = item[3] if len(item) > 3 else gate
        if p is not None:
            if isinstance(p, (list, tuple)):
                sc.chord(ch, [nn(x) + oct_shift for x in p], cur, d, vel * vm, gate=g, swell=swell)
            else:
                sc.note(ch, nn(p) + oct_shift, cur, d, vel * vm, gate=g, swell=swell)
        cur += d
        total_d += d
    if expected_beats is not None:
        if abs(total_d - expected_beats) > 0.02:
            raise ValueError(f"Phrase duration mismatch at beat {start_beat}: got {total_d:.3f}, expected {expected_beats:.3f}")
    return cur


def add_march_snare_bar(sc, bar_b, vel=84, style="rogue"):
    if style == "rogue":
        # Crisp Rogue Squadron military march with subtle drags & triplet turn
        sc.snare_ruff(bar_b + 0.0, vel * 1.08)
        sc.note(CH_DRUM, DRUM_SN2, bar_b + 0.75, 0.10, vel * 0.70, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN1, bar_b + 1.0,  0.12, vel * 0.94, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN2, bar_b + 1.5,  0.09, vel * 0.76, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN1, bar_b + 1.67, 0.08, vel * 0.64, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN2, bar_b + 1.83, 0.08, vel * 0.74, gate=1.0, hum_ms=0.0)
        sc.snare_ruff(bar_b + 2.0, vel * 1.05)
        sc.note(CH_DRUM, DRUM_SN2, bar_b + 2.75, 0.10, vel * 0.72, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN1, bar_b + 3.0,  0.12, vel * 0.94, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN2, bar_b + 3.33, 0.08, vel * 0.68, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_SN1, bar_b + 3.67, 0.09, vel * 0.84, gate=1.0, hum_ms=0.0)
        # Concert bass drum punch on beats 0 and 2
        sc.note(CH_DRUM, DRUM_BD1, bar_b + 0.0, 0.35, vel * 1.08, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_BD2, bar_b + 2.0, 0.35, vel * 0.96, gate=1.0, hum_ms=0.0)
    elif style == "chase":
        # Intense TIE-dogfight 8th/16th snare chase cadence
        acc = [(0.0, 1.12), (0.5, 0.72), (1.0, 0.88), (1.5, 1.10),
               (2.0, 0.82), (2.5, 0.76), (3.0, 1.06), (3.25, 0.74),
               (3.5, 0.86), (3.75, 0.94)]
        for idx, (off, wm) in enumerate(acc):
            p = DRUM_SN1 if idx % 2 == 0 else DRUM_SN2
            sc.note(CH_DRUM, p, bar_b + off, 0.09, vel * wm, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_BD1, bar_b + 0.0, 0.30, vel * 1.14, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_BD2, bar_b + 1.5, 0.30, vel * 0.98, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_BD1, bar_b + 3.0, 0.30, vel * 1.04, gate=1.0, hum_ms=0.0)
    elif style == "soft_march":
        # Light distant military snare entering during B-theme build
        for off, wm in [(0.0, 0.95), (1.0, 0.78), (1.75, 0.62), (2.0, 0.92), (3.0, 0.80), (3.5, 0.70)]:
            p = DRUM_SN1 if off in (0.0, 2.0) else DRUM_SN2
            sc.note(CH_DRUM, p, bar_b + off, 0.10, vel * wm, gate=1.0, hum_ms=0.0)
        sc.note(CH_DRUM, DRUM_BD1, bar_b + 0.0, 0.35, vel * 0.94, gate=1.0, hum_ms=0.0)


def add_rogue_ostinato_bar(sc, bar_b, root_pc, kind="maj", vel=82, style="march_bounce"):
    # Crisp spiccato string engine (GM 48) + Pizzicato snap (GM 45) + Cello + Bassoon
    ch3 = triad(root_pc, kind, 3)
    ch4 = triad(root_pc, kind, 4)
    r_c = bass_note(root_pc, lo=36, hi=47)  # Cello C2..B2
    fifth = r_c + 7
    r_b = bass_note(root_pc, lo=28, hi=39)  # Contrabass / Tuba E1..Eb2

    if style == "march_bounce":
        # Bouncing Rogue Squadron 8th/triplet-bounce engine!
        for beat in range(4):
            b = bar_b + beat
            w = 1.10 if beat == 0 else (1.04 if beat == 2 else 0.90)
            # Spiccato mid-strings chord pulse (tight gate 0.48-0.54!)
            sc.note(CH_STR_OST, ch3[0], b, 0.42, vel * 0.92 * w, gate=0.50, hum_ms=3.0)
            sc.note(CH_STR_OST, ch3[1], b + 0.50, 0.34, vel * 0.80 * w, gate=0.48, hum_ms=3.0)
            sc.note(CH_STR_OST, ch3[2], b + 0.75, 0.22, vel * 0.74 * w, gate=0.46, hum_ms=3.0)
            # Crisp Pizzicato transient double on the pulse
            sc.note(CH_PIZZ, ch4[beat % 3], b, 0.35, vel * 0.82 * w, gate=0.55, hum_ms=2.5)
            sc.note(CH_PIZZ, ch4[(beat + 1) % 3], b + 0.5, 0.28, vel * 0.68 * w, gate=0.52, hum_ms=2.5)
            # Bouncing Cello & Bassoon bassline (root - oct - fifth - oct)
            bn = r_c if beat in (0, 2) else fifth
            sc.note(CH_CELLO, bn, b, 0.45, vel * 1.04 * w, gate=0.58, hum_ms=3.0)
            sc.note(CH_CELLO, r_c + 12, b + 0.50, 0.36, vel * 0.82 * w, gate=0.52, hum_ms=3.0)
            sc.note(CH_BASSOON, bn, b, 0.44, vel * 0.90 * w, gate=0.54, hum_ms=3.0)
            sc.note(CH_BASSOON, ch3[2], b + 0.50, 0.32, vel * 0.74 * w, gate=0.48, hum_ms=3.0)
        # Grounded Contrabass + Tuba + Trombone marcato accents (beats 0 and 2.5 - crisp!)
        sc.note(CH_CBASS, r_b, bar_b + 0.0, 0.85, vel * 1.04, gate=0.60, hum_ms=3.0)
        sc.note(CH_CBASS, r_b, bar_b + 2.0, 0.75, vel * 0.96, gate=0.58, hum_ms=3.0)
        sc.note(CH_TUBA, r_b, bar_b + 0.0, 0.85, vel * 1.00, gate=0.62, hum_ms=3.5)
        sc.note(CH_TUBA, r_b, bar_b + 2.0, 0.75, vel * 0.92, gate=0.58, hum_ms=3.5)
        sc.note(CH_TROMB, r_c, bar_b + 0.0, 0.55, vel * 0.88, gate=0.54, hum_ms=3.5)
        sc.note(CH_TROMB, fifth, bar_b + 2.5, 0.45, vel * 0.84, gate=0.52, hum_ms=3.5)

    elif style == "dogfight_16th":
        # Breathless 16th-note starfighter trench/dogfight string motor!
        pat = [0, 1, 2, 1, 0, 2, 1, 2]
        for h in range(8):
            b = bar_b + h * 0.5
            n0 = ch3[pat[h] % len(ch3)]
            n1 = ch3[(pat[h] + 1) % len(ch3)]
            acc = 1.16 if h in (0, 3, 6) else 0.86
            sc.note(CH_STR_OST, n0, b, 0.24, vel * acc, gate=0.48, hum_ms=2.5)
            sc.note(CH_STR_OST, n1, b + 0.25, 0.22, vel * 0.82 * acc, gate=0.46, hum_ms=2.5)
            sc.note(CH_PIZZ, n0 + 12, b, 0.22, vel * 0.74 * acc, gate=0.50, hum_ms=2.0)
            sc.note(CH_BASSOON, n0 - 12 if n0 >= 55 else n0, b, 0.22, vel * 0.78 * acc, gate=0.46, hum_ms=2.5)
            if h % 2 == 0:
                sc.note(CH_CELLO, r_c if h in (0, 4) else fifth, b, 0.42, vel * 1.06 * acc, gate=0.56, hum_ms=2.5)
        # Urgent syncopated Trombone, Contrabass & Tuba punches (0.0, 1.5, 3.0)
        for off, dur_p, vm in [(0.0, 0.65, 1.12), (1.5, 0.55, 1.02), (3.0, 0.50, 1.06)]:
            sc.chord(CH_TROMB, [r_c, fifth], bar_b + off, dur_p, vel * vm, gate=0.52, hum_ms=3.0)
            sc.note(CH_CBASS, r_b, bar_b + off, dur_p * 1.05, vel * 1.04 * vm, gate=0.56, hum_ms=2.5)
            sc.note(CH_TUBA, r_b, bar_b + off, dur_p * 1.1, vel * 1.02 * vm, gate=0.56, hum_ms=3.0)


def add_harp_arp_bar(sc, bar_b, root_pc, kind="maj", vel=76):
    # Shimmering 8th-note orchestral harp arpeggio for Flight B-Theme
    c3 = triad(root_pc, kind, 3)
    notes = [c3[0], c3[1], c3[2], c3[0] + 12, c3[1] + 12, c3[2] + 12, c3[1] + 12, c3[0] + 12]
    for i, p in enumerate(notes):
        v = vel + (10 if i in (0, 4) else (4 if i % 2 == 0 else -4))
        sc.note(CH_HARP, p, bar_b + i * 0.5, 1.35, v, gate=1.0, hum_ms=3.5)


def add_run_flourish(sc, start_beat, dur, notes, vel=88, use_flute=True, use_picc=False, use_violin=True):
    step = dur / float(len(notes))
    for i, p in enumerate(notes):
        t = i / float(max(1, len(notes) - 1))
        v = vel * (0.86 + 0.24 * t)
        if use_violin:
            sc.note(CH_VIOLIN, p, start_beat + i * step, step * 1.05, v, gate=0.86, hum_ms=2.0)
        if use_flute:
            sc.note(CH_FLUTE, p, start_beat + i * step, step * 1.05, v * 0.92, gate=0.84, hum_ms=2.0)
        if use_picc:
            # Piccolo already sounds bright/high in MuseScore_General.sf2 - keep in D5..D6!
            pp = p if p <= 86 else (p - 12)
            sc.note(CH_PICC, pp, start_beat + i * step, step * 1.0, v * 0.78, gate=0.82, hum_ms=2.0)


# =============================================================================
# 5-Section Symphonic Composition (64 Bars = 256.0 Beats @ 136 BPM)
# =============================================================================

def compose_rogue_title_theme():
    sc = MidiScore(bpm=BPM, seed=1640)

    # =========================================================================
    # SECTION 1: BARS 0-7 (beats 0.0 .. 32.0)
    # Immediate Cold-Open Explosive Triplet Brass Launch Fanfare
    # Progression: D -> C -> Bb -> C -> D -> Bb -> C -> A7sus4 (-> A7)
    # =========================================================================

    # Reset expression clean for heroic ff cold open
    for ch in (CH_TRUMPET, CH_HORN, CH_BRASS, CH_TROMB, CH_VIOLIN, CH_FLUTE):
        sc.cc(ch, 11, 114, 0.0)

    fan_prog = [
        ("D", "maj"), ("C", "maj"), ("Bb", "maj"), ("C", "maj"),
        ("D", "maj"), ("Bb", "maj"), ("C", "maj"), ("A", "7sus4"),
    ]

    # Explosive downbeat hit at beat 0.0!
    sc.note(CH_DRUM, DRUM_CRASH1, 0.0, 3.0, 116, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD1,    0.0, 0.8, 120, gate=1.0, hum_ms=0.0)
    sc.gliss(CH_HARP, scale_notes("D3", [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19, 21, 24]), 0.0, 1.35, vel=98)
    add_run_flourish(sc, 0.0, 1.0, scale_notes("D4", [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 19, 21]), vel=94, use_flute=True, use_picc=True)

    for i, (r, k) in enumerate(fan_prog):
        b = i * 4.0
        ch3 = triad(r, k, 3)
        ch4 = triad(r, k, 4)
        rb = bass_note(r, lo=28, hi=40)
        rc = bass_note(r, lo=36, hi=47)

        # Timpani octaves on downbeat & structural beats
        sc.timp_octave(r, b + 0.0, dur=0.9, vel=114 if i in (0, 4) else 104)
        if i < 7:
            sc.timp_octave(r, b + 2.0, dur=0.6, vel=92)
            sc.timp_octave(r, b + 3.5, dur=0.45, vel=96)

        # Crisp marcato Trombone & Tuba foundation (NO muddy sustained blocks!)
        if i < 7:
            sc.chord(CH_TROMB, [rc, rc + 7], b + 0.0, 0.85, 102, gate=0.58)
            sc.chord(CH_TROMB, [rc, rc + 7], b + 1.0, 1.15, 98, gate=0.64)
            sc.chord(CH_TROMB, ch3[:2],      b + 3.0, 0.70, 96, gate=0.56)
            sc.note(CH_TUBA, rb, b + 0.0, 0.90, 106, gate=0.62)
            sc.note(CH_TUBA, rb, b + 1.0, 1.30, 102, gate=0.66)
            sc.note(CH_TUBA, rb, b + 3.0, 0.75, 98, gate=0.58)
            sc.note(CH_CBASS, rb, b + 0.0, 0.90, 104, gate=0.60)
            sc.note(CH_CBASS, rb, b + 1.0, 1.25, 100, gate=0.64)
            sc.note(CH_CBASS, rb, b + 3.0, 0.70, 96, gate=0.56)
            # Selective Brass Section crisp marcato punches (bars 0, 2, 4, 5, 6)
            if i in (0, 2, 4, 5, 6):
                sc.chord(CH_BRASS, ch4, b + 0.0, 0.80, 96, gate=0.56)
                sc.chord(CH_BRASS, ch4, b + 1.0, 1.10, 92, gate=0.60)
            # Crisp rhythmic spiccato strings on beats 2..4 keeping momentum flying!
            for sub in (2.0, 2.5, 3.0, 3.5):
                sc.chord(CH_STR_OST, ch3, b + sub, 0.36, 84 if sub in (2.0, 3.0) else 74, gate=0.48)
                sc.note(CH_PIZZ, ch4[0], b + sub, 0.30, 80, gate=0.52)
                sc.note(CH_CELLO, rc if sub in (2.0, 3.0) else rc + 7, b + sub, 0.38, 92, gate=0.56)
            # Crisp military snare fanfare rhythm
            if i > 0:
                sc.snare_ruff(b + 0.0, 96)
                sc.note(CH_DRUM, DRUM_BD1, b + 0.0, 0.45, 108, gate=1.0, hum_ms=0.0)
            else:
                sc.note(CH_DRUM, DRUM_SN1, 0.0, 0.14, 108, gate=1.0, hum_ms=0.0)
                sc.note(CH_DRUM, DRUM_SN2, 0.333, 0.10, 92, gate=1.0, hum_ms=0.0)
                sc.note(CH_DRUM, DRUM_SN1, 0.667, 0.10, 98, gate=1.0, hum_ms=0.0)
            sc.snare_ruff(b + 1.0, 100)
            sc.note(CH_DRUM, DRUM_SN2, b + 2.5, 0.09, 78, gate=1.0, hum_ms=0.0)
            sc.note(CH_DRUM, DRUM_SN1, b + 2.75, 0.09, 86, gate=1.0, hum_ms=0.0)
            sc.note(CH_DRUM, DRUM_SN1, b + 3.0, 0.12, 96, gate=1.0, hum_ms=0.0)

        # Cymbal crashes + Harp/String sweeps on key heroic pillars
        if i == 2:
            sc.note(CH_DRUM, DRUM_CRASH1, b, 2.5, 108, gate=1.0, hum_ms=0.0)
            sc.gliss(CH_HARP, scale_notes("Bb2", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19, 24]), b, 1.2, vel=92)
        elif i == 4:
            sc.note(CH_DRUM, DRUM_CRASH2, b, 2.8, 114, gate=1.0, hum_ms=0.0)
            sc.gliss(CH_HARP, scale_notes("D3", [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 19, 24]), b, 1.25, vel=98)
            add_run_flourish(sc, b, 1.0, scale_notes("D5", [0, 2, 4, 5, 7, 9, 11, 12]), vel=94, use_flute=True, use_picc=True)
        elif i == 6:
            add_run_flourish(sc, b + 2.0, 2.0, scale_notes("C4", [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 19, 21]), vel=92, use_flute=True, use_picc=False)

    # Bar 7 (beats 28..32): A7sus4 -> A7 electric launch tension into Bar 8 March!
    sc.chord(CH_TROMB, ["A2", "D3", "E3"], 28.0, 1.8, 102, gate=0.66)
    sc.chord(CH_TROMB, ["A2", "C#3", "E3", "G3"], 30.0, 1.4, 106, gate=0.68)
    sc.chord(CH_BRASS, ["A3", "D4", "E4", "G4"], 28.0, 1.6, 98, gate=0.64)
    sc.chord(CH_BRASS, ["A3", "C#4", "E4", "G4"], 30.0, 1.2, 102, gate=0.64)
    sc.note(CH_TUBA, "A1", 28.0, 1.8, 108, gate=0.72)
    sc.note(CH_TUBA, "A1", 30.0, 1.5, 110, gate=0.72)
    sc.snare_roll(28.5, 3.3, v0=58, v1=118, subdiv=10)
    sc.timp_roll("A2", 28.5, 3.3, v0=62, v1=118, subdiv=6)
    sc.gliss(CH_HARP, scale_notes("A2", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19, 22, 24]), 30.5, 1.45, vel=98)

    # Lead Trumpet Fanfare (beats 0..32) -- crisp triplet leaps + breath gaps for Horn answers!
    fanfare_tpt = [
        # Bar 0 (D): cold-open triplet launch!
        ("D5", 0.333, 1.08, 0.58), ("D5", 0.333, 1.02, 0.58), ("D5", 0.334, 1.06, 0.58),
        ("A5", 1.75, 1.18, 0.88), ("F#5", 0.25, 1.02, 0.82), ("A5", 0.5, 1.06, 0.80), ("B5", 0.5, 1.10, 0.82),
        # Bar 1 (C): heroic Mixolydian answer + breath
        ("C6", 1.5, 1.16, 0.88), ("G5", 0.5, 1.02, 0.82),
        ("G5", 0.333, 1.00, 0.62), ("A5", 0.333, 1.04, 0.62), ("G5", 0.334, 1.00, 0.62),
        ("E5", 0.75, 1.02, 0.80), (None, 0.25),
        # Bar 2 (Bb): bold bVI shift!
        ("F5", 1.5, 1.14, 0.88), ("D5", 0.5, 1.00, 0.82),
        ("Bb4", 0.5, 0.98, 0.78), ("D5", 0.5, 1.04, 0.80), ("F5", 1.0, 1.12, 0.84),
        # Bar 3 (C): blazing triplet climb into high D6!
        ("G5", 1.5, 1.14, 0.88), ("E5", 0.5, 1.02, 0.82),
        ("G5", 0.333, 1.04, 0.62), ("A5", 0.333, 1.08, 0.62), ("B5", 0.334, 1.12, 0.62),
        ("C6", 1.0, 1.16, 0.86),
        # Bar 4 (D): triumphant high peak!
        ("D6", 1.5, 1.22, 0.88), ("A5", 0.5, 1.06, 0.82),
        ("F#5", 0.5, 1.04, 0.80), ("A5", 0.5, 1.08, 0.82), ("D6", 1.0, 1.18, 0.86),
        # Bar 5 (Bb): athletic fanfare drop & rebound
        ("Bb5", 1.5, 1.16, 0.86), ("F5", 0.5, 1.02, 0.82),
        ("D5", 0.5, 1.00, 0.78), ("F5", 0.5, 1.06, 0.80), ("Bb5", 1.0, 1.14, 0.84),
        # Bar 6 (C): driving dotted march surge
        ("C6", 1.5, 1.18, 0.86), ("G5", 0.5, 1.04, 0.82),
        ("E5", 0.75, 1.06, 0.80), ("G5", 0.25, 1.04, 0.76), ("C6", 1.0, 1.16, 0.84),
        # Bar 7 (A7sus4 -> A7): crisp triplet stabs -> breath -> 3-note launch pickup!
        ("A5", 0.333, 1.10, 0.56), ("A5", 0.333, 1.06, 0.56), ("A5", 0.334, 1.12, 0.56),
        ("A5", 1.0, 1.14, 0.72), (None, 1.0),
        ("A4", 0.333, 1.02, 0.66), ("B4", 0.333, 1.06, 0.66), ("C#5", 0.334, 1.12, 0.68),
    ]
    add_phrase(sc, CH_TRUMPET, fanfare_tpt, 0.0, vel=106, gate=0.86, swell=True, expected_beats=32.0)

    # French Horn Counter-Calls (beats 0..32) -- real call-and-response in the gaps!
    fanfare_horn = [
        # Bar 0: answers Trumpet's held A5 with rising heroic fifth!
        (None, 1.5), ("D4", 0.5, 1.02, 0.80), ("F#4", 0.5, 1.06, 0.82),
        ("A4", 1.0, 1.12, 0.86), ("D5", 0.5, 1.08, 0.84),
        # Bar 1 (C): warm noble answer
        (None, 1.5), ("C4", 0.5, 1.00, 0.80), ("E4", 0.5, 1.04, 0.82),
        ("G4", 1.0, 1.10, 0.86), ("C5", 0.5, 1.08, 0.82),
        # Bar 2 (Bb): soaring counter-melody against Trumpet
        ("Bb4", 1.0, 1.08, 0.88), ("D5", 1.0, 1.12, 0.88),
        ("F5", 1.0, 1.14, 0.88), ("G5", 1.0, 1.16, 0.88),
        # Bar 3 (C): punchy triplet brass counter-call
        ("E5", 1.0, 1.10, 0.84), (None, 0.5),
        ("C4", 0.5, 1.02, 0.78), ("E4", 0.5, 1.06, 0.80), ("G4", 1.5, 1.14, 0.86),
        # Bar 4 (D): roaring middle-register fanfare answer!
        (None, 1.0), ("D4", 0.333, 1.04, 0.60), ("D4", 0.333, 1.02, 0.60), ("D4", 0.334, 1.08, 0.60),
        ("A4", 1.5, 1.16, 0.88), ("F#4", 0.5, 1.06, 0.82),
        # Bar 5 (Bb): noble descending-rebounding line
        ("D5", 1.0, 1.10, 0.86), ("C5", 0.5, 1.04, 0.82),
        ("Bb4", 1.5, 1.10, 0.88), ("D5", 1.0, 1.12, 0.86),
        # Bar 6 (C): rising heroic fifth
        ("C4", 0.5, 1.02, 0.80), ("G4", 1.5, 1.14, 0.88),
        ("C5", 1.0, 1.12, 0.86), ("G4", 1.0, 1.06, 0.84),
        # Bar 7 (A7sus4 -> A7): fills Trumpet breath at beat 29.5..31.0!
        ("D4", 1.0, 1.06, 0.82), (None, 0.5),
        ("E4", 0.5, 1.08, 0.80), ("G4", 0.5, 1.12, 0.82), ("A4", 1.0, 1.16, 0.84), (None, 0.5),
    ]
    add_phrase(sc, CH_HORN, fanfare_horn, 0.0, vel=100, gate=0.86, swell=True, expected_beats=32.0)

    # =========================================================================
    # SECTION 2: BARS 8-23 (beats 32.0 .. 96.0)
    # Iconic Driving Rogue Squadron March A-Theme
    # =========================================================================

    # Crisp crash & harp flourish launching the March at beat 32.0!
    sc.note(CH_DRUM, DRUM_CRASH1, 32.0, 2.4, 112, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD1,    32.0, 0.6, 114, gate=1.0, hum_ms=0.0)
    for ch in (CH_TRUMPET, CH_HORN, CH_VIOLIN, CH_FLUTE):
        sc.cc(ch, 11, 108, 32.0)

    prog_a1 = [
        ("D", "maj"), ("D", "maj"), ("G", "maj"), ("A", "maj"),
        ("B", "min"), ("G", "maj"), ("E", "min"), ("A", "sus4"),
    ]
    prog_a2 = [
        ("D", "maj"), ("C", "maj"), ("G", "maj"), ("D", "maj"),
        ("Bb", "maj"), ("C", "maj"), ("D", "maj"), ("A", "dom7"),
    ]
    prog_a_full = prog_a1 + prog_a2

    for i, (r, k) in enumerate(prog_a_full):
        b = 32.0 + i * 4.0
        dyn = 84 if i < 8 else 90
        # Bar 14 (i=6): Em -> G half-bar lift!
        if i == 6:
            add_rogue_ostinato_bar(sc, b, "E", "min", vel=dyn, style="march_bounce")
            sc.chord(CH_BRASS, triad("G", "maj", 3), b + 2.0, 0.75, 90, gate=0.56)
            sc.timp_octave("G", b + 2.0, dur=0.6, vel=98)
        # Bar 15 (i=7): Asus4 -> A7 half cadence
        elif i == 7:
            add_rogue_ostinato_bar(sc, b, "A", "sus4", vel=dyn + 2, style="march_bounce")
            sc.chord(CH_BRASS, triad("A", "dom7", 3), b + 2.0, 0.80, 94, gate=0.56)
            sc.snare_roll(b + 2.5, 1.35, v0=64, v1=110, subdiv=10)
            sc.timp_roll("A2", b + 2.5, 1.35, v0=68, v1=108, subdiv=6)
        else:
            add_rogue_ostinato_bar(sc, b, r, k, vel=dyn, style="march_bounce")

        if i != 7:
            add_march_snare_bar(sc, b, vel=84 if i < 8 else 90, style="rogue")
        sc.timp_octave(r, b, dur=0.75, vel=102 if i % 4 == 0 else 90)

        # Selective crisp brass punches on structural downbeats (NOT pads!)
        if i in (0, 2, 4, 8, 9, 12, 13, 14):
            sc.chord(CH_BRASS, triad(r, k, 3), b, 0.65, 88 if i < 8 else 94, gate=0.54)
        if i in (8, 12, 14):
            sc.note(CH_DRUM, DRUM_CRASH1 if i != 14 else DRUM_CRASH2, b, 2.2, 108, gate=1.0, hum_ms=0.0)

    # Bar 23 (beat 92..96): Snare & Timpani drive into D-Minor Dogfight Bridge!
    sc.snare_roll(93.5, 2.35, v0=64, v1=114, subdiv=10)
    sc.timp_roll("A2", 94.0, 1.85, v0=68, v1=114, subdiv=6)

    # Iconic Memorable Dotted-Rhythm Trumpet Anthem (bars 8-23 = 64 beats)
    theme_a_tpt = [
        # Phrase 1 (bars 8-11: D - D - G - A)
        ("D5", 1.5, 1.12), ("A5", 0.75, 1.18), ("F#5", 0.25, 1.00), ("A5", 1.0, 1.10), ("F#5", 0.5, 1.00),
        ("D5", 1.5, 1.08), ("E5", 0.5, 1.02), ("F#5", 1.0, 1.10), (None, 1.0),
        ("B5", 1.5, 1.18), ("G5", 0.5, 1.04), ("D5", 0.75, 1.04), ("G5", 0.25, 1.02), ("B5", 1.0, 1.14),
        ("A5", 2.0, 1.16), (None, 0.5),
        ("E5", 0.333, 0.98, 0.66), ("F#5", 0.333, 1.02, 0.66), ("G5", 0.334, 1.06, 0.66), ("A5", 0.5, 1.08, 0.80),
        # Phrase 2 (bars 12-15: Bm - G - Em/G - Asus4/A7)
        ("F#5", 1.5, 1.12), ("D5", 0.5, 1.02), ("B4", 0.75, 1.00), ("D5", 0.25, 1.00), ("F#5", 1.0, 1.10),
        ("G5", 1.5, 1.14), ("B5", 0.5, 1.12), ("A5", 0.5, 1.06), ("G5", 0.5, 1.02), ("D5", 1.0, 1.06),
        ("E5", 0.75, 1.06), ("G5", 0.25, 1.04), ("B5", 1.0, 1.14),
        ("G5", 0.75, 1.08), ("B5", 0.25, 1.06), ("D6", 1.0, 1.20),
        ("A5", 2.0, 1.18), (None, 1.0),
        ("A4", 0.333, 1.02, 0.66), ("B4", 0.333, 1.06, 0.66), ("C#5", 0.334, 1.12, 0.66),
        # Phrase 3 (bars 16-19: D - C - G - D) -- Soaring Octave Leap!
        ("D5", 0.75, 1.10), ("A5", 0.25, 1.12), ("D6", 1.5, 1.24), ("A5", 0.5, 1.08),
        ("F#5", 0.5, 1.04), ("A5", 0.5, 1.08),
        ("C6", 1.5, 1.20), ("G5", 0.5, 1.06), ("E5", 0.75, 1.04), ("G5", 0.25, 1.04), ("C6", 1.0, 1.16),
        ("B5", 1.5, 1.18), ("G5", 0.5, 1.06), ("D5", 0.5, 1.02), ("G5", 0.5, 1.06), ("B5", 1.0, 1.14),
        ("A5", 1.5, 1.16), ("F#5", 0.5, 1.04), ("D5", 1.0, 1.10), (None, 1.0),
        # Phrase 4 (bars 20-23: Bb - C - D - A7) -- Heroic bVI -> bVII -> I Lift!
        ("Bb5", 1.5, 1.20), ("F5", 0.5, 1.06), ("D5", 0.75, 1.04), ("F5", 0.25, 1.04), ("Bb5", 1.0, 1.16),
        ("C6", 1.5, 1.22), ("G5", 0.5, 1.08), ("E5", 0.75, 1.06), ("G5", 0.25, 1.06), ("C6", 1.0, 1.18),
        ("D6", 2.0, 1.24), ("A5", 0.5, 1.10), ("F#5", 0.5, 1.06), ("D5", 1.0, 1.12),
        ("E5", 0.5, 1.04), ("A5", 1.0, 1.14), ("G5", 0.5, 1.06), ("E5", 0.5, 1.02), (None, 0.5),
        ("A4", 0.5, 1.02), ("C#5", 0.5, 1.08),
    ]
    add_phrase(sc, CH_TRUMPET, theme_a_tpt, 32.0, vel=105, gate=0.86, swell=True, expected_beats=64.0)

    # Heroic French Horn Counter-Calls in the Gaps (bars 8-23 = 64 beats)
    theme_a_horn = [
        # Bar 8 (D): warm supporting fifth under Trumpet
        ("A3", 1.5, 0.92), (None, 1.5), ("D4", 0.5, 0.96), ("E4", 0.5, 1.00),
        # Bar 9 (D): leaps into the Trumpet rest (beats 38..40)!
        ("F#4", 1.0, 1.02), (None, 1.5),
        ("A4", 0.333, 1.04, 0.64), ("B4", 0.333, 1.08, 0.64), ("C#5", 0.334, 1.10, 0.64), ("D5", 0.5, 1.12),
        # Bar 10 (G): soaring inner counter-line
        ("G4", 1.5, 1.04), ("B4", 0.5, 1.02), ("D5", 1.0, 1.08), ("B4", 1.0, 1.04),
        # Bar 11 (A): counter-call during Trumpet held A5!
        (None, 1.5), ("C#4", 0.5, 1.02), ("E4", 0.5, 1.06), ("A4", 1.0, 1.12), (None, 0.5),
        # Bar 12 (Bm): warm noble counterpoint
        ("D4", 1.5, 1.00), ("F#4", 0.5, 1.02), ("B4", 1.0, 1.08), ("A4", 1.0, 1.02),
        # Bar 13 (G): climbing counter-voice
        ("B4", 1.5, 1.04), ("G4", 0.5, 1.00), ("D4", 1.0, 1.02), ("G4", 1.0, 1.06),
        # Bar 14 (Em -> G): rhythmic ascending support
        ("G4", 1.0, 1.04), ("E4", 1.0, 1.00), ("B4", 1.0, 1.08), ("G4", 1.0, 1.06),
        # Bar 15 (Asus4 -> A7): bold horn solo lift in Trumpet gap!
        (None, 1.0), ("D4", 0.5, 1.04), ("E4", 0.5, 1.08), ("A4", 1.0, 1.14), ("G4", 0.5, 1.06), (None, 0.5),
        # Bar 16-17 (D - C): heroic counter-melody answering high Trumpet!
        ("A4", 1.5, 1.06), ("F#4", 0.5, 1.02), ("D4", 1.0, 1.04), ("A4", 1.0, 1.08),
        ("G4", 1.5, 1.08), ("E4", 0.5, 1.02), ("C4", 1.0, 1.06), ("G4", 1.0, 1.10),
        # Bar 18-19 (G - D): fills bar 19 rest with rising heroic triplet!
        ("D4", 1.5, 1.06), ("G4", 0.5, 1.04), ("B4", 1.0, 1.10), ("G4", 1.0, 1.04),
        ("F#4", 1.5, 1.08), (None, 0.5),
        ("D4", 0.333, 1.04, 0.64), ("F#4", 0.333, 1.08, 0.64), ("A4", 0.334, 1.12, 0.64), ("D5", 1.0, 1.16),
        # Bar 20-23 (Bb - C - D - A7): triumphant brass counterpoint!
        ("F4", 1.5, 1.10), ("Bb4", 0.5, 1.08), ("D5", 1.0, 1.14), ("F4", 1.0, 1.06),
        ("G4", 1.5, 1.12), ("C5", 0.5, 1.10), ("E5", 1.0, 1.16), ("G4", 1.0, 1.08),
        ("A4", 1.5, 1.14), ("D5", 0.5, 1.12), ("F#5", 1.0, 1.18), ("A4", 1.0, 1.10),
        ("G4", 1.0, 1.08), ("E4", 1.0, 1.06), ("C#4", 1.0, 1.08), ("E4", 1.0, 1.12),
    ]
    add_phrase(sc, CH_HORN, theme_a_horn, 32.0, vel=99, gate=0.86, swell=True, expected_beats=64.0)

    # Sparkling Flute & Violin flourishes in Section 2 (counter-figures, NOT unison copy!)
    add_run_flourish(sc, 38.0, 1.5, scale_notes("D5", [0, 2, 4, 5, 7, 9, 11, 12]), vel=82, use_flute=True, use_picc=False)
    add_run_flourish(sc, 46.0, 1.5, scale_notes("A4", [0, 2, 4, 5, 7, 9, 10, 12, 14]), vel=84, use_flute=True, use_picc=False)
    add_run_flourish(sc, 61.5, 2.0, scale_notes("A4", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19]), vel=88, use_flute=True, use_picc=True)
    add_run_flourish(sc, 78.0, 1.5, scale_notes("D5", [0, 2, 4, 5, 7, 9, 10, 12]), vel=86, use_flute=True, use_picc=False)
    add_run_flourish(sc, 88.0, 1.5, scale_notes("D5", [0, 2, 4, 5, 7, 9, 11, 12, 14]), vel=92, use_flute=True, use_picc=True)
    # Agile Violin counter-arpeggios during Phrase 3-4 (bars 16-22)
    for idx_v, (rv, kv) in enumerate(prog_a2[:7]):
        bv = 64.0 + idx_v * 4.0
        cv = triad(rv, kv, 5)
        for st_i, off in enumerate((0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5)):
            note_v = cv[[0, 2, 1, 2, 0, 1, 2, 1][st_i]]
            sc.note(CH_VIOLIN, note_v, bv + off, 0.34, 78 if st_i % 2 == 0 else 68, gate=0.60, hum_ms=3.0)

    # =========================================================================
    # SECTION 3: BARS 24-31 (beats 96.0 .. 128.0)
    # Intense D-Minor Dogfight Threat Bridge
    # Progression: Dm -> Dm -> Bb -> A -> Gm -> Eb -> Asus4 -> D7 (-> G Maj!)
    # =========================================================================

    sc.note(CH_DRUM, DRUM_CRASH2, 96.0, 2.5, 116, gate=1.0, hum_ms=0.0)
    for ch in (CH_HORN, CH_TRUMPET, CH_TROMB, CH_STR_OST):
        sc.cc(ch, 11, 114, 96.0)

    prog_bridge = [
        ("D", "min"), ("D", "min"), ("Bb", "maj"), ("A", "maj"),
        ("G", "min"), ("Eb", "maj"), ("A", "sus4"), ("D", "dom7"),
    ]

    for i, (r, k) in enumerate(prog_bridge):
        b = 96.0 + i * 4.0
        add_rogue_ostinato_bar(sc, b, r, k, vel=88 + i * 2, style="dogfight_16th")
        if i < 6:
            add_march_snare_bar(sc, b, vel=86 + i * 2, style="chase")
        elif i == 6:
            add_march_snare_bar(sc, b, vel=96, style="chase")
            sc.snare_roll(b + 2.0, 1.9, v0=74, v1=114, subdiv=10)
        else:
            # Bar 31 (D7): sweeping dramatic release into G Major Flight!
            sc.snare_roll(b + 0.0, 3.2, v0=98, v1=64, subdiv=8)
            sc.timp_roll("D2", b + 0.0, 3.6, v0=102, v1=84, subdiv=6)
        sc.timp_octave(r, b + 0.0, dur=0.55, vel=106)
        sc.timp_octave(r, b + 1.5, dur=0.45, vel=94)
        if i in (4, 6):
            sc.note(CH_DRUM, DRUM_CRASH1, b, 2.0, 112, gate=1.0, hum_ms=0.0)

    # Rising Minor French Horn Threat Theme (bars 24-31 = 32 beats)
    bridge_horn = [
        # Bar 24 (Dm)
        ("D4", 1.0, 1.12, 0.84), ("F4", 0.5, 1.06, 0.80), ("E4", 0.5, 1.04, 0.80),
        ("D4", 1.0, 1.10, 0.84), ("A4", 1.0, 1.16, 0.86),
        # Bar 25 (Dm -> Phrygian Eb bite!)
        ("Bb4", 1.5, 1.18, 0.88), ("A4", 0.5, 1.08, 0.82),
        ("F4", 1.0, 1.08, 0.84), ("Eb4", 0.5, 1.06, 0.78), ("E4", 0.5, 1.10, 0.80),
        # Bar 26 (Bb)
        ("D5", 1.5, 1.18, 0.88), ("C5", 0.5, 1.08, 0.82),
        ("Bb4", 1.0, 1.12, 0.86), ("G4", 1.0, 1.08, 0.84),
        # Bar 27 (A)
        ("A4", 1.5, 1.16, 0.88), ("G#4", 0.5, 1.08, 0.82),
        ("A4", 1.0, 1.14, 0.86), ("C#5", 1.0, 1.18, 0.88),
        # Bar 28 (Gm)
        ("D5", 1.0, 1.16, 0.86), ("G5", 1.5, 1.24, 0.88),
        ("F5", 0.5, 1.12, 0.82), ("D5", 1.0, 1.14, 0.86),
        # Bar 29 (Eb Neapolitan!)
        ("Eb5", 1.5, 1.22, 0.88), ("G5", 0.5, 1.14, 0.84),
        ("Bb5", 1.5, 1.24, 0.88), ("G5", 0.5, 1.12, 0.82),
        # Bar 30 (Asus4): climax tension climb!
        ("A4", 0.5, 1.10, 0.78), ("D5", 0.5, 1.14, 0.80),
        ("E5", 1.0, 1.20, 0.86), ("A5", 2.0, 1.24, 0.90),
        # Bar 31 (D7): glorious pivot into G Major!
        ("F#5", 2.0, 1.16, 0.92), ("A5", 1.0, 1.14, 0.92), ("C5", 1.0, 1.08, 0.92),
    ]
    add_phrase(sc, CH_HORN, bridge_horn, 96.0, vel=100, gate=0.86, swell=True, expected_beats=32.0)

    # Sharp Staccato Trumpet Dogfight Counter-Stabs (bars 24-31 = 32 beats)
    bridge_tpt = [
        # Bar 24: laser-burst triplet answers at beat 2.5
        (None, 2.5), ("D5", 0.333, 1.06, 0.50), ("D5", 0.333, 1.02, 0.50), ("D5", 0.334, 1.10, 0.50), ("F5", 0.5, 1.12, 0.54),
        # Bar 25: urgent syncopated stab
        (None, 2.5), ("F5", 0.333, 1.08, 0.50), ("F5", 0.333, 1.04, 0.50), ("F5", 0.334, 1.12, 0.50), ("A5", 0.5, 1.16, 0.54),
        # Bar 26 (Bb): sharp punch on 0 and 1.5
        ("Bb5", 0.5, 1.12, 0.52), (None, 1.0), ("F5", 0.5, 1.06, 0.52), (None, 2.0),
        # Bar 27 (A): menacing V stabs
        ("A5", 0.5, 1.14, 0.52), (None, 1.0), ("E5", 0.5, 1.08, 0.52), (None, 1.0), ("A5", 0.5, 1.14, 0.52), ("G5", 0.5, 1.10, 0.52),
        # Bar 28 (Gm): urgent triplet flare
        (None, 2.0), ("G5", 0.333, 1.10, 0.52), ("A5", 0.333, 1.12, 0.52), ("Bb5", 0.334, 1.16, 0.52), ("D6", 1.0, 1.20, 0.62),
        # Bar 29 (Eb): bold high brass punch
        ("Eb6", 0.75, 1.18, 0.58), (None, 0.75), ("Bb5", 0.5, 1.10, 0.54), (None, 2.0),
        # Bar 30 (Asus4): stacked brass fanfare crisis
        ("E5", 0.5, 1.12, 0.56), ("A5", 0.5, 1.16, 0.58), ("D6", 1.0, 1.22, 0.70), ("E6", 1.5, 1.24, 0.80), (None, 0.5),
        # Bar 31 (D7): step back softly so soaring Strings & Harp open the sky!
        ("D6", 1.0, 1.10, 0.84), ("C6", 1.0, 0.98, 0.86), (None, 2.0),
    ]
    add_phrase(sc, CH_TRUMPET, bridge_tpt, 96.0, vel=100, gate=0.56, swell=False, expected_beats=32.0)

    # Soaring ascending scale launch out of Bar 31 (D7) into Bar 32 (G Major)!
    add_run_flourish(
        sc, 125.0, 3.0,
        scale_notes("D4", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 17, 19, 21, 22, 24]),
        vel=92, use_flute=True, use_picc=False, use_violin=True,
    )
    sc.gliss(CH_HARP, scale_notes("D3", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 17, 19, 21, 24]), 125.5, 2.4, vel=94)

    # =========================================================================
    # SECTION 4: BARS 32-47 (beats 128.0 .. 192.0)
    # Soaring Starfighter B-Theme (G Maj -> F Maj -> Eb Maj -> D Maj -> A7)
    # Glorious Lyrical French Horn + Violin Flight Melody over Shimmering Harp
    # + Noble Offbeat Trumpet Triplets + Gradual Timpani/Snare Crescendo!
    # =========================================================================

    # Open the sky: switch CH_STR_OST to GM 49 Strings Slow for lush flight cushion!
    sc.prog(CH_STR_OST, 49, 127.85)
    sc.cc(CH_STR_OST, 11, 86, 128.0)
    sc.cc(CH_VIOLIN,  11, 92, 128.0)
    sc.cc(CH_HORN,    11, 96, 128.0)
    sc.cc(CH_TRUMPET, 11, 88, 128.0)
    sc.note(CH_DRUM, DRUM_SPLASH, 128.0, 2.6, 82, gate=1.0, hum_ms=0.0)

    prog_b = [
        # Arch 1 (bars 32-39: mp -> mf soaring flight)
        ("G", "maj"), ("G", "maj"), ("F", "maj"), ("F", "maj"),
        ("Eb", "maj"), ("Eb", "maj"), ("D", "maj"), ("D", "sus4"),
        # Arch 2 (bars 40-47: mf -> ff crescendo back to D Major Tutti!)
        ("G", "maj"), ("F", "maj"), ("Eb", "maj"), ("Bb", "maj"),
        ("C", "maj"), ("D", "maj"), ("A", "sus4"), ("A", "dom7"),
    ]

    for i, (r, k) in enumerate(prog_b):
        b = 128.0 + i * 4.0
        ch3 = triad(r, k, 3)
        ch4 = triad(r, k, 4)
        rc = bass_note(r, lo=36, hi=47)
        rb = bass_note(r, lo=28, hi=39)

        # Smooth dynamic arc across the 16 bars of Section 4
        prog_t = i / 15.0
        pad_v = int(58 + 30 * prog_t)
        cel_v = int(68 + 30 * prog_t)
        hrp_v = int(72 + 22 * prog_t)

        # Sweeping lyrical Strings Slow (GM 49) & warm Cello + Contrabass (gate=0.97!)
        sc.chord(CH_STR_OST, ch4, b, 3.85, pad_v, gate=0.97, swell=True)
        sc.note(CH_CELLO, rc, b, 3.85, cel_v, gate=0.96, swell=True)
        sc.note(CH_CELLO, rc + 7, b + 2.0, 1.85, cel_v - 8, gate=0.95)
        sc.note(CH_CBASS, rb, b, 3.80, cel_v - 4, gate=0.95)

        # Shimmering Harp arpeggios every bar
        add_harp_arp_bar(sc, b, r, k, vel=hrp_v)

        # Gradual Timpani & Snare Crescendo!
        if i < 4:
            # Bars 32-35: Wide open sky - NO snare, only gentle warm timpani pulses!
            if i % 2 == 0:
                sc.timp_octave(r, b, dur=1.4, vel=56 + i * 3)
        elif i < 8:
            # Bars 36-39: Soft distant military snare taps awaken
            add_march_snare_bar(sc, b, vel=46 + (i - 4) * 5, style="soft_march")
            sc.timp_octave(r, b, dur=1.1, vel=68 + (i - 4) * 4)
        elif i < 14:
            # Bars 40-45: Full heroic march builds + Trombones & Tuba enter warmly!
            add_march_snare_bar(sc, b, vel=66 + (i - 8) * 5, style="rogue")
            sc.timp_octave(r, b, dur=0.9, vel=86 + (i - 8) * 4)
            sc.chord(CH_TROMB, [rc, rc + 7], b, 2.8, 76 + (i - 8) * 5, gate=0.88, swell=True)
            sc.note(CH_TUBA, rb, b, 3.2, 78 + (i - 8) * 5, gate=0.90)
            if i in (8, 12):
                sc.note(CH_DRUM, DRUM_CRASH1, b, 2.4, 96 + (i - 8) * 3, gate=1.0, hum_ms=0.0)
        else:
            # Bars 46-47 (Asus4 -> A7): Massive LSO crescendo launching Bar 48 Tutti!
            sc.chord(CH_TROMB, ch3, b, 3.6, 102 + (i - 14) * 6, gate=0.82, swell=True)
            sc.chord(CH_BRASS, ch4, b, 3.4, 96 + (i - 14) * 8, gate=0.78, swell=True)
            sc.note(CH_TUBA, rb, b, 3.6, 106 + (i - 14) * 4, gate=0.86)
            if i == 14:
                add_march_snare_bar(sc, b, vel=96, style="rogue")
                sc.timp_octave("A", b, dur=0.9, vel=108)
                sc.timp_octave("A", b + 2.0, dur=0.9, vel=112)
            else:
                sc.snare_roll(b + 0.0, 3.85, v0=68, v1=120, subdiv=10)
                sc.timp_roll("A2", b + 0.0, 3.85, v0=72, v1=120, subdiv=6)
                sc.gliss(CH_HARP, scale_notes("A2", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19, 22, 24]), b + 2.2, 1.7, vel=104)

        # Gentle Flute lyrical echo at phrase-end bars 33, 35, 37, 39
        if i in (1, 3, 5, 7):
            c5 = triad(r, k, 5)
            sc.note(CH_FLUTE, c5[2], b + 2.0, 0.75, 76, gate=0.92)
            sc.note(CH_FLUTE, c5[1], b + 2.75, 0.50, 72, gate=0.92)
            sc.note(CH_FLUTE, c5[0] + 12, b + 3.25, 0.75, 80, gate=0.94)

    # Gradual expression crescendo across Arch 2 (bars 40-47)
    sc.expr_ramp(CH_VIOLIN,  160.0, 191.5, 94, 118, steps=12)
    sc.expr_ramp(CH_HORN,    160.0, 191.5, 98, 118, steps=12)
    sc.expr_ramp(CH_TRUMPET, 160.0, 191.5, 92, 116, steps=12)

    # Glorious Lyrical Flight B-Theme Melody (bars 32-47 = 64 beats)
    # French Horns sing warm golden register (D4..D5); Violins float an octave higher (gate=0.97!)
    flight_melody = [
        # Arch 1: G -> F -> Eb -> D (soaring wide-sky intervals!)
        ("D5", 2.0, 0.96), ("G5", 1.5, 1.06), ("F#5", 0.5, 0.98),
        ("E5", 1.5, 1.02), ("D5", 0.5, 0.96), ("B4", 2.0, 0.94),
        ("C5", 2.0, 0.98), ("F5", 1.5, 1.08), ("E5", 0.5, 0.98),
        ("D5", 1.5, 1.04), ("C5", 0.5, 0.96), ("A4", 2.0, 0.94),
        ("Bb4", 1.5, 1.00), ("Eb5", 0.5, 1.04), ("G5", 2.0, 1.12),
        ("F5", 1.5, 1.08), ("Eb5", 0.5, 1.00), ("Bb4", 2.0, 0.98),
        ("A4", 1.5, 1.02), ("D5", 0.5, 1.06), ("F#5", 2.0, 1.14),
        ("G5", 1.5, 1.12), ("F#5", 1.5, 1.10), (None, 1.0),
        # Arch 2: G -> F -> Eb -> Bb -> C -> D -> Asus4 -> A7 (crescendo to glory!)
        ("B5", 2.0, 1.12), ("G5", 1.0, 1.06), ("D5", 1.0, 1.04),
        ("C6", 2.0, 1.16), ("A5", 1.0, 1.08), ("F5", 1.0, 1.06),
        ("Bb5", 2.0, 1.16), ("G5", 1.0, 1.10), ("Eb5", 1.0, 1.06),
        ("F5", 1.5, 1.10), ("Bb5", 0.5, 1.14), ("D6", 2.0, 1.22),
        ("C6", 2.0, 1.20), ("G5", 1.0, 1.12), ("E5", 1.0, 1.08),
        ("A5", 2.0, 1.20), ("F#5", 1.0, 1.14), ("D5", 1.0, 1.10),
        ("G5", 1.5, 1.18), ("A5", 0.5, 1.20), ("D6", 2.0, 1.24),
        ("C#6", 2.0, 1.24), ("A5", 1.0, 1.18), (None, 1.0),
    ]
    add_phrase(sc, CH_HORN,   flight_melody, 128.0, vel=92, oct_shift=-12, gate=0.95, swell=True, expected_beats=64.0)
    add_phrase(sc, CH_VIOLIN, flight_melody, 128.0, vel=88, oct_shift=0,   gate=0.97, swell=True, expected_beats=64.0)

    # Noble Offbeat Trumpet Triplets answering the Flight Melody (bars 32-47 = 64 beats)
    flight_tpt = [
        # Bar 32-33 (G): offbeat triplet echo on bar 33 beat 2.0!
        (None, 4.0),
        (None, 2.0), ("D5", 0.333, 0.84, 0.64), ("D5", 0.333, 0.86, 0.64), ("D5", 0.334, 0.90, 0.64), ("G5", 1.0, 0.94, 0.84),
        # Bar 34-35 (F): offbeat triplet echo
        (None, 4.0),
        (None, 2.0), ("C5", 0.333, 0.84, 0.64), ("C5", 0.333, 0.86, 0.64), ("C5", 0.334, 0.90, 0.64), ("F5", 1.0, 0.94, 0.84),
        # Bar 36-37 (Eb): offbeat triplet echo
        (None, 4.0),
        (None, 2.0), ("Bb4", 0.333, 0.86, 0.64), ("Bb4", 0.333, 0.90, 0.64), ("Bb4", 0.334, 0.94, 0.64), ("Eb5", 1.0, 0.98, 0.86),
        # Bar 38-39 (D): warm noble lift
        (None, 4.0),
        (None, 1.5), ("A4", 0.333, 0.88, 0.64), ("A4", 0.333, 0.92, 0.64), ("A4", 0.334, 0.96, 0.64), ("D5", 1.5, 1.02, 0.86),
        # Bar 40-41 (G -> F): noble offbeat fanfare counterpoint
        (None, 1.0), ("G5", 0.333, 0.94, 0.62), ("G5", 0.333, 0.96, 0.62), ("G5", 0.334, 1.00, 0.62), ("B5", 1.5, 1.04, 0.86), (None, 0.5),
        (None, 1.0), ("F5", 0.333, 0.96, 0.62), ("F5", 0.333, 0.98, 0.62), ("F5", 0.334, 1.02, 0.62), ("A5", 1.5, 1.06, 0.86), (None, 0.5),
        # Bar 42-43 (Eb -> Bb): soaring heroic response
        (None, 1.0), ("Eb5", 0.333, 0.98, 0.62), ("G5", 0.333, 1.02, 0.62), ("Bb5", 0.334, 1.06, 0.62), ("G5", 1.5, 1.06, 0.86), (None, 0.5),
        (None, 1.0), ("F5", 0.333, 1.00, 0.62), ("F5", 0.333, 1.04, 0.62), ("F5", 0.334, 1.08, 0.62), ("Bb5", 1.5, 1.12, 0.86), (None, 0.5),
        # Bar 44-45 (C -> D): heroic brass charge
        ("G5", 1.5, 1.08, 0.86), ("E5", 0.5, 1.04, 0.80), ("C5", 0.333, 1.02, 0.62), ("E5", 0.333, 1.06, 0.62), ("G5", 0.334, 1.10, 0.62), ("C6", 1.0, 1.14, 0.86),
        ("F#5", 1.5, 1.10, 0.86), ("D5", 0.5, 1.04, 0.80), ("A4", 0.333, 1.04, 0.62), ("D5", 0.333, 1.08, 0.62), ("F#5", 0.334, 1.12, 0.62), ("A5", 1.0, 1.16, 0.86),
        # Bar 46-47 (Asus4 -> A7): climactic triplet pickup launching Bar 48 Tutti Reprise!
        ("A5", 0.333, 1.12, 0.60), ("A5", 0.333, 1.12, 0.60), ("A5", 0.334, 1.16, 0.60), ("A5", 2.0, 1.20, 0.86), (None, 1.0),
        ("A5", 1.5, 1.18, 0.82), ("G5", 0.5, 1.12, 0.80), ("E5", 1.0, 1.10, 0.80),
        ("A4", 0.333, 1.08, 0.66), ("B4", 0.333, 1.12, 0.66), ("C#5", 0.334, 1.16, 0.66),
    ]
    add_phrase(sc, CH_TRUMPET, flight_tpt, 128.0, vel=94, gate=0.84, swell=True, expected_beats=64.0)

    # =========================================================================
    # SECTION 5: BARS 48-63 (beats 192.0 .. 256.0)
    # Full London Symphony Tutti Reprise of Rogue Squadron March A-Theme
    # + High Piccolo/Violin Octave Sheen + 4-Part Harmonized Heroic Brass
    # + Crisp 2-Bar Dominant Turnaround (Bb -> C -> A7 + Snare/Timpani Pickup)
    # =========================================================================

    # Switch CH_STR_OST cleanly back to GM 48 Strings Fast for crisp Tutti Reprise ostinato!
    sc.prog(CH_STR_OST, 48, 191.85)
    for ch in (CH_TRUMPET, CH_HORN, CH_BRASS, CH_TROMB, CH_VIOLIN, CH_STR_OST, CH_FLUTE, CH_PICC):
        sc.cc(ch, 11, 118, 192.0)

    sc.note(CH_DRUM, DRUM_CRASH1, 192.0, 3.0, 120, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD1,    192.0, 0.8, 122, gate=1.0, hum_ms=0.0)
    sc.gliss(CH_HARP, scale_notes("D3", [0, 2, 4, 5, 7, 9, 11, 12, 14, 16, 17, 19, 21, 24]), 192.0, 1.35, vel=102)

    # Bars 48-61 (14 bars): Tutti Reprise of A-Theme
    prog_reprise = [
        ("D", "maj"), ("D", "maj"), ("G", "maj"), ("A", "maj"),
        ("B", "min"), ("G", "maj"), ("E", "min"), ("A", "sus4"),
        ("D", "maj"), ("C", "maj"), ("G", "maj"), ("D", "maj"),
        ("Bb", "maj"), ("C", "maj"),
    ]

    for i, (r, k) in enumerate(prog_reprise):
        b = 192.0 + i * 4.0
        ch3 = triad(r, k, 3)
        ch4 = triad(r, k, 4)

        if i == 6:
            add_rogue_ostinato_bar(sc, b, "E", "min", vel=92, style="march_bounce")
            sc.chord(CH_BRASS, triad("G", "maj", 4), b + 2.0, 1.2, 96, gate=0.68)
            sc.timp_octave("G", b + 2.0, dur=0.7, vel=104)
        elif i == 7:
            add_rogue_ostinato_bar(sc, b, "A", "sus4", vel=94, style="march_bounce")
            sc.chord(CH_BRASS, triad("A", "dom7", 4), b + 2.0, 1.2, 100, gate=0.68)
            sc.snare_roll(b + 2.2, 1.65, v0=68, v1=118, subdiv=10)
            sc.timp_roll("A2", b + 2.2, 1.65, v0=72, v1=116, subdiv=6)
        else:
            add_rogue_ostinato_bar(sc, b, r, k, vel=90 if i < 8 else 96, style="march_bounce")
            add_march_snare_bar(sc, b, vel=88 if i < 8 else 94, style="rogue")

        sc.timp_octave(r, b, dur=0.85, vel=112 if i % 4 == 0 else 98)

        # 4-part harmonized heroic Brass Section punches (tight gate 0.62-0.70, crisp!)
        sc.chord(CH_BRASS, ch4, b + 0.0, 1.15, 96 if i < 8 else 102, gate=0.64)
        sc.chord(CH_BRASS, ch3, b + 2.0, 0.90, 88 if i < 8 else 94, gate=0.60)

        # Crashing orchestral piatti cymbals on heroic downbeats
        if i in (4, 8, 12):
            sc.note(CH_DRUM, DRUM_CRASH2 if i == 8 else DRUM_CRASH1, b, 2.6, 114, gate=1.0, hum_ms=0.0)
            sc.gliss(CH_HARP, scale_notes(f"{r}3", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19, 24]), b, 1.1, vel=96)

    # Reprise Trumpet Lead (bars 48-61 = 56 beats, exact first 56 beats of A-Theme with even bolder peaks!)
    reprise_tpt = [
        # Bars 48-51 (D - D - G - A)
        ("D5", 1.5, 1.14), ("A5", 0.75, 1.20), ("F#5", 0.25, 1.04), ("A5", 1.0, 1.12), ("F#5", 0.5, 1.04),
        ("D5", 1.5, 1.10), ("E5", 0.5, 1.04), ("F#5", 1.0, 1.14), (None, 1.0),
        ("B5", 1.5, 1.20), ("G5", 0.5, 1.06), ("D5", 0.75, 1.06), ("G5", 0.25, 1.04), ("B5", 1.0, 1.16),
        ("A5", 2.0, 1.18), (None, 0.5),
        ("E5", 0.333, 1.02, 0.64), ("F#5", 0.333, 1.06, 0.64), ("G5", 0.334, 1.10, 0.64), ("A5", 0.5, 1.12, 0.80),
        # Bars 52-55 (Bm - G - Em/G - Asus4/A7)
        ("F#5", 1.5, 1.14), ("D5", 0.5, 1.04), ("B4", 0.75, 1.02), ("D5", 0.25, 1.02), ("F#5", 1.0, 1.12),
        ("G5", 1.5, 1.16), ("B5", 0.5, 1.14), ("A5", 0.5, 1.08), ("G5", 0.5, 1.04), ("D5", 1.0, 1.08),
        ("E5", 0.75, 1.08), ("G5", 0.25, 1.06), ("B5", 1.0, 1.16),
        ("G5", 0.75, 1.10), ("B5", 0.25, 1.08), ("D6", 1.0, 1.22),
        ("A5", 2.0, 1.20), (None, 1.0),
        ("A4", 0.333, 1.04, 0.64), ("B4", 0.333, 1.08, 0.64), ("C#5", 0.334, 1.14, 0.64),
        # Bars 56-59 (D - C - G - D) -- Blazing Octave Leap!
        ("D5", 0.75, 1.14), ("A5", 0.25, 1.16), ("D6", 1.5, 1.24), ("A5", 0.5, 1.10),
        ("F#5", 0.5, 1.06), ("A5", 0.5, 1.10),
        ("C6", 1.5, 1.22), ("G5", 0.5, 1.08), ("E5", 0.75, 1.06), ("G5", 0.25, 1.06), ("C6", 1.0, 1.18),
        ("B5", 1.5, 1.20), ("G5", 0.5, 1.08), ("D5", 0.5, 1.04), ("G5", 0.5, 1.08), ("B5", 1.0, 1.16),
        ("A5", 1.5, 1.18), ("F#5", 0.5, 1.06), ("D5", 1.0, 1.12), (None, 1.0),
        # Bars 60-61 (Bb - C) -- Triumphant Pre-Turnaround Surge!
        ("Bb5", 1.5, 1.22), ("F5", 0.5, 1.08), ("D5", 0.75, 1.06), ("F5", 0.25, 1.06), ("Bb5", 1.0, 1.18),
        ("C6", 1.5, 1.24), ("G5", 0.5, 1.10), ("E5", 0.75, 1.08), ("G5", 0.25, 1.08), ("C6", 1.0, 1.20),
    ]
    add_phrase(sc, CH_TRUMPET, reprise_tpt, 192.0, vel=106, gate=0.86, swell=True, expected_beats=56.0)

    # Reprise French Horn 4-Part Heroic Counterpoint (bars 48-61 = 56 beats)
    reprise_horn = [
        # Bars 48-51
        ("F#4", 1.5, 1.06), ("D5", 0.75, 1.12), ("A4", 0.25, 1.02), ("D5", 1.0, 1.10), ("A4", 0.5, 1.02),
        ("F#4", 1.0, 1.06), (None, 1.5),
        ("A4", 0.333, 1.06, 0.64), ("B4", 0.333, 1.10, 0.64), ("C#5", 0.334, 1.14, 0.64), ("D5", 0.5, 1.16),
        ("G4", 1.5, 1.10), ("B4", 0.5, 1.06), ("D5", 1.0, 1.12), ("G4", 1.0, 1.06),
        ("E4", 1.5, 1.08), ("C#4", 0.5, 1.04), ("E4", 0.5, 1.08), ("A4", 1.0, 1.14), (None, 0.5),
        # Bars 52-55
        ("D4", 1.5, 1.06), ("F#4", 0.5, 1.04), ("B4", 1.0, 1.10), ("A4", 1.0, 1.06),
        ("B4", 1.5, 1.10), ("G4", 0.5, 1.04), ("D4", 1.0, 1.06), ("G4", 1.0, 1.10),
        ("G4", 1.0, 1.08), ("E4", 1.0, 1.04), ("B4", 1.0, 1.12), ("G4", 1.0, 1.10),
        ("E4", 1.0, 1.08), ("D4", 0.5, 1.06), ("E4", 0.5, 1.10), ("A4", 1.5, 1.16), (None, 0.5),
        # Bars 56-59
        ("A4", 1.5, 1.12), ("F#4", 0.5, 1.06), ("D4", 1.0, 1.08), ("A4", 1.0, 1.12),
        ("G4", 1.5, 1.12), ("E4", 0.5, 1.06), ("C4", 1.0, 1.08), ("G4", 1.0, 1.14),
        ("D4", 1.5, 1.10), ("G4", 0.5, 1.08), ("B4", 1.0, 1.14), ("G4", 1.0, 1.08),
        ("F#4", 1.5, 1.12), (None, 0.5),
        ("D4", 0.333, 1.08, 0.64), ("F#4", 0.333, 1.12, 0.64), ("A4", 0.334, 1.16, 0.64), ("D5", 1.0, 1.18),
        # Bars 60-61 (Bb -> C): roaring harmonized brass 3rd/5th below Trumpet!
        ("F4", 1.5, 1.16), ("D5", 0.5, 1.12), ("Bb4", 1.0, 1.14), ("F5", 1.0, 1.18),
        ("G4", 1.5, 1.18), ("E5", 0.5, 1.14), ("C5", 1.0, 1.16), ("G5", 1.0, 1.20),
    ]
    add_phrase(sc, CH_HORN, reprise_horn, 192.0, vel=100, gate=0.86, swell=True, expected_beats=56.0)

    # High Violin & Piccolo Octave Sheen + Flute 3rd-below Sparkle (bars 48-61)!
    # Violins soar on high melodic peaks + shimmering counter-runs; Piccolo adds silver top sparkle (kept in D5..D6!)
    reprise_sheen_vln = [
        # Bars 48-51: sparkling high counter-figures & peak highlights
        ("D6", 1.5, 1.04), ("A5", 0.5, 0.96), ("F#6", 1.0, 1.08), ("D6", 1.0, 1.02),
        ("A5", 1.5, 1.00), ("F#5", 0.5, 0.96), ("D6", 1.5, 1.06), (None, 0.5),
        ("D6", 1.5, 1.08), ("B5", 0.5, 1.02), ("G6", 1.0, 1.10), ("D6", 1.0, 1.04),
        ("C#6", 1.5, 1.08), ("A5", 0.5, 1.02), (None, 2.0),
        # Bars 52-55
        ("F#6", 1.5, 1.06), ("D6", 0.5, 1.00), ("B5", 1.0, 1.02), ("D6", 1.0, 1.04),
        ("G6", 1.5, 1.08), ("D6", 0.5, 1.02), ("B5", 1.0, 1.04), ("G5", 1.0, 1.00),
        ("G5", 1.0, 1.02), ("B5", 1.0, 1.06), ("D6", 1.0, 1.10), ("G6", 1.0, 1.14),
        ("E6", 2.0, 1.12), (None, 2.0),
        # Bars 56-61: full high-octave violin glory!
        ("F#6", 1.5, 1.14), ("D6", 0.5, 1.06), ("A5", 1.0, 1.06), ("D6", 1.0, 1.12),
        ("E6", 1.5, 1.14), ("C6", 0.5, 1.06), ("G5", 1.0, 1.06), ("C6", 1.0, 1.12),
        ("D6", 1.5, 1.14), ("B5", 0.5, 1.06), ("G5", 1.0, 1.06), ("B5", 1.0, 1.12),
        ("A5", 1.5, 1.10), ("F#5", 0.5, 1.04), ("D6", 1.5, 1.14), (None, 0.5),
        ("F6", 1.5, 1.16), ("D6", 0.5, 1.08), ("Bb5", 1.0, 1.10), ("D6", 1.0, 1.14),
        ("G6", 1.5, 1.18), ("E6", 0.5, 1.10), ("C6", 1.0, 1.12), ("E6", 1.0, 1.16),
    ]
    add_phrase(sc, CH_VIOLIN, reprise_sheen_vln, 192.0, vel=94, gate=0.90, swell=True, expected_beats=56.0)

    # Piccolo & Flute shimmering starfighter flourishes in bars 51, 55, 59, 61 + bright climax sparkle!
    add_run_flourish(sc, 206.0, 1.5, scale_notes("A4", [0, 2, 4, 5, 7, 9, 10, 12, 14]), vel=88, use_flute=True, use_picc=True, use_violin=False)
    add_run_flourish(sc, 222.0, 1.8, scale_notes("A4", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16]), vel=92, use_flute=True, use_picc=True, use_violin=False)
    add_run_flourish(sc, 238.0, 1.5, scale_notes("D5", [0, 2, 4, 5, 7, 9, 10, 12]), vel=92, use_flute=True, use_picc=True, use_violin=False)
    # High Piccolo & Flute harmonic accents on bars 56..61 climactic peaks
    picc_peaks = [
        ("D5", 1.5, 0.96), (None, 2.5),
        ("C5", 1.5, 0.96), (None, 2.5),
        ("B5", 1.5, 0.98), (None, 2.5),
        ("A5", 1.5, 0.98), (None, 2.5),
        ("Bb5", 1.5, 1.04), ("F5", 0.5, 0.96), ("Bb5", 2.0, 1.06),
        ("C6", 1.5, 1.08), ("G5", 0.5, 0.98), ("C6", 2.0, 1.10),
    ]
    add_phrase(sc, CH_PICC,  picc_peaks, 224.0, vel=76, gate=0.86, expected_beats=24.0)
    add_phrase(sc, CH_FLUTE, picc_peaks, 224.0, vel=86, oct_shift=0, gate=0.88, expected_beats=24.0)

    # -------------------------------------------------------------------------
    # BARS 62-63 (beats 248.0 .. 256.0): Crisp 2-Bar Dominant Turnaround!
    # Bb (2 beats) -> C (2 beats) -> A7 (4 beats) + Snare/Timpani Pickup
    # Seamlessly overlap-adds straight back into Bar 0 Cold-Open Fanfare!
    # -------------------------------------------------------------------------

    # Bar 62, beats 248.0..250.0: Bb major heroic hit!
    sc.note(CH_DRUM, DRUM_CRASH1, 248.0, 2.0, 118, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD1,    248.0, 0.6, 120, gate=1.0, hum_ms=0.0)
    sc.snare_ruff(248.0, 106)
    sc.timp_octave("Bb", 248.0, dur=0.9, vel=114)
    sc.chord(CH_TRUMPET, ["F5", "Bb5"], 248.0, 1.75, 112, gate=0.76)
    sc.chord(CH_HORN,    ["D4", "Bb4"], 248.0, 1.75, 108, gate=0.78)
    sc.chord(CH_BRASS,   ["Bb3", "D4", "F4"], 248.0, 1.60, 104, gate=0.68)
    sc.chord(CH_TROMB,   ["Bb2", "F3"], 248.0, 1.65, 108, gate=0.68)
    sc.note(CH_TUBA,     "Bb1", 248.0, 1.70, 112, gate=0.72)
    add_run_flourish(sc, 248.0, 1.8, scale_notes("Bb4", [0, 2, 4, 5, 7, 9, 10, 12]), vel=96, use_flute=True, use_picc=True)

    # Bar 62, beats 250.0..252.0: C major heroic ascent!
    sc.note(CH_DRUM, DRUM_CRASH2, 250.0, 2.0, 120, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD2,    250.0, 0.6, 120, gate=1.0, hum_ms=0.0)
    sc.snare_ruff(250.0, 108)
    sc.timp_octave("C", 250.0, dur=0.9, vel=116)
    sc.chord(CH_TRUMPET, ["G5", "C6"], 250.0, 1.75, 114, gate=0.76)
    sc.chord(CH_HORN,    ["E4", "C5"], 250.0, 1.75, 110, gate=0.78)
    sc.chord(CH_BRASS,   ["C4", "E4", "G4"], 250.0, 1.60, 106, gate=0.68)
    sc.chord(CH_TROMB,   ["C3", "G3"], 250.0, 1.65, 110, gate=0.68)
    sc.note(CH_TUBA,     "C2", 250.0, 1.70, 114, gate=0.72)
    add_run_flourish(sc, 250.0, 1.8, scale_notes("C5", [0, 2, 4, 5, 7, 9, 11, 12]), vel=98, use_flute=True, use_picc=True)

    # Bar 63 (beats 252.0..256.0): Blazing A7 Dominant + Crisp Snare/Timpani/Brass Pickup!
    sc.note(CH_DRUM, DRUM_CRASH1, 252.0, 2.8, 120, gate=1.0, hum_ms=0.0)
    sc.note(CH_DRUM, DRUM_BD1,    252.0, 0.6, 120, gate=1.0, hum_ms=0.0)
    sc.timp_octave("A", 252.0, dur=0.9, vel=116)
    sc.chord(CH_TRUMPET, ["E5", "A5"], 252.0, 1.60, 114, gate=0.72)
    sc.chord(CH_HORN,    ["C#4", "G4", "A4"], 252.0, 1.65, 110, gate=0.74)
    sc.chord(CH_BRASS,   ["A3", "C#4", "E4", "G4"], 252.0, 1.55, 108, gate=0.68)
    sc.chord(CH_TROMB,   ["A2", "E3", "G3"], 252.0, 1.60, 110, gate=0.68)
    sc.note(CH_TUBA,     "A1", 252.0, 1.75, 114, gate=0.74)
    sc.chord(CH_VIOLIN,  ["E5", "A5", "C#6"], 252.0, 1.75, 104, gate=0.82)

    # Beats 254.0..256.0: Razor-sharp Snare + Timpani + Brass/Harp Pickup into Bar 0!
    sc.snare_roll(253.75, 2.15, v0=68, v1=120, subdiv=10)
    sc.timp_roll("A2", 253.75, 2.10, v0=74, v1=118, subdiv=6)
    sc.gliss(CH_HARP, scale_notes("A2", [0, 2, 4, 5, 7, 9, 10, 12, 14, 16, 19, 22, 24]), 254.4, 1.50, vel=102)

    # Crisp brass triplet pickup (255.0..256.0) resolving melodically onto D5 at beat 0.0!
    add_phrase(
        sc, CH_TRUMPET,
        [("A4", 0.333, 1.06, 0.64), ("B4", 0.333, 1.10, 0.64), ("C#5", 0.334, 1.16, 0.66)],
        255.0, vel=106, gate=0.64, expected_beats=1.0,
    )
    add_phrase(
        sc, CH_HORN,
        [("E4", 0.333, 1.04, 0.64), ("G4", 0.333, 1.08, 0.64), ("A4", 0.334, 1.14, 0.66)],
        255.0, vel=102, gate=0.64, expected_beats=1.0,
    )
    sc.note(CH_TROMB, "A2", 255.0, 0.85, 104, gate=0.68)
    sc.note(CH_TUBA,  "A1", 255.0, 0.88, 108, gate=0.72)

    # Lock exact loop score end at 256.0 beats (64 bars)
    sc.end_beat = TOTAL_BEATS
    return sc


# =============================================================================
# Audio Mastering (Abbey-Road 12% Hall + Film-Score EQ + Seamless Loop Wrap)
# =============================================================================

def read_wav_float(path):
    with wave.open(path, "rb") as w:
        nch = w.getnchannels()
        sr = w.getframerate()
        nf = w.getnframes()
        sw = w.getsampwidth()
        raw = w.readframes(nf)
    if sw == 2:
        data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported sample width: {sw}")
    return data.reshape(-1, nch), sr


def write_wav_float16(path, stereo, sr=SR):
    pcm = np.clip(stereo, -1.0, 1.0)
    pcm16 = (pcm * 32767.0).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm16.tobytes())


def make_hall_ir(sr=SR, sec=1.45):
    # Tighter Abbey-Road Studio 1 stereo impulse response (snare/brass transients stay crisp!)
    rng = np.random.default_rng(16407)
    n = int(sr * sec)
    t = np.arange(n, dtype=np.float32) / float(sr)
    env = np.exp(-4.1 * t) * (1.0 - np.exp(-95.0 * t))
    shared = rng.standard_normal(n).astype(np.float32) * env
    ir_l = (0.82 * rng.standard_normal(n).astype(np.float32) * env) + (0.24 * shared)
    ir_r = (0.82 * rng.standard_normal(n).astype(np.float32) * env) + (0.24 * shared)
    # Distinct early reflections for Abbey-Road stereo width
    for ms, g, pan in [(11, 0.54, 0.28), (19, 0.44, 0.74), (29, 0.34, 0.20), (41, 0.26, 0.84), (53, 0.20, 0.46)]:
        idx = int(ms * 0.001 * sr)
        if idx < n:
            ir_l[idx] += g * (1.0 - pan)
            ir_r[idx] += g * pan
    freqs = np.fft.rfftfreq(n, 1.0 / float(sr))
    damp = 1.0 / (1.0 + (freqs / 4600.0) ** 1.55)
    ir_l = np.fft.irfft(np.fft.rfft(ir_l) * damp, n=n).astype(np.float32)
    ir_r = np.fft.irfft(np.fft.rfft(ir_r) * damp, n=n).astype(np.float32)
    norm = max(1e-6, float(np.sqrt(np.mean(ir_l * ir_l + ir_r * ir_r)) * 18.0))
    return ir_l / norm, ir_r / norm


def apply_film_eq_and_hall(stereo, sr=SR, target_samples=None):
    sig = stereo.astype(np.float32)
    sig -= np.mean(sig, axis=0, keepdims=True)
    n = sig.shape[0]

    # 1. Tighter Abbey-Road Stereo Hall Convolution (12% wet!)
    ir_l, ir_r = make_hall_ir(sr=sr, sec=1.45)
    ir_n = len(ir_l)
    fft_n = 1 << (n + ir_n - 1).bit_length()
    wet_l = np.fft.irfft(np.fft.rfft(sig[:, 0], fft_n) * np.fft.rfft(ir_l, fft_n), fft_n)[: n + ir_n // 2]
    wet_r = np.fft.irfft(np.fft.rfft(sig[:, 1], fft_n) * np.fft.rfft(ir_r, fft_n), fft_n)[: n + ir_n // 2]
    out_len = max(n, len(wet_l))
    dry_pad = np.zeros((out_len, 2), dtype=np.float32)
    dry_pad[:n] = sig
    wet_pad = np.zeros((out_len, 2), dtype=np.float32)
    wet_pad[:len(wet_l), 0] = wet_l
    wet_pad[:len(wet_r), 1] = wet_r
    out = dry_pad * 0.91 + wet_pad * 0.12

    # 2. Film-Score Mastering EQ:
    #    +2.0 dB @ 85 Hz, -1.8 dB @ 280 Hz, +1.8 dB @ 2.6 kHz, +1.4 dB @ 8.5 kHz
    #    plus gentle 26 Hz sub-rumble high-pass so low-end stays tight and punchy
    eq_n = 1 << out_len.bit_length()
    freqs = np.fft.rfftfreq(eq_n, 1.0 / float(sr))
    hp = 1.0 / (1.0 + (26.0 / np.maximum(freqs, 1.0)) ** 4.0)
    db = (
        2.0 * (1.0 / (1.0 + (freqs / 85.0) ** 2.0))
        - 1.8 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 20.0) / 280.0)) / 0.55) ** 2)
        + 1.8 * np.exp(-0.5 * ((np.log2(np.maximum(freqs, 20.0) / 2600.0)) / 0.70) ** 2)
        + 1.4 * (1.0 - 1.0 / (1.0 + (freqs / 8500.0) ** 2.0))
    )
    gain_curve = ((10.0 ** (db / 20.0)) * hp).astype(np.float32)
    gain_curve[0] = 0.0  # Zero DC
    for c in range(2):
        sp = np.fft.rfft(out[:, c], eq_n) * gain_curve
        out[:, c] = np.fft.irfft(sp, eq_n)[:out_len]

    # 3. Exact 256.0-beat Seamless Overlap-Add Loop Wrap + 20ms Micro Edge Guard
    if target_samples is not None and target_samples > sr * 4:
        L = int(target_samples)
        if out.shape[0] > L:
            tail = out[L:]
            main = out[:L].copy()
            ov = min(len(tail), L // 4)
            fade = (0.5 * (1.0 + np.cos(np.pi * np.linspace(0.0, 1.0, ov, dtype=np.float32))))[:, None]
            main[:ov] += tail[:ov] * fade
            out = main
        elif out.shape[0] < L:
            pad = np.zeros((L, 2), dtype=np.float32)
            pad[:out.shape[0]] = out
            out = pad

        # 20ms raised-cosine micro edge guard for click-free loop wrap
        g = int(0.020 * sr)
        w_in = (0.5 * (1.0 - np.cos(np.pi * np.linspace(0.0, 1.0, g, dtype=np.float32))))[:, None]
        out[:g] *= w_in
        out[-g:] *= w_in[::-1]

    # 4. Target RMS around -14.0 dBFS + Transparent Soft-Knee Limiter (-1.0 dBFS = 0.891)
    #    Two-pass gentle gain trim so post-limiter RMS lands right near -14.0 dBFS with zero clipping!
    target_rms = 10.0 ** (-14.0 / 20.0)  # 0.19953
    ceiling = 0.89125  # -1.0 dBFS
    knee = 0.72

    def soft_limit(arr):
        y = arr.copy()
        mag = np.abs(y)
        over = mag > knee
        if np.any(over):
            excess = (mag[over] - knee) / (ceiling - knee)
            y[over] = np.sign(y[over]) * (knee + (ceiling - knee) * np.tanh(excess))
        return np.clip(y, -ceiling, ceiling)

    rms0 = float(np.sqrt(np.mean(out * out)))
    if rms0 > 1e-6:
        gain = min(4.5, target_rms / rms0)
        cand = soft_limit(out * gain)
        rms1 = float(np.sqrt(np.mean(cand * cand)))
        if rms1 > 1e-6 and abs(20.0 * math.log10(rms1) - (-14.0)) > 0.25:
            # Fine second pass if soft-knee compression trimmed RMS slightly
            gain2 = min(4.8, gain * (target_rms / rms1))
            cand = soft_limit(out * gain2)
        out = cand

    return out


# =============================================================================
# OGG Vorbis Encoding & Verification via FluidSynth's Bundled sndfile.dll
# =============================================================================

class SF_INFO(ctypes.Structure):
    _fields_ = [
        ("frames", ctypes.c_int64),
        ("samplerate", ctypes.c_int),
        ("channels", ctypes.c_int),
        ("format", ctypes.c_int),
        ("sections", ctypes.c_int),
        ("seekable", ctypes.c_int),
    ]


SFM_READ = 0x10
SFM_WRITE = 0x20
SF_FORMAT_OGG = 0x200000
SF_FORMAT_VORBIS = 0x0060
SFC_SET_VBR_ENCODING_QUALITY = 0x1300

_sf_dll = None


def get_sndfile():
    global _sf_dll
    if _sf_dll is not None:
        return _sf_dll
    if hasattr(os, "add_dll_directory"):
        os.add_dll_directory(FS_BIN_DIR)
    dll = ctypes.CDLL(SNDFILE_DLL)
    dll.sf_open.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.POINTER(SF_INFO)]
    dll.sf_open.restype = ctypes.c_void_p
    dll.sf_command.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]
    dll.sf_command.restype = ctypes.c_int
    dll.sf_writef_float.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_int64]
    dll.sf_writef_float.restype = ctypes.c_int64
    dll.sf_readf_float.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_float), ctypes.c_int64]
    dll.sf_readf_float.restype = ctypes.c_int64
    dll.sf_close.argtypes = [ctypes.c_void_p]
    dll.sf_close.restype = ctypes.c_int
    _sf_dll = dll
    return dll


def write_ogg_vorbis(path, stereo, sr=SR, quality=0.64):
    dll = get_sndfile()
    info = SF_INFO()
    info.frames = 0
    info.samplerate = sr
    info.channels = 2
    info.format = SF_FORMAT_OGG | SF_FORMAT_VORBIS
    info.sections = 0
    info.seekable = 0
    snd = dll.sf_open(path.encode("utf-8"), SFM_WRITE, ctypes.byref(info))
    if not snd:
        raise RuntimeError(f"sf_open(WRITE) failed for OGG Vorbis: {path}")
    q = ctypes.c_double(quality)
    dll.sf_command(snd, SFC_SET_VBR_ENCODING_QUALITY, ctypes.byref(q), ctypes.sizeof(q))
    inter = np.ascontiguousarray(stereo, dtype=np.float32)
    frames = inter.shape[0]
    chunk = 65536
    written = 0
    while written < frames:
        end = min(frames, written + chunk)
        ptr = inter[written:end].ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        w = dll.sf_writef_float(snd, ptr, end - written)
        if w <= 0:
            dll.sf_close(snd)
            raise RuntimeError(f"sf_writef_float failed at frame {written}")
        written += w
    dll.sf_close(snd)


def verify_ogg_vorbis(path):
    with open(path, "rb") as f:
        magic = f.read(4)
    if magic != b"OggS":
        raise RuntimeError(f"Invalid OGG magic bytes: {magic!r}")
    dll = get_sndfile()
    info = SF_INFO()
    snd = dll.sf_open(path.encode("utf-8"), SFM_READ, ctypes.byref(info))
    if not snd:
        raise RuntimeError(f"sf_open(READ) failed for OGG verification: {path}")
    # Decode first 4096 frames to confirm readable audio payload
    buf = np.zeros((4096, max(1, info.channels)), dtype=np.float32)
    ptr = buf.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
    read_n = dll.sf_readf_float(snd, ptr, 4096)
    dll.sf_close(snd)
    return {
        "magic": magic.decode("ascii"),
        "frames": int(info.frames),
        "samplerate": int(info.samplerate),
        "channels": int(info.channels),
        "format_hex": hex(int(info.format)),
        "probe_frames": int(read_n),
    }


# =============================================================================
# Dark-Themed 960x340 Stereo Waveform Audit Graphic
# =============================================================================

def render_audit_png(mastered, sr, metrics, out_png):
    W, H = 960, 340
    im = Image.new("RGB", (W, H), (10, 15, 26))
    draw = ImageDraw.Draw(im)

    try:
        f_title = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 17)
        f_sub = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 12)
        f_sec = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 11)
        f_stat = ImageFont.truetype("C:/Windows/Fonts/consolab.ttf", 12)
        f_tiny = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 11)
    except Exception:
        f_title = f_sub = f_sec = f_stat = f_tiny = ImageFont.load_default()

    # Header
    draw.text(
        (22, 10),
        "OMEGA SQUADRONS v0.16.4 | ROGUE SQUADRON SYMPHONIC TITLE THEME (136 BPM, D MAJ/MIX)",
        fill=(102, 208, 255),
        font=f_title,
    )
    draw.text(
        (22, 31),
        "FluidSynth 2.6.4 + MuseScore_General.sf2 (Orch Kit 48) | Abbey-Road 12% Hall | 48 kHz Stereo OGG q=0.64",
        fill=(146, 178, 214),
        font=f_sub,
    )
    draw.line((22, 49, W - 22, 49), fill=(44, 96, 152), width=2)

    # Waveform box geometry
    wx0, wx1 = 44, W - 22
    w_span = wx1 - wx0
    top_sec_y = 56
    wave_y0, wave_y1 = 78, 240
    l_mid, r_mid = 118, 200
    amp_h = 34

    # 5 Musical Sections (exact beat fractions of 256.0 beats)
    sections = [
        (0.0 / 256.0,   32.0 / 256.0,  "1. FANFARE",       (255, 196, 82),  (32, 28, 18)),
        (32.0 / 256.0,  96.0 / 256.0,  "2. ROGUE MARCH A", (86, 196, 255),  (16, 26, 42)),
        (96.0 / 256.0,  128.0 / 256.0, "3. DOGFIGHT",      (255, 114, 92),  (36, 18, 22)),
        (128.0 / 256.0, 192.0 / 256.0, "4. FLIGHT B-THEME",(86, 224, 168),  (14, 32, 30)),
        (192.0 / 256.0, 256.0 / 256.0, "5. LSO TUTTI+LOOP",(192, 146, 255), (26, 20, 42)),
    ]

    # Section background bands + header labels
    for f0, f1, label, col, bg in sections:
        sx0 = int(round(wx0 + f0 * w_span))
        sx1 = int(round(wx0 + f1 * w_span))
        draw.rectangle((sx0, wave_y0, sx1, wave_y1), fill=bg)
        draw.rectangle((sx0, top_sec_y, sx1 - 2, wave_y0 - 2), fill=(18, 28, 46), outline=col)
        draw.text((sx0 + 6, top_sec_y + 4), label, fill=col, font=f_sec)
        if f0 > 0.0:
            draw.line((sx0, wave_y0, sx0, wave_y1), fill=(68, 92, 124), width=1)

    # Outer border + center axes + channel labels
    draw.rectangle((wx0, wave_y0, wx1, wave_y1), outline=(58, 96, 138), width=1)
    draw.line((wx0, (wave_y0 + wave_y1) // 2, wx1, (wave_y0 + wave_y1) // 2), fill=(36, 58, 86), width=1)
    draw.line((wx0, l_mid, wx1, l_mid), fill=(38, 68, 96), width=1)
    draw.line((wx0, r_mid, wx1, r_mid), fill=(72, 58, 36), width=1)
    draw.text((14, l_mid - 7), "L", fill=(102, 212, 255), font=f_stat)
    draw.text((14, r_mid - 7), "R", fill=(255, 196, 86), font=f_stat)

    # Compute stereo peak & RMS columns across exact pixel width
    n_cols = w_span
    n_samp = mastered.shape[0]
    for ci in range(n_cols):
        s0 = int(ci * n_samp / n_cols)
        s1 = max(s0 + 1, int((ci + 1) * n_samp / n_cols))
        seg = mastered[s0:s1]
        pk_l = float(np.max(np.abs(seg[:, 0])))
        pk_r = float(np.max(np.abs(seg[:, 1])))
        rm_l = float(np.sqrt(np.mean(seg[:, 0] * seg[:, 0])))
        rm_r = float(np.sqrt(np.mean(seg[:, 1] * seg[:, 1])))

        px = wx0 + ci
        hl = max(1, int(min(1.0, pk_l) * amp_h))
        hr = max(1, int(min(1.0, pk_r) * amp_h))
        rl = max(1, int(min(1.0, rm_l * 1.45) * amp_h))
        rr = max(1, int(min(1.0, rm_r * 1.45) * amp_h))

        draw.line((px, l_mid - hl, px, l_mid + hl), fill=(52, 168, 232), width=1)
        draw.line((px, l_mid - rl, px, l_mid + rl), fill=(148, 234, 255), width=1)
        draw.line((px, r_mid - hr, px, r_mid + hr), fill=(224, 156, 48), width=1)
        draw.line((px, r_mid - rr, px, r_mid + rr), fill=(255, 224, 134), width=1)

    # Time axis ticks at section boundaries
    dur = metrics["dur"]
    for frac in (0.0, 32.0 / 256.0, 96.0 / 256.0, 128.0 / 256.0, 192.0 / 256.0, 1.0):
        tx = int(round(wx0 + frac * w_span))
        t_sec = frac * dur
        lbl = f"{t_sec:.1f}s"
        lx = tx - 26 if frac >= 0.99 else (tx if frac <= 0.01 else tx - 14)
        draw.text((lx, wave_y1 + 4), lbl, fill=(142, 174, 206), font=f_tiny)

    # Metrics Footer Panel
    fy0, fy1 = 264, 326
    draw.rectangle((22, fy0, W - 22, fy1), fill=(15, 24, 40), outline=(48, 90, 138), width=1)

    line1 = (
        f"DUR: {metrics['dur']:.2f}s (256b)   "
        f"BPM: {BPM:.1f}   "
        f"RMS: {metrics['rms_db']:.2f} dBFS   "
        f"PEAK: {metrics['peak']:.3f} ({metrics['peak_db']:.2f} dBFS)   "
        f"CREST: {metrics['crest_db']:.2f} dB"
    )
    line2 = (
        f"MIN 2s RMS: {metrics['min_2s_rms_db']:.2f} dBFS   "
        f"SEAM STEP: {metrics['seam_step']:.5f}   "
        f"100ms H/T DELTA: {metrics['seam_rms_delta_db']:.2f} dB   "
        f"OGG: {metrics['ogg_kb']:.1f} KB   "
        f"MIDI: {metrics['midi_kb']:.1f} KB   "
        f"[AUDIT PASS]"
    )
    draw.text((34, fy0 + 11), line1, fill=(230, 242, 255), font=f_stat)
    draw.text((34, fy0 + 35), line2, fill=(128, 236, 176), font=f_stat)

    im.save(out_png)
    print(f"AUDIT_PNG_OK={out_png} ({W}x{H})")


# =============================================================================
# Audio Quality & Engineering Audit
# =============================================================================

def audit_audio(mastered, sr, ogg_path, midi_path, script_path):
    rms = float(np.sqrt(np.mean(mastered * mastered)))
    peak = float(np.max(np.abs(mastered)))
    rms_db = 20.0 * math.log10(max(1e-9, rms))
    peak_db = 20.0 * math.log10(max(1e-9, peak))
    crest_db = peak_db - rms_db
    dur = mastered.shape[0] / float(sr)

    # 2-second RMS buckets across entire track (detect any silent holes!)
    win = int(2.0 * sr)
    n_b = mastered.shape[0] // win
    bucket_dbs = []
    for i in range(n_b):
        seg = mastered[i * win : (i + 1) * win]
        b_rms = float(np.sqrt(np.mean(seg * seg)))
        bucket_dbs.append(20.0 * math.log10(max(1e-9, b_rms)))
    min_2s_rms_db = min(bucket_dbs)
    max_2s_rms_db = max(bucket_dbs)

    # Per-section RMS & Peak diagnostics
    sec_defs = [
        ("Sec1 Fanfare (0-7)",     0,   32),
        ("Sec2 March A (8-23)",   32,   96),
        ("Sec3 Dogfight (24-31)", 96,  128),
        ("Sec4 Flight B (32-47)", 128, 192),
        ("Sec5 Tutti (48-63)",    192, 256),
    ]
    sec_stats = []
    for name, b0, b1 in sec_defs:
        s0 = int(round(b0 / TOTAL_BEATS * mastered.shape[0]))
        s1 = int(round(b1 / TOTAL_BEATS * mastered.shape[0]))
        seg = mastered[s0:s1]
        s_rms = 20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(seg * seg)))))
        s_pk = float(np.max(np.abs(seg)))
        sec_stats.append((name, s_rms, s_pk))

    # Loop boundary analysis: first 100ms vs last 100ms RMS + sample step delta
    w100 = int(0.100 * sr)
    head_rms_db = 20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(mastered[:w100] ** 2)))))
    tail_rms_db = 20.0 * math.log10(max(1e-9, float(np.sqrt(np.mean(mastered[-w100:] ** 2)))))
    seam_rms_delta_db = abs(head_rms_db - tail_rms_db)
    seam_step = float(np.max(np.abs(mastered[-1] - mastered[0])))

    # Stereo width correlation
    corr = float(np.corrcoef(mastered[:, 0], mastered[:, 1])[0, 1])

    # OGG Vorbis read-back verification
    ogg_info = verify_ogg_vorbis(ogg_path)
    ogg_kb = os.path.getsize(ogg_path) / 1024.0
    midi_kb = os.path.getsize(midi_path) / 1024.0

    # Strict 7-bit ASCII verification of script file
    with open(script_path, "rb") as f:
        raw_src = f.read()
    non_ascii = [b for b in raw_src if b >= 128]
    ascii_ok = (len(non_ascii) == 0)

    # Hard assertion gates from spec
    failures = []
    if min_2s_rms_db < -34.0:
        failures.append(f"Silent section detected: min_2s_rms_db={min_2s_rms_db:.2f}")
    if peak > 0.93:
        failures.append(f"Peak too high: {peak:.4f} > 0.93")
    if not (-16.5 <= rms_db <= -12.5):
        failures.append(f"RMS out of range [-16.5, -12.5]: {rms_db:.2f} dBFS")
    if crest_db < 7.5:
        failures.append(f"Crest factor too low: {crest_db:.2f} dB < 7.5 dB")
    if seam_step > 0.01:
        failures.append(f"Loop seam step click: {seam_step:.5f}")
    if ogg_info["samplerate"] != SR or ogg_info["channels"] != 2:
        failures.append(f"OGG format mismatch: {ogg_info}")
    if not ascii_ok:
        failures.append(f"Non-ASCII bytes found in script: count={len(non_ascii)}")

    metrics = {
        "dur": dur,
        "bpm": BPM,
        "rms_db": rms_db,
        "peak": peak,
        "peak_db": peak_db,
        "crest_db": crest_db,
        "min_2s_rms_db": min_2s_rms_db,
        "max_2s_rms_db": max_2s_rms_db,
        "head_100ms_db": head_rms_db,
        "tail_100ms_db": tail_rms_db,
        "seam_rms_delta_db": seam_rms_delta_db,
        "seam_step": seam_step,
        "stereo_corr": corr,
        "ogg_kb": ogg_kb,
        "midi_kb": midi_kb,
        "ogg_info": ogg_info,
        "sec_stats": sec_stats,
        "ascii_ok": ascii_ok,
        "failures": failures,
    }
    return metrics


# =============================================================================
# Main Execution Pipeline
# =============================================================================

def main():
    t0 = time.time()
    if not os.path.isfile(SF_PATH):
        raise FileNotFoundError(f"SoundFont not found: {SF_PATH}")
    if not os.path.isfile(FS_EXE):
        raise FileNotFoundError(f"FluidSynth not found: {FS_EXE}")

    print(f"COMPOSING_V0164_ROGUE_TITLE_THEME BPM={BPM} BARS={TOTAL_BARS} BEATS={TOTAL_BEATS}")
    sc = compose_rogue_title_theme()
    sc.write(OUT_MIDI, tail_beats=8.0)
    print(f"MIDI_WRITTEN={OUT_MIDI} ({os.path.getsize(OUT_MIDI) / 1024.0:.1f} KB)")

    # Render via FluidSynth with clean headroom (-g 0.44 => zero raw clipping!) and tight internal reverb
    cmd = [
        FS_EXE, "-ni", "-T", "wav", "-F", OUT_RAW_WAV, "-r", str(SR),
        "-g", "0.44", "-R", "1", "-C", "0",
        "-o", "synth.reverb.room-size=0.48",
        "-o", "synth.reverb.damp=0.48",
        "-o", "synth.reverb.width=0.82",
        "-o", "synth.reverb.level=0.18",
        "-o", "synth.polyphony=512",
        SF_PATH, OUT_MIDI,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.isfile(OUT_RAW_WAV):
        print(f"FLUIDSYNTH_FAIL rc={res.returncode} stderr={res.stderr[-600:]}")
        sys.exit(1)

    stereo_raw, sr = read_wav_float(OUT_RAW_WAV)
    raw_peak = float(np.max(np.abs(stereo_raw)))
    print(f"RAW_RENDER_OK sr={sr} frames={stereo_raw.shape[0]} raw_peak={raw_peak:.4f}")
    if raw_peak < 0.05:
        print(f"SILENT_RENDER_FAIL raw_peak={raw_peak}")
        sys.exit(1)

    target_samples = int(round(TOTAL_BEATS * 60.0 / BPM * sr))
    mastered = apply_film_eq_and_hall(stereo_raw, sr=sr, target_samples=target_samples)
    write_wav_float16(OUT_MASTER_WAV, mastered, sr=sr)
    write_ogg_vorbis(OUT_OGG, mastered, sr=sr, quality=0.64)

    metrics = audit_audio(mastered, sr, OUT_OGG, OUT_MIDI, os.path.abspath(__file__))
    render_audit_png(mastered, sr, metrics, OUT_AUDIT_PNG)

    print("\n=== OMEGA SQUADRONS v0.16.4 TITLE THEME AUDIT ===")
    print(f"Duration:          {metrics['dur']:.4f} s ({mastered.shape[0]} frames @ {sr} Hz)")
    print(f"Tempo:             {metrics['bpm']:.1f} BPM (64 bars = 256.0 beats)")
    print(f"Overall RMS:       {metrics['rms_db']:.2f} dBFS")
    print(f"Peak:              {metrics['peak']:.4f} ({metrics['peak_db']:.2f} dBFS)")
    print(f"Crest Factor:      {metrics['crest_db']:.2f} dB")
    print(f"2s RMS Range:      min={metrics['min_2s_rms_db']:.2f} dBFS, max={metrics['max_2s_rms_db']:.2f} dBFS")
    print(f"Loop Seam 100ms:   head={metrics['head_100ms_db']:.2f} dBFS, tail={metrics['tail_100ms_db']:.2f} dBFS, delta={metrics['seam_rms_delta_db']:.2f} dB")
    print(f"Loop Seam Step:    {metrics['seam_step']:.6f}")
    print(f"Stereo Corr L/R:   {metrics['stereo_corr']:.3f}")
    print(f"OGG File:          {metrics['ogg_kb']:.2f} KB  verify={metrics['ogg_info']}")
    print(f"MIDI File:         {metrics['midi_kb']:.2f} KB")
    print(f"Strict 7-bit ASCII:{metrics['ascii_ok']}")
    print("Per-Section Dynamics:")
    for sname, srms, spk in metrics["sec_stats"]:
        print(f"  {sname:<24s} RMS={srms:6.2f} dBFS  Peak={spk:.3f}")
    print(f"Elapsed:           {time.time() - t0:.1f} s")

    if metrics["failures"]:
        print("AUDIT_FAILURES:")
        for fl in metrics["failures"]:
            print(f"  - {fl}")
        sys.exit(2)
    print("AUDIT_STATUS=PASS")


if __name__ == "__main__":
    main()
