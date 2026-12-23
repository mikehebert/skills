#!/usr/bin/env python3
"""
analyze_audio.py — Stdlib-only audio timing, BPM, energy-transition, and chunk-slicing helper
for audio-driven `make-movie` multi-clip productions (music videos, trailers, narration, voiceovers).

Requirements: Python 3.10+ and `ffmpeg` / `ffprobe` on PATH. No third-party packages required.

Usage:
  python analyze_audio.py <audio_file> [--slice-dir <out_dir>] [--chunk-seconds 30] [--step 2.0] [--json]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path


def run_cmd(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, check=True)


def probe_audio(audio_path: Path) -> dict:
    proc = run_cmd([
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration,bit_rate,format_name:stream=codec_name,sample_rate,channels",
        "-select_streams", "a:0",
        "-of", "json",
        str(audio_path),
    ])
    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    stream = (data.get("streams") or [{}])[0]
    return {
        "path": str(audio_path),
        "duration_s": round(float(fmt.get("duration", 0.0)), 3),
        "format": fmt.get("format_name", "unknown"),
        "codec": stream.get("codec_name", "unknown"),
        "sample_rate": int(stream.get("sample_rate", 0) or 0),
        "channels": int(stream.get("channels", 0) or 0),
        "bit_rate": int(fmt.get("bit_rate", 0) or 0),
    }


def decode_mono_pcm(audio_path: Path, target_sr: int = 16000) -> tuple[list[int], int]:
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        tmp_path = tmp.name
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-i", str(audio_path),
                "-ac", "1", "-ar", str(target_sr),
                "-sample_fmt", "s16",
                tmp_path,
            ],
            check=True,
            capture_output=True,
        )
        with wave.open(tmp_path, "rb") as wf:
            n_frames = wf.getnframes()
            sr = wf.getframerate()
            raw = wf.readframes(n_frames)
        samples = list(struct.unpack(f"<{n_frames}h", raw))
        return samples, sr
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def rms_db(chunk: list[int]) -> float:
    if not chunk:
        return -96.0
    acc = 0.0
    for s in chunk:
        acc += s * s
    rms = math.sqrt(acc / len(chunk)) / 32768.0
    if rms <= 1e-6:
        return -96.0
    return round(20.0 * math.log10(rms), 2)


def compute_energy_profile(samples: list[int], sr: int, step_s: float) -> list[dict]:
    win = max(1, int(round(sr * step_s)))
    profile = []
    idx = 0
    while idx < len(samples):
        seg = samples[idx : idx + win]
        t0 = round(idx / sr, 2)
        t1 = round(min(len(samples), idx + win) / sr, 2)
        profile.append({"start_s": t0, "end_s": t1, "rms_db": rms_db(seg)})
        idx += win
    return profile


def detect_transitions(profile: list[dict], top_k: int = 12) -> list[dict]:
    changes = []
    for i in range(1, len(profile)):
        delta = round(profile[i]["rms_db"] - profile[i - 1]["rms_db"], 2)
        if abs(delta) >= 2.5:
            changes.append({
                "time_s": profile[i]["start_s"],
                "delta_db": delta,
                "direction": "RISE" if delta > 0 else "DROP",
                "from_db": profile[i - 1]["rms_db"],
                "to_db": profile[i]["rms_db"],
            })
    changes.sort(key=lambda x: abs(x["delta_db"]), reverse=True)
    top = sorted(changes[:top_k], key=lambda x: x["time_s"])
    return top


def estimate_bpm(samples: list[int], sr: int, min_bpm: float = 70.0, max_bpm: float = 170.0) -> dict:
    """Estimate tempo via half-wave-rectified onset-envelope autocorrelation."""
    hop = max(1, int(sr * 0.01))  # 10 ms frames -> 100 Hz envelope
    env_rate = sr / hop
    energies = []
    for i in range(0, len(samples) - hop, hop):
        seg = samples[i : i + hop]
        s2 = sum(x * x for x in seg) / hop
        energies.append(math.sqrt(s2))

    if len(energies) < int(env_rate * 8):
        return {"bpm": None, "confidence": 0.0, "note": "Audio too short for reliable BPM estimate"}

    # Positive energy flux (onset strength)
    flux = [max(0.0, energies[i] - energies[i - 1]) for i in range(1, len(energies))]
    mean_f = sum(flux) / len(flux)
    flux = [x - mean_f for x in flux]

    lag_min = max(1, int(round(env_rate * 60.0 / max_bpm)))
    lag_max = min(len(flux) // 3, int(round(env_rate * 60.0 / min_bpm)))
    if lag_max <= lag_min:
        return {"bpm": None, "confidence": 0.0, "note": "Insufficient frames for BPM lag range"}

    # Cap length for fast pure-Python autocorrelation (middle 90 seconds if track is long)
    max_len = int(env_rate * 90)
    if len(flux) > max_len:
        start = (len(flux) - max_len) // 2
        f_win = flux[start : start + max_len]
    else:
        f_win = flux

    n = len(f_win)
    zero_lag = sum(x * x for x in f_win) or 1e-9
    scores: list[tuple[int, float]] = []
    for lag in range(lag_min, lag_max + 1):
        # Sum correlation at lag + harmonic reinforcement (2*lag) to avoid half/double-time errors
        c1 = sum(f_win[i] * f_win[i + lag] for i in range(n - lag)) / zero_lag
        c2 = 0.0
        if 2 * lag < n:
            c2 = sum(f_win[i] * f_win[i + 2 * lag] for i in range(n - 2 * lag)) / zero_lag
        scores.append((lag, c1 + 0.5 * c2))

    best_lag, best_score = max(scores, key=lambda pair: pair[1])
    raw_bpm = 60.0 * env_rate / best_lag
    # Snap lightly if within 0.6 BPM of an integer tempo
    snapped = round(raw_bpm) if abs(raw_bpm - round(raw_bpm)) <= 0.6 else round(raw_bpm, 1)
    bar_4_4_s = round(4.0 * 60.0 / snapped, 3)
    return {
        "bpm": snapped,
        "raw_bpm": round(raw_bpm, 2),
        "confidence": round(best_score, 3),
        "bar_1_s": bar_4_4_s,
        "bar_2_s": round(bar_4_4_s * 2, 3),
        "bar_4_s": round(bar_4_4_s * 4, 3),
    }


def slice_audio(audio_path: Path, out_dir: Path, chunk_s: int, duration_s: float) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    t = 0
    total = int(math.ceil(duration_s))
    while t < total:
        t_end = min(total, t + chunk_s)
        out_file = out_dir / f"chunk_{t:03d}_{t_end:03d}.mp3"
        subprocess.run(
            [
                "ffmpeg", "-y", "-v", "error",
                "-ss", str(t), "-t", str(chunk_s),
                "-i", str(audio_path),
                "-c:a", "libmp3lame", "-b:a", "128k",
                str(out_file),
            ],
            check=True,
            capture_output=True,
        )
        written.append(str(out_file))
        t += chunk_s
    return written


def fmt_tc(seconds: float) -> str:
    m = int(seconds // 60)
    s = seconds - m * 60
    return f"{m}:{s:05.2f}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze audio duration, BPM, energy shifts, and slice chunks.")
    parser.add_argument("audio", help="Path to input audio file (mp3, wav, m4a, flac, etc.)")
    parser.add_argument("--slice-dir", default="", help="Optional directory to write MP3 listening chunks")
    parser.add_argument("--chunk-seconds", type=int, default=30, help="Chunk duration in seconds (default: 30)")
    parser.add_argument("--step", type=float, default=2.0, help="Energy profile window in seconds (default: 2.0)")
    parser.add_argument("--json", action="store_true", help="Output structured JSON instead of human-readable report")
    args = parser.parse_args()

    audio_path = Path(args.audio).resolve()
    if not audio_path.is_file():
        print(f"Error: audio file not found: {audio_path}", file=sys.stderr)
        return 1

    meta = probe_audio(audio_path)
    samples, sr = decode_mono_pcm(audio_path, target_sr=16000)
    profile = compute_energy_profile(samples, sr, args.step)
    transitions = detect_transitions(profile)
    tempo = estimate_bpm(samples, sr)

    chunks: list[str] = []
    if args.slice_dir:
        chunks = slice_audio(audio_path, Path(args.slice_dir).resolve(), args.chunk_seconds, meta["duration_s"])

    result = {
        "metadata": meta,
        "tempo": tempo,
        "transitions": transitions,
        "energy_profile": profile,
        "chunks": chunks,
    }

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"=== Audio Analysis: {audio_path.name} ===")
    print(f"Duration   : {fmt_tc(meta['duration_s'])} ({meta['duration_s']:.2f}s)")
    print(f"Stream     : {meta['codec']}, {meta['sample_rate']} Hz, {meta['channels']} ch")
    if tempo.get("bpm"):
        conf_note = "strong beat" if tempo["confidence"] >= 0.25 else "weak/non-rhythmic (verify by ear)"
        print(
            f"Est. Tempo : {tempo['bpm']} BPM (raw {tempo['raw_bpm']}, confidence {tempo['confidence']} — {conf_note})"
        )
        print(
            f"4/4 Grid   : 1 bar = {tempo['bar_1_s']}s | 2 bars = {tempo['bar_2_s']}s | 4 bars = {tempo['bar_4_s']}s"
        )
    else:
        print(f"Est. Tempo : N/A ({tempo.get('note', '')})")

    print("\n--- Major Energy Shifts (Drops & Rises) ---")
    if not transitions:
        print("  (none >= 2.5 dB)")
    for tr in transitions:
        print(
            f"  {fmt_tc(tr['time_s'])} ({tr['time_s']:6.2f}s) | {tr['direction']:4s} {tr['delta_db']:+6.2f} dB "
            f"({tr['from_db']:.1f} -> {tr['to_db']:.1f} dB)"
        )

    print(f"\n--- RMS Energy Profile ({args.step:.1f}s windows) ---")
    for row in profile:
        bar_len = max(0, min(32, int((row["rms_db"] + 48.0) * 0.75)))
        bar = "#" * bar_len
        print(f"  {fmt_tc(row['start_s'])} - {fmt_tc(row['end_s'])} | {row['rms_db']:6.1f} dB | {bar}")

    if chunks:
        print(f"\n--- Sliced Listening Chunks ({len(chunks)}) ---")
        for c in chunks:
            print(f"  {c}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
