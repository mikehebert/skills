# Make-Movie Requirements, Models & From-Scratch Reinstall Guide

Complete inventory of the ComfyUI core environment, custom nodes, Python packages, and local model weights required for the `make-movie` skill (including the automated local consistency QA pipeline) on an **NVIDIA RTX 4080 (16 GB VRAM, Windows 11)**.

Run [verify_environment.py](../scripts/verify_environment.py) at any time to confirm every tool, node, package, and weight is present:

```powershell
& "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
  "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\verify_environment.py"
```

---

## 1. System & Core Runtime

| Component | Version / Spec | Notes |
| :--- | :--- | :--- |
| **ComfyUI Core** | `v0.49.1+` (ComfyUI Desktop / standalone) | Includes built-in MiniMax-H3 nodes (`MiniMaxH3ReferenceToVideo`, `MiniMaxH3ImageToVideo`, `MiniMaxH3AddGuide`, `MiniMaxH3ContextWindows`, `MiniMaxH3LatentUpscaleWithModel`), `VideoDeflicker`, `OpticalFlowLoader`, and `LoadVideo`. |
| **ComfyUI Python venv** | Python `3.13.x`, PyTorch `2.12+cu130`, `transformers >= 4.57` (`5.14+`) | Located at `%USERPROFILE%\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe`. |
| **`comfy-cli` + `comfy-mcp`** | `comfy-cli 1.31+` | Powers `comfy-mcp` server control, workflow validation, and `comfy node install`. |
| **FFmpeg / FFprobe** | `ffmpeg` & `ffprobe` on `PATH` (`6.1+`) | Required by `analyze_audio.py`, `audit_audio_tails.py`, `build_act_previews.py`, and audio re-muxing. |
| **Shared Model Paths YAML** | `%USERPROFILE%\AppData\Roaming\Comfy Desktop\shared_model_paths.yaml` | Mounts `%USERPROFILE%\ComfyUI-Shared\models` alongside ComfyUI's local `models/` directory. Always pass `--extra-model-paths-config` when restarting ComfyUI via `comfy-mcp`. |

---

## 2. Custom Node Packs (All Required / Recommended)

Install all 7 custom node packs via ComfyUI Manager or `comfy-cli`:

```powershell
comfy node install `
  ComfyUI-MiniMaxH3Mod `
  ComfyUI-VideoQuality-Metrics `
  comfyui_faceanalysis `
  ComfyUI-Image-Evaluation `
  similarity-score `
  ComfyUI-QwenVL `
  comfyui-videohelpersuite
