#!/usr/bin/env python3
"""Pure-NumPy Rebel Alliance voice DSP filter for Godot Squadrons v0.9.0.

Transforms dry mono or stereo PCM/float WAV recordings into classic
Star Wars Rebel Alliance radio/briefing character voices using only
the Python standard library and NumPy.

Presets:
  - ackbar       : Admiral Ackbar (Mon Calamari flagship bridge commlink)
  - mon_mothma   : Mon Mothma (dignified Home One holo-briefing)
  - rebel_pilot  : Red Squadron cockpit helmet commlink

Usage examples:
  python tools/rebel_voice_filter.py --input dry.wav --output ackbar.wav --preset ackbar
  python tools/rebel_voice_filter.py --demo --out-dir ./tmp_voice_demo
"""

from __future__ import annotations

import argparse
import os
import struct
import sys
import tempfile
import wave
from dataclasses import dataclass
from typing import Callable

import numpy as np


EPS = 1e-8
PRESETS = ("ackbar", "mon_mothma", "rebel_pilot")
PCM_EXTENSIBLE_GUID_PCM = bytes.fromhex("0100000000001000800000aa00389b71")
PCM_EXTENSIBLE_GUID_FLOAT = bytes.fromhex("0300000000001000800000aa00389b71")


@dataclass(frozen=True)
class SignalStats:
    duration_s: float
    sample_rate: int
    num_samples: int
    rms_linear: float
    rms_dbfs: float
    peak_linear: float
    peak_dbfs: float
    crest_db: float
    clipped_samples: int
    non_finite_samples: int


def next_pow2(n: int) -> int:
    if n <= 1:
        return 1
    return 1 << (int(n) - 1).bit_length()


def db_to_lin(db: float) -> float:
    return float(10.0 ** (db / 20.0))


def lin_to_db(val: float) -> float:
    return float(20.0 * np.log10(max(val, 1e-12)))


def compute_stats(x: np.ndarray, sr: int) -> SignalStats:
    arr = np.asarray(x, dtype=np.float64)
    non_finite = int(np.sum(~np.isfinite(arr)))
    clean = np.where(np.isfinite(arr), arr, 0.0)
    n = int(clean.size)
    if n == 0:
        return SignalStats(0.0, sr, 0, 0.0, -120.0, 0.0, -120.0, 0.0, 0, non_finite)
    rms = float(np.sqrt(np.mean(clean * clean)))
    peak = float(np.max(np.abs(clean)))
    rms_db = lin_to_db(rms)
    peak_db = lin_to_db(peak)
    crest_db = peak_db - rms_db if rms > 1e-10 else 0.0
    clipped = int(np.sum(np.abs(clean) >= 0.9999))
    return SignalStats(
        duration_s=float(n) / float(sr),
        sample_rate=int(sr),
        num_samples=n,
        rms_linear=rms,
        rms_dbfs=rms_db,
        peak_linear=peak,
        peak_dbfs=peak_db,
        crest_db=crest_db,
        clipped_samples=clipped,
        non_finite_samples=non_finite,
    )


def _decode_pcm_bytes(raw: bytes, bits: int, audio_format: int, channels: int) -> np.ndarray:
    if audio_format == 1:
        if bits == 8:
            data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
        elif bits == 16:
            data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
        elif bits == 24:
            if len(raw) % 3 != 0:
                raise ValueError("Corrupt 24-bit PCM byte length.")
            b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
            vals = (
                b[:, 0].astype(np.int32)
                | (b[:, 1].astype(np.int32) << 8)
                | (b[:, 2].astype(np.int32) << 16)
            )
            vals = np.where((vals & 0x800000) != 0, vals - 0x1000000, vals)
            data = vals.astype(np.float32) / 8388608.0
        elif bits == 32:
            data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
        else:
            raise ValueError(f"Unsupported integer PCM bit depth: {bits}")
    elif audio_format == 3:
        if bits == 32:
            data = np.frombuffer(raw, dtype="<f4").astype(np.float32)
        elif bits == 64:
            data = np.frombuffer(raw, dtype="<f8").astype(np.float32)
        else:
            raise ValueError(f"Unsupported IEEE float bit depth: {bits}")
    else:
        raise ValueError(f"Unsupported WAV format tag: {audio_format}")

    if channels > 1:
        n_frames = data.size // channels
        if n_frames == 0:
            return np.zeros(0, dtype=np.float32)
        data = data[: n_frames * channels].reshape(n_frames, channels).mean(axis=1)
    return np.ascontiguousarray(data, dtype=np.float32)


def read_wav(path: str) -> tuple[np.ndarray, int]:
    """Read 8/16/24/32-bit PCM or 32/64-bit IEEE float WAV as float32 mono."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Input WAV not found: {path}")

    with open(path, "rb") as f:
        header = f.read(12)
        if len(header) < 12 or header[0:4] != b"RIFF" or header[8:12] != b"WAVE":
            raise ValueError(f"Not a valid RIFF/WAVE file: {path}")

        audio_format: int | None = None
        channels = 0
        sample_rate = 0
        bits_per_sample = 0
        data_bytes: bytes | None = None

        while True:
            chunk_hdr = f.read(8)
            if len(chunk_hdr) < 8:
                break
            chunk_id, chunk_size = struct.unpack("<4sI", chunk_hdr)
            chunk_data = f.read(chunk_size)
            if chunk_size & 1:
                f.read(1)

            if chunk_id == b"fmt ":
                if len(chunk_data) < 16:
                    raise ValueError("Truncated WAV fmt chunk.")
                fmt_tag, channels, sample_rate, _, _, bits_per_sample = struct.unpack(
                    "<HHIIHH", chunk_data[:16]
                )
                if fmt_tag == 0xFFFE:
                    if len(chunk_data) < 40:
                        raise ValueError("Truncated WAVE_FORMAT_EXTENSIBLE fmt chunk.")
                    subformat = chunk_data[24:40]
                    if subformat == PCM_EXTENSIBLE_GUID_PCM:
                        audio_format = 1
                    elif subformat == PCM_EXTENSIBLE_GUID_FLOAT:
                        audio_format = 3
                    else:
                        raise ValueError("Unsupported WAVE_FORMAT_EXTENSIBLE subformat.")
                else:
                    audio_format = fmt_tag
            elif chunk_id == b"data":
                data_bytes = chunk_data

    if audio_format is None or sample_rate <= 0 or channels <= 0:
        raise ValueError(f"Missing or invalid fmt chunk in WAV: {path}")
    if data_bytes is None:
        raise ValueError(f"Missing data chunk in WAV: {path}")

    mono = _decode_pcm_bytes(data_bytes, bits_per_sample, audio_format, channels)
    mono = np.where(np.isfinite(mono), mono, 0.0).astype(np.float32)
    return mono, int(sample_rate)


def write_wav(path: str, audio: np.ndarray, sr: int) -> None:
    """Write float mono signal to 16-bit PCM mono WAV safely."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)

    arr = np.asarray(audio, dtype=np.float32)
    arr = np.where(np.isfinite(arr), arr, 0.0)
    arr = np.clip(arr, -1.0, 1.0)
    pcm16 = np.rint(arr * 32767.0).astype("<i2")

    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(sr))
        wf.writeframes(pcm16.tobytes())


