#!/usr/bin/env python3
"""Automated local video consistency QA for the make-movie skill.

Runs inside ComfyUI's Python venv (which has torch, torchvision, lpips, transformers,
insightface, open_clip/clip, cv2, accelerate, bitsandbytes) to audit video clips
BEFORE handing them over for human review.

Checks performed:
  Within each clip:
    1. RAFT optical-flow warping error & luminance flicker (shimmer, morphing, strobe)
    2. Unintended mid-clip hard-cut detection (sudden frame-to-frame LPIPS spike)
    3. Intra-clip subject/style stability (DINOv2 cosine similarity across sampled frames)
    4. Intra-clip face identity stability (InsightFace buffalo_l ArcFace cosine similarity)
    5. Optional keyframe endpoint lock (Sxx_kf/kfA -> frame 0; Sxx_kfB -> final frame)
  Between consecutive clips (multi-clip mode):
    6. Cross-clip face identity consistency (ArcFace mean embedding similarity)
    7. Cross-clip style & palette continuity (CLIP similarity + LAB color shift)
    8. Cut-boundary check (flags accidental jump-cuts on editorial cuts, or seam breaks
       on --continuous takes) + optional side-by-side boundary contact sheet export
  Optional deep semantic audit (--run-vlm flagged|all):
    9. Local Qwen3-VL-8B-Instruct-FP8 multi-frame & cut-pair continuity critique
"""

import argparse
import gc
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import torch
import torch.nn.functional as F
from PIL import Image


DEFAULT_COMFY_ROOT = Path(os.environ.get("COMFYUI_ROOT", Path.home() / "ComfyUI-Installs" / "ComfyUI (1)" / "ComfyUI"))
DEFAULT_INSIGHTFACE_ROOT = DEFAULT_COMFY_ROOT / "models" / "insightface"
DEFAULT_VLM_DIR = DEFAULT_COMFY_ROOT / "models" / "LLM" / "Qwen" / "Qwen3-VL-4B-Instruct"

# Calibrated thresholds for 24 fps AI video (MiniMax H3 / Pika H3 Flex)
THRESHOLDS = {
    "warp_err_warn": 0.065,          # Mean RAFT flow-warped L1 error (0..1 scale)
    "warp_err_fail": 0.110,
    "luma_flicker_warn": 0.025,      # Mean 2nd-order frame luminance delta
    "luma_flicker_fail": 0.050,
    "mid_cut_lpips_warn": 0.52,      # Single-step LPIPS jump inside a clip (unintended hard cut)
    "mid_cut_lpips_fail": 0.65,
    "dino_intra_warn": 0.62,         # Min DINOv2 similarity vs frame 0
    "dino_intra_fail": 0.45,
    "face_intra_warn": 0.48,         # Min ArcFace cosine sim vs clip's first detected face
    "face_intra_fail": 0.35,
    "face_anchor_warn": 0.42,        # Mean ArcFace cosine sim vs best matching anchor face
    "face_anchor_fail": 0.30,
    "kf_start_dino_warn": 0.65,      # Frame 0 vs Sxx_kf / Sxx_kfA
    "kf_end_dino_warn": 0.65,        # Last frame vs Sxx_kfB (FL2VA landing check)
    "cross_face_warn": 0.45,         # Adjacent clip face embedding similarity
    "cross_clip_style_warn": 0.62,   # Adjacent clip CLIP visual style similarity
    "cross_luma_jump_warn": 38.0,    # LAB L* mean jump (0..255 OpenCV scale)
    "jump_cut_lpips_warn": 0.22,     # Editorial cut too similar -> reads as jump-cut
    "jump_cut_dino_warn": 0.90,
    "cont_seam_lpips_warn": 0.32,    # Continuous-take seam too different -> visible splice
}


def pick_device(requested: str, min_free_gb: float = 2.0) -> torch.device:
    if requested == "cpu":
        return torch.device("cpu")
    if torch.cuda.is_available():
        try:
            free_b, _ = torch.cuda.mem_get_info()
            free_gb = free_b / (1024 ** 3)
            if requested == "auto" and free_gb < min_free_gb:
                print(
                    f"[QA] Only {free_gb:.1f} GB CUDA VRAM free (< {min_free_gb:.1f} GB needed); "
                    "falling back to CPU to avoid contending with active GPU renders.",
                    flush=True,
                )
                return torch.device("cpu")
        except Exception:
            pass
        return torch.device("cuda")
    return torch.device("cpu")


def resolve_clip_path(edit_order_path: Path, clips_dir: Optional[Path], fname: str, href: str) -> Path:
    """Resolve clip path from markdown link href (file:// or relative), direct clips_dir, or recursive act/scene search."""
    if href:
        if href.startswith("file:///"):
            cand = Path(href[8:].replace("%20", " "))
            if cand.exists():
                return cand
        elif not re.match(r"^[a-z]+://", href, re.I):
            cand = (edit_order_path.parent / href.replace("%20", " ")).resolve()
            if cand.exists():
                return cand
    base_clips = clips_dir or (edit_order_path.parent / "clips_draft")
    direct = base_clips / fname
    if direct.exists() or not base_clips.exists():
        return direct
    for match in base_clips.rglob(fname):
        if match.is_file():
            return match
    return direct


def parse_edit_order(edit_order_path: Path, clips_dir: Optional[Path]) -> List[Dict[str, Any]]:
    row_re = re.compile(
        r"^\|\s*(\d{1,4})\s*\|\s*`(S\d{1,4})`([^|]*)\|[^|]*\|\s*`([\d.]+)s`\s*\|\s*"
        r"\[([^\]]+\.mp4)\]\(([^)]+)\)[^|]*\|[^|]*\|\s*`([^`]+)`\s*\|[^|]*\|[^|]*\|\s*(.*)\|\s*$"
    )
    rows = []
    with open(edit_order_path, "r", encoding="utf-8") as f:
        for line in f:
            m = row_re.match(line)
            if not m:
                continue
            idx, shot, title, slot_s, fname, href, mode, notes = m.groups()
            rows.append({
                "idx": int(idx),
                "shot": shot.upper(),
                "title": title.strip(" —-"),
                "mode": mode.strip(),
                "path": resolve_clip_path(edit_order_path, clips_dir, fname, href),
                "notes": notes.strip(),
            })
    return rows


def infer_shot_id(path: Path) -> str:
    m = re.search(r"\b(S\d{1,4})\b", path.stem, re.I)
    return m.group(1).upper() if m else path.stem