```

| Registry Pack ID | GitHub Repo | Purpose in `make-movie` |
| :--- | :--- | :--- |
| `ComfyUI-MiniMaxH3Mod` | `ComfyUI-MiniMaxH3Mod` (registry) | Persistent character/style `.safetensors` RefMods (`MiniMaxH3RefModApply`, `MiniMaxH3RefModContinuumBridge`) for `FL2VA` / chunked continuation. |
| `ComfyUI-VideoQuality-Metrics` | `jajos12/ComfyUI-VideoQuality-Metrics` | Within-clip temporal QA: `VQ_TemporalConsistency` (RAFT optical-flow warping & flicker), `VQ_MotionSmoothness`, `VQ_DOVERQuality`, `VQ_FASTVQAScore`, `VQ_FVD`, `VQ_MetricsLogger`. |
| `comfyui_faceanalysis` | `cubiq/ComfyUI_FaceAnalysis` | Facial identity consistency (`FaceAnalysisModels`, `FaceEmbedDistance`) via InsightFace ArcFace embeddings. |
| `ComfyUI-Image-Evaluation` | `wu12023/ComfyUI-Image-Evaluation` | Visual/semantic consistency (`Dino_Score-🔬`, `Clip_Score-🔬`). |
| `similarity-score` | `risunobushi/ComfyUI-Similarity-Score` | Perceptual & semantic pair distance (`ImageSimilarityScores`: CLIP cosine similarity + LPIPS distance). |
| `ComfyUI-QwenVL` | `1038lab/ComfyUI-QwenVL` | Local Video-VLM semantic & continuity auditing (`AILab_QwenVL`, `AILab_QwenVL_Advanced`). |
| `comfyui-videohelpersuite` | `Kosinkadink/ComfyUI-VideoHelperSuite` | Video frame loading, subsampling, and combining (`VHS_LoadVideo`, `VHS_VideoCombine`). |

### Post-Install Patches (Important on Fresh Reinstall!)

1. **Install `openai-clip` for `similarity-score`** (and `kernels` if using FP8 Qwen-VL checkpoints with `transformers 5.x`):
   ```powershell
   & "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" -m pip install openai-clip "kernels>=0.15.2,<0.16.0"
   ```
2. **Fix non-relative import in `ComfyUI-VideoQuality-Metrics\nodes\laion_nodes.py`** (line 3 upstream uses `from core.laion_aesthetic import ...`, which fails under ComfyUI's package loader with `ModuleNotFoundError: No module named 'core'`):
   Replace line 3 in `custom_nodes\ComfyUI-VideoQuality-Metrics\nodes\laion_nodes.py` with:
   ```python
   try:
       from ..core.laion_aesthetic import calculate_laion_aesthetic_score, is_laion_available
   except (ImportError, ValueError):
       from core.laion_aesthetic import calculate_laion_aesthetic_score, is_laion_available
   ```
3. **Verify `insightface` + `onnxruntime` installed in ComfyUI `.venv`** (`comfyui_faceanalysis` works with InsightFace alone even if `dlib` is skipped):
   ```powershell
   & "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" -m pip install insightface onnxruntime color-matcher
   ```
4. **Restart ComfyUI** with `--extra-model-paths-config "$env:USERPROFILE\AppData\Roaming\Comfy Desktop\shared_model_paths.yaml"` and check `get_logs` for zero `IMPORT FAILED` lines.

---

## 3. Local Model Weights Manifest

Store generation weights in either `ComfyUI/models/` or `%USERPROFILE%\ComfyUI-Shared\models/` (mounted via `shared_model_paths.yaml`). QA weights live under `ComfyUI/models/` and the standard user caches (`~/.cache/`).

### A. Core Video & Audio Generation (Required — MiniMax H3 / Pika H3 Flex)

| Folder / Filename | Approx. Size | Role |
| :--- | :---: | :--- |
| `diffusion_models/minimax_h3_ref2va_pruned_int8_convrot.safetensors` | 20.0 GB | Primary `Ref2VA` video+audio UNet (pruned INT8 for 16 GB VRAM). |
| `diffusion_models/minimax_h3_fl2va_pruned_int8_convrot.safetensors` | 20.0 GB | Primary `FL2VA` / `I2VA` video+audio UNet (pruned INT8). |
| `loras/pika_h3_flex_ref2va_v1_bf16.safetensors` | 1.87 GB | Pika H3 Flex 6-step distilled LoRA for fast `Ref2VA` drafts (`CFG 1.0`). |
| `loras/pika_h3_flex_fl2va_v1_bf16.safetensors` | 1.87 GB | Pika H3 Flex 6-step distilled LoRA for fast `FL2VA` / `I2VA` drafts and `previz` quick iteration. |
| `loras/minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16.safetensors` | 1.82 GB | MiniMax H3 4-step Turbo LoRA for `Ref2VA` `previz` quick iteration (`0.25–0.35 MP`, `clips_previz/`). |
| `loras/minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors` | 1.87 GB | MiniMax H3 8-step Turbo LoRA for `video_minimax_h3_i2v` / `FL2VA`. |
| `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` | 15.0 GB | MiniMax H3 Qwen3-VL 32B multimodal text encoder (NVFP4 AWQ). |
| `vae/minimax_h3_video_vae_int8_convrot.safetensors` | 2.68 GB | **Required daily-driver** INT8 Video VAE (prevents `VAEDecode` OOMs on 16 GB VRAM). |
| `vae/minimax_h3_audio_vae_fp32.safetensors` | 577 MB | MiniMax H3 synchronized Audio VAE. |

*(Optional Base/Hero H3 weights for 128 GB RAM systems: `diffusion_models/minimax_h3_*_pruned_bf16.safetensors` [~40.2 GB, final hero DiT], `text_encoders/qwen3vl_32b_minimax_h3_int8_convrot.safetensors` [~27.1 GB] or `_bf16` [~51.5 GB, hero text encoder — runs once per shot], `vae/minimax_h3_video_vae_fp16.safetensors` [4.85 GB, hero video decode]. Optional speedup: compatible `sageattention` build for Ada/RTX 4080.)*

### B. Hero Upscaling & Restoration (Recommended)

| Folder / Filename | Approx. Size | Role |
| :--- | :---: | :--- |
| `latent_upscale_models/minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors` | 659 MB | H3-native 3D-conv latent upscaler (`MiniMaxH3LatentUpscaleWithModel`). |
| `diffusion_models/seedvr2_7b_int8_convrot.safetensors` | 7.76 GB | **Default hero** pixel-space video restoration upscaler. |
| `diffusion_models/seedvr2_3b_int8_convrot.safetensors` | 3.22 GB | Fast fallback pixel-space video restoration upscaler (`utility_seedvr2_3b_int8_upscale_video`). |
| `vae/seedvr2_ema_vae_fp16.safetensors` | 478 MB | Companion EMA VAE for SeedVR2 7B / 3B. |

### C. Consistency QA & Continuity Auditing Models (Required for Automated QA Loop)

| Model | Local Path / Cache | Approx. Size | Role |
| :--- | :--- | :---: | :--- |
| **Qwen3-VL-4B-Instruct (Default)** | `ComfyUI/models/LLM/Qwen/Qwen3-VL-4B-Instruct/` (`Qwen/Qwen3-VL-4B-Instruct`) | 8.9 GB (~9 GB VRAM BF16) | Default local VLM for deep semantic & continuity auditing (native BF16 SDPA, fast on Windows RTX 4080 with zero Triton dependency). |
| **Qwen3-VL-8B-Instruct-FP8 (Optional)** | `ComfyUI/models/LLM/Qwen/Qwen3-VL-8B-Instruct-FP8/` (`Qwen/Qwen3-VL-8B-Instruct-FP8`) | 10.6 GB (~7.5–10 GB VRAM) | Higher-capacity optional VLM (requires `kernels>=0.15.2,<0.16.0`; pass `--vlm-model-dir` or select in `AILab_QwenVL_Advanced`). |
| **Ollama `qwen3-vl:8b` (Default) / `30b-a3b` (Optional)** | Ollama daemon (`http://127.0.0.1:11434`) | ~6.2 GB / ~19.6 GB | **`qwen3-vl:8b`** fits 100% in RTX 4080 VRAM (~20s rubric audit, fast daily driver). `qwen3-vl:30b-a3b` spills to RAM (~1–3 min per 2-image check due to Ollama's `--image-min-tokens 1024`); reserve for deep single-image escalations when ComfyUI VRAM is free. Avoid `format: "json"` with `qwen3-vl` on Ollama `0.40.26`. |
| **Grounding DINO (`local-visual-qa`)** | `~/.cache/huggingface/hub/` (`IDEA-Research/grounding-dino-base`) | ~930 MB | Open-vocab prop detection, forbidden-object checks, and bounding-box scale ratio checks for standalone keyframe QA. |
| **InsightFace `buffalo_l`** | `ComfyUI/models/insightface/models/buffalo_l/` | 282 MB | 512-D ArcFace facial identity embeddings (within-clip & cross-clip face stability). |
| **RAFT-Small** | `~/.cache/torch/hub/checkpoints/raft_small_C_T_V2-01064c6d.pth` | 3.8 MB | Optical-flow warping error (flicker, shimmer, texture melting). |
| **DOVER + Swin-T + R3D-18** | `~/.cache/video_quality_metrics/dover/DOVER.pth` + torch hub | ~475 MB | No-reference aesthetic/technical video quality & FVD (`ComfyUI-VideoQuality-Metrics`). |
| **DINOv2-base & DINO-vits16** | `~/.cache/huggingface/hub/` (`facebook/dinov2-base`, `facebook/dino-vits16`) | ~430 MB | Fine-grained visual subject, outfit, object & keyframe-lock similarity. |
| **CLIP ViT-B/16 & ViT-B/32** | `~/.cache/huggingface/hub/` (`openai/clip-vit-base-patch16`) + `~/.cache/clip/ViT-B-32.pt` | ~910 MB | Cross-clip semantic & visual style consistency. |
| **LPIPS (AlexNet)** | `lpips` package + torch hub | ~15 MB | Frame-step mid-clip hard-cut detection & cut-boundary / seam distance. |