# ---------------------------------------------------------------------------
# FFT convolution and biquad-equivalent EQ curves
# ---------------------------------------------------------------------------


def fft_convolve(x: np.ndarray, kernel: np.ndarray) -> np.ndarray:
    """Linear convolution via overlap-add FFT, preserving exact full length."""
    nx = int(x.size)
    nk = int(kernel.size)
    if nx == 0 or nk == 0:
        return np.zeros(0, dtype=np.float32)

    out_len = nx + nk - 1
    if out_len <= 131072:
        n_fft = next_pow2(out_len)
        X = np.fft.rfft(x.astype(np.float64), n_fft)
        K = np.fft.rfft(kernel.astype(np.float64), n_fft)
        y = np.fft.irfft(X * K, n_fft)[:out_len]
        return y.astype(np.float32)

    block_size = max(16384, next_pow2(nk))
    n_fft = next_pow2(block_size + nk - 1)
    K = np.fft.rfft(kernel.astype(np.float64), n_fft)
    out = np.zeros(out_len, dtype=np.float64)

    pos = 0
    while pos < nx:
        end = min(pos + block_size, nx)
        seg = x[pos:end].astype(np.float64)
        conv = np.fft.irfft(np.fft.rfft(seg, n_fft) * K, n_fft)
        write_len = min(n_fft, out_len - pos)
        out[pos : pos + write_len] += conv[:write_len]
        pos = end

    return out.astype(np.float32)


def butter_hp_mag(freqs: np.ndarray, fc: float, order: int = 4) -> np.ndarray:
    f_safe = np.maximum(freqs, 1e-6)
    mag = 1.0 / np.sqrt(1.0 + np.power(fc / f_safe, 2.0 * order))
    return np.where(freqs <= 0.0, 0.0, mag)


def butter_lp_mag(freqs: np.ndarray, fc: float, order: int = 4) -> np.ndarray:
    mag = 1.0 / np.sqrt(1.0 + np.power(np.maximum(freqs, 0.0) / fc, 2.0 * order))
    return mag


def peaking_eq_db(freqs: np.ndarray, fc: float, gain_db: float, q: float) -> np.ndarray:
    f_safe = np.maximum(freqs, 1e-6)
    ratio = q * (f_safe / fc - fc / f_safe)
    curve = gain_db / (1.0 + ratio * ratio)
    return np.where(freqs <= 0.0, 0.0, curve)


def design_zero_phase_fir(
    sr: int, mag_fn: Callable[[np.ndarray], np.ndarray], n_taps: int = 4097
) -> np.ndarray:
    """Design a Blackman-windowed linear-phase FIR from a magnitude function."""
    if n_taps % 2 == 0:
        n_taps += 1
    n_fft = next_pow2(n_taps * 2)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / float(sr))
    mag = np.asarray(mag_fn(freqs), dtype=np.float64)
    mag = np.clip(np.where(np.isfinite(mag), mag, 0.0), 0.0, 64.0)
    ir = np.fft.irfft(mag, n_fft)
    half = n_taps // 2
    kernel = np.concatenate((ir[-half:], ir[: half + 1]))
    kernel *= np.blackman(n_taps)
    return kernel.astype(np.float32)


