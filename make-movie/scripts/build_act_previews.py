#!/usr/bin/env python3
"""Assemble normalized per-act preview MP4 files from a make-movie edit_order.md.

Handles:
- Mixed clip widths/heights across workflows (e.g., 1056x608 and 1088x608)
- Exact trim windows parsed from notes (`trim In: X.Xs -> Out: Y.Ys` / `trim Out: Y.Ys`)
- Constant `FL2VA speed-fit` via setpts + chained atempo so kfB lands on the cut
- Silent-clip fallback via anullsrc (48 kHz stereo) so concat never fails
- Micro audio fades (30ms in / 40ms out) to eliminate hard-cut clicks/pops
"""

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import tempfile


def slugify_act(label: str) -> str:
    """Convert a section heading label (e.g. 'ACT I', 'PROLOGUE') to a filename slug."""
    roman_map = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6", "vii": "7", "viii": "8"}
    low = label.strip().lower()
    m = re.match(r"^act\s+([ivx]+|\d+)$", low)
    if m:
        num = m.group(1)
        return f"act{roman_map.get(num, num)}"
    slug = re.sub(r"[^a-z0-9]+", "_", low).strip("_")
    return slug or "section"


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


def parse_edit_order(edit_order_path: str, clips_dir: str):
    """Parse ordered shot rows grouped by ### section headers from edit_order.md."""
    acts = collections.OrderedDict()
    current_act = None
    row_re = re.compile(
        r"^\|\s*(\d{1,4})\s*\|\s*`(S\d{1,4})`[^|]*\|[^|]*\|\s*`([\d.]+)s`\s*\|\s*"
        r"\[([^\]]+\.mp4)\]\(([^)]+)\)[^|]*\|[^|]*\|\s*`([^`]+)`\s*\|[^|]*\|[^|]*\|\s*(.*)\|\s*$"
    )
    head_re = re.compile(r"^###\s+([^—–\-:(]+)")

    with open(edit_order_path, "r", encoding="utf-8") as f:
        for line in f:
            m_h = head_re.match(line)
            if m_h:
                current_act = m_h.group(1).strip()
                continue
            if not current_act:
                continue
            m_r = row_re.match(line)
            if not m_r:
                continue
            idx, shot, slot_s, fname, href, mode, notes = m_r.groups()
            slot = float(slot_s)
            in_t, out_t = 0.0, slot
            m_trim = re.search(r"trim\s+`?In:\s*([\d.]+)s\s*(?:→|->)\s*Out:\s*([\d.]+)s`?", notes, re.I)
            m_out = re.search(r"trim\s+`?Out:\s*([\d.]+)s`?", notes, re.I)
            if m_trim:
                in_t, out_t = float(m_trim.group(1)), float(m_trim.group(2))
            elif m_out:
                out_t = float(m_out.group(1))
            speed_fit = bool(re.search(r"FL2VA\s+speed-fit", notes, re.I))
            acts.setdefault(current_act, []).append({
                "idx": int(idx),
                "shot": shot,
                "slot": slot,
                "in": in_t,
                "out": out_t,
                "file": fname,
                "path": resolve_clip_path(edit_order_path, clips_dir, fname, href),
                "mode": mode,
                "speed_fit": speed_fit,
            })
    return acts


