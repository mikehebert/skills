#!/usr/bin/env python3
"""Scan clips referenced by edit_order.md for dialogue/audio cutoffs using 100 ms RMS windows.

Separates:
- SHORT: source clip duration < trimmed Out point
- TRIM-ONLY: audio still active near Out, but finishes cleanly inside the source clip
- SOURCE-END HOT: audio still active near the end of the source MP4 (may be SFX/impact,
  deliberate interruption, or clipped speech — export tail MP3s to listen)
"""

import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys


def resolve_clip_path(edit_order_path: str, clips_dir: str, fname: str, href: str) -> str:
    """Resolve clip path from markdown link href (file:// or relative), direct clips_dir, or recursive act/scene search."""
    if href:
        if href.startswith("file:///"):
            cand = href[8:].replace("%20", " ")
            if os.path.exists(cand):
                return cand
        elif not re.match(r"^[a-z]+://", href, re.I):
            cand = os.path.abspath(os.path.join(os.path.dirname(edit_order_path), href.replace("%20", " ")))
            if os.path.exists(cand):
                return cand
    direct = os.path.join(clips_dir, fname)
    if os.path.exists(direct) or not os.path.isdir(clips_dir):
        return direct
    for root, _, files in os.walk(clips_dir):
        if fname in files:
            return os.path.join(root, fname)
    return direct


def parse_rows(edit_order_path: str, clips_dir: str, all_shots: bool):
    row_re = re.compile(
        r"^\|\s*(\d{1,4})\s*\|\s*`(S\d{1,4})`([^|]*)\|[^|]*\|\s*`([\d.]+)s`\s*\|\s*"
        r"\[([^\]]+\.mp4)\]\(([^)]+)\)[^|]*\|[^|]*\|\s*`([^`]+)`\s*\|[^|]*\|[^|]*\|\s*(.*)\|\s*$"
    )
    head_re = re.compile(r"^###\s+([^—–\-:(]+)")
    cur_act = ""
    rows = []
    with open(edit_order_path, "r", encoding="utf-8") as f:
        for line in f:
            mh = head_re.match(line)
            if mh:
                cur_act = mh.group(1).strip()
                continue
            mr = row_re.match(line)
            if not mr:
                continue
            idx, shot, title, slot_s, fname, href, mode, notes = mr.groups()
            dlg_active = bool(re.search(r"Dialogue stem active", notes, re.I))
            if not all_shots and not dlg_active:
                continue
            slot = float(slot_s)
            in_t, out_t = 0.0, slot
            mt = re.search(r"trim\s+`?In:\s*([\d.]+)s\s*(?:→|->)\s*Out:\s*([\d.]+)s`?", notes, re.I)
            mo = re.search(r"trim\s+`?Out:\s*([\d.]+)s`?", notes, re.I)
            if mt:
                in_t, out_t = float(mt.group(1)), float(mt.group(2))
            elif mo:
                out_t = float(mo.group(1))
            speed_fit = bool(re.search(r"FL2VA\s+speed-fit", notes, re.I))
            rows.append({
                "idx": int(idx),
                "act": cur_act,
                "shot": shot,
                "title": title.strip(" —-"),
                "slot": slot,
                "in": in_t,
                "out": out_t,
                "file": fname,
                "path": resolve_clip_path(edit_order_path, clips_dir, fname, href),
                "mode": mode,
                "speed_fit": speed_fit,
                "dlg_active": dlg_active,
            })
    return rows


def probe_clip(path: str):
    out = subprocess.check_output([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "json", path,
    ], text=True)
    data = json.loads(out)
    dur = float(data["format"]["duration"])
    has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
    return dur, has_audio


def analyze_rms(path: str, win_ms: int = 100):
    sr = 8000
    win = int(sr * win_ms / 1000)
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", path,
        "-ac", "1", "-ar", str(sr), "-f", "s16le", "-",
    ])
    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    rms = []
    for i in range(0, len(samples) - win + 1, win):
        seg = samples[i:i + win]
        ms = sum(x * x for x in seg) / win
        rms.append(20.0 * math.log10(math.sqrt(ms) / 32768.0) if ms > 0 else -96.0)
    return rms, win_ms / 1000.0