def apply_eq(
    x: np.ndarray,
    sr: int,
    mag_fn: Callable[[np.ndarray], np.ndarray],
    n_taps: int = 4097,
) -> np.ndarray:
    """Apply zero-phase EQ curve preserving original sample length."""
    if x.size == 0:
        return x.copy()
    taps = min(n_taps, max(255, next_pow2(sr // 6) | 1))
    if taps % 2 == 0:
        taps += 1
    kernel = design_zero_phase_fir(sr, mag_fn, n_taps=taps)
    full = fft_convolve(x, kernel)
    half = taps // 2
    return np.ascontiguousarray(full[half : half + x.size], dtype=np.float32)


# ---------------------------------------------------------------------------
# STFT, identity-phase-locked phase vocoder, and formant warping
# ---------------------------------------------------------------------------


def stft(x: np.ndarray, n_fft: int, hop: int) -> tuple[np.ndarray, np.ndarray]:
    window = np.hanning(n_fft + 1)[:-1].astype(np.float64)
    pad = n_fft // 2
    xp = np.pad(x.astype(np.float64), (pad, pad), mode="constant")
    remainder = (xp.size - n_fft) % hop
    if remainder != 0:
        xp = np.pad(xp, (0, hop - remainder), mode="constant")
    n_frames = 1 + (xp.size - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + (np.arange(n_frames)[:, None] * hop)
    frames = xp[idx] * window[None, :]
    spec = np.fft.rfft(frames, axis=1).T
    return spec, window


def istft(spec: np.ndarray, window: np.ndarray, hop: int, target_len: int) -> np.ndarray:
    n_bins, n_frames = spec.shape
    n_fft = (n_bins - 1) * 2
    out_len = (n_frames - 1) * hop + n_fft
    y = np.zeros(out_len, dtype=np.float64)
    wsum = np.zeros(out_len, dtype=np.float64)
    win_sq = window * window

    frames = np.fft.irfft(spec.T, n=n_fft, axis=1) * window[None, :]
    for i in range(n_frames):
        s = i * hop
        y[s : s + n_fft] += frames[i]
        wsum[s : s + n_fft] += win_sq

    mask = wsum > 1e-8
    y[mask] /= wsum[mask]
    pad = n_fft // 2
    y = y[pad : pad + target_len]
    if y.size < target_len:
        y = np.pad(y, (0, target_len - y.size), mode="constant")
    return y.astype(np.float32)


def _catmull_rom_resample(x: np.ndarray, out_len: int) -> np.ndarray:
    """High-quality cubic Catmull-Rom resampler in pure NumPy."""
    n = int(x.size)
    if n == 0 or out_len <= 0:
        return np.zeros(max(0, out_len), dtype=np.float32)
    if n == 1 or out_len == 1:
        return np.full(out_len, float(x[0]), dtype=np.float32)

    positions = np.linspace(0.0, float(n - 1), out_len, dtype=np.float64)
    i1 = np.floor(positions).astype(np.int64)
    t = positions - i1
    i0 = np.clip(i1 - 1, 0, n - 1)
    i1 = np.clip(i1, 0, n - 1)
    i2 = np.clip(i1 + 1, 0, n - 1)
    i3 = np.clip(i1 + 2, 0, n - 1)

    p0 = x[i0].astype(np.float64)
    p1 = x[i1].astype(np.float64)
    p2 = x[i2].astype(np.float64)
    p3 = x[i3].astype(np.float64)

    t2 = t * t
    t3 = t2 * t
    y = 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )
    return y.astype(np.float32)


def _phase_vocoder_stretch(spec: np.ndarray, rate: float, hop: int) -> np.ndarray:
    """Identity-phase-locked phase vocoder. rate = 1 / duration_stretch."""
    n_bins, n_frames = spec.shape
    if n_frames < 2:
        return spec.copy()

    n_fft = (n_bins - 1) * 2
    expected = (2.0 * np.pi * hop * np.arange(n_bins, dtype=np.float64)) / float(n_fft)
    time_steps = np.arange(0.0, float(n_frames - 1), rate, dtype=np.float64)
    out = np.zeros((n_bins, time_steps.size), dtype=np.complex128)
    phase_acc = np.angle(spec[:, 0]).copy()

    bin_idx = np.arange(n_bins, dtype=np.int64)
    for out_idx, t in enumerate(time_steps):
        k = int(np.floor(t))
        k_next = min(k + 1, n_frames - 1)
        frac = t - float(k)

        s0 = spec[:, k]
        s1 = spec[:, k_next]
        mag = (1.0 - frac) * np.abs(s0) + frac * np.abs(s1)

        if out_idx == 0:
            out[:, out_idx] = mag * np.exp(1j * phase_acc)
            continue

        phi0 = np.angle(s0)
        phi1 = np.angle(s1)
        dphi = phi1 - phi0 - expected
        dphi = (dphi + np.pi) % (2.0 * np.pi) - np.pi
        true_adv = expected + dphi

        # Find spectral peaks for Laroche-Dolson identity phase locking.
        mag_cur = np.abs(s0)
        is_peak = np.zeros(n_bins, dtype=bool)
        if n_bins > 2:
            is_peak[1:-1] = (mag_cur[1:-1] >= mag_cur[:-2]) & (mag_cur[1:-1] >= mag_cur[2:])
            is_peak[0] = mag_cur[0] >= mag_cur[1]
            is_peak[-1] = mag_cur[-1] >= mag_cur[-2]
        peaks = np.flatnonzero(is_peak)

        if peaks.size == 0:
            phase_acc = phase_acc + true_adv
        else:
            # Assign every bin to its nearest spectral peak region.
            if peaks.size == 1:
                nearest_peak = np.full(n_bins, peaks[0], dtype=np.int64)
            else:
                mids = (peaks[:-1] + peaks[1:]) * 0.5
                region = np.searchsorted(mids, bin_idx)
                nearest_peak = peaks[region]

            new_peak_phase = phase_acc[peaks] + true_adv[peaks]
            phase_next = np.empty(n_bins, dtype=np.float64)
            phase_next[peaks] = new_peak_phase
            # Preserve local inter-bin phase relationships around each peak.
            locked = phase_next[nearest_peak] + (phi0 - phi0[nearest_peak])
            phase_acc = locked

        out[:, out_idx] = mag * np.exp(1j * phase_acc)

    return out


def pitch_shift_preserve_tempo(x: np.ndarray, sr: int, semitones: float) -> np.ndarray:
    """Shift pitch by semitones while preserving original duration."""
    if x.size == 0 or abs(semitones) < 1e-4:
        return x.copy()

    ratio = float(2.0 ** (semitones / 12.0))
    n_fft = 2048 if sr >= 32000 else 1024
    hop = n_fft // 4

    spec, window = stft(x, n_fft=n_fft, hop=hop)
    # Time-stretch by ratio so resampling back to len(x) scales pitch by ratio.
    stretched_spec = _phase_vocoder_stretch(spec, rate=1.0 / ratio, hop=hop)
    stretched_len = max(1, int(round(x.size * ratio)))
    stretched = istft(stretched_spec, window=window, hop=hop, target_len=stretched_len)
    shifted = _catmull_rom_resample(stretched, out_len=int(x.size))
    return shifted


def formant_warp_stft(x: np.ndarray, sr: int, warp: float = 0.92) -> np.ndarray:
    """Shift smooth vocal-tract spectral envelope without altering pitch."""
    if x.size == 0 or abs(warp - 1.0) < 1e-4:
        return x.copy()

    n_fft = 2048 if sr >= 32000 else 1024
    hop = n_fft // 4
    spec, window = stft(x, n_fft=n_fft, hop=hop)
    n_bins, _ = spec.shape

    mag = np.abs(spec)
    phase = np.angle(spec)
    log_mag = np.log(np.maximum(mag, 1e-7))

    # Real cepstrum lifter separates vocal-tract envelope (< ~2.2 ms) from F0.
    cep = np.fft.irfft(log_mag, n=n_fft, axis=0)
    cutoff = max(8, min(n_fft // 4, int(round(sr * 0.0022))))
    lifter = np.zeros(n_fft, dtype=np.float64)
    lifter[0] = 1.0
    taper_len = max(4, cutoff // 3)
    flat_end = max(1, cutoff - taper_len)
    lifter[1:flat_end] = 1.0
    taper = 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, taper_len, dtype=np.float64)))
    lifter[flat_end : flat_end + taper_len] = taper
    lifter[n_fft - (cutoff - 1) :] = lifter[1:cutoff][::-1]
    env = np.fft.rfft(cep * lifter[:, None], n=n_fft, axis=0).real

    fine = log_mag - env
    bins = np.arange(n_bins, dtype=np.float64)
    # warp < 1 shifts formants downward (lookup higher source frequency).
    src_bins = bins / warp
    valid = src_bins <= float(n_bins - 1)
    src_clamped = np.clip(src_bins, 0.0, float(n_bins - 1))
    b0 = np.floor(src_clamped).astype(np.int64)
    b1 = np.minimum(b0 + 1, n_bins - 1)
    frac = (src_clamped - b0)[:, None]
    env_warped = (1.0 - frac) * env[b0, :] + frac * env[b1, :]

    # Gently attenuate bins above warped Nyquist edge.
    roll_bins = np.where(~valid, src_bins - float(n_bins - 1), 0.0)
    env_warped -= 0.12 * roll_bins[:, None]

    # Clamp envelope delta so silent valleys cannot spike.
    delta = np.clip(env_warped - env, -2.5, 2.0)
    mag_new = np.exp(log_mag + delta)
    spec_new = mag_new * np.exp(1j * phase)
    _ = fine
    return istft(spec_new, window=window, hop=hop, target_len=int(x.size))


# ---------------------------------------------------------------------------
# Envelope followers, throat modulation, saturation, compression, limiter
# ---------------------------------------------------------------------------


def _smooth_ar_blocks(values: np.ndarray, hop_s: float, attack_s: float, release_s: float) -> np.ndarray:
    a_att = float(np.exp(-hop_s / max(attack_s, 1e-4)))
    a_rel = float(np.exp(-hop_s / max(release_s, 1e-4)))
    out = np.empty_like(values, dtype=np.float64)
    prev = float(values[0]) if values.size > 0 else 0.0
    for i in range(values.size):
        v = float(values[i])
        coeff = a_att if v > prev else a_rel
        prev = coeff * prev + (1.0 - coeff) * v
        out[i] = prev
    return out


def compute_rms_envelope(
    x: np.ndarray,
    sr: int,
    hop_ms: float = 2.0,
    attack_ms: float = 8.0,
    release_ms: float = 85.0,
) -> np.ndarray:
    n = int(x.size)
    if n == 0:
        return np.zeros(0, dtype=np.float32)
    hop = max(1, int(round(sr * hop_ms * 0.001)))
    win = max(hop, int(round(sr * 0.012)))
    pad = (win - hop) // 2
    xp = np.pad(x.astype(np.float64), (pad, pad + win), mode="constant")
    n_blocks = int(np.ceil(float(n) / float(hop)))
    centers = np.arange(n_blocks, dtype=np.int64) * hop
    sq = xp * xp
    csum = np.concatenate(([0.0], np.cumsum(sq)))
    starts = centers
    ends = np.minimum(starts + win, xp.size)
    block_rms = np.sqrt(np.maximum(csum[ends] - csum[starts], 0.0) / np.maximum(ends - starts, 1))
    smoothed = _smooth_ar_blocks(block_rms, hop / float(sr), attack_ms * 0.001, release_ms * 0.001)
    t_blocks = (centers + 0.5 * hop).astype(np.float64)
    t_samples = np.arange(n, dtype=np.float64)
    return np.interp(t_samples, t_blocks, smoothed).astype(np.float32)


def compute_speech_gate(
    x: np.ndarray,
    sr: int,
    floor_db: float = -42.0,
    open_db: float = -26.0,
    attack_ms: float = 6.0,
    release_ms: float = 95.0,
) -> np.ndarray:
    env = compute_rms_envelope(x, sr, hop_ms=2.0, attack_ms=attack_ms, release_ms=release_ms)
    if env.size == 0:
        return env
    ref_peak = float(np.percentile(env, 95))
    if ref_peak < 1e-5:
        return np.zeros_like(env)
    rel_db = 20.0 * np.log10(np.maximum(env / ref_peak, 1e-8))
    gate = np.clip((rel_db - floor_db) / max(open_db - floor_db, 1e-3), 0.0, 1.0)
    # Smooth cosine S-curve so gate opens and closes completely noiselessly.
    gate = gate * gate * (3.0 - 2.0 * gate)
    return gate.astype(np.float32)


def apply_mon_calamari_throat_mod(x: np.ndarray, sr: int) -> np.ndarray:
    """Speech-gated 35 Hz + 70 Hz gravelly throat modulation on voiced vowels."""
    if x.size == 0:
        return x.copy()

    # Low-mid voiced band vs high sibilant band keeps consonants crisp.
    low_mid = apply_eq(
        x,
        sr,
        lambda f: butter_hp_mag(f, 90.0, order=3) * butter_lp_mag(f, 820.0, order=3),
        n_taps=2049,
    )
    high_sib = apply_eq(
        x,
        sr,
        lambda f: butter_hp_mag(f, 2400.0, order=3) * butter_lp_mag(f, 6800.0, order=3),
        n_taps=2049,
    )
    env_lm = compute_rms_envelope(low_mid, sr, hop_ms=2.0, attack_ms=6.0, release_ms=65.0)
    env_hs = compute_rms_envelope(high_sib, sr, hop_ms=2.0, attack_ms=4.0, release_ms=45.0)

    speech_gate = compute_speech_gate(x, sr, floor_db=-38.0, open_db=-20.0, attack_ms=6.0, release_ms=70.0)
    voiced_ratio = env_lm / np.maximum(env_lm + 1.45 * env_hs + 1e-6, 1e-6)
    voiced_weight = np.clip((voiced_ratio - 0.34) / 0.44, 0.0, 1.0)
    voiced_weight = voiced_weight * voiced_weight * (3.0 - 2.0 * voiced_weight)
    gate = (speech_gate * voiced_weight).astype(np.float64)

    n = int(x.size)
    t = np.arange(n, dtype=np.float64) / float(sr)
    # Slow biological pitch wobble keeps the sub-harmonic growl organic.
    wobble = 1.6 * np.sin(2.0 * np.pi * 2.1 * t) + 0.9 * np.sin(2.0 * np.pi * 0.73 * t + 0.8)
    phase_35 = 2.0 * np.pi * np.cumsum((35.0 + wobble) / float(sr))
    phase_70 = 2.0 * np.pi * np.cumsum((70.0 + 1.8 * wobble) / float(sr)) + 0.65

    am_wave = 0.68 * np.sin(phase_35) + 0.32 * np.sin(phase_70)
    am_depth = 0.27
    modulated = x.astype(np.float64) * (1.0 + am_depth * gate * am_wave)

    # Subtle sub-harmonic chest growl derived from low-passed speech (zero in pauses).
    chest = apply_eq(x, sr, lambda f: butter_hp_mag(f, 75.0, 3) * butter_lp_mag(f, 360.0, 3), n_taps=2049)
    growl_tex = np.tanh(2.1 * chest.astype(np.float64) * (0.55 + 0.85 * am_wave))
    out = modulated + 0.14 * (gate ** 1.4) * growl_tex
    return out.astype(np.float32)


def soft_saturate(x: np.ndarray, drive: float = 1.5, bias: float = 0.0, mix: float = 1.0) -> np.ndarray:
    """Warm asymmetric tanh tube/transformer saturation."""
    if x.size == 0 or drive <= 1e-4:
        return x.copy()
    xf = x.astype(np.float64)
    dc_off = np.tanh(drive * bias)
    norm = max(float(np.tanh(drive)), 1e-4)
    wet = (np.tanh(drive * (xf + bias)) - dc_off) / norm
    out = (1.0 - mix) * xf + mix * wet
    return out.astype(np.float32)


def compress_rms(
    x: np.ndarray,
    sr: int,
    threshold_db: float = -20.0,
    ratio: float = 4.0,
    knee_db: float = 6.0,
    attack_ms: float = 6.0,
    release_ms: float = 95.0,
    makeup_db: float = 0.0,
) -> np.ndarray:
    """Soft-knee RMS envelope compressor."""
    if x.size == 0 or ratio <= 1.0:
        return x.copy()
    env = compute_rms_envelope(x, sr, hop_ms=2.0, attack_ms=attack_ms, release_ms=release_ms)
    env_db = 20.0 * np.log10(np.maximum(env.astype(np.float64), 1e-8))
    slope = 1.0 - 1.0 / ratio
    half_knee = max(knee_db * 0.5, 1e-3)
    diff = env_db - threshold_db

    over_db = np.zeros_like(env_db)
    above = diff >= half_knee
    in_knee = (diff > -half_knee) & (~above)
    over_db[above] = diff[above]
    k = diff[in_knee] + half_knee
    over_db[in_knee] = (k * k) / (2.0 * knee_db)

    gain_db = -slope * over_db + makeup_db
    gain = np.power(10.0, gain_db / 20.0)
    return (x.astype(np.float64) * gain).astype(np.float32)


def normalize_and_limit(
    x: np.ndarray,
    sr: int,
    target_rms_dbfs: float = -16.5,
    ceiling_dbfs: float = -1.2,
) -> np.ndarray:
    """Level-match to target RMS and apply smooth peak limiter preventing clipping."""
    if x.size == 0:
        return x.copy()
    xf = np.where(np.isfinite(x.astype(np.float64)), x.astype(np.float64), 0.0)
    rms = float(np.sqrt(np.mean(xf * xf)))
    if rms > 1e-6:
        gain = db_to_lin(target_rms_dbfs) / rms
        gain = min(gain, db_to_lin(18.0))
        xf *= gain

    ceiling = db_to_lin(ceiling_dbfs)
    hop = max(1, int(round(sr * 0.001)))
    n = xf.size
    n_blocks = int(np.ceil(float(n) / float(hop)))
    padded = np.pad(np.abs(xf), (0, n_blocks * hop - n), mode="constant")
    peaks = padded.reshape(n_blocks, hop).max(axis=1)
    needed = np.minimum(1.0, (ceiling * 0.96) / np.maximum(peaks, 1e-8))
    # Smooth gain downwards quickly and recover cleanly.
    gain_blk = np.empty_like(needed)
    a_att = float(np.exp(-(hop / float(sr)) / 0.002))
    a_rel = float(np.exp(-(hop / float(sr)) / 0.055))
    cur = 1.0
    for i in range(needed.size):
        tgt = float(needed[i])
        coeff = a_att if tgt < cur else a_rel
        cur = coeff * cur + (1.0 - coeff) * tgt
        gain_blk[i] = cur
    t_blk = (np.arange(n_blocks, dtype=np.float64) + 0.5) * hop
    gain_s = np.interp(np.arange(n, dtype=np.float64), t_blk, gain_blk)
    limited = xf * gain_s

    # Final smooth safety knee strictly inside [-ceiling, ceiling].
    knee_start = ceiling * 0.90
    abs_l = np.abs(limited)
    over = abs_l > knee_start
    if np.any(over):
        headroom = max(ceiling - knee_start, 1e-5)
        limited[over] = np.sign(limited[over]) * (
            knee_start + headroom * np.tanh((abs_l[over] - knee_start) / headroom)
        )
    return np.clip(limited, -ceiling, ceiling).astype(np.float32)


# ---------------------------------------------------------------------------
# Synthetic room reverb IR & Star Wars commlink / holo SFX
# ---------------------------------------------------------------------------


def make_room_ir(
    sr: int,
    rt60: float,
    pre_delay_ms: float,
    early_taps_ms: list[tuple[float, float]],
    high_damp_ratio: float = 0.45,
    seed: int = 42,
) -> np.ndarray:
    """Create a deterministic synthetic room impulse response."""
    rng = np.random.default_rng(seed)
    ir_len = max(64, int(round(sr * (rt60 * 1.15 + pre_delay_ms * 0.001))))
    ir = np.zeros(ir_len, dtype=np.float64)

    for tap_ms, amp in early_taps_ms:
        idx = int(round((tap_ms + pre_delay_ms) * 0.001 * sr))
        if 0 <= idx < ir_len:
            ir[idx] += amp

    tail_start = min(ir_len, int(round(pre_delay_ms * 0.001 * sr)))
    tail_len = ir_len - tail_start
    if tail_len > 0:
        t = np.arange(tail_len, dtype=np.float64) / float(sr)
        noise = rng.standard_normal(tail_len)
        low_noise = apply_eq(
            noise.astype(np.float32),
            sr,
            lambda f: butter_hp_mag(f, 120.0, 2) * butter_lp_mag(f, 2200.0, 2),
            n_taps=513,
        ).astype(np.float64)
        high_noise = apply_eq(
            noise.astype(np.float32),
            sr,
            lambda f: butter_hp_mag(f, 1800.0, 2) * butter_lp_mag(f, 7500.0, 2),
            n_taps=513,
        ).astype(np.float64)
        # Exponential -60 dB decay: exp(-6.9078 * t / rt60).
        env_lo = np.exp(-6.9078 * t / max(rt60, 0.02))
        env_hi = np.exp(-6.9078 * t / max(rt60 * high_damp_ratio, 0.02))
        attack_ramp = np.minimum(1.0, t / 0.015)
        tail = attack_ramp * (0.72 * low_noise * env_lo + 0.34 * high_noise * env_hi)
        ir[tail_start:] += tail

    energy = float(np.sqrt(np.sum(ir * ir)))
    if energy > 1e-8:
        ir /= energy
    return ir.astype(np.float32)


def apply_reverb(
    x: np.ndarray,
    sr: int,
    ir: np.ndarray,
    wet_mix: float = 0.18,
    tail_s: float = 0.18,
) -> np.ndarray:
    if x.size == 0 or wet_mix <= 0.0:
        return x.copy()
    extra = max(0, int(round(sr * tail_s)))
    target_len = int(x.size) + extra
    dry = np.pad(x.astype(np.float64), (0, extra), mode="constant")
    wet = fft_convolve(x, ir)[:target_len].astype(np.float64)
    if wet.size < target_len:
        wet = np.pad(wet, (0, target_len - wet.size), mode="constant")
    return ((1.0 - wet_mix * 0.35) * dry + wet_mix * wet).astype(np.float32)


def _cosine_fade(x: np.ndarray, fade_in_s: float, fade_out_s: float, sr: int) -> np.ndarray:
    y = x.astype(np.float64).copy()
    fi = min(y.size // 2, max(1, int(round(fade_in_s * sr))))
    fo = min(y.size // 2, max(1, int(round(fade_out_s * sr))))
    y[:fi] *= 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fi)))
    y[-fo:] *= 0.5 * (1.0 + np.cos(np.linspace(0.0, np.pi, fo)))
    return y.astype(np.float32)


def _make_squelch_burst(
    sr: int,
    duration_s: float,
    low_hz: float,
    high_hz: float,
    level: float,
    seed: int,
    include_click: bool = True,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = max(16, int(round(sr * duration_s)))
    noise = rng.standard_normal(n).astype(np.float32)
    shaped = apply_eq(
        noise,
        sr,
        lambda f: butter_hp_mag(f, low_hz, 3) * butter_lp_mag(f, high_hz, 3),
        n_taps=513,
    )
    rms = float(np.sqrt(np.mean(shaped * shaped)))
    if rms > 1e-6:
        shaped = shaped * (level / rms)
    shaped = _cosine_fade(shaped, 0.004, 0.012, sr)
    if include_click:
        click_n = min(n, max(8, int(round(sr * 0.0028))))
        tc = np.arange(click_n, dtype=np.float64) / float(sr)
        click = np.exp(-tc / 0.0007) * np.sin(2.0 * np.pi * 1350.0 * tc)
        shaped[:click_n] += (level * 1.45 * click).astype(np.float32)
    return shaped.astype(np.float32)


def _make_bridge_key_blip(sr: int, level: float = 0.055) -> np.ndarray:
    n = max(32, int(round(sr * 0.052)))
    t = np.arange(n, dtype=np.float64) / float(sr)
    tone = 0.65 * np.sin(2.0 * np.pi * 780.0 * t) + 0.35 * np.sin(2.0 * np.pi * 1170.0 * t)
    env = np.exp(-t / 0.022)
    return _cosine_fade((level * tone * env).astype(np.float32), 0.003, 0.010, sr)


def _make_holo_chime(sr: int, ascending: bool = True, level: float = 0.065) -> np.ndarray:
    notes = (880.0, 1318.51) if ascending else (1318.51, 880.0)
    note_dur = 0.095 if ascending else 0.085
    total = int(round(sr * (note_dur * 2.0 + 0.04)))
    y = np.zeros(total, dtype=np.float64)
    for idx, freq in enumerate(notes):
        start = int(round(idx * note_dur * 0.85 * sr))
        ln = total - start
        t = np.arange(ln, dtype=np.float64) / float(sr)
        bell = (
            0.78 * np.sin(2.0 * np.pi * freq * t)
            + 0.17 * np.sin(2.0 * np.pi * freq * 2.0 * t)
            + 0.05 * np.sin(2.0 * np.pi * freq * 3.0 * t)
        )
        env = (1.0 - np.exp(-t / 0.006)) * np.exp(-t / 0.085)
        y[start:] += bell * env
    return _cosine_fade((level * y).astype(np.float32), 0.004, 0.030, sr)


def _make_roger_beep(sr: int, level: float = 0.14) -> np.ndarray:
    """Iconic crisp Rebel cockpit roger-beep chirp filtered through headset band."""
    n1 = max(16, int(round(sr * 0.044)))
    n2 = max(16, int(round(sr * 0.056)))
    gap = max(8, int(round(sr * 0.008)))
    t1 = np.arange(n1, dtype=np.float64) / float(sr)
    t2 = np.arange(n2, dtype=np.float64) / float(sr)
    b1 = _cosine_fade((np.sin(2.0 * np.pi * 1760.0 * t1)).astype(np.float32), 0.004, 0.005, sr)
    b2 = _cosine_fade((np.sin(2.0 * np.pi * 2120.0 * t2)).astype(np.float32), 0.004, 0.009, sr)
    raw = np.concatenate((b1, np.zeros(gap, dtype=np.float32), b2)) * level
    raw = apply_eq(
        raw,
        sr,
        lambda f: butter_hp_mag(f, 400.0, 3) * butter_lp_mag(f, 2900.0, 3),
        n_taps=513,
    )
    tail_sq = _make_squelch_burst(sr, 0.036, 480.0, 2900.0, level * 0.30, seed=109, include_click=False)
    return np.concatenate((raw, tail_sq)).astype(np.float32)


def _apply_holo_shimmer(x: np.ndarray, sr: int, mix: float = 0.032) -> np.ndarray:
    """Ultra-subtle crystalline holoprojector shimmer in upper midrange."""
    if x.size == 0 or mix <= 0.0:
        return x.copy()
    hi = apply_eq(
        x,
        sr,
        lambda f: butter_hp_mag(f, 2200.0, 2) * butter_lp_mag(f, 5600.0, 3),
        n_taps=1025,
    ).astype(np.float64)
    n = hi.size
    idx = np.arange(n, dtype=np.float64)
    t = idx / float(sr)
    d1 = (0.0075 + 0.0014 * np.sin(2.0 * np.pi * 0.72 * t)) * sr
    d2 = (0.0118 + 0.0017 * np.sin(2.0 * np.pi * 1.13 * t + 1.4)) * sr
    p1 = np.clip(idx - d1, 0.0, float(n - 1))
    p2 = np.clip(idx - d2, 0.0, float(n - 1))
    shimmer = 0.5 * (np.interp(p1, idx, hi) + np.interp(p2, idx, hi))
    return (x.astype(np.float64) + mix * shimmer).astype(np.float32)


# ---------------------------------------------------------------------------
# Character Presets
# ---------------------------------------------------------------------------


def process_ackbar(x: np.ndarray, sr: int) -> np.ndarray:
    """Admiral Ackbar: deep gravelly Mon Calamari flagship bridge commlink."""
    y = x.astype(np.float32)
    # 1. Remove sub-rumble before pitch/formant processing.
    y = apply_eq(y, sr, lambda f: butter_hp_mag(f, 65.0, order=3), n_taps=2049)

    # 2. Pitch down -3.0 semitones preserving original speech tempo.
    y = pitch_shift_preserve_tempo(y, sr, semitones=-3.0)

    # 3. Subtle downward formant warp for deeper Mon Calamari vocal tract.
    y = formant_warp_stft(y, sr, warp=0.92)

    # 4. Speech-gated gravelly 35 Hz + 70 Hz throat modulation (silent in pauses).
    y = apply_mon_calamari_throat_mod(y, sr)

    # 5. Mon Calamari aquatic chest resonance + Home One bridge bandpass (280-3400 Hz).
    def ackbar_eq(f: np.ndarray) -> np.ndarray:
        eq_db = (
            peaking_eq_db(f, 240.0, 5.0, 1.35)
            + peaking_eq_db(f, 680.0, 3.6, 1.55)
            + peaking_eq_db(f, 1850.0, 2.2, 1.25)
            + peaking_eq_db(f, 2900.0, 1.4, 1.6)
        )
        return (
            butter_hp_mag(f, 280.0, order=4)
            * butter_lp_mag(f, 3400.0, order=4)
            * np.power(10.0, eq_db / 20.0)
        )

    y = apply_eq(y, sr, ackbar_eq, n_taps=4097)

    # 6. Gentle analog console saturation + broadcast compression.
    y = soft_saturate(y, drive=1.75, bias=0.05, mix=0.72)
    y = compress_rms(
        y, sr, threshold_db=-20.0, ratio=4.2, knee_db=6.0, attack_ms=5.0, release_ms=90.0, makeup_db=3.0
    )

    # 7. Crisp short Home One bridge-room reverb.
    bridge_ir = make_room_ir(
        sr=sr,
        rt60=0.28,
        pre_delay_ms=10.0,
        early_taps_ms=[
            (4.5, 0.34),
            (9.2, -0.26),
            (15.0, 0.22),
            (22.5, -0.17),
            (31.0, 0.14),
            (42.0, -0.10),
        ],
        high_damp_ratio=0.50,
        seed=1983,
    )
    y = apply_reverb(y, sr, bridge_ir, wet_mix=0.18, tail_s=0.16)
    y = normalize_and_limit(y, sr, target_rms_dbfs=-16.0, ceiling_dbfs=-1.2)

    # 8. Subtle mic-key click/squelch intro and outro.
    intro = np.concatenate(
        (
            _make_squelch_burst(sr, 0.050, 320.0, 3200.0, 0.055, seed=71, include_click=True),
            _make_bridge_key_blip(sr, level=0.048),
        )
    )
    outro = _make_squelch_burst(sr, 0.058, 320.0, 3200.0, 0.048, seed=72, include_click=True)
    pad_short = np.zeros(int(round(sr * 0.025)), dtype=np.float32)
    out = np.concatenate((intro, pad_short, y, pad_short, outro))
    return normalize_and_limit(out, sr, target_rms_dbfs=-16.2, ceiling_dbfs=-1.2)


def process_mon_mothma(x: np.ndarray, sr: int) -> np.ndarray:
    """Mon Mothma: dignified warm studio EQ with ultra-subtle holo-briefing sheen."""
    y = x.astype(np.float32)

    # 1. Dignified studio EQ: 140 Hz HP, 280 Hz warmth, 2.6 kHz & 4.2 kHz articulation.
    def mothma_studio_eq(f: np.ndarray) -> np.ndarray:
        eq_db = (
            peaking_eq_db(f, 280.0, 2.6, 1.15)
            + peaking_eq_db(f, 520.0, -1.0, 1.8)
            + peaking_eq_db(f, 2600.0, 2.8, 1.3)
            + peaking_eq_db(f, 4200.0, 2.2, 1.45)
        )
        return butter_hp_mag(f, 140.0, order=3) * np.power(10.0, eq_db / 20.0)

    y = apply_eq(y, sr, mothma_studio_eq, n_taps=4097)

    # 2. Very light gentle vocal compression (clean, zero harsh grit).
    y = compress_rms(
        y, sr, threshold_db=-18.0, ratio=2.2, knee_db=8.5, attack_ms=11.0, release_ms=135.0, makeup_db=1.8
    )

    # 3. Gentle holoprojection bandlimit (220-5600 Hz) + faint crystalline shimmer.
    y = apply_eq(
        y,
        sr,
        lambda f: butter_hp_mag(f, 220.0, order=2) * butter_lp_mag(f, 5600.0, order=4),
        n_taps=4097,
    )
    y = _apply_holo_shimmer(y, sr, mix=0.032)

    # 4. Subtle Home One briefing-room reverb.
    briefing_ir = make_room_ir(
        sr=sr,
        rt60=0.38,
        pre_delay_ms=14.0,
        early_taps_ms=[
            (6.0, 0.30),
            (12.5, -0.24),
            (20.0, 0.19),
            (29.0, 0.15),
            (41.0, -0.12),
            (56.0, 0.09),
            (72.0, -0.07),
        ],
        high_damp_ratio=0.55,
        seed=2004,
    )
    y = apply_reverb(y, sr, briefing_ir, wet_mix=0.14, tail_s=0.22)
    y = normalize_and_limit(y, sr, target_rms_dbfs=-17.0, ceiling_dbfs=-1.4)

    # 5. Soft crystalline holoprojection chime key-in / key-out.
    chime_in = _make_holo_chime(sr, ascending=True, level=0.062)
    chime_out = _make_holo_chime(sr, ascending=False, level=0.050)
    gap = np.zeros(int(round(sr * 0.045)), dtype=np.float32)
    out = np.concatenate((chime_in, gap, y, gap, chime_out))
    return normalize_and_limit(out, sr, target_rms_dbfs=-17.2, ceiling_dbfs=-1.4)


def process_rebel_pilot(x: np.ndarray, sr: int) -> np.ndarray:
    """Red Squadron pilot: tight 400-2900 Hz headset radio, grit, gated static, roger beep."""
    y = x.astype(np.float32)

    # 1. Tight cockpit headset mic bandpass (400-2900 Hz) with nasal mid-push.
    def pilot_eq(f: np.ndarray) -> np.ndarray:
        eq_db = (
            peaking_eq_db(f, 1150.0, 3.2, 1.3)
            + peaking_eq_db(f, 2250.0, 3.8, 1.55)
        )
        return (
            butter_hp_mag(f, 400.0, order=5)
            * butter_lp_mag(f, 2900.0, order=5)
            * np.power(10.0, eq_db / 20.0)
        )

    y = apply_eq(y, sr, pilot_eq, n_taps=4097)

    # 2. Crunchy radio drive + tight limiter-style headset compression.
    y = soft_saturate(y, drive=3.4, bias=0.09, mix=0.88)
    y = compress_rms(
        y, sr, threshold_db=-24.0, ratio=6.8, knee_db=5.0, attack_ms=3.0, release_ms=70.0, makeup_db=4.5
    )

    # 3. Re-tighten bandpass after saturation so harmonics stay inside cockpit radio.
    y = apply_eq(
        y,
        sr,
        lambda f: butter_hp_mag(f, 400.0, order=4) * butter_lp_mag(f, 2900.0, order=4),
        n_taps=2049,
    )

    # 4. Faint cockpit static bed strictly gated with speech (zero buzz in long silence).
    rng = np.random.default_rng(77)
    static_raw = rng.standard_normal(y.size).astype(np.float32)
    static_bed = apply_eq(
        static_raw,
        sr,
        lambda f: butter_hp_mag(f, 450.0, 3) * butter_lp_mag(f, 2850.0, 3),
        n_taps=1025,
    )
    bed_rms = float(np.sqrt(np.mean(static_bed * static_bed)))
    sig_rms = max(float(np.sqrt(np.mean(y * y))), 1e-4)
    if bed_rms > 1e-6:
        static_bed = static_bed * ((sig_rms * 0.048) / bed_rms)
    gate = compute_speech_gate(y, sr, floor_db=-36.0, open_db=-20.0, attack_ms=4.0, release_ms=110.0)
    y = (y.astype(np.float64) + static_bed.astype(np.float64) * gate.astype(np.float64)).astype(np.float32)

    y = normalize_and_limit(y, sr, target_rms_dbfs=-15.5, ceiling_dbfs=-1.2)

    # 5. Quick mic-key intro squelch + iconic Rebel roger-beep chirp at end.
    intro = _make_squelch_burst(sr, 0.046, 460.0, 2900.0, 0.068, seed=108, include_click=True)
    roger = _make_roger_beep(sr, level=0.145)
    pad = np.zeros(int(round(sr * 0.022)), dtype=np.float32)
    out = np.concatenate((intro, pad, y, pad, roger))
    return normalize_and_limit(out, sr, target_rms_dbfs=-15.8, ceiling_dbfs=-1.2)


def apply_preset(x: np.ndarray, sr: int, preset: str) -> np.ndarray:
    if preset == "ackbar":
        return process_ackbar(x, sr)
    if preset == "mon_mothma":
        return process_mon_mothma(x, sr)
    if preset == "rebel_pilot":
        return process_rebel_pilot(x, sr)
    raise ValueError(f"Unknown preset '{preset}'. Expected one of: {', '.join(PRESETS)}")


# ---------------------------------------------------------------------------
# Realistic synthetic speech-like test signal generator (--demo)
# ---------------------------------------------------------------------------


def _synthesize_vowel_burst(
    sr: int,
    duration_s: float,
    f0_start: float,
    f0_end: float,
    f1_pts: tuple[float, float],
    f2_pts: tuple[float, float],
    f3_pts: tuple[float, float],
    amp: float = 0.85,
) -> np.ndarray:
    """Harmonic glottal pulse train shaped through 3 time-varying formants."""
    n = max(64, int(round(sr * duration_s)))
    t = np.arange(n, dtype=np.float64) / float(sr)
    progress = t / max(duration_s, 1e-4)

    f0 = f0_start + (f0_end - f0_start) * progress + 2.4 * np.sin(2.0 * np.pi * 5.2 * t)
    phase = 2.0 * np.pi * np.cumsum(f0 / float(sr))

    # Build band-limited glottal harmonic excitation up to ~6.5 kHz.
    max_harm = min(48, int(6500.0 / max(min(f0_start, f0_end), 60.0)))
    f1 = f1_pts[0] + (f1_pts[1] - f1_pts[0]) * progress
    f2 = f2_pts[0] + (f2_pts[1] - f2_pts[0]) * progress
    f3 = f3_pts[0] + (f3_pts[1] - f3_pts[0]) * progress

    out = np.zeros(n, dtype=np.float64)
    nyq = sr * 0.48
    for h in range(1, max_harm + 1):
        fh = f0 * float(h)
        if float(np.min(fh)) >= nyq:
            break
        # Natural glottal source spectral tilt ~ -9 dB/oct.
        tilt = 1.0 / np.power(float(h), 0.78)
        # 3 Lorentzian formant resonators.
        g1 = 1.0 / (1.0 + np.square((fh - f1) / 95.0))
        g2 = 0.72 / (1.0 + np.square((fh - f2) / 145.0))
        g3 = 0.42 / (1.0 + np.square((fh - f3) / 220.0))
        gain = tilt * (0.06 + g1 + g2 + g3)
        gain = np.where(fh < nyq, gain, 0.0)
        out += gain * np.sin(phase * float(h))

    # Gentle syllable amplitude contour.
    env = np.sin(np.pi * np.clip(progress, 0.0, 1.0)) ** 0.45
    out *= env
    peak = float(np.max(np.abs(out)))
    if peak > 1e-6:
        out *= amp / peak
    return _cosine_fade(out.astype(np.float32), 0.015, 0.025, sr)


def _synthesize_sibilant(sr: int, duration_s: float, seed: int, amp: float = 0.22) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = max(32, int(round(sr * duration_s)))
    noise = rng.standard_normal(n).astype(np.float32)
    sib = apply_eq(
        noise,
        sr,
        lambda f: butter_hp_mag(f, 2900.0, 3) * butter_lp_mag(f, 7600.0, 3),
        n_taps=513,
    )
    peak = float(np.max(np.abs(sib)))
    if peak > 1e-6:
        sib *= amp / peak
    return _cosine_fade(sib, 0.010, 0.015, sr)


def synthesize_demo_speech(sr: int = 44100) -> np.ndarray:
    """Create a realistic modulated speech-like test signal with pauses."""
    segments = [
        np.zeros(int(round(sr * 0.25)), dtype=np.float32),
        # Phrase 1: "It is a trap" cadence (with consonant burst).
        _synthesize_vowel_burst(sr, 0.22, 134.0, 148.0, (360, 420), (2100, 1850), (2750, 2650), 0.72),
        _synthesize_sibilant(sr, 0.075, seed=11, amp=0.18),
        _synthesize_vowel_burst(sr, 0.30, 145.0, 162.0, (680, 560), (1320, 1520), (2550, 2600), 0.85),
        _synthesize_sibilant(sr, 0.060, seed=12, amp=0.20),
        _synthesize_vowel_burst(sr, 0.36, 158.0, 132.0, (740, 610), (1180, 1350), (2480, 2550), 0.88),
        # Clear silence pause to test noise gating and zero sub-harmonic buzz.
        np.zeros(int(round(sr * 0.42)), dtype=np.float32),
        # Phrase 2: Multi-formant declarative phrase.
        _synthesize_vowel_burst(sr, 0.34, 128.0, 150.0, (460, 690), (1750, 1220), (2580, 2480), 0.82),
        _synthesize_sibilant(sr, 0.070, seed=13, amp=0.17),
        _synthesize_vowel_burst(sr, 0.38, 146.0, 136.0, (540, 350), (960, 2150), (2450, 2800), 0.84),
        _synthesize_vowel_burst(sr, 0.28, 138.0, 118.0, (410, 520), (1050, 920), (2400, 2320), 0.78),
        # Second silence pause.
        np.zeros(int(round(sr * 0.35)), dtype=np.float32),
        # Phrase 3: Short closing command.
        _synthesize_sibilant(sr, 0.055, seed=14, amp=0.18),
        _synthesize_vowel_burst(sr, 0.26, 142.0, 126.0, (580, 700), (1400, 1150), (2520, 2440), 0.80),
        _synthesize_vowel_burst(sr, 0.32, 124.0, 106.0, (480, 360), (1200, 940), (2460, 2360), 0.76),
        np.zeros(int(round(sr * 0.25)), dtype=np.float32),
    ]
    signal = np.concatenate(segments).astype(np.float32)
    return normalize_and_limit(signal, sr, target_rms_dbfs=-18.5, ceiling_dbfs=-2.0)


def _format_stats_line(label: str, path: str, stats: SignalStats) -> str:
    return (
        f"[{label}] {path}\n"
        f"  duration={stats.duration_s:.3f}s sr={stats.sample_rate}Hz "
        f"samples={stats.num_samples} rms={stats.rms_dbfs:.2f}dBFS ({stats.rms_linear:.4f}) "
        f"peak={stats.peak_dbfs:.2f}dBFS ({stats.peak_linear:.4f}) "
        f"crest={stats.crest_db:.2f}dB clipped={stats.clipped_samples} "
        f"non_finite={stats.non_finite_samples}"
    )


def _run_demo(out_dir: str | None, sr: int) -> int:
    target_dir = out_dir if out_dir else tempfile.mkdtemp(prefix="rebel_voice_demo_")
    os.makedirs(target_dir, exist_ok=True)
    print(f"Generating synthetic demo speech in: {target_dir}")

    dry = synthesize_demo_speech(sr=sr)
    dry_path = os.path.join(target_dir, "demo_input.wav")
    write_wav(dry_path, dry, sr)
    print(_format_stats_line("input", dry_path, compute_stats(dry, sr)))

    # Also check mid-pause silence on Ackbar throat-mod stage directly.
    dry_pause_check = apply_mon_calamari_throat_mod(dry, sr)
    p0 = int(round(sr * 1.38))
    p1 = int(round(sr * 1.62))
    pause_rms = float(np.sqrt(np.mean(np.square(dry_pause_check[p0:p1].astype(np.float64)))))
    print(f"[check] Ackbar throat-mod silence-pause RMS={lin_to_db(pause_rms):.2f}dBFS ({pause_rms:.6f})")

    had_error = False
    for preset in PRESETS:
        processed = apply_preset(dry, sr, preset)
        out_path = os.path.join(target_dir, f"demo_{preset}.wav")
        write_wav(out_path, processed, sr)
        readback, read_sr = read_wav(out_path)
        stats = compute_stats(readback, read_sr)
        print(_format_stats_line(preset, out_path, stats))
        if (
            stats.num_samples == 0
            or stats.non_finite_samples > 0
            or stats.clipped_samples > 0
            or stats.rms_dbfs < -40.0
            or stats.peak_linear > 0.98
        ):
            print(f"ERROR: Validation failed for preset '{preset}'!", file=sys.stderr)
            had_error = True

    return 1 if had_error else 0


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Godot Squadrons v0.9.0 pure-NumPy Rebel Alliance voice DSP filter."
    )
    parser.add_argument("--input", type=str, help="Path to input WAV (8/16/24/32-bit PCM or 32/64-bit float).")
    parser.add_argument("--output", type=str, help="Path to output 16-bit mono PCM WAV.")
    parser.add_argument("--preset", type=str, choices=PRESETS, help="Voice DSP preset to apply.")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Synthesize realistic speech-like test signal and run all presets.",
    )
    parser.add_argument(
        "--out-dir",
        type=str,
        default=None,
        help="Output directory for --demo WAV files (defaults to a temp directory).",
    )
    parser.add_argument(
        "--sample-rate",
        type=int,
        default=44100,
        help="Sample rate for --demo synthesis (default: 44100).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.demo:
        if args.sample_rate < 16000 or args.sample_rate > 192000:
            print("ERROR: --sample-rate must be between 16000 and 192000 Hz.", file=sys.stderr)
            return 2
        return _run_demo(args.out_dir, args.sample_rate)

    if not args.input or not args.output or not args.preset:
        parser.error("Either pass --demo, or provide all of --input, --output, and --preset.")

    audio, sr = read_wav(args.input)
    if audio.size == 0:
        print("ERROR: Input WAV contains zero audio frames.", file=sys.stderr)
        return 1

    in_stats = compute_stats(audio, sr)
    print(_format_stats_line("input", args.input, in_stats))

    processed = apply_preset(audio, sr, args.preset)
    write_wav(args.output, processed, sr)

    out_stats = compute_stats(processed, sr)
    print(_format_stats_line(args.preset, args.output, out_stats))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