#### One-Shot Prefetch Script for All QA Models (Fresh Install)

Run inside ComfyUI's `.venv` Python to pre-populate every QA model cleanly offline:

```python
import os, urllib.request
from pathlib import Path
from torchvision.models.optical_flow import raft_small, Raft_Small_Weights
from torchvision.models import swin_t, Swin_T_Weights
from torchvision.models.video import r3d_18, R3D_18_Weights
from insightface.app import FaceAnalysis
from transformers import AutoImageProcessor, AutoModel, ViTModel, CLIPModel, CLIPProcessor
from huggingface_hub import snapshot_download
import lpips, clip

COMFY_MODELS = Path(os.environ.get("COMFYUI_ROOT", Path.home() / "ComfyUI-Installs" / "ComfyUI (1)" / "ComfyUI")) / "models"

# 1. Torchvision (RAFT, Swin-T, R3D-18)
raft_small(weights=Raft_Small_Weights.DEFAULT)
swin_t(weights=Swin_T_Weights.IMAGENET1K_V1)
r3d_18(weights=R3D_18_Weights.KINETICS400_V1)

# 2. DOVER
dover_dir = Path.home() / ".cache" / "video_quality_metrics" / "dover"
dover_dir.mkdir(parents=True, exist_ok=True)
if not (dover_dir / "DOVER.pth").exists():
    urllib.request.urlretrieve("https://github.com/QualityAssessment/DOVER/releases/download/v0.1.0/DOVER.pth", dover_dir / "DOVER.pth")

# 3. InsightFace buffalo_l
ins_root = COMFY_MODELS / "insightface"
ins_root.mkdir(parents=True, exist_ok=True)
FaceAnalysis(name="buffalo_l", root=str(ins_root), providers=["CPUExecutionProvider"]).prepare(ctx_id=-1)

# 4. LPIPS, CLIP, DINO v1 & DINOv2
lpips.LPIPS(net="alex")
clip.load("ViT-B/32", device="cpu")
ViTModel.from_pretrained("facebook/dino-vits16")
AutoImageProcessor.from_pretrained("facebook/dinov2-base")
AutoModel.from_pretrained("facebook/dinov2-base")
CLIPModel.from_pretrained("openai/clip-vit-base-patch16")
CLIPProcessor.from_pretrained("openai/clip-vit-base-patch16")

# 5. Local Qwen3-VL-4B-Instruct (default BF16; fast on Windows RTX 4080)
qwen_dir = COMFY_MODELS / "LLM" / "Qwen" / "Qwen3-VL-4B-Instruct"
qwen_dir.mkdir(parents=True, exist_ok=True)
snapshot_download("Qwen/Qwen3-VL-4B-Instruct", local_dir=str(qwen_dir), ignore_patterns=["*.md", ".git*"])
```

### D. Optional Add-On Models (Install Only When Needed)

- **Throwaway blocking/angle sketches (`SKETCH_` only):** `diffusion_models/z_image_turbo_bf16.safetensors` (~11.7 GB) or `krea2_turbo_int8_convrot.safetensors` (~12.9 GB). *(Final anchors & keyframes always use `image-generator`.)*
- **Local music / score generation:** `diffusion_models/acestep_v1.5_turbo.safetensors` (~4.57 GB) + `vae/ace_1.5_vae.safetensors` + `text_encoders/qwen_0.6b_ace15.safetensors` / `qwen_4b_ace15.safetensors`.
- **Dialogue cloning, separation & lip-sync (downloaded on demand via ComfyUI templates):** `audio-chatterbox_tts` / `audio-chatterbox_vc`, `audio_melbandroformer_audio_separation`, `audio_stable_audio_3_medium` (ambience beds), `video_ltx2_3_ia2v` / `video_humo` (audio-driven lip-sync). Always confirm disk budget before downloading multi-GB optional packs.
