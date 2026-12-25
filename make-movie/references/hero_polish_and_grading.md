# Hero Upscaling, Filmic Grading & VFX Motion Patterns (RTX 4080)

Reusable local post-production and VFX patterns learned from live-action cinema productions on RTX 4080.

## 1. Eliminating SeedVR2 "Cartoonish" Over-Sharpening (Filmic Optical-Blend)
Use **`seedvr2_7b_int8_convrot.safetensors`** (default hero upscaler; fast fallback: `seedvr2_3b_int8_convrot.safetensors`) + `seedvr2_ema_vae_fp16.safetensors`. Current upstream SeedVR2 models over-sharpen micro-contrast and edges on live-action footage, creating an illustrative/cartoon look if used raw.
- **Fix:** Scale both the `0.6 MP` draft and the `2×` SeedVR2 output to `1920×1080` (Lanczos crop), linearly blend **`60%` Draft + `40%` SeedVR2** in `gbrp`, and add subtle temporal 35mm grain (`noise=c0s=5:c0f=t+u:c1s=1:c1f=t+u`) with `-c:a copy`.
- **Latent upscaler caveat:** Never run `MiniMaxH3LatentUpscaleWithModel` standalone without a Stage 2 H3 low-noise diffusion refinement pass (direct decode produces localized color smudges).

## 2. Unified Show LUT & Non-Destructive Grading
When AI-generated shots across scenes exhibit inconsistent saturation (e.g., neon purples/oranges or mismatched black floors):
- Build a **`33×33×33` `.cube` 3D LUT** with selective-hue saturation restraint (taming synthetic magentas/purples/cyans more than natural skin tones and warm practical highlights) + gentle filmic highlight shoulder roll-off, applied alongside subtle optical gate softness (`gblur=sigma=0.30`) and warm highlight halation (`+16%` bloom above `y=188`).
- Avoid heavy global desaturation (which washes out skin and firelight); prefer gentle silver retention (`~0.16`) with targeted hue restraint.
- **Non-destructive rule:** Always archive ungraded hero clips in `clips_hero/_ungraded_backup/` before applying a show LUT so grade revisions always source from clean ungraded pixels and never double-grade.

## 3. Camera Push-Ins & Translucent Smoke/Ghost VFX in MiniMax H3
- **Slow push-ins onto faces:** Single-frame `I2VA` often drifts facial identity as a small distant subject grows closer. Generate a closer anchor-conditioned end frame (`kfB`) and render as 2-keyframe `FL2VA` (`kfA → kfB`).
- **Translucent smoke/ghost entities:**
  - Start from an **empty background plate** (`kfA`) and generate hooded, 80–85% see-through smoke keyframes directly off that plate so background architecture stays visible through the entity.
  - Avoid prompt terms like `"dark cloaks"`, `"solid wraiths"`, or `"bright white eyes"` (which trigger opaque solid figures) and avoid bare unhooded silhouettes (which H3 can turn into glowing walking mannequins).
  - For **free horizontal drift**, use `I2VA` from a locked hooded translucent smoke keyframe rather than `FL2VA` with a static-position end frame.

## 4. QA & VRAM Hygiene
- Always call `free_memory(unload_models=True)` before running local `Qwen3-VL` QA (`check_clip_consistency.py --run-vlm`) so it does not fall back to CPU and stall.
- Pass `--no-face` when running `check_clip_consistency.py` on non-human, smoke, or ghost clips to avoid InsightFace false flags.
