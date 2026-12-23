#!/usr/bin/env python3
r"""Verify all local ComfyUI custom nodes, Python packages, and models required by make-movie.

Run with ComfyUI's venv Python:
  & "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
    "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\verify_environment.py"
"""

import argparse
import importlib
import os
import shutil
import sys
from pathlib import Path

DEFAULT_COMFY_ROOT = Path(os.environ.get("COMFYUI_ROOT", Path.home() / "ComfyUI-Installs" / "ComfyUI (1)" / "ComfyUI"))
DEFAULT_SHARED_MODELS = Path(os.environ.get("COMFYUI_SHARED_MODELS", Path.home() / "ComfyUI-Shared" / "models"))

REQUIRED_CUSTOM_NODES = [
    ("ComfyUI-MiniMaxH3Mod", "H3 RefMod / continuum bridge (optional for basic Ref2VA, required for FL2VA+RefMod)"),
    ("ComfyUI-VideoQuality-Metrics", "RAFT optical-flow warping, flicker, motion smoothness, DOVER, FAST-VQA"),
    ("comfyui_faceanalysis", "InsightFace ArcFace facial identity similarity"),
    ("ComfyUI-Image-Evaluation", "DINO & CLIP evaluation nodes"),
    ("similarity-score", "CLIP & LPIPS similarity nodes"),
    ("ComfyUI-QwenVL", "Local Qwen3-VL / Qwen2.5-VL video & multi-image auditing"),
    ("comfyui-videohelpersuite", "VHS video loading, frame subsampling, and combining"),
]

REQUIRED_PYTHON_PACKAGES = [
    "torch",
    "torchvision",
    "transformers",
    "accelerate",
    "bitsandbytes",
    "insightface",
    "onnxruntime",
    "lpips",
    "clip",
    "open_clip",
    "torchmetrics",
    "cv2",
    "imageio_ffmpeg",
    "color_matcher",
]

REQUIRED_MODELS = [
    ("diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors", "Core H3 Ref2VA UNet (INT8)"),
    ("diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors", "Core H3 FL2VA UNet (INT8)"),
    ("loras/pika_h3_flex_ref2va_v1_bf16.safetensors", "Pika H3 Flex 6-step Ref2VA LoRA"),
    ("loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors", "MiniMax H3 8-step FL2VA Turbo LoRA"),
    ("text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors", "MiniMax H3 Qwen3-VL 32B text encoder"),
    ("vae/minimax_h3_video_vae_int8_convrot.safetensors", "MiniMax H3 Video VAE (INT8, 16GB safe)"),
    ("vae/minimax_h3_audio_vae_fp32.safetensors", "MiniMax H3 Audio VAE"),
]

RECOMMENDED_MODELS = [
    ("loras/pika_h3_flex_fl2va_v1_bf16.safetensors", "Pika H3 Flex 6-step FL2VA LoRA"),
    ("vae/minimax_h3_video_vae_fp16.safetensors", "MiniMax H3 Video VAE (FP16 hero)"),
    ("latent_upscale_models/minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors", "MiniMax H3 3D latent upscaler"),
    ("diffusion_models/seedvr2_3b_int8_convrot.safetensors", "SeedVR2 3B Int8 video restoration upscaler"),
    ("vae/seedvr2_ema_vae_fp16.safetensors", "SeedVR2 EMA VAE"),
]

QA_LOCAL_PATHS = [
    ("LLM/Qwen/Qwen3-VL-4B-Instruct/config.json", "Local Qwen3-VL-4B-Instruct VLM (default BF16)"),
    ("insightface/models/buffalo_l", "InsightFace buffalo_l ArcFace weights"),
]


def find_model(rel_path: str, roots: list[Path]) -> Path | None:
    for r in roots:
        cand = r / rel_path
        if cand.exists():
            return cand
    return None


def main():
    parser = argparse.ArgumentParser(description="Verify make-movie local ComfyUI environment")
    parser.add_argument("--comfy-root", default=str(DEFAULT_COMFY_ROOT))
    parser.add_argument("--shared-models", default=str(DEFAULT_SHARED_MODELS))
    args = parser.parse_args()

    comfy_root = Path(args.comfy_root)
    model_roots = [comfy_root / "models", Path(args.shared_models)]
    missing_req = 0

    print("=== 1. System CLI Tools ===")
    for tool in ("ffmpeg", "ffprobe"):
        p = shutil.which(tool)
        status = f"OK ({p})" if p else "MISSING"
        if not p:
            missing_req += 1
        print(f"  {tool:10s}: {status}")

    print("\n=== 2. Python Packages ===")
    for mod in REQUIRED_PYTHON_PACKAGES:
        try:
            m = importlib.import_module(mod)
            ver = getattr(m, "__version__", "loaded")
            print(f"  [OK]   {mod:16s} ({ver})")
        except Exception as e:
            print(f"  [MISS] {mod:16s} ({e})")
            missing_req += 1

    print("\n=== 3. Custom Nodes ===")
    cn_dir = comfy_root / "custom_nodes"
    for name, desc in REQUIRED_CUSTOM_NODES:
        exists = (cn_dir / name).exists()
        tag = "[OK]  " if exists else "[MISS]"
        if not exists:
            missing_req += 1
        print(f"  {tag} {name:30s} — {desc}")

    print("\n=== 4. Core Generation Models (Required) ===")
    for rel, desc in REQUIRED_MODELS:
        found = find_model(rel, model_roots)
        tag = "[OK]  " if found else "[MISS]"
        if not found:
            missing_req += 1
        print(f"  {tag} {rel} ({desc})")

    print("\n=== 5. Hero / Upscale Models (Recommended) ===")
    for rel, desc in RECOMMENDED_MODELS:
        found = find_model(rel, model_roots)
        tag = "[OK]  " if found else "[OPT] "
        print(f"  {tag} {rel} ({desc})")

    print("\n=== 6. Consistency QA Models ===")
    for rel, desc in QA_LOCAL_PATHS:
        found = find_model(rel, model_roots)
        tag = "[OK]  " if found else "[MISS]"
        if not found:
            missing_req += 1
        print(f"  {tag} models/{rel} ({desc})")

    home = Path.home()
    cache_checks = [
        (home / ".cache" / "video_quality_metrics" / "dover" / "DOVER.pth", "DOVER weights"),
        (home / ".cache" / "torch" / "hub" / "checkpoints", "Torch hub (RAFT-Small, Swin-T, R3D-18)"),
        (home / ".cache" / "huggingface" / "hub" / "models--facebook--dinov2-base", "DINOv2-base HF cache"),
        (home / ".cache" / "huggingface" / "hub" / "models--facebook--dino-vits16", "DINO-vits16 HF cache"),
        (home / ".cache" / "huggingface" / "hub" / "models--openai--clip-vit-base-patch16", "CLIP ViT-B/16 HF cache"),
        (home / ".cache" / "clip" / "ViT-B-32.pt", "OpenAI CLIP ViT-B/32"),
    ]
    for p, desc in cache_checks:
        exists = p.exists()
        tag = "[OK]  " if exists else "[MISS]"
        if not exists:
            missing_req += 1
        print(f"  {tag} {p} ({desc})")

    print(f"\n=== RESULT: {'ALL CHECKS PASSED' if missing_req == 0 else f'{missing_req} MISSING ITEM(S)'} ===")
    sys.exit(0 if missing_req == 0 else 1)


if __name__ == "__main__":
    main()