def read_video_frames(path: Path, max_frames: int = 40) -> Tuple[List[np.ndarray], float, int]:
    """Read uniformly sampled RGB uint8 frames, plus exact first and last frames."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {path}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    all_frames = []
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        all_frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    cap.release()

    n = len(all_frames)
    if n == 0:
        raise RuntimeError(f"Video has 0 decodable frames: {path}")
    if total <= 0:
        total = n

    if n <= max_frames:
        return all_frames, fps, n

    idxs = np.linspace(0, n - 1, max_frames, dtype=int)
    idxs = sorted(set(int(i) for i in idxs))
    if idxs[0] != 0:
        idxs[0] = 0
    if idxs[-1] != n - 1:
        idxs[-1] = n - 1
    return [all_frames[i] for i in idxs], fps, n


class ModelSuite:
    """Lazy-loaded local vision & metric models."""

    def __init__(self, device: torch.device, insightface_root: Path, enable_face: bool = True):
        self.device = device
        self.insightface_root = insightface_root
        self.enable_face = enable_face
        self._raft = None
        self._lpips = None
        self._dino_proc = None
        self._dino_model = None
        self._clip_proc = None
        self._clip_model = None
        self._face_app = None
        self._face_unavailable = False

    def raft(self):
        if self._raft is None:
            from torchvision.models.optical_flow import raft_small, Raft_Small_Weights
            self._raft = raft_small(weights=Raft_Small_Weights.DEFAULT).to(self.device).eval()
        return self._raft

    def lpips_model(self):
        if self._lpips is None:
            import lpips
            self._lpips = lpips.LPIPS(net="alex", verbose=False).to(self.device).eval()
        return self._lpips

    def dino(self):
        if self._dino_model is None:
            from transformers import AutoImageProcessor, AutoModel
            model_id = "facebook/dinov2-base"
            try:
                self._dino_proc = AutoImageProcessor.from_pretrained(model_id, local_files_only=True)
                self._dino_model = AutoModel.from_pretrained(model_id, local_files_only=True).to(self.device).eval()
            except Exception:
                self._dino_proc = AutoImageProcessor.from_pretrained(model_id)
                self._dino_model = AutoModel.from_pretrained(model_id).to(self.device).eval()
        return self._dino_proc, self._dino_model

    def clip_model(self):
        if self._clip_model is None:
            from transformers import CLIPModel, CLIPProcessor
            model_id = "openai/clip-vit-base-patch16"
            try:
                self._clip_proc = CLIPProcessor.from_pretrained(model_id, local_files_only=True)
                self._clip_model = CLIPModel.from_pretrained(model_id, local_files_only=True).to(self.device).eval()
            except Exception:
                self._clip_proc = CLIPProcessor.from_pretrained(model_id)
                self._clip_model = CLIPModel.from_pretrained(model_id).to(self.device).eval()
        return self._clip_proc, self._clip_model

    def face_app(self):
        if not self.enable_face or self._face_unavailable:
            return None
        if self._face_app is None:
            try:
                from insightface.app import FaceAnalysis
                app = FaceAnalysis(
                    name="buffalo_l",
                    root=str(self.insightface_root),
                    providers=["CPUExecutionProvider"],
                )
                app.prepare(ctx_id=-1, det_size=(640, 640))
                self._face_app = app
            except Exception as exc:
                print(f"[WARN] InsightFace unavailable ({exc}); skipping face checks.", file=sys.stderr)
                self._face_unavailable = True
                return None
        return self._face_app

    def unload_all(self):
        for attr in ("_raft", "_lpips", "_dino_model", "_clip_model"):
            m = getattr(self, attr, None)
            if m is not None:
                try:
                    m.to("cpu")
                except Exception:
                    pass
                setattr(self, attr, None)
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


def compute_raft_warp_error(frames: List[np.ndarray], suite: ModelSuite, max_pairs: int = 24) -> Tuple[float, float, float, float, float]:
    """Return (mean_warp_error, max_warp_error, flow_vx_mean, flow_vy_mean, flow_mag_mean) using RAFT-Small optical flow."""
    if len(frames) < 2:
        return 0.0, 0.0, 0.0, 0.0, 0.0
    raft = suite.raft()
    device = suite.device

    # Subsample consecutive pairs if many frames
    step = max(1, (len(frames) - 1) // max_pairs)
    pair_idxs = list(range(0, len(frames) - 1, step))

    # Resize to RAFT-friendly multiples of 8 (approx 384px wide for fast accurate flow)
    h0, w0 = frames[0].shape[:2]
    scale = min(1.0, 384.0 / max(w0, h0))
    tw = max(128, int(round(w0 * scale / 8.0)) * 8)
    th = max(128, int(round(h0 * scale / 8.0)) * 8)

    # Precompute base grid
    yy, xx = torch.meshgrid(
        torch.arange(th, device=device, dtype=torch.float32),
        torch.arange(tw, device=device, dtype=torch.float32),
        indexing="ij",
    )

    errs = []
    vxs, vys, mags = [], [], []
    with torch.no_grad():
        for i in pair_idxs:
            f1 = cv2.resize(frames[i], (tw, th), interpolation=cv2.INTER_AREA)
            f2 = cv2.resize(frames[i + 1], (tw, th), interpolation=cv2.INTER_AREA)
            t1 = torch.from_numpy(f1).permute(2, 0, 1).unsqueeze(0).float().to(device) / 255.0
            t2 = torch.from_numpy(f2).permute(2, 0, 1).unsqueeze(0).float().to(device) / 255.0
            # RAFT expects [-1, 1]
            flow = raft(t1 * 2.0 - 1.0, t2 * 2.0 - 1.0)[-1]  # [1, 2, H, W]
            fx, fy = flow[0, 0], flow[0, 1]
            vxs.append(float(fx.mean().item()))
            vys.append(float(fy.mean().item()))
            mags.append(float(torch.sqrt(fx * fx + fy * fy).mean().item()))
            gx = 2.0 * ((xx + fx) / max(tw - 1, 1)) - 1.0
            gy = 2.0 * ((yy + fy) / max(th - 1, 1)) - 1.0
            grid = torch.stack((gx, gy), dim=-1).unsqueeze(0)
            valid = (gx >= -1.0) & (gx <= 1.0) & (gy >= -1.0) & (gy <= 1.0)
            warped_t2 = F.grid_sample(t2, grid, mode="bilinear", padding_mode="border", align_corners=True)
            diff = (t1 - warped_t2).abs().mean(dim=1)[0]
            if valid.any():
                errs.append(float(diff[valid].mean().item()))
            else:
                errs.append(float(diff.mean().item()))

    return (
        float(np.mean(errs)),
        float(np.max(errs)),
        float(np.mean(vxs)),
        float(np.mean(vys)),
        float(np.mean(mags)),
    )


def compute_lpips_pair(img1: np.ndarray, img2: np.ndarray, suite: ModelSuite) -> float:
    model = suite.lpips_model()
    device = suite.device
    a = cv2.resize(img1, (256, 256), interpolation=cv2.INTER_AREA)
    b = cv2.resize(img2, (256, 256), interpolation=cv2.INTER_AREA)
    ta = torch.from_numpy(a).permute(2, 0, 1).unsqueeze(0).float().to(device) / 127.5 - 1.0
    tb = torch.from_numpy(b).permute(2, 0, 1).unsqueeze(0).float().to(device) / 127.5 - 1.0
    with torch.no_grad():
        return float(model(ta, tb).item())


def compute_dino_embeddings(images: List[np.ndarray], suite: ModelSuite) -> np.ndarray:
    proc, model = suite.dino()
    pils = [Image.fromarray(img) for img in images]
    embs = []
    with torch.no_grad():
        for i in range(0, len(pils), 8):
            batch = proc(images=pils[i:i + 8], return_tensors="pt").to(suite.device)
            out = model(**batch).last_hidden_state[:, 0, :]  # CLS token
            out = F.normalize(out, p=2, dim=-1)
            embs.append(out.cpu().numpy())
    return np.concatenate(embs, axis=0)


def compute_clip_embeddings(images: List[np.ndarray], suite: ModelSuite) -> np.ndarray:
    proc, model = suite.clip_model()
    pils = [Image.fromarray(img) for img in images]
    embs = []
    with torch.no_grad():
        for i in range(0, len(pils), 8):
            batch = proc(images=pils[i:i + 8], return_tensors="pt").to(suite.device)
            feat = model.get_image_features(**batch)
            if not isinstance(feat, torch.Tensor):
                feat = feat.pooler_output
            feat = F.normalize(feat, p=2, dim=-1)
            embs.append(feat.cpu().numpy())
    return np.concatenate(embs, axis=0)


def extract_primary_face_embedding(img_rgb: np.ndarray, suite: ModelSuite) -> Optional[np.ndarray]:
    app = suite.face_app()
    if app is None:
        return None
    bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
    faces = app.get(bgr)
    if not faces:
        return None
    # Pick largest detected face by bbox area
    best = max(faces, key=lambda f: max(0.0, (f.bbox[2] - f.bbox[0]) * (f.bbox[3] - f.bbox[1])))
    emb = best.normed_embedding
    if emb is None:
        return None
    return np.asarray(emb, dtype=np.float32)


def extract_all_face_embeddings(img_rgb: np.ndarray, suite: ModelSuite) -> List[np.ndarray]:
    app = suite.face_app()
    if app is None:
        return []
    bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
    faces = app.get(bgr)
    out = []
    for f in faces:
        if f.normed_embedding is not None:
            out.append(np.asarray(f.normed_embedding, dtype=np.float32))
    return out


def compute_luma_and_lab(frames: List[np.ndarray]) -> Tuple[float, np.ndarray]:
    """Return (luma_flicker, mean_lab_vector [L, a, b] across frames)."""
    lumas = []
    labs = []
    for f in frames:
        lab = cv2.cvtColor(f, cv2.COLOR_RGB2LAB).astype(np.float32)
        lumas.append(float(lab[:, :, 0].mean()) / 255.0)
        labs.append(lab.reshape(-1, 3).mean(axis=0))
    lumas_arr = np.array(lumas, dtype=np.float32)
    if len(lumas_arr) >= 3:
        second_diff = np.abs(lumas_arr[2:] - 2.0 * lumas_arr[1:-1] + lumas_arr[:-2])
        flicker = float(second_diff.mean())
    elif len(lumas_arr) == 2:
        flicker = float(abs(lumas_arr[1] - lumas_arr[0]))
    else:
        flicker = 0.0
    return flicker, np.mean(labs, axis=0)


def load_rgb_image(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.uint8)


def find_shot_keyframes(keyframes_dir: Optional[Path], shot_id: str) -> Tuple[Optional[Path], Optional[Path]]:
    if not keyframes_dir or not keyframes_dir.exists():
        return None, None
    exts = (".jpg", ".jpeg", ".png", ".webp")
    kf_start, kf_end = None, None
    for p in sorted(keyframes_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in exts:
            continue
        stem = p.stem.upper()
        if re.match(rf"^{re.escape(shot_id)}(_KFA|_KF)?$", stem):
            if kf_start is None or stem.endswith("_KFA"):
                kf_start = p
        elif re.match(rf"^{re.escape(shot_id)}_KFB$", stem):
            kf_end = p
    return kf_start, kf_end


def save_boundary_strip(img_a: np.ndarray, img_b: np.ndarray, label_a: str, label_b: str, out_path: Path):
    h = 360
    def resize_h(im):
        w = max(1, int(round(im.shape[1] * (h / im.shape[0]))))
        return cv2.resize(im, (w, h), interpolation=cv2.INTER_AREA)
    ra, rb = resize_h(img_a), resize_h(img_b)
    gap = np.full((h, 8, 3), 24, dtype=np.uint8)
    strip = np.concatenate([ra, gap, rb], axis=1)
    bgr = cv2.cvtColor(strip, cv2.COLOR_RGB2BGR)
    cv2.putText(bgr, label_a, (12, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
    cv2.putText(bgr, label_b, (ra.shape[1] + 20, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (255, 255, 255), 2, cv2.LINE_AA)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), bgr)


def _format_rubric_suffix(rubric_checks: Optional[List[str]]) -> str:
    if not rubric_checks:
        return ""
    lines = "\n".join(f"  - {c}" for c in rubric_checks)
    return f"\nAdditionally check these project-specific invariants:\n{lines}\n"


def _ollama_encode_pil(im: Image.Image, max_side: Optional[int] = None) -> str:
    import base64
    import io
    work = im
    if max_side and max(im.size) > max_side:
        scale = max_side / float(max(im.size))
        work = im.resize((max(1, int(round(im.width * scale))), max(1, int(round(im.height * scale)))), Image.LANCZOS)
    buf = io.BytesIO()
    work.save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def _tile_frames_grid(pil_images: List[Image.Image], cols: int = 3, cell_w: int = 448) -> Image.Image:
    """Composite multiple frames into one numbered grid image to minimize Ollama vision tokens."""
    from PIL import ImageDraw
    if not pil_images:
        return Image.new("RGB", (cell_w, cell_w))
    cell_h = max(1, int(round(cell_w * pil_images[0].height / max(1, pil_images[0].width))))
    rows = int(math.ceil(len(pil_images) / float(cols)))
    bar = 22
    canvas = Image.new("RGB", (cols * cell_w + (cols - 1) * 4, rows * (cell_h + bar) + (rows - 1) * 4), (18, 18, 20))
    draw = ImageDraw.Draw(canvas)
    for idx, im in enumerate(pil_images):
        r, c = divmod(idx, cols)
        x0 = c * (cell_w + 4)
        y0 = r * (cell_h + bar + 4)
        resized = im.resize((cell_w, cell_h), Image.LANCZOS)
        canvas.paste(resized, (x0, y0 + bar))
        draw.text((x0 + 6, y0 + 4), f"Frame {idx + 1}", fill=(240, 240, 240))
    return canvas


def run_ollama_vlm_audit(
    model_name: str,
    ollama_url: str,
    clip_tasks: List[Dict[str, Any]],
    cut_tasks: List[Dict[str, Any]],
    rubric_checks: Optional[List[str]] = None,
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Run local Ollama VLM (default qwen3-vl:8b) using single-grid sheets to audit clips and cuts."""
    import requests
    if not clip_tasks and not cut_tasks:
        return {}, {}
    url = ollama_url.rstrip("/")
    rubric_txt = _format_rubric_suffix(rubric_checks)

    def ask(grid_img: Image.Image, prompt_text: str) -> str:
        payload = {
            "model": model_name,
            "stream": False,
            "think": False,
            "messages": [{
                "role": "user",
                "content": prompt_text,
                "images": [_ollama_encode_pil(grid_img, max_side=1344)],
            }],
            "options": {"temperature": 0.1, "num_predict": 2048, "num_ctx": 8192},
        }
        r = requests.post(f"{url}/api/chat", json=payload, timeout=240)
        r.raise_for_status()
        msg = r.json().get("message", {})
        return (msg.get("content") or msg.get("thinking") or "").strip()

    clip_notes: Dict[str, str] = {}
    for task in clip_tasks:
        frames = task["frames"]
        idxs = np.linspace(0, len(frames) - 1, min(6, len(frames)), dtype=int)
        pils = [Image.fromarray(frames[i]) for i in idxs]
        grid = _tile_frames_grid(pils, cols=3, cell_w=448)
        prompt = (
            "You are a strict film-post continuity QC supervisor auditing a 3x2 grid of 6 sequential frames (Frame 1..Frame 6) from ONE AI-generated video clip. "
            "Check for: (1) character face/wardrobe/body morphing or extra limbs, (2) unintended mid-clip hard cut or backdrop swap, "
            "(3) prop teleportation/disappearance, (4) severe flicker/lighting jumps."
            f"{rubric_txt} "
            "Start with exactly 'VERDICT: PASS', 'VERDICT: WARN', or 'VERDICT: FAIL', followed by 2-4 concise bullet points citing Frame 1..6."
        )
        print(f"  [Ollama VLM:{model_name}] Auditing clip {task['shot']} (3x2 grid of {len(pils)} frames)...", flush=True)
        clip_notes[task["shot"]] = ask(grid, prompt)

    cut_notes: Dict[str, str] = {}
    for task in cut_tasks:
        img_a, img_b = task["img_a"], task["img_b"]
        grid = _tile_frames_grid([Image.fromarray(img_a), Image.fromarray(img_b)], cols=2, cell_w=512)
        prompt = (
            "You are a strict film continuity supervisor comparing Frame 1 (last frame of Shot A, left) and Frame 2 (first frame of Shot B, right). "
            "Check for: (1) character identity/wardrobe/prop continuity, (2) color/lighting/palette mismatch, "
            "(3) accidental jump-cut (if camera framing is nearly identical with minor shifts instead of a clean contrasting cut). "
            "Start with 'VERDICT: PASS', 'VERDICT: WARN', or 'VERDICT: FAIL', followed by 2-3 concise bullet points."
        )
        print(f"  [Ollama VLM:{model_name}] Auditing cut {task['pair']}...", flush=True)
        cut_notes[task["pair"]] = ask(grid, prompt)

    return clip_notes, cut_notes