def probe_info(path: str):
    """Return (duration_s, has_audio, width, height) for a media file."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type,width,height",
        "-of", "json", path,
    ]
    data = json.loads(subprocess.check_output(cmd, text=True))
    dur = float(data["format"]["duration"])
    streams = data.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    return dur, has_audio, int(v.get("width", 0)), int(v.get("height", 0))


def build_atempo_chain(ratio: float) -> str:
    """Build chained atempo filters (each stage strictly within [0.5, 2.0])."""
    parts = []
    rem = ratio
    while rem > 2.0:
        parts.append("atempo=2.0")
        rem /= 2.0
    while rem < 0.5:
        parts.append("atempo=0.5")
        rem /= 0.5
    parts.append(f"atempo={rem:.6f}")
    return ",".join(parts)


def choose_target_size(acts, explicit_w, explicit_h):
    """Auto-select the largest common even width x height when not explicitly set."""
    if explicit_w and explicit_h:
        return explicit_w, explicit_h
    sizes = collections.Counter()
    for shots in acts.values():
        for s in shots:
            if os.path.exists(s["path"]):
                _, _, w, h = probe_info(s["path"])
                if w > 0 and h > 0:
                    sizes[(w, h)] += 1
    if not sizes:
        return 1088, 608
    # Prefer the largest pixel area among observed dimensions so nothing is downscaled.
    best_w, best_h = max(sizes.keys(), key=lambda wh: (wh[0] * wh[1], sizes[wh]))
    return explicit_w or best_w, explicit_h or best_h


def render_segment(shot: dict, seg_path: str, width: int, height: int, fps: int):
    """Render one normalized segment matching target resolution, fps, audio rate, and duration."""
    src_dur, has_audio, _, _ = probe_info(shot["path"])
    slot = shot["slot"]
    scale_expr = f"scale={width}:{height}:flags=lanczos,fps={fps},setsar=1"

    if shot["speed_fit"] and abs(src_dur - slot) > 0.02 and slot > 0:
        dur = slot
        ratio = src_dur / slot
        vf = f"setpts=PTS/{ratio:.6f},{scale_expr}"
        fade_out_st = max(0.0, round(dur - 0.04, 3))
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", shot["path"]]
        if has_audio:
            af = (
                f"{build_atempo_chain(ratio)},aresample=48000,apad,atrim=0:{dur:.3f},"
                f"afade=t=in:st=0:d=0.03,afade=t=out:st={fade_out_st:.3f}:d=0.04"
            )
            cmd += ["-vf", vf, "-af", af, "-t", f"{dur:.3f}"]
        else:
            cmd += [
                "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
                "-map", "0:v", "-map", "1:a", "-vf", vf, "-t", f"{dur:.3f}",
            ]
    else:
        dur = round(shot["out"] - shot["in"], 3)
        if dur <= 0:
            dur = slot
        fade_out_st = max(0.0, round(dur - 0.04, 3))
        cmd = ["ffmpeg", "-y", "-v", "error", "-ss", f"{shot['in']:.3f}", "-t", f"{dur:.3f}", "-i", shot["path"]]
        if has_audio:
            af = (
                f"aresample=48000,apad,atrim=0:{dur:.3f},"
                f"afade=t=in:st=0:d=0.03,afade=t=out:st={fade_out_st:.3f}:d=0.04"
            )
            cmd += ["-vf", scale_expr, "-af", af, "-t", f"{dur:.3f}"]
        else:
            cmd += [
                "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=r=48000:cl=stereo",
                "-map", "0:v", "-map", "1:a", "-vf", scale_expr, "-t", f"{dur:.3f}",
            ]

    cmd += [
        "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        seg_path,
    ]
    subprocess.check_call(cmd)


def main():
    parser = argparse.ArgumentParser(description="Build normalized per-act preview MP4s from edit_order.md")
    parser.add_argument("--edit-order", default="edit_order.md", help="Path to edit_order.md")
    parser.add_argument("--clips-dir", help="Directory containing source MP4s (default: <edit-order dir>/clips_draft)")
    parser.add_argument("--out-dir", help="Output directory for *_preview.mp4 (default: <edit-order dir>)")
    parser.add_argument("--scratch-dir", help="Directory for temporary normalized segments")
    parser.add_argument("--acts", nargs="*", help="Subset of act slugs to build (e.g. prologue act1 act2)")
    parser.add_argument("--width", type=int, help="Target width (default: largest detected)")
    parser.add_argument("--height", type=int, help="Target height (default: largest detected)")
    parser.add_argument("--fps", type=int, default=24, help="Target frame rate (default: 24)")
    parser.add_argument("--dry-run", action="store_true", help="Parse and verify files without encoding")
    parser.add_argument("--concat-full", action="store_true", help="Concatenate all act previews into one full MP4")
    parser.add_argument("--full-name", default="full_episode_preview.mp4", help="Output filename for --concat-full")
    args = parser.parse_args()

    edit_order = os.path.abspath(args.edit_order)
    if not os.path.exists(edit_order):
        sys.exit(f"edit_order.md not found: {edit_order}")
    base_dir = os.path.dirname(edit_order)
    clips_dir = os.path.abspath(args.clips_dir or os.path.join(base_dir, "clips_draft"))
    out_dir = os.path.abspath(args.out_dir or base_dir)
    scratch_dir = os.path.abspath(args.scratch_dir or os.path.join(tempfile.gettempdir(), "make_movie_act_previews"))

    acts = parse_edit_order(edit_order, clips_dir)
    if not acts:
        sys.exit(f"No shot sections/rows parsed from {edit_order}")

    missing = []
    total_shots = 0
    for act_name, shots in acts.items():
        slug = slugify_act(act_name)
        out_name = f"{slug}_preview.mp4"
        dur = sum(x["slot"] for x in shots)
        sf = [x["shot"] for x in shots if x["speed_fit"]]
        total_shots += len(shots)
        for x in shots:
            if not os.path.exists(x["path"]):
                missing.append(x["path"])
        print(
            f"{act_name:10s} -> {out_name:22s} | {len(shots):2d} shots "
            f"({shots[0]['shot']}–{shots[-1]['shot']}) | target {dur:6.1f}s "
            f"({int(dur // 60):02d}:{dur % 60:04.1f}) | speed-fit: {sf}"
        )

    width, height = choose_target_size(acts, args.width, args.height)
    print(f"TOTAL: {total_shots} shots | missing files: {len(missing)} | target: {width}x{height} @ {args.fps} fps")
    if missing:
        for m in missing:
            print("MISSING:", m)
        sys.exit(1)
    if args.dry_run:
        return

    wanted = {a.lower() for a in args.acts} if args.acts else None
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(scratch_dir, exist_ok=True)

    for act_name, shots in acts.items():
        slug = slugify_act(act_name)
        if wanted is not None and slug not in wanted:
            continue
        out_name = f"{slug}_preview.mp4"
        seg_dir = os.path.join(scratch_dir, slug)
        os.makedirs(seg_dir, exist_ok=True)
        concat_path = os.path.join(scratch_dir, f"{slug}_concat.txt")
        lines = []
        print(f"\n=== Building {out_name} ({len(shots)} shots) ===", flush=True)
        for i, s in enumerate(shots, 1):
            seg_path = os.path.join(seg_dir, f"{s['idx']:04d}_{s['shot']}.mp4")
            render_segment(s, seg_path, width, height, args.fps)
            escaped = seg_path.replace("\\", "/").replace("'", "'\\''")
            lines.append(f"file '{escaped}'")
            if i % 10 == 0 or i == len(shots):
                print(f"  [{i}/{len(shots)}] {s['shot']} done", flush=True)
        with open(concat_path, "w", encoding="utf-8") as cf:
            cf.write("\n".join(lines) + "\n")
        out_path = os.path.join(out_dir, out_name)
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", concat_path,
            "-c", "copy", "-movflags", "+faststart", out_path,
        ])
        size_mb = os.path.getsize(out_path) / (1024 * 1024)
        dur, has_a, out_w, out_h = probe_info(out_path)
        print(
            f"WROTE {out_path} | {dur:.2f}s ({int(dur // 60):02d}:{dur % 60:04.1f}) | "
            f"{out_w}x{out_h} | {size_mb:.1f} MB | audio={has_a}",
            flush=True,
        )

    if args.concat_full:
        act_files = [os.path.join(out_dir, f"{slugify_act(name)}_preview.mp4") for name in acts.keys()]
        missing_acts = [p for p in act_files if not os.path.exists(p)]
        if missing_acts:
            sys.exit(f"Cannot --concat-full; missing act preview(s): {missing_acts}")
        full_concat = os.path.join(scratch_dir, "full_concat.txt")
        with open(full_concat, "w", encoding="utf-8") as cf:
            for p in act_files:
                escaped = p.replace("\\", "/").replace("'", "'\\''")
                cf.write(f"file '{escaped}'\n")
        full_out = os.path.join(out_dir, args.full_name)
        subprocess.check_call([
            "ffmpeg", "-y", "-v", "error",
            "-f", "concat", "-safe", "0", "-i", full_concat,
            "-c", "copy", "-movflags", "+faststart", full_out,
        ])
        size_mb = os.path.getsize(full_out) / (1024 * 1024)
        dur, has_a, out_w, out_h = probe_info(full_out)
        print(
            f"WROTE {full_out} | {dur:.2f}s ({int(dur // 60):02d}:{dur % 60:04.1f}) | "
            f"{out_w}x{out_h} | {size_mb:.1f} MB | audio={has_a}",
            flush=True,
        )


if __name__ == "__main__":
    main()
