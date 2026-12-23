---
name: comfy-upscale-4k
description: >-
  Upscale images to 4K locally using ComfyUI on the user's RTX 4080 (16 GB VRAM)
  with SeedVR2 7B Int8 by default (and SeedVR2 3B Int8 as a fast fallback). Use
  whenever the user asks to upscale, enlarge, sharpen, restore, or enhance an
  image to 4K/UHD using local ComfyUI.
---

# ComfyUI Local 4K Image Upscaler

Upscale images to 4K resolution on the user's local ComfyUI install (`http://127.0.0.1:8188`, NVIDIA GeForce RTX 4080 16 GB VRAM) using **SeedVR2 7B Int8** (`utility_seedvr2_7b_int8_upscale_image`) by default.

## Models

- **Default (higher quality):** `seedvr2_7b_int8_convrot.safetensors` (`models/diffusion_models`) + `seedvr2_ema_vae_fp16.safetensors` (`models/vae`)
- **Fast / lower-VRAM fallback:** `seedvr2_3b_int8_convrot.safetensors` (`models/diffusion_models`) + `seedvr2_ema_vae_fp16.safetensors` (`models/vae`)

Both run completely locally for free — never use paid `API`-tagged templates unless the user explicitly asks.

## Workflow Steps

1. **Preflight check**
   - Call `server_info` to confirm local ComfyUI is reachable and check `hardware`/`freshness`.
   - If ComfyUI is not running, offer or call `launch_comfyui`.

2. **Compute the 4K target scale**
   - Read the input image's width `W` and height `H` (e.g., via Python `PIL.Image` or `ffprobe` if not already known).
   - Target a **3840 px long edge** while preserving aspect ratio (e.g., `3840x2160` for 16:9, `2160x3840` for 9:16, `3840x3840` for 1:1).
   - Compute `multiplier = round(3840 / max(W, H), 3)`.
   - If the user asks for an explicit scale factor (e.g. `2x` or `4x`) or custom resolution, honor that instead. If the image is already >= 3840 px on the long edge, confirm before upscaling further.

3. **Stage input & prepare workflow**
   - Upload the local input image with `upload_file` and capture the returned ComfyUI input filename.
   - Copy the bundled template workflow from `./resources/seedvr2_7b_int8_upscale_image.json` to a temporary scratch path (or call `fetch_template(name="utility_seedvr2_7b_int8_upscale_image", out_path=...)` if you want the latest gallery copy).
   - Set workflow slots with `set_workflow_slot`:
     - `1.image`: returned filename from `upload_file`
     - `66.resize_type.multiplier`: computed `multiplier` (or requested factor)
     - `9.filename_prefix`: e.g., `upscale_4k/<basename>`
     - `66.unet_name`: keep `seedvr2_7b_int8_convrot.safetensors` by default; switch to `seedvr2_3b_int8_convrot.safetensors` if the user asks for a faster run or if the 7B model OOMs at high resolution.
     - `66.color_correction_method`: leave `"none"` by default; if the user notices a color shift, retry with another available option.

4. **Validate before running**
   - Run `validate_workflow` on the edited workflow JSON (or trust `local_check` from `fetch_template` before edits).
   - If validation reports a missing model, check `check_template(name="utility_seedvr2_7b_int8_upscale_image")` and surface the exact gap rather than guessing.

5. **Run asynchronously & wait**
   - 4K SeedVR2 7B Int8 upscales take a noticeable moment on a 16 GB RTX 4080. Submit with `run_workflow(workflow_path=..., wait=False)`.
   - Wait for completion with `job(action="wait", prompt_id=...)` (or stream with `job(action="watch", prompt_id=...)`).
   - If it fails with an OOM or CUDA error, report the error and offer to retry with `66.unet_name="seedvr2_3b_int8_convrot.safetensors"`.

6. **Verify & report**
   - Retrieve the output path(s) from the job response or `fetch_outputs`.
   - Confirm the output file exists and report its final pixel dimensions (`W x H`) and saved path with a clickable `file:///` link.
   - If the user wants a pixel-faithful upscale (e.g., UI screenshots, crisp text, logos) where diffusion might alter small glyphs, note that SeedVR2 is a generative diffusion upscaler and offer a traditional model (such as `4x-UltraSharp` in `models/upscale_models`) if they want zero hallucination.

## Bundled Template Slot Reference

Key slots in `./resources/seedvr2_7b_int8_upscale_image.json`:

| Slot | Node | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `1.image` | `LoadImage` | `indoor_portrait.png` | Uploaded input image name |
| `9.filename_prefix` | `SaveImage` | `seedvr2_after/image` | Output subfolder and filename prefix |
| `66.resize_type.multiplier` | `ResizeImageMaskNode` | `4` | Scale multiplier applied to input |
| `66/57.resize_type` | `ResizeImageMaskNode` | `scale by multiplier` | Resize mode (`scale longer dimension`, etc.) |
| `66/57.scale_method` | `ResizeImageMaskNode` | `lanczos` | Pre-scale interpolation method |
| `66.unet_name` | `UNETLoader` | `seedvr2_7b_int8_convrot.safetensors` | SeedVR2 model (swap to `3b` for faster runs) |
| `66.vae_name` | `VAELoader` | `seedvr2_ema_vae_fp16.safetensors` | SeedVR2 VAE |
| `66.seed` | `KSampler` | `959948902156062` | Sampling seed |
| `66.color_correction_method` | Color correction node | `none` | Optional color matching |