def run_local_vlm_audit(
    vlm_dir: Path,
    clip_tasks: List[Dict[str, Any]],
    cut_tasks: List[Dict[str, Any]],
    device: torch.device,
    rubric_checks: Optional[List[str]] = None,
) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Run local Qwen3-VL-8B-Instruct-FP8 to audit flagged clips and cut boundaries."""
    if not clip_tasks and not cut_tasks:
        return {}, {}
    if not vlm_dir.exists():
        print(f"[WARN] VLM model dir not found ({vlm_dir}); skipping VLM audit.", file=sys.stderr)
        return {}, {}

    print(f"[VLM] Loading local Qwen3-VL from {vlm_dir} ...", flush=True)
    try:
        from transformers import AutoModelForImageTextToText as AutoVLM
    except ImportError:
        from transformers import AutoModelForVision2Seq as AutoVLM
    from transformers import AutoProcessor

    processor = AutoProcessor.from_pretrained(str(vlm_dir))
    load_dtype = torch.bfloat16 if device.type == "cuda" else torch.float32
    model = AutoVLM.from_pretrained(
        str(vlm_dir),
        dtype=load_dtype,
        attn_implementation="sdpa",
    ).to(device).eval()

    def ask_vlm(pil_images: List[Image.Image], prompt_text: str) -> str:
        content = [{"type": "image", "image": im} for im in pil_images]
        content.append({"type": "text", "text": prompt_text})
        messages = [{"role": "user", "content": content}]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = processor(text=[text], images=pil_images, padding=True, return_tensors="pt").to(device)
        with torch.no_grad():
            out_ids = model.generate(**inputs, max_new_tokens=220, do_sample=False)
        trimmed = out_ids[:, inputs.input_ids.shape[1]:]
        return processor.batch_decode(trimmed, skip_special_tokens=True)[0].strip()

    rubric_txt = _format_rubric_suffix(rubric_checks)
    clip_notes: Dict[str, str] = {}
    for task in clip_tasks:
        frames = task["frames"]
        idxs = np.linspace(0, len(frames) - 1, min(6, len(frames)), dtype=int)
        pils = [Image.fromarray(frames[i]).resize((448, int(round(448 * frames[i].shape[0] / frames[i].shape[1])))) for i in idxs]
        prompt = (
            "You are a strict film-post continuity QC supervisor auditing sequential frames from ONE AI-generated video clip. "
            "Check for: (1) character face/wardrobe/body morphing or extra limbs, (2) unintended mid-clip hard cut or backdrop swap, "
            "(3) prop teleportation/disappearance, (4) severe flicker/lighting jumps."
            f"{rubric_txt} "
            "Start with exactly 'VERDICT: PASS', 'VERDICT: WARN', or 'VERDICT: FAIL', followed by 2-4 concise bullet points citing frame numbers (1-indexed)."
        )
        print(f"  [VLM] Auditing clip {task['shot']} ({len(pils)} frames)...", flush=True)
        clip_notes[task["shot"]] = ask_vlm(pils, prompt)

    cut_notes: Dict[str, str] = {}
    for task in cut_tasks:
        img_a, img_b = task["img_a"], task["img_b"]
        pils = [
            Image.fromarray(img_a).resize((448, int(round(448 * img_a.shape[0] / img_a.shape[1])))),
            Image.fromarray(img_b).resize((448, int(round(448 * img_b.shape[0] / img_b.shape[1])))),
        ]
        prompt = (
            "You are a strict film continuity supervisor comparing Image 1 (last frame of Shot A) and Image 2 (first frame of Shot B). "
            "Check for: (1) character identity/wardrobe/prop continuity, (2) color/lighting/palette mismatch, "
            "(3) accidental jump-cut (if camera framing is nearly identical with minor shifts instead of a clean contrasting cut). "
            "Start with 'VERDICT: PASS', 'VERDICT: WARN', or 'VERDICT: FAIL', followed by 2-3 concise bullet points."
        )
        print(f"  [VLM] Auditing cut {task['pair']}...", flush=True)
        cut_notes[task["pair"]] = ask_vlm(pils, prompt)

    del model, processor
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    return clip_notes, cut_notes


def evaluate_clip(
    clip_info: Dict[str, Any],
    suite: ModelSuite,
    anchor_faces: List[Tuple[str, np.ndarray]],
    keyframes_dir: Optional[Path],
    max_frames: int,
) -> Tuple[Dict[str, Any], List[np.ndarray], Optional[np.ndarray], np.ndarray, np.ndarray]:
    path = clip_info["path"]
    shot = clip_info["shot"]
    frames, fps, total_frames = read_video_frames(path, max_frames=max_frames)

    # 1. RAFT optical-flow warping error + directional flow + luminance flicker
    warp_mean, warp_max, flow_vx, flow_vy, flow_mag = compute_raft_warp_error(frames, suite)
    luma_flicker, mean_lab = compute_luma_and_lab(frames)

    # 2. Frame-to-frame LPIPS to detect unintended mid-clip hard cuts
    step_lpips = []
    for i in range(len(frames) - 1):
        step_lpips.append(compute_lpips_pair(frames[i], frames[i + 1], suite))
    max_step_lpips = float(max(step_lpips)) if step_lpips else 0.0
    max_step_idx = int(np.argmax(step_lpips)) if step_lpips else -1

    # 3. Sample 8 evenly spaced frames for DINOv2, CLIP, and InsightFace
    s_idxs = sorted(set(int(i) for i in np.linspace(0, len(frames) - 1, min(8, len(frames)), dtype=int)))
    s_frames = [frames[i] for i in s_idxs]
    dino_embs = compute_dino_embeddings(s_frames, suite)
    clip_embs = compute_clip_embeddings(s_frames, suite)

    dino_vs_first = [float(np.dot(dino_embs[0], dino_embs[j])) for j in range(1, len(dino_embs))]
    dino_intra_mean = float(np.mean(dino_vs_first)) if dino_vs_first else 1.0
    dino_intra_min = float(np.min(dino_vs_first)) if dino_vs_first else 1.0

    # 4. Face identity embeddings (InsightFace)
    face_embs = []
    for fr in s_frames:
        fe = extract_primary_face_embedding(fr, suite)
        if fe is not None:
            face_embs.append(fe)

    face_intra_min = None
    face_intra_mean = None
    face_anchor_best = None
    face_anchor_name = None
    mean_face_emb = None
    if face_embs:
        mean_face_emb = np.mean(face_embs, axis=0)
        mean_face_emb /= max(float(np.linalg.norm(mean_face_emb)), 1e-8)
        if len(face_embs) >= 2:
            sims = [float(np.dot(face_embs[0], fe)) for fe in face_embs[1:]]
            face_intra_min = float(min(sims))
            face_intra_mean = float(np.mean(sims))
        else:
            face_intra_min = 1.0
            face_intra_mean = 1.0
        if anchor_faces:
            best_sim, best_name = -1.0, None
            for aname, aemb in anchor_faces:
                sim = float(np.dot(mean_face_emb, aemb))
                if sim > best_sim:
                    best_sim, best_name = sim, aname
            face_anchor_best = best_sim
            face_anchor_name = best_name

    # 5. Optional keyframe start/end lock checks
    kf_start_path, kf_end_path = find_shot_keyframes(keyframes_dir, shot)
    kf_start_dino, kf_start_lpips = None, None
    kf_end_dino, kf_end_lpips = None, None
    if kf_start_path:
        kf_img = load_rgb_image(kf_start_path)
        kf_emb = compute_dino_embeddings([kf_img], suite)[0]
        kf_start_dino = float(np.dot(kf_emb, dino_embs[0]))
        kf_start_lpips = compute_lpips_pair(kf_img, frames[0], suite)
    if kf_end_path:
        kf_img = load_rgb_image(kf_end_path)
        kf_emb = compute_dino_embeddings([kf_img], suite)[0]
        kf_end_dino = float(np.dot(kf_emb, dino_embs[-1]))
        kf_end_lpips = compute_lpips_pair(kf_img, frames[-1], suite)

    # Verdict + remediation hints
    issues: List[str] = []
    fixes: List[str] = []
    severity = "PASS"

    def flag(level: str, msg: str, fix: str):
        nonlocal severity
        if level == "FAIL":
            severity = "FAIL"
        elif level == "WARN" and severity != "FAIL":
            severity = "WARN"
        issues.append(f"[{level}] {msg}")
        if fix not in fixes:
            fixes.append(fix)

    if warp_mean >= THRESHOLDS["warp_err_fail"]:
        flag("FAIL", f"High RAFT warping error ({warp_mean:.4f}, max {warp_max:.4f}) — severe flicker/morphing",
             "Re-roll seed or check distilled LoRA step count (6-step Flex / 8-step Turbo; disable BlockSparseAttention); for mild flicker run ComfyUI VideoDeflicker.")
    elif warp_mean >= THRESHOLDS["warp_err_warn"]:
        flag("WARN", f"Elevated RAFT warping error ({warp_mean:.4f}, max {warp_max:.4f})",
             "Inspect contact sheet; if mild shimmer, run ComfyUI VideoDeflicker, else re-roll seed.")

    if luma_flicker >= THRESHOLDS["luma_flicker_fail"]:
        flag("FAIL", f"Severe luminance flicker ({luma_flicker:.4f})",
             "Run ComfyUI VideoDeflicker or re-render with stable lighting prompt / 20-step Base H3.")
    elif luma_flicker >= THRESHOLDS["luma_flicker_warn"]:
        flag("WARN", f"Noticeable luminance flicker ({luma_flicker:.4f})",
             "Consider ComfyUI VideoDeflicker pass or color-stabilization in post.")

    if max_step_lpips >= THRESHOLDS["mid_cut_lpips_fail"]:
        flag("FAIL", f"Probable unintended mid-clip hard cut (step LPIPS={max_step_lpips:.3f} at sample {max_step_idx}->{max_step_idx+1})",
             "If Ref2VA used a mismatched REF-LOC-* in <Picture 2>, switch to self-referencing <Picture 1> in both slots and re-render.")
    elif max_step_lpips >= THRESHOLDS["mid_cut_lpips_warn"]:
        flag("WARN", f"Sharp intra-clip jump (step LPIPS={max_step_lpips:.3f} at sample {max_step_idx}->{max_step_idx+1})",
             "Verify whether a cut was scripted; if unintended, remove mismatched location anchor in <Picture 2> and re-render.")

    if dino_intra_min < THRESHOLDS["dino_intra_fail"]:
        flag("FAIL", f"Severe intra-clip subject/scene drift (min DINOv2={dino_intra_min:.3f})",
             "Strengthen invariant-trait cues in prompt, shorten clip <=8.71s, or switch to Ref2VA + MiniMaxH3AddGuide / 20-step Base H3.")
    elif dino_intra_min < THRESHOLDS["dino_intra_warn"]:
        flag("WARN", f"Moderate intra-clip visual drift (min DINOv2={dino_intra_min:.3f})",
             "Inspect mid/late frames on contact sheet (may be normal for fast camera reveals/FL2VA; re-roll if subject morphed).")

    if face_intra_min is not None:
        if face_intra_min < THRESHOLDS["face_intra_fail"]:
            flag("FAIL", f"Face identity melted/drifted mid-clip (min ArcFace={face_intra_min:.3f})",
                 "Re-roll seed or pass protagonist REF-* turnaround sheet in Ref2VA <Picture 2> with explicit facial trait reinforcement.")
        elif face_intra_min < THRESHOLDS["face_intra_warn"]:
            flag("WARN", f"Mild intra-clip face drift (min ArcFace={face_intra_min:.3f})",
                 "Check mid-frame full-res crops against REF-* anchor before approving.")

    if face_anchor_best is not None:
        if face_anchor_best < THRESHOLDS["face_anchor_fail"]:
            flag("FAIL", f"Face deviates from anchor {face_anchor_name} (ArcFace={face_anchor_best:.3f})",
                 "Re-render with Ref2VA locked to the approved protagonist REF-* sheet (or Base 20-step H3).")
        elif face_anchor_best < THRESHOLDS["face_anchor_warn"]:
            flag("WARN", f"Moderate face deviation vs anchor {face_anchor_name} (ArcFace={face_anchor_best:.3f})",
                 "Confirm full-res face crop vs anchor (extreme profile/stylized angles can lower ArcFace scores).")

    if kf_start_dino is not None and kf_start_dino < THRESHOLDS["kf_start_dino_warn"]:
        flag("WARN", f"Opening frame diverges from keyframe {kf_start_path.name} (DINOv2={kf_start_dino:.3f}, LPIPS={kf_start_lpips:.3f})",
             "Verify workflow LoadImage slot wasn't cached (strip widgets_values_named) and <Picture 1> is aligned to 0.00s.")
    if kf_end_dino is not None and kf_end_dino < THRESHOLDS["kf_end_dino_warn"]:
        flag("WARN", f"Final frame missed FL2VA end keyframe {kf_end_path.name} (DINOv2={kf_end_dino:.3f}, LPIPS={kf_end_lpips:.3f})",
             "Verify exact 17k+5 S.SS duration timestamp in FL2VA prompt Line 1 and re-render.")

    mean_clip_emb = np.mean(clip_embs, axis=0)
    mean_clip_emb /= max(float(np.linalg.norm(mean_clip_emb)), 1e-8)

    result = {
        "shot": shot,
        "file": path.name,
        "path": str(path),
        "mode": clip_info.get("mode", ""),
        "fps": round(fps, 3),
        "total_frames": total_frames,
        "duration_s": round(total_frames / max(fps, 1.0), 2),
        "status": severity,
        "metrics": {
            "raft_warp_mean": round(warp_mean, 4),
            "raft_warp_max": round(warp_max, 4),
            "flow_vx_mean": round(flow_vx, 3),
            "flow_vy_mean": round(flow_vy, 3),
            "flow_mag_mean": round(flow_mag, 3),
            "lab_mean": [round(float(x), 2) for x in mean_lab],
            "luma_flicker": round(luma_flicker, 4),
            "max_step_lpips": round(max_step_lpips, 3),
            "dino_intra_mean": round(dino_intra_mean, 3),
            "dino_intra_min": round(dino_intra_min, 3),
            "faces_detected_samples": f"{len(face_embs)}/{len(s_frames)}",
            "face_intra_min": round(face_intra_min, 3) if face_intra_min is not None else None,
            "face_intra_mean": round(face_intra_mean, 3) if face_intra_mean is not None else None,
            "face_anchor_best": round(face_anchor_best, 3) if face_anchor_best is not None else None,
            "face_anchor_name": face_anchor_name,
            "kf_start_dino": round(kf_start_dino, 3) if kf_start_dino is not None else None,
            "kf_start_lpips": round(kf_start_lpips, 3) if kf_start_lpips is not None else None,
            "kf_end_dino": round(kf_end_dino, 3) if kf_end_dino is not None else None,
            "kf_end_lpips": round(kf_end_lpips, 3) if kf_end_lpips is not None else None,
        },
        "issues": issues,
        "recommended_fixes": fixes,
    }
    return result, frames, mean_face_emb, mean_clip_emb, mean_lab


def write_markdown_report(report: Dict[str, Any], md_path: Path):
    lines = ["# Video Consistency QA Report\n"]
    s = report["summary"]
    lines.append(
        f"- **Clips audited:** {s['total_clips']} (`PASS`: {s['pass']}, `WARN`: {s['warn']}, `FAIL`: {s['fail']})\n"
        f"- **Cut boundaries audited:** {s['total_cuts']} (`PASS`: {s['cuts_pass']}, `WARN`: {s['cuts_warn']})\n"
    )
    lines.append("## Per-Clip Within-Clip Metrics\n")
    lines.append("| Shot | Status | RAFT Warp | Flicker | Max Step LPIPS | Min DINOv2 | Face Intra | Face vs Anchor | Keyframe Lock |")
    lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for c in report["clips"]:
        m = c["metrics"]
        fi = f"{m['face_intra_min']:.2f}" if m["face_intra_min"] is not None else "n/a"
        fa = f"{m['face_anchor_best']:.2f}" if m["face_anchor_best"] is not None else "n/a"
        kf_parts = []
        if m["kf_start_dino"] is not None:
            kf_parts.append(f"A:{m['kf_start_dino']:.2f}")
        if m["kf_end_dino"] is not None:
            kf_parts.append(f"B:{m['kf_end_dino']:.2f}")
        kf_str = " / ".join(kf_parts) if kf_parts else "n/a"
        lines.append(
            f"| `{c['shot']}` | **{c['status']}** | {m['raft_warp_mean']:.4f} | {m['luma_flicker']:.4f} | "
            f"{m['max_step_lpips']:.3f} | {m['dino_intra_min']:.3f} | {fi} | {fa} | {kf_str} |"
        )

    flagged = [c for c in report["clips"] if c["issues"] or c.get("vlm_audit")]
    if flagged:
        lines.append("\n## Flagged Clips & Recommended Corrections\n")
        for c in flagged:
            lines.append(f"### `{c['shot']}` — {c['file']} (`{c['status']}`)")
            for iss in c["issues"]:
                lines.append(f"- {iss}")
            for fix in c["recommended_fixes"]:
                lines.append(f"- **Fix:** {fix}")
            if c.get("vlm_audit"):
                lines.append(f"\n**Local Qwen3-VL Audit:**\n\n{c['vlm_audit']}\n")

    if report["cuts"]:
        lines.append("\n## Between-Clip Continuity & Cut Boundaries\n")
        lines.append("| Cut Pair | Status | Boundary LPIPS | Boundary DINOv2 | CLIP Style Sim | Cross Face Sim | Luma Δ |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: |")
        for k in report["cuts"]:
            cf = f"{k['cross_face_sim']:.2f}" if k["cross_face_sim"] is not None else "n/a"
            lines.append(
                f"| `{k['pair']}` | **{k['status']}** | {k['boundary_lpips']:.3f} | {k['boundary_dino']:.3f} | "
                f"{k['cross_clip_style']:.3f} | {cf} | {k['luma_jump']:.1f} |"
            )
        for k in report["cuts"]:
            if k["issues"] or k.get("vlm_audit"):
                lines.append(f"\n### Cut `{k['pair']}` (`{k['status']}`)")
                for iss in k["issues"]:
                    lines.append(f"- {iss}")
                for fix in k["recommended_fixes"]:
                    lines.append(f"- **Fix:** {fix}")
                if k.get("vlm_audit"):
                    lines.append(f"\n**Local Qwen3-VL Cut Audit:**\n\n{k['vlm_audit']}\n")

    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Local video consistency QA for make-movie")
    parser.add_argument("--clips", nargs="*", help="One or more video file paths to audit in order")
    parser.add_argument("--clips-dir", help="Directory of ordered .mp4 clips to audit")
    parser.add_argument("--edit-order", help="Path to edit_order.md (reads ordered shot list)")
    parser.add_argument("--anchors-dir", help="Directory of REF-* anchor images for face identity checks")
    parser.add_argument("--keyframes-dir", help="Directory of Sxx_kf / kfA / kfB keyframes for endpoint checks")
    parser.add_argument("--continuous", action="store_true", help="Treat consecutive clips as continuous unbroken takes rather than editorial cuts")
    parser.add_argument("--no-face", action="store_true", help="Skip InsightFace checks (useful for non-human/abstract/stylized projects)")
    parser.add_argument("--max-frames", type=int, default=36, help="Max sampled frames per clip (default: 36)")
    parser.add_argument("--run-vlm", choices=["off", "flagged", "all"], default="off", help="Run local VLM semantic audit")
    parser.add_argument("--vlm-backend", choices=["auto", "ollama", "transformers"], default="auto", help="VLM backend (auto prefers Ollama if running)")
    parser.add_argument("--ollama-model", default="qwen3-vl:8b", help="Ollama vision model tag")
    parser.add_argument("--ollama-url", default=os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434"), help="Ollama server URL")
    parser.add_argument("--rubric", help="Optional JSON rubric file with project-specific vlm_checks")
    parser.add_argument("--rubric-key", help="Section key inside --rubric JSON")
    parser.add_argument("--vlm-model-dir", default=str(DEFAULT_VLM_DIR), help="Path to local Qwen3-VL model folder")
    parser.add_argument("--insightface-root", default=str(DEFAULT_INSIGHTFACE_ROOT), help="InsightFace models root directory")
    parser.add_argument("--cut-boundary-dir", help="Optional directory to save side-by-side Last(N)|First(N+1) PNGs")
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--json-out", help="Write full JSON report")
    parser.add_argument("--md-out", help="Write Markdown QA summary report")
    args = parser.parse_args()

    # Build ordered clip list
    clip_infos: List[Dict[str, Any]] = []
    if args.edit_order:
        eo = Path(args.edit_order).resolve()
        cdir = Path(args.clips_dir).resolve() if args.clips_dir else None
        clip_infos = parse_edit_order(eo, cdir)
    elif args.clips:
        for i, p in enumerate(args.clips, 1):
            pp = Path(p).resolve()
            clip_infos.append({"idx": i, "shot": infer_shot_id(pp), "path": pp, "mode": ""})
    elif args.clips_dir:
        cdir = Path(args.clips_dir).resolve()
        mp4s = sorted(cdir.rglob("*.mp4"), key=lambda p: (p.name.lower(), str(p).lower()))
        for i, pp in enumerate(mp4s, 1):
            clip_infos.append({"idx": i, "shot": infer_shot_id(pp), "path": pp, "mode": ""})
    else:
        sys.exit("Provide --clips, --clips-dir, or --edit-order")

    clip_infos = [c for c in clip_infos if c["path"].exists()]
    if not clip_infos:
        sys.exit("No existing video files found to audit.")

    device = pick_device(args.device)
    print(f"[QA] Auditing {len(clip_infos)} clip(s) on {device} ...")

    suite = ModelSuite(device=device, insightface_root=Path(args.insightface_root), enable_face=not args.no_face)

    # Load anchor face embeddings if provided
    anchor_faces: List[Tuple[str, np.ndarray]] = []
    if args.anchors_dir and not args.no_face:
        adir = Path(args.anchors_dir)
        if adir.exists():
            for p in sorted(adir.iterdir()):
                if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                    embs = extract_all_face_embeddings(load_rgb_image(p), suite)
                    for k, e in enumerate(embs):
                        anchor_faces.append((f"{p.name}#{k+1}", e))
            print(f"[QA] Indexed {len(anchor_faces)} reference face(s) from {adir}")

    keyframes_dir = Path(args.keyframes_dir).resolve() if args.keyframes_dir else None
    boundary_dir = Path(args.cut_boundary_dir).resolve() if args.cut_boundary_dir else None

    clip_results = []
    clip_frames_cache: List[List[np.ndarray]] = []
    clip_face_embs: List[Optional[np.ndarray]] = []
    clip_style_embs: List[np.ndarray] = []
    clip_labs: List[np.ndarray] = []

    for ci in clip_infos:
        res, frames, face_emb, style_emb, lab = evaluate_clip(
            ci, suite, anchor_faces, keyframes_dir, max_frames=args.max_frames
        )
        clip_results.append(res)
        clip_frames_cache.append(frames)
        clip_face_embs.append(face_emb)
        clip_style_embs.append(style_emb)
        clip_labs.append(lab)
        m = res["metrics"]
        print(
            f"  {res['shot']:5s} [{res['status']:4s}] warp={m['raft_warp_mean']:.4f} "
            f"flicker={m['luma_flicker']:.4f} stepLPIPS={m['max_step_lpips']:.3f} "
            f"dinoMin={m['dino_intra_min']:.3f} face={m['face_intra_min']}"
        )

    # Between-clip continuity checks
    cut_results = []
    for i in range(len(clip_results) - 1):
        ca, cb = clip_results[i], clip_results[i + 1]
        last_a = clip_frames_cache[i][-1]
        first_b = clip_frames_cache[i + 1][0]
        pair_label = f"{ca['shot']}->{cb['shot']}"

        b_lpips = compute_lpips_pair(last_a, first_b, suite)
        b_embs = compute_dino_embeddings([last_a, first_b], suite)
        b_dino = float(np.dot(b_embs[0], b_embs[1]))
        style_sim = float(np.dot(clip_style_embs[i], clip_style_embs[i + 1]))
        luma_jump = float(abs(clip_labs[i][0] - clip_labs[i + 1][0]))

        cross_face = None
        if clip_face_embs[i] is not None and clip_face_embs[i + 1] is not None:
            cross_face = float(np.dot(clip_face_embs[i], clip_face_embs[i + 1]))

        issues, fixes = [], []
        status = "PASS"

        def cflag(msg: str, fix: str):
            nonlocal status
            status = "WARN"
            issues.append(f"[WARN] {msg}")
            if fix not in fixes:
                fixes.append(fix)

        if args.continuous:
            if b_lpips >= THRESHOLDS["cont_seam_lpips_warn"]:
                cflag(f"Visible continuous-take seam jump (boundary LPIPS={b_lpips:.3f}, DINOv2={b_dino:.3f})",
                      "Chain via Ref2VA + MiniMaxH3AddGuide (22-39f overlap at frame_idx:0) or extract anchor 10-22f before freeze-tail.")
        else:
            if b_lpips < THRESHOLDS["jump_cut_lpips_warn"] and b_dino > THRESHOLDS["jump_cut_dino_warn"]:
                cflag(f"Possible accidental jump-cut (boundary LPIPS={b_lpips:.3f}, DINOv2={b_dino:.3f} — framing too similar)",
                      "Enforce cut contrast: regenerate Shot B's keyframe with a contrasting shot size or angle (Wide<->CU, Reverse, Profile).")

        if style_sim < THRESHOLDS["cross_clip_style_warn"]:
            cflag(f"Style/visual palette divergence across cut (CLIP sim={style_sim:.3f})",
                  "Check [STYLE_TAG] adherence, re-anchor Shot B to master REF-* sheets, or apply unified grade/Adjustment Clip.")

        if luma_jump >= THRESHOLDS["cross_luma_jump_warn"]:
            cflag(f"Large exposure/brightness jump across cut (LAB L* delta={luma_jump:.1f})",
                  "Verify whether scene lighting changed intentionally; if same scene, color-match exposure in post or re-render.")

        if cross_face is not None and cross_face < THRESHOLDS["cross_face_warn"]:
            cflag(f"Face identity shift between adjacent clips (ArcFace={cross_face:.3f})",
                  "Confirm same vs. different character; if same character, re-render weaker clip locked to REF-* turnaround sheet.")

        boundary_img_path = None
        if boundary_dir:
            out_png = boundary_dir / f"cut_{i+1:02d}_{ca['shot']}_{cb['shot']}.png"
            save_boundary_strip(last_a, first_b, f"{ca['shot']} LAST", f"{cb['shot']} FIRST", out_png)
            boundary_img_path = str(out_png)

        cut_results.append({
            "pair": pair_label,
            "status": status,
            "boundary_lpips": round(b_lpips, 3),
            "boundary_dino": round(b_dino, 3),
            "cross_clip_style": round(style_sim, 3),
            "cross_face_sim": round(cross_face, 3) if cross_face is not None else None,
            "luma_jump": round(luma_jump, 1),
            "boundary_strip": boundary_img_path,
            "issues": issues,
            "recommended_fixes": fixes,
        })

    # Optional local VLM semantic audit (unload metric models first to free VRAM!)
    if args.run_vlm != "off":
        rubric_checks: Optional[List[str]] = None
        if args.rubric:
            rdata = json.loads(Path(args.rubric).read_text(encoding="utf-8"))
            section = rdata.get(args.rubric_key, {}) if args.rubric_key else rdata
            if isinstance(section, dict):
                rubric_checks = section.get("vlm_checks") or None
        suite.unload_all()
        vlm_clips = []
        for res, frs in zip(clip_results, clip_frames_cache):
            if args.run_vlm == "all" or res["status"] != "PASS":
                vlm_clips.append({"shot": res["shot"], "frames": frs})
        vlm_cuts = []
        for idx_c, k in enumerate(cut_results):
            if args.run_vlm == "all" or k["status"] != "PASS":
                vlm_cuts.append({
                    "pair": k["pair"],
                    "img_a": clip_frames_cache[idx_c][-1],
                    "img_b": clip_frames_cache[idx_c + 1][0],
                })
        use_ollama = False
        resolved_ollama_model = args.ollama_model
        if args.vlm_backend in ("auto", "ollama"):
            try:
                import requests
                r = requests.get(f"{args.ollama_url.rstrip('/')}/api/tags", timeout=2.0)
                if r.status_code == 200:
                    models = [m.get("name", "") for m in r.json().get("models", [])]
                    if args.ollama_model in models:
                        use_ollama = True
                    else:
                        # Prefer VRAM-resident 8b/4b vision tags in auto mode rather than RAM-spilled 30b models
                        fast_matches = [m for m in models if m.startswith(args.ollama_model.split(":")[0]) and any(t in m for t in ("8b", "4b", "7b"))]
                        any_matches = [m for m in models if m.startswith(args.ollama_model.split(":")[0])]
                        if fast_matches:
                            resolved_ollama_model = fast_matches[0]
                            use_ollama = True
                        elif args.vlm_backend == "ollama" and any_matches:
                            resolved_ollama_model = any_matches[0]
                            use_ollama = True
                        elif args.vlm_backend == "ollama":
                            print(f"[WARN] Ollama model '{args.ollama_model}' not found; available: {models}", file=sys.stderr)
            except Exception:
                if args.vlm_backend == "ollama":
                    print(f"[WARN] Ollama not reachable at {args.ollama_url}; falling back to Transformers.", file=sys.stderr)
        c_notes: Dict[str, str] = {}
        k_notes: Dict[str, str] = {}
        if use_ollama:
            try:
                c_notes, k_notes = run_ollama_vlm_audit(resolved_ollama_model, args.ollama_url, vlm_clips, vlm_cuts, rubric_checks=rubric_checks)
            except Exception as exc:
                print(f"[WARN] Ollama VLM audit failed ({exc}); falling back to local Transformers Qwen3-VL.", file=sys.stderr)
                use_ollama = False
        if not use_ollama:
            vlm_device = pick_device(args.device, min_free_gb=9.5)
            c_notes, k_notes = run_local_vlm_audit(Path(args.vlm_model_dir), vlm_clips, vlm_cuts, vlm_device, rubric_checks=rubric_checks)
        for res in clip_results:
            if res["shot"] in c_notes:
                res["vlm_audit"] = c_notes[res["shot"]]
                if "VERDICT: FAIL" in res["vlm_audit"].upper():
                    res["status"] = "FAIL"
                elif "VERDICT: WARN" in res["vlm_audit"].upper() and res["status"] == "PASS":
                    res["status"] = "WARN"
        for k in cut_results:
            if k["pair"] in k_notes:
                k["vlm_audit"] = k_notes[k["pair"]]
                if "VERDICT: FAIL" in k["vlm_audit"].upper() or "VERDICT: WARN" in k["vlm_audit"].upper():
                    k["status"] = "WARN"

    summary = {
        "total_clips": len(clip_results),
        "pass": sum(1 for c in clip_results if c["status"] == "PASS"),
        "warn": sum(1 for c in clip_results if c["status"] == "WARN"),
        "fail": sum(1 for c in clip_results if c["status"] == "FAIL"),
        "total_cuts": len(cut_results),
        "cuts_pass": sum(1 for k in cut_results if k["status"] == "PASS"),
        "cuts_warn": sum(1 for k in cut_results if k["status"] != "PASS"),
    }
    report = {"summary": summary, "clips": clip_results, "cuts": cut_results}

    print(
        f"\n[QA SUMMARY] Clips: {summary['pass']} PASS / {summary['warn']} WARN / {summary['fail']} FAIL | "
        f"Cuts: {summary['cuts_pass']} PASS / {summary['cuts_warn']} WARN"
    )

    if args.json_out:
        jp = Path(args.json_out)
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(f"Wrote JSON report -> {jp}")

    if args.md_out:
        mp = Path(args.md_out)
        write_markdown_report(report, mp)
        print(f"Wrote Markdown report -> {mp}")

    # Non-zero exit only on FAIL (for CI/automation awareness; print clean summary either way)
    if summary["fail"] > 0:
        sys.exit(2)


if __name__ == "__main__":
    main()