def main():
    parser = argparse.ArgumentParser(description="Audit edit_order.md clips for audio cutoffs")
    parser.add_argument("--edit-order", default="edit_order.md", help="Path to edit_order.md")
    parser.add_argument("--clips-dir", help="Clips directory (default: <edit-order dir>/clips_draft)")
    parser.add_argument("--all-shots", action="store_true", help="Scan non-dialogue clips too")
    parser.add_argument("--tail-pad", type=float, default=0.4, help="Desired clean tail seconds after last speech (default: 0.4)")
    parser.add_argument("--export-tails-dir", help="Export 3.5s tail MP3s for source-end-hot clips to this folder")
    parser.add_argument("--json-out", help="Write full audit report JSON to this path")
    parser.add_argument("--ignore", nargs="*", default=[], help="Shot IDs intentionally trimmed early (e.g. S009)")
    args = parser.parse_args()

    edit_order = os.path.abspath(args.edit_order)
    if not os.path.exists(edit_order):
        sys.exit(f"edit_order.md not found: {edit_order}")
    clips_dir = os.path.abspath(args.clips_dir or os.path.join(os.path.dirname(edit_order), "clips_draft"))
    ignore = {s.upper() for s in args.ignore}

    rows = parse_rows(edit_order, clips_dir, args.all_shots)
    short_clips, trim_only, src_hot = [], [], []
    report = []

    for r in rows:
        if r["shot"].upper() in ignore:
            continue
        if not os.path.exists(r["path"]):
            print(f"MISSING: {r['shot']} -> {r['path']}")
            continue
        src_dur, has_audio = probe_clip(r["path"])
        eff_out = src_dur if r["speed_fit"] else r["out"]
        if not r["speed_fit"] and r["out"] > src_dur + 0.02:
            short_clips.append({**r, "src_dur": round(src_dur, 3)})
        if not has_audio:
            continue
        rms, step_s = analyze_rms(r["path"])
        if not rms:
            continue
        peak = max(rms)
        floor = sorted(rms)[max(0, int(len(rms) * 0.15))]
        thr = max(floor + 10.0, peak - 20.0, -36.0)
        last_i = max((i for i, d in enumerate(rms) if d >= thr), default=0)
        last_s = round((last_i + 1) * step_s, 2)
        desired = round(min(src_dur, last_s + args.tail_pad), 2)
        entry = {
            "shot": r["shot"], "act": r["act"], "mode": r["mode"], "title": r["title"],
            "slot": r["slot"], "out": round(eff_out, 2), "src_dur": round(src_dur, 2),
            "last_act_s": last_s, "desired_out_s": desired,
            "peak_db": round(peak, 1), "thr_db": round(thr, 1),
        }
        report.append(entry)
        if last_s > eff_out - 0.15:
            if last_s >= src_dur - 0.25:
                src_hot.append(entry)
            else:
                trim_only.append(entry)

    print(f"Scanned {len(report)} clips ({'all' if args.all_shots else 'dialogue-active'}; ignored={sorted(ignore)})")
    print(f"SHORT (out > src_dur): {len(short_clips)}")
    for x in short_clips:
        print(f"  {x['shot']} ({x['act']}) out={x['out']:.2f}s > src={x['src_dur']:.2f}s | {x['title']}")

    print(f"\nTRIM-ONLY CUTOFFS (fixable by extending Out inside src_dur): {len(trim_only)}")
    for x in trim_only:
        print(f"  {x['shot']} ({x['act']:8s}) out={x['out']:5.2f}s -> want={x['desired_out_s']:5.2f}s (src={x['src_dur']:5.2f}s, last={x['last_act_s']:5.2f}s) | {x['title']}")

    print(f"\nSOURCE-END HOT (listen to verify SFX/interruption vs clipped speech): {len(src_hot)}")
    for x in src_hot:
        print(f"  {x['shot']} ({x['act']:8s}) out={x['out']:5.2f}s src={x['src_dur']:5.2f}s last={x['last_act_s']:5.2f}s | {x['title']}")

    if args.export_tails_dir and src_hot:
        os.makedirs(args.export_tails_dir, exist_ok=True)
        by_shot = {r["shot"]: r for r in rows}
        for x in src_hot:
            src = by_shot[x["shot"]]["path"]
            st = max(0.0, x["src_dur"] - 3.5)
            out_mp3 = os.path.join(args.export_tails_dir, f"{x['shot']}_tail.mp3")
            subprocess.check_call([
                "ffmpeg", "-y", "-v", "error", "-ss", f"{st:.2f}", "-i", src,
                "-ac", "1", "-ar", "24000", "-b:a", "48k", out_mp3,
            ])
        print(f"\nExported {len(src_hot)} tail MP3s -> {args.export_tails_dir}")

    if args.json_out:
        os.makedirs(os.path.dirname(os.path.abspath(args.json_out)), exist_ok=True)
        with open(args.json_out, "w", encoding="utf-8") as jf:
            json.dump({"short": short_clips, "trim_only": trim_only, "source_end_hot": src_hot, "all": report}, jf, indent=2)
        print(f"Wrote JSON report -> {args.json_out}")


if __name__ == "__main__":
    main()
