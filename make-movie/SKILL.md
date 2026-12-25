---
name: make-movie
description: >-
  End-to-end local movie, short film, music video, trailer, and video clip production on
  the user's RTX 4080 (16 GB VRAM) via comfy-mcp and image-generator. Use when the user asks
  to make a movie, short film, commercial, music video, scene, storyboarded multi-clip
  sequence, or animated clip locally, draft with Pika H3 Flex / MiniMax H3, or polish/upscale
  a hero shot.
---

# Make Movie (Local RTX 4080 Pipeline)

Produce synchronized video-and-audio clips — from single shots up to full multi-clip short films, trailers, commercials, and music videos — locally through `comfy-mcp` and `image-generator`, tuned for an **NVIDIA RTX 4080 (16 GB VRAM)**.

## Scope Router: Single Clip vs. Multi-Shot Production

- **MiniMax H3 / Specialized Style Routing (Prefer When Applicable):**
  - **Prompt writing (`T2VA`, `I2VA`, `FL2VA`, `L2VA`, `Ref2VA`):** Prefer the **`h3-prompt-writing`** skill whenever drafting or rewriting MiniMax H3 or Pika H3 Flex prompts.
  - **Style-matched projects:** When the request matches one of the specialized MiniMax H3 style skills below, read and prefer that skill for creative direction, storyboarding, and H3 prompt crafting, then execute local ComfyUI rendering/assembly through `make-movie`:
    - `3d-animation-short-generator` — stylized 3D animated narrative shorts
    - `brand-promo-video-generator` — brand, product, website, or app promotional shorts
    - `co-op-game-intro-generator` — two-player co-op game menus and opening animations
    - `handdrawn-live-video-generator` — rough glowing hand-drawn animation blended into live-action spaces
    - `minimalist-product-ad-generator` — clean minimalist e-commerce / launch product ads
    - `music-video-subtitle-generator` — music videos or emotional shorts with beat-reactive lyric typography
    - `paper-collage-explainer-generator` — tactile halftone paper-collage explainers and B-roll
    - `papercraft-stop-motion-explainer` — cut-paper, pop-up-book, and layered diorama stop-motion explainers
- **Single clip (`<= 10s`, one scene or quick draft):** Follow the streamlined **Single-Clip Workflow** below directly.
- **Multi-shot production (`> 10s`, multi-cut narrative film, short, trailer, commercial, explainer, or music video):** Read [multi_clip_production.md](./references/multi_clip_production.md) **before starting**. It defines the full 5-phase consistency pipeline:
  1. Treatment, global `[STYLE_TAG]`, & beat/shot breakdown in `storyboard.md` (with optional audio/BPM/energy analysis via [analyze_audio.py](./scripts/analyze_audio.py)).
  2. Locked Master Anchor Sheets (`REF-01..REF-N`) reviewed first.
  3. Reference-conditioned keyframes batched by Act/Scene (including chained `kfA` → `kfB` for within-shot `FL2VA` transitions, enforcing strong **shot-to-shot cut contrast** — never cutting between similar views/angles so AI video clip boundaries never read as jump-cuts).
  4. Model-grouped local batch rendering (`Ref2VA` block, then `FL2VA` block) with a 1–2 shot PoC gate.
  5. Automated local consistency QA & self-correction ([check_clip_consistency.py](./scripts/check_clip_consistency.py) — RAFT flicker, DINOv2/CLIP/LPIPS, InsightFace, and local `Qwen3-VL` audit), `ffprobe` + audio-tail audit ([audit_audio_tails.py](./scripts/audit_audio_tails.py)), stitched per-act and full-episode previews ([build_act_previews.py](./scripts/build_act_previews.py)), numbered `01_S01_...mp4` delivery, `edit_order.md` with structured post-production hints (re-checking continuity, audio tails, and headers on every active script/shot change), and optional selective hero upgrades.
- **Environment & From-Scratch Reinstall:** See [requirements_and_setup.md](./references/requirements_and_setup.md) for the complete manifest of required ComfyUI custom nodes, Python packages, and local model weights, and run [verify_environment.py](./scripts/verify_environment.py) to verify a fresh install.

## Hardware & Budget Rules (RTX 4080, 16 GB VRAM)

- **Previz tier (quick iteration — strictly isolated from Draft & Hero):**
  - Use for **blocking, camera motion, timing, and prompt testing** without changing your `draft` or `hero` defaults.
  - **Resolution & duration:** Target **`0.25–0.35 MP`** (e.g., `640×368` or `768×432`, 32-px aligned — ~3–4× fewer latent tokens than `0.6 MP`) and cap at **`124f` (`5.17s`) or `141f` (`5.88s`)** unless testing a specific longer beat.
  - **LoRA / step schedule:**
    - **`Ref2VA`:** `minimax_h3_ref2v_turbo_4step_v0.1_comfyui_bf16` (4-step distilled; keep `CFG 1.0`, never stack extra LoRAs).
    - **`FL2VA` / `I2VA`:** `pika_h3_flex_fl2va_v1_bf16` (6-step distilled; faster than the 8-step Turbo default).
  - **Text encoder / VAE:** Reuse the draft `qwen3vl_32b_minimax_h3_nvfp4_awq` + `minimax_h3_video_vae_int8_convrot` so switching `previz` → `draft` requires zero model reload.
  - **Keep weights warm & skip QA:** When iterating within the same mode, do **not** call `free_memory(unload_models=True)` between rolls, and **skip `check_clip_consistency.py` / `Qwen3-VL` by default** (deliver only the `.mp4` + `4×3` contact sheet). Record the winning seed in the prompt frontmatter to promote directly into `0.6 MP` `draft` with matching blocking and timing.
  - **Isolation guardrail:** Write previz outputs exclusively to **`clips_previz/`** with a **`PREVIZ_`** prefix (mirroring the `SKETCH_` rule for throwaway low-res images). Never promote `clips_previz/` directly into `edit_order.md`, `<scene>_hero_preview.mp4`, `clips_hero/`, or SeedVR2 upscaling — always render the `0.6 MP` `draft` first.
  - **Stitched preview naming & placement (tier-explicit):** Always include the tier in stitched preview filenames and store them directly inside their respective tier folders (keeping the project root clean):
    - `clips_previz/<scene>_previz_preview.mp4` (stitched from `clips_previz/<scene>/`)
    - `clips_draft/<scene>_draft_preview.mp4` (stitched from `clips_draft/<scene>/`)
    - `clips_hero/<scene>_hero_preview.mp4` (stitched from `clips_hero/<scene>/`)
- **Daily driver (fast drafts & iteration):**
  - **`Ref2VA` (character/prop/location consistency):** Use **Pika H3 Flex** (`video_pika_h3_flex_ref2va`) with pruned INT8 H3 weights (`minimax_h3_ref2va_pruned_int8_convrot`) and its 6-step `lcm` + `ManualSigmas` schedule (`CFG 1.0`). Do not stack extra Turbo/Lightning LoRAs on top.
  - **`FL2VA` / `I2VA` (start→end interpolation or first-frame motion):** Prefer `video_pika_h3_flex_fl2va` if its LoRA is installed. If `workflow_models` shows `pika_h3_flex_fl2va` weights missing, use **`video_minimax_h3_i2v`** with its local pruned INT8 FL2VA UNet + **8-step Turbo LoRA** (`105.value = true`, `105.value_2 = 8`; switch `105.value = false` for a 20-step Base hero pass). Subgraph node `105` exposes `last_frame` on input slot `1` — wire a second `LoadImage` node into it for zero-download local `FL2VA`.
  - **`T2VA` (text-only):** Use `video_pika_h3_flex_t2v` (or `video_minimax_h3_t2v` for Base).
- **Safe resolution & duration:** Target **0.4–0.7 MP** (`0.6 MP` = `1056×608` or `1088×608` depending on template/mode alignment; always normalize dimensions before stream-copy concatenating previews) and **5–9 seconds** per clip as the safe default (`10–13s` single-pass `Ref2VA` and up to `15.08s` / `362f` single-pass `FL2VA` at `0.6 MP` also run reliably on 16 GB VRAM with the INT8 video VAE after freeing VRAM). Always check `system_stats` before launching; call `free_memory(unload_models=True)` if `vram_free` is tight (note that external GPU processes like local LLMs cannot be freed by `comfy-mcp`).
- **MiniMax-H3 `17k+5` Frame Grid (`24 fps`):** ComfyUI quantizes the duration float `a` via `frames = max(5, round(a * 24)) + (5 - (max(5, round(a * 24)) % 17)) % 17`. Always set `FL2VA`/`L2VA` prompt alignment timestamps (`S.SS`) to the **actual** rendered duration:
  - `5.0` → `124f` = **`5.17s`** | `5.5` → `141f` = **`5.88s`** | `6.0` → `158f` = **`6.58s`** | `6.5` → `175f` = **`7.29s`** | `8.0` → `192f` = **`8.00s`** *(exact)* | `8.5` → `209f` = **`8.71s`**
  - `9.0` → `226f` = **`9.42s`** | `9.5–10.0` → `243f` = **`10.12s`** | `10.5` → `260f` = **`10.83s`** | `11.5` → `294f` = **`12.25s`** | `12.0–12.5` → `311f` = **`12.96s`** | `13.0` → `328f` = **`13.67s`** | `14.5–15.0` → `362f` = **`15.08s`**
- **Final hero pass (after locking prompt & references — leverages 128 GB system RAM):** Offer these upgrade paths on selected shots:
  1. **Model precision upgrades (biggest quality-per-GB ROI):**
     - **Text encoder first (runs *once* per shot, not per step):** Upgrade from 4-bit `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (`14.61 GB`, no native Ada NVFP4 cores on RTX 4080) to `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` (`~27.1 GB`) or `bf16` (`~51.5 GB`).
     - **DiT for final keepers:** Keep `pruned_int8_convrot` (`19.53 GB`) for drafts/daily work; optionally swap to `pruned_bf16` (`~40.2 GB`, streams from 128 GB RAM) for zero quantization drift on final locked hero shots.
     - **Video VAE:** Always decode hero renders with `minimax_h3_video_vae_fp16.safetensors` (`4.85 GB`) instead of `int8_convrot`.
     - **Throughput tip:** Installing a compatible `sageattention` build for Ada/RTX 4080 cuts per-step attention time on higher-step hero passes.
  2. **15–25 step base MiniMax H3 pass** (`video_minimax_h3_r2v`, `video_minimax_h3_i2v` with `105.value = false`, or `video_minimax_h3_t2v`; `CFG 3.5–4.5`) for maximum micro-detail — **always disable/bypass Turbo/Flex LoRAs** when running 15+ steps.
  3. **Two-stage MiniMax H3 latent upscale (best H3-native quality):** Generate at `0.5–0.7 MP`, then resize the joint A/V latent with **`MiniMaxH3LatentUpscaleWithModel`** (requires a 3D-conv `LATENT_UPSCALE_MODEL` in `models/latent_upscale_models/`, e.g. `minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors`; width/height must be 32-px aligned, audio passes through untouched) followed by a low-noise refinement pass. Never use generic `LatentUpscaleBy` on H3 latents (16× spatial compression + NestedTensor audio breaks or corrupts).
  4. **Pixel-space video restoration upscale (Recommended 1080p Hero Recipe — Filmic Optical-Blend SeedVR2 7B Int8):** Use `seedvr2_7b_int8_convrot.safetensors` (`7.76 GB`; fast fallback: `utility_seedvr2_3b_int8_upscale_video` / `seedvr2_3b_int8_convrot.safetensors`) + `seedvr2_ema_vae_fp16.safetensors`, `scale_multiplier=2`, `color_correction_method=lab`, `split_latent=true`, `chunking_mode=auto`, `temporal_overlap=2`, `steps=1`, `cfg=1`, `euler/simple`, `denoise=1`, then finish in `ffmpeg` with `1920×1080` Lanczos crop/scale + **`60%` Draft / `40%` SeedVR2 linear blend** (eliminates raw AI over-sharpening/micro-shimmer) + subtle temporal 35mm grain (`noise=c0s=5:c0f=t+u:c1s=1:c1f=t+u`), encoded `libx264 -preset slow -crf 16` with original draft audio stream-copied (`-c:a copy`), verifying 1:1 frame-count/duration match and 1:1 1080p crops against drafts. **Batch-queueing rule:** For multi-clip hero/upscale batches, **submit all clips into ComfyUI's queue up front** (saving each `prompt_id` to a manifest JSON) rather than submitting one clip at a time—this keeps SeedVR2 resident in VRAM and lets the user watch the entire queue live in the ComfyUI Antigravity plugin. Run a lightweight background watcher that polls `/history/<prompt_id>` and applies Stage 2/3 post-processing + promotion automatically as each clip completes (avoid long `job(action="wait")` calls, which hit ~3 min MCP timeouts). Alternatives: `utility_nvidia_rtx_video_enhance` or `utility_relayvsr_video_x2_upscale` (always keep frame counts exact and re-mux original audio if dropped). See [hero_polish_and_grading.md](./references/hero_polish_and_grading.md) for non-destructive Show LUT grading, slow push-in `FL2VA` face-locking, translucent smoke/ghost VFX prompting, and `--no-face` QA hygiene.

## Quality, Long-Clip & Memory Optimization (Artifact Prevention)

- **LoRA & step-schedule discipline:**
  - `pika_h3_flex_ref2va_v1_bf16` is distilled for **6 steps** (`lcm` + `ManualSigmas`, `CFG 1.0`); `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16` is distilled for **8 steps**. Never over-step distilled LoRAs (20+ steps on a 6/8-step LoRA warps motion/layout and burns artifacts into video and audio).
  - **Avoid `BlockSparseAttention` ("Model Sparse Attention") / Sol-Attn with Turbo/Flex LoRAs:** Known ComfyUI conflict (`Comfy-Org/ComfyUI#16382`) that injects color blocks, tearing, or scrambled frames. Use standard dense attention (or `SageAttention` if installed).
  - **Audio glitches:** If acceleration/attention patches distort audio, check `MiniMaxH3SigmaShift` (video/audio flow shifts) or disable the conflicting attention patch.
- **Long clips (`> 8–9s`, `> 209 frames`) — Extension & Continuity Stitching Strategies:**
  - MiniMax-H3's trained range is **`124–362` frames (`5.17s–15.08s` at `24 fps`)** (node hard cap is `3,600` frames / `150s`, untested beyond `362f`). Keep default drafts `<= 209f` (`8.71s`) for fast iteration, and call `free_memory(unload_models=True)` + use the INT8 video VAE before running `10–15s` (`243–362f`) single-pass renders at `0.6 MP` on 16 GB VRAM.
  - **Choose `FL2VA` vs. `Ref2VA` vs. Hybrid by continuity goal (Keyframe-First Mode Selection):**
    - **Rule of thumb:** Prefer generating locked keyframes via `image-generator` over asking H3 to infer geometry, scale, or continuity from text alone — **use 2–3 locked keyframes (`FL2VA` / `AddGuide`)** for character push-ins, prop state changes (`A → B`), scale-sensitive landmarks, hero-prop continuity across cuts, and obstacle-avoidance blocking (always derive `kfB`/`kfMid` from a single locked `kfA`, never independently); **use 1 locked, QA'd keyframe (`I2VA` / `Ref2VA`)** for free-drifting motion (fog, smoke, drifting ghosts, water), simple establishing shots, and dialogue close-ups anchored to a voice ref (avoid pinning a static `last_frame`, which freezes drift).
    - **`FL2VA` (`MiniMaxH3ImageToVideo` with `first_frame` + `last_frame`, plus optional `MiniMaxH3AddGuide` mid-frame waypoint):** Highest visual sharpness and strict start/end coordinate lock, ideal for *within-shot* transitions (`kfA` → `kfB`) or **static-lock compositions** (`first_frame == last_frame` when `Ref2VA` keeps hallucinating unwanted particles/motion). **Obstacle-avoidance blocking fix:** when `FL2VA` must move a character around a solid foreground obstacle (e.g., behind a table → in front of it) and shortcuts/clips straight through it, generate a pixel-locked intermediate waypoint keyframe (`kfMid`, conditioned on *both* `kfA` and `kfB`) showing the subject clear of the obstacle, and wire `MiniMaxH3AddGuide` (`frame_idx` at midpoint) directly onto `MiniMaxH3ImageToVideo`'s `positive` + `latent` outputs. *(Gotcha: a static `kfMid` can pin small background animated elements like distant swinging props back to a still midpoint — offset them in `kfMid` or patch that isolated region from a prior locked-tripod take.)* **Limitation if chained alone:** lacks global character/wardrobe memory (causing identity/color drift after 2–3 chunks) and naturally exhibits a **`~1.2–1.5s` "freeze tail"** where motion decelerates as it locks onto `last_frame`. **Seamless-cut workaround:** when an `FL2VA` shot must flow smoothly into the next cut without stalling, render **1–2 `17k+5` grid steps longer** than the target slot (e.g., `15.08s` for a `~13.8s` cut) and trim `Out` `~1.2–1.5s` early right at peak motion.
    - **`Ref2VA` (`MiniMaxH3ReferenceToVideo`):** Locks identity, wardrobe, props, and audio/style across shots via `ref_images` (up to `9`), `ref_videos` (up to `3`, `2–15s`), `ref_video_audios`, and `ref_audios`, and supports official `[video continuation]` / `[video continuation + keyframe completion]` prompts. **Limitation alone:** without frame pins, composition and exact frame boundaries vary loosely.
    - **Hybrid — `Ref2VA` + Chained `MiniMaxH3AddGuide` (`video_minimax_h3_multiframe_reference`, recommended for multi-beat or clip-to-clip handoffs):** Combines `Ref2VA` identity locks (`ref_images` = master anchors) with timeline-pinned `MiniMaxH3AddGuide` nodes (`frame_idx` at `24 fps`, negative values count from the end). Anchor intermediate/final keyframes anywhere on the timeline, **or feed the last `22` or `39` frames (`17k+5`) + audio of Clip A into `MiniMaxH3AddGuide` at `frame_idx: 0`** to continue *both* motion momentum and audio without a freeze-tail reset.
    - **Hybrid — `FL2VA` + `RefMod` (`ComfyUI-MiniMaxH3Mod`):** When using `FL2VA` or chunked Continuum sampling, inject persistent character/style `.safetensors` RefMods via `MiniMaxH3RefModContinuumBridge` / `MiniMaxH3RefModApply` so identity does not drift across segments.
  - **Strategy by target duration:**
    1. **9–15s (`226–362` frames, single pass):**
       - **For `FL2VA`: run single-pass *without* `MiniMaxH3ContextWindows`.** Pairing `MiniMaxH3ContextWindows` with `FL2VA` (`first_frame` + `last_frame`) triggers a mid-clip double-loop (~`5.3s`) at the window seam; single-pass `FL2VA` up to `362f` (`15.08s`) at `0.6 MP` with the INT8 video VAE runs cleanly on 16 GB VRAM with zero looping and zero OOM.
       - **For `Ref2VA` / `I2VA` / `T2VA` (when VRAM or drift requires windowing):** Patch `MODEL` (after any `LoraLoaderModelOnly`) with built-in **`MiniMaxH3ContextWindows`**: `context_length` `124` or `158` (`17*n + 5`), `context_overlap` `22` or `39` (`17*n + 5`), `fuse_method: "pyramid"`, `freenoise: true` (or `sequential_steps > 0` with `carry_frames` at `17*n + 5` for window-by-window continuation). **Multi-speaker warning:** do *not* let `ContextWindows` freely split an unpinned multi-speaker `<d>` script across overlapping windows — seam collisions swap speaker lines and garble words past `~2s`. If VRAM is tight, draft at `~0.4 MP` and restore detail afterward via **`MiniMaxH3LatentUpscaleWithModel`** or the Filmic Optical-Blend SeedVR2 1080p pass.
    2. **> 15s (`> 362` frames, unbroken take) — Overlap Handover + Seam Hygiene:** Prefer **`Ref2VA` + `MiniMaxH3AddGuide` (`22–39f` clip+audio overlap at `frame_idx: 0`)** over raw 1-frame `I2VA` handoffs. If chaining `I2VA`/`FL2VA` from decoded frames instead, extract the anchor **10–22 frames *before* the end** (before the freeze tail) rather than the final frame, always re-anchor to original `REF-*` sheets (never chain `output_N → input_{N+1}` unanchored), match color/luminance back to Clip 1 in post, and trim/de-overlap in `ffmpeg` with a **`~15–50 ms` audio crossfade** (or mute/regenerate BGM separately so music does not reset at every chunk).
    3. **> 15s (narrative multi-shot) — Cut Contrast Instead of Chaining:** Whenever a continuous single take is not required, cut cleanly across contrasting shot sizes/angles ([multi_clip_production.md](./references/multi_clip_production.md)) rather than chaining chunks; hard cuts eliminate cumulative VAE softening and color drift.
  - **Do not use temporal upsampling (VFI) to extend duration:** 2× frame interpolation only yields smoother `48 fps` playback (same duration) or `0.5×` slow motion at `24 fps` (and desyncs/stretches H3 audio); it cannot generate new action or dialogue.
- **Character Voice Consistency (Dialogue Projects — Default + User Choice):**
  - **Audition & lock voice refs first (`voice_refs/`):** Before rendering dialogue clips, audition 3–5 clean dry `5–10s` solo takes per speaking character (via Gemini TTS/ElevenLabs voice design, mic take, or a clean separated H3 take; note local `audio-chatterbox_tts` clones from a seed sample rather than designing from text) and get user approval — see Phase 2B of [multi_clip_production.md](./references/multi_clip_production.md) for the full audition workflow and reliability breakdown.
  - Whenever a project has a speaking character across multiple shots (or repeated clips), use **Option 1 (Default)** below unless the user selects one of the optional native-H3 alternatives (prompt the user to confirm):
  - **Option 1 (Default) — External Cloned TTS + Audio-Driven Video / Lip-Sync (100% voice lock):** Generate locked character dialogue stems *first* from one short master voice sample per character — locally via **Chatterbox TTS** (`audio-chatterbox_tts`, `audio-chatterbox_tts_multilingual`, or `audio-chatterbox_tts_dialog` for multi-speaker scripts) or via Gemini TTS / ElevenLabs. Drive talking shots with an audio-driven lip-sync template (`video_ltx2_3_ia2v`, `video_ltx2_3_id_lora`, or `video_humo`), or render H3 with closed-lip cues (`lips remain closed without speaking`) for VO / run a lip-sync pass (`api_minimax_h3_max_lipsync`, `api_veed_lipsync_2_0`), then mix clean dialogue stems with foley/music in post. *Caveat on `video_wan2_1_infinitetalk` (`two_speakers`):* slow (`~18 min` per `15s` angle on 4080), `25 fps` mismatch vs H3's `24 fps`, untrimmed `9f` chunk overlaps from `BatchImagesNode`, and weak lip animation on stylized/3/4 non-human puppets — reserve it only for single-speaker human dubbing tests if already installed. *Disk-budget gate:* confirm with the user before downloading multi-GB model packs (e.g., `~27.65 GB` for InfiniteTalk) solely for an unproven PoC.
  - **Optional (ask user) — Native Single-Pass `Ref2VA` (`<Audio N>` + `AddGuide`):** Offer when organic H3 facial acting/breath/lip-sync in one pass matters more than strict vocal identity. Connect one clean 5–10s solo voice clip per character to `MiniMaxH3ReferenceToVideo.ref_audios` (bound in `subject_definitions` as `<Audio N>` for `<Subject N> (Sx)` and `retention_analysis` as `reference`), set `non_diegetic_music: N/A` during dialogue renders, and prefer **20–30 step Base `Ref2VA`** (`video_minimax_h3_r2v`) over step-distilled Turbo/Flex LoRAs for stronger timbre adherence. Keep multi-speaker dialogue inside a single window (avoid unpinned `ContextWindows` splits, which swap lines and garble words past `~2s`). For stitched long takes, pass the tail `22–39f` + matching `audio` slice into `MiniMaxH3AddGuide` (`frame_idx: 0`). *(Experimental note: pinning a single locked master WAV via `MiniMaxH3AddGuide` at `frame_idx: 0` + `ContextWindows` across multiple camera angles holds frame-accurate timing/lip-sync at `~3–4 min` per `15s` angle at `864×480` 4-step Turbo, but final visual quality / workflow preference is not yet validated — treat as experimental, not default, until tested at full resolution and approved.)* *Do not rely on `FL2VA` (no audio ref) or `ComfyUI-MiniMaxH3Mod` Audio RefMods for speaker cloning (known speaker-transfer failure; music conditioning only).*
  - **Optional (ask user) — Hybrid Native H3 + Post Voice Conversion:** Render dialogue natively with `Ref2VA` (`<Audio N>`, `non_diegetic_music: N/A`), then extract the audio stems and run speech-to-speech voice conversion against each character's master voice profile to lock timbre while keeping H3's original lip-sync timing.
- **VRAM & VAE decode optimization (16 GB VRAM):**
  - Prefer **`minimax_h3_video_vae_int8_convrot.safetensors`** over `minimax_h3_video_vae_fp16.safetensors` for drafts and long clips to prevent `VAEDecode` OOMs; reserve `fp16` VAE for short hero passes.
  - Keep `PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True` in ComfyUI launch args if experiencing memory fragmentation, and call `free_memory(unload_models=True)` whenever `vram_free < 12 GB`.

## Automated Consistency QA & Self-Correction Loop (Pre-Handoff Gate)

**Default rule:** Before handing rendered **draft or hero** clips over for human review (both single-clip and multi-shot projects), run local consistency checks and fix detected defects automatically. **Skip this gate for `previz` clips** (`clips_previz/` / `PREVIZ_` prefix) to keep H3 weights resident in VRAM and preserve fast iteration; deliver only the `.mp4` and `4×3` contact sheet. Cap autonomous remediation at **2–3 targeted correction retries per shot** (backing up prior takes to `<scratch>/archive_prev/`); if a shot still warns/fails, hand off the best take alongside the QA report so the user can decide.

### 1. Run Local Automated Consistency Audit (`check_clip_consistency.py`)

First call `free_memory(unload_models=True)` in `comfy-mcp` if ComfyUI still holds generation weights in VRAM (especially before `--run-vlm`), then execute [check_clip_consistency.py](./scripts/check_clip_consistency.py) using ComfyUI's `.venv` Python:

```powershell
# Single clip (metrics + local Qwen3-VL audit if flagged, or --run-vlm all for full review)
& "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
  "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\check_clip_consistency.py" `
  --clips "<path-to-clip.mp4>" --anchors-dir "<anchors-dir>" --keyframes-dir "<keyframes-dir>" `
  --run-vlm flagged --md-out "<scratch>\qa_report.md" --json-out "<scratch>\qa_report.json"

# Multi-shot project (within-clip + between-clip + side-by-side cut-boundary strips)
& "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
  "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\check_clip_consistency.py" `
  --edit-order "<project>\edit_order.md" --anchors-dir "<project>\anchors" `
  --keyframes-dir "<project>\keyframes" --cut-boundary-dir "<scratch>\cut_boundaries" `
  --run-vlm flagged --md-out "<scratch>\qa_report.md" --json-out "<scratch>\qa_report.json"
```

- Pass `--no-face` for non-human, abstract, or heavily stylized projects where InsightFace detection is irrelevant; pass `--continuous` when consecutive clips are chained unbroken takes rather than editorial cuts.
- **Two-tier speed strategy:** Tier 1 runs fast local metrics (`RAFT-Small` optical-flow warping & luminance flicker, step-`LPIPS` mid-clip hard-cut detection, `DINOv2-base` intra-clip drift & keyframe lock, `InsightFace buffalo_l` ArcFace identity, and cross-clip `CLIP` style + `LAB` exposure + cut-boundary `LPIPS`). Tier 2 (`--run-vlm flagged`, or `--run-vlm all` on short hero batches) unloads metric models and runs local **`Qwen3-VL-4B-Instruct`** (native BF16 ~8.9 GB, zero Triton dependency; optional `Qwen3-VL-8B-Instruct-FP8` via `--vlm-model-dir`) for semantic continuity inspection (morphing, extra limbs, wardrobe/prop permanence, backdrop swaps, cut continuity). Note: `--device auto` checks free CUDA VRAM and automatically falls back to CPU if another ComfyUI render is using the GPU.

### 2. Diagnosis → Local Self-Correction Playbook

> **Triage rule:** When a one-off render glitch occurs (e.g., lens obstruction, stray artifact) on an already-correct keyframe, **re-roll the seed first** before regenerating keyframes or rewriting prompts.

| QA Finding | Likely Root Cause | Local Correction Before Human Handoff |
| :--- | :--- | :--- |
| **High `raft_warp_mean` / `luma_flicker`** | Shimmer, texture buzz, wrong LoRA step schedule, or sparse-attn conflict | If framing/acting is great and shimmer is mild, run ComfyUI built-in **`VideoDeflicker`** (keep/re-mux original H3 audio). If severe morphing, confirm 6-step Flex / 8-step Turbo + dense attention and re-roll seed. |
| **High `max_step_lpips` (`>= 0.52`) or subject fading out late in pull-out** | Unintended mid-clip hard cut (mismatched `REF-LOC-*` in `Ref2VA` `<Picture 2>`) or **empty-scene subject erasure** (pairing a character-occupied `<Picture 1>` with an unoccupied version of the same set in `<Picture 2>`) | Switch `Ref2VA` to **self-reference `<Picture 1>` in both slots** (or strip studio backdrop explicitly in `subject_definitions` + `retention_analysis`) and re-render. |
| **Low `dino_intra_min` or `face_intra_min` / `face_anchor_best`** | Subject/face morphing mid-clip or drifting from `REF-*` | Inspect full-res mid-frame crops and `Qwen3-VL` audit first (avoid false positives on fast reveals, extreme side/rear profiles, or wide walking shots). If real drift: strengthen invariant-trait cues in prompt, bind `REF-*` turnaround in `<Picture 2>`, shorten to `<= 8.71s`, or upgrade to 20-step Base `Ref2VA` / `Ref2VA` + `MiniMaxH3AddGuide`. |
| **Low `kf_start_dino` or `kf_end_dino`** | Cached workflow slot (`widgets_values_named` not stripped) or `FL2VA` `S.SS` timestamp mismatch | Strip `widgets_values_named`, verify `S.SS` matches the exact `17k+5` quantized duration, and re-render. |
| **Accidental jump-cut (`boundary_lpips < 0.22` & `boundary_dino > 0.90`)** | Adjacent editorial shots share overly similar framing/angle | Regenerate Shot B's keyframe with contrasting shot size or camera angle (Wide ↔ CU, Reverse, Profile) and re-render Shot B. |
| **Cross-clip `luma_jump` / low `cross_clip_style`** | Exposure or palette drift across shots in the same scene | Verify `[STYLE_TAG]` and `REF-*` conditioning; color-match in post / shared Adjustment Clip, or re-render outlier clip. **FFmpeg saturation rule:** always use `hue=s=<factor>` (linear YUV scaling) rather than `eq=saturation=` (which shifts TV-range shadow chroma non-linearly and overshoots), and always re-grade from the ungraded raw source rather than stacking passes. |
| **`Qwen3-VL` `WARN`/`FAIL` (extra limbs, prop teleport, backdrop swap)** | Semantic/anatomy/continuity error missed by embeddings | Fix the cited frame/prompt/anchor issue and re-render the affected clip, then re-run `check_clip_consistency.py` on the updated clip + its neighbors. |

- **Interactive ComfyUI QA Nodes (Optional Graph Inspection):** All backing node packs are installed locally for ad-hoc visual inspection inside ComfyUI: `VHS_LoadVideo` → `VQ_TemporalConsistency` / `VQ_MotionSmoothness` / `VQ_DOVERQuality` (`ComfyUI-VideoQuality-Metrics`), `FaceAnalysisModels` + `FaceEmbedDistance` (`comfyui_faceanalysis`), `Dino_Score-🔬` (`ComfyUI-Image-Evaluation`), `ImageSimilarityScores` (`similarity-score`), and `AILab_QwenVL_Advanced` (`ComfyUI-QwenVL`).

### 3. Required Nodes & Models Summary (From-Scratch Reinstall)

Full versions, exact filenames, post-install patches (`openai-clip`, `laion_nodes.py` relative import), and a one-shot QA model prefetch script live in **[requirements_and_setup.md](./references/requirements_and_setup.md)**. Core inventory:

- **7 ComfyUI Custom Node Packs:** `ComfyUI-MiniMaxH3Mod`, `ComfyUI-VideoQuality-Metrics`, `comfyui_faceanalysis`, `ComfyUI-Image-Evaluation`, `similarity-score`, `ComfyUI-QwenVL`, `comfyui-videohelpersuite`.
- **Core Generation Models (`ComfyUI/models` or `ComfyUI-Shared/models`):** `minimax_h3_ref2va_pruned_int8_convrot.safetensors`, `minimax_h3_fl2va_pruned_int8_convrot.safetensors`, `pika_h3_flex_ref2va_v1_bf16.safetensors`, `pika_h3_flex_fl2va_v1_bf16.safetensors`, `minimax_h3_fl2v_turbo_8step_v1.0_comfyui_bf16.safetensors`, `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`, `minimax_h3_video_vae_int8_convrot.safetensors`, `minimax_h3_audio_vae_fp32.safetensors`.
- **Hero Upscalers (Recommended):** `minimax_h3_latent_upscaler_3d_conv_v1_fp16.safetensors`, `seedvr2_7b_int8_convrot.safetensors` (default hero; fast fallback: `seedvr2_3b_int8_convrot.safetensors`) + `seedvr2_ema_vae_fp16.safetensors`.
- **Consistency QA Models:** `models/LLM/Qwen/Qwen3-VL-4B-Instruct/` (default native BF16; optional `Qwen3-VL-8B-Instruct-FP8/`), `models/insightface/models/buffalo_l/`, `~/.cache/video_quality_metrics/dover/DOVER.pth`, plus cached `RAFT-Small`, `Swin-T`, `R3D-18`, `facebook/dinov2-base`, `facebook/dino-vits16`, `openai/clip-vit-base-patch16`, OpenAI CLIP `ViT-B/32`, and `lpips` AlexNet.
- **Verify anytime:** Run [verify_environment.py](./scripts/verify_environment.py) via ComfyUI's `.venv` Python.

## Single-Clip Workflow

1. **Preflight local ComfyUI:**
   - Call `server_info` and `system_stats` to confirm `127.0.0.1:8188` is up and check `vram_free` (call `free_memory(unload_models=True)` if `< 12 GB` free).
   - Use `search_templates(query=..., exclude_api=True)` to pick the local OSS template matching the mode (`Ref2VA`, `FL2VA`/`I2VA`, or `T2VA`).
   - Run `fetch_template` to save the workflow JSON to a scratch path, then run `workflow_models` to confirm all required weights are `"present"` (never silently route to paid API nodes).
   - **Shared-model path check:** If `local_check` or `workflow_models` reports expected local weights missing after `launch_comfyui`, check for a separate shared models directory (e.g., `ComfyUI-Shared\models\`) and restart with `restart_comfyui(extra_args=["--extra-model-paths-config", "<path-to-yaml>"])` before re-downloading anything.

2. **Generate & stage reference images (when needed):**
   - **Always use `image-generator` for final character, prop, location, and keyframe assets** (style-agnostic, native `~1.0 MP` / `1344×756` — feeds both `0.6 MP` drafts and `1.0–1.5 MP` hero passes cleanly). Optional low-res local ComfyUI images (`832×480`–`960×544`, e.g., `z_image_turbo_bf16` / `krea2_turbo`) may be used **solely** for throwaway framing/blocking/angle sketches under `<scratch>/blocking_sketches/` (`SKETCH_` prefix) — **never** place them in `anchors/` or `keyframes/`, upload them for video renders, or include them in the finished film.
   - Invoke `image-generator` to create concrete start/end keyframe anchors (for `I2VA`/`FL2VA`/`L2VA`; chain `kfB` off `kfA` for locked camera/layout) or character/subject + scene anchors (for `Ref2VA`).
   - **Image-generator guardrails:** Pass at most **3** `ImagePaths` per call, and launch at most **1–2 concurrent `image-generator` subagents** at once (3+ regularly triggers HTTP 503 capacity errors).
   - Upload reference images to ComfyUI's input folder with `upload_file(paths=[...], overwrite=True)`. When uploading revised versions of an existing keyframe or clip, use **unique revision filenames** (e.g., `S24_kf_midnight.jpg`, `24_S26_v2.mp4`) so ComfyUI input caches never collide.

3. **Configure slots & write the MiniMax-H3 prompt:**
   - Inspect tweakable slots with `list_workflow_slots` and apply edits with `set_workflow_slot(overrides=["ADDR=VALUE", ...], stdout=False)` — **always pass `"ADDR=VALUE"` strings**, never `{address, value}` JSON dicts (e.g., `["114.image=foo.jpg", "92.filename_prefix=video/clip"]`):
     - Set `LoadImage` slots (e.g., `149.image`, `150.image` for `Ref2VA`; `114.image` + wired `last_frame` `LoadImage` for `FL2VA`) to the uploaded filenames.
     - Set `ResolutionSelector` to the project's target aspect ratio (e.g., `16:9`, `9:16`, `2.39:1`, `4:3`, `1:1`) and megapixels within **0.4–0.7 MP** (e.g., `0.6`) for `draft` — or **0.25–0.35 MP** (`124–141f`, `PREVIZ_` prefix in `clips_previz/`) when running a quick `previz` iteration — and duration (`PrimitiveFloat` seconds) to **5–8.5** (or `10–13` for longer single-pass `Ref2VA` monologues).
     - Draft the prompt using the **`h3-prompt-writing`** skill (or the matching MiniMax H3 style skill) and the **Prompt Writing (Official MiniMax-H3 Guides)** section below so the structure matches the mode and `S.SS` matches the true quantized clip duration.
     - **Critical JSON cloning & Windows scripting rule:** If editing/cloning workflow JSONs programmatically via Python instead of `set_workflow_slot`, **strip `widgets_values_named` from every node** — ComfyUI prioritizes `widgets_values_named` over `widgets_values` and will silently return cached outputs from the template if it is left behind. On Windows/PowerShell, write multi-line Python scripts to scratch `.py` files instead of inline `python -c '...'` whenever prompts contain `<Picture N>` tags (PowerShell parses `<` as a redirection operator) or nested quotes.
   - Always run `list_workflow_slots` (spot-check) and `validate_workflow` after editing, confirming `valid: true` and `spends_credits: false`.

4. **Execute asynchronously, run automated QA & deliver preview:**
   - Submit with `run_workflow(wait=False, workflow_path=...)`.
   - Poll with `job(action="wait", prompt_id=..., timeout_seconds=90)` (repeating if `timed_out: true`, or using a `schedule` timer for multi-minute queued batches; never re-submit an in-flight job).
   - Download outputs with `fetch_outputs(prompt_id=..., out_dir=...)`, rename to a clean filename *first*, and only **after** renaming run `preview_media(media_path=..., grid="4x3", inline_image=true)` (never rename and preview in parallel on Windows).
   - **Pre-handoff local consistency check & self-correction:** For `previz` clips (`clips_previz/`), skip QA and `free_memory` so H3 weights stay warm in VRAM, and record the seed for promotion to `draft`. For `draft` and `hero` clips, call `free_memory(unload_models=True)` if VRAM is tight, run [check_clip_consistency.py](./scripts/check_clip_consistency.py) (`--clips "<clip.mp4>" --run-vlm flagged`), and inspect the contact sheet with `read_file`. If QA flags flicker, unintended mid-clip cuts, drift, or missed keyframe landing, apply the matching correction from the playbook above (up to 2–3 retries) before presenting the clip.
   - Return clickable `file://` links to the `.mp4`, contact sheet, QA summary (if any corrections were applied), and any generated reference images, and ask whether the user wants to iterate on the draft or run a **hero pass** (latent upscale, SeedVR2 upscale, or 20–30 step base MiniMax H3).

## Prompt Writing (Official MiniMax-H3 Guides)

Prefer the **`h3-prompt-writing`** skill (and any matching MiniMax H3 style skill listed in the Scope Router) for MiniMax H3 / Pika H3 Flex prompts. Always follow the official MiniMax-H3 prompting guides when writing video/audio prompts (applies to both Pika H3 Flex drafts and MiniMax H3 base hero passes):

- **Base modes (`T2VA` / `I2VA` / `FL2VA` / `L2VA`):** [Official MiniMax-H3 Prompt Writing Guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_base_en.md) — bundled locally at [VIDEO_PROMPT_WRITING_GUIDE_base_en.md](./references/VIDEO_PROMPT_WRITING_GUIDE_base_en.md). Read the local reference before writing multi-shot, keyframe, dialogue, or complex audio prompts.
- **Full-Reference mode (`Ref2VA` / `R2V`):** [Official MiniMax-H3 Full-Reference Guide](https://huggingface.co/MiniMaxAI/MiniMax-H3/blob/main/docs/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md) — bundled locally at [VIDEO_PROMPT_WRITING_GUIDE_ref_en.md](./references/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md). Shares the base guide's shot, camera, speaker/dialogue, on-screen text, and sound rules.

### 1. Base Mode Format (`T2VA` / `I2VA` / `FL2VA` / `L2VA`)

Use this format for `video_pika_h3_flex_t2v`, `video_pika_h3_flex_fl2va`, `video_minimax_h3_t2v`, and `video_minimax_h3_i2v`.

- **Part 1 — Alignment instruction** (must be line 1, followed by one blank line; `N` = final shot index, `S.SS` = actual `17k+5` quantized clip duration to exactly two decimal places — see table above):
  - **T2VA:** Omit Part 1; start directly with `integrated_multimodal_description:`.
  - **I2VA:** `For the target video, at 0.00 seconds into the target video, <Picture 1> (from [Shot 1]) is fully referenced.`
  - **FL2VA:** `How the reference pictures align with the target video — Picture 1 (from Shot 1) aligns with the 0.00-second mark of the target video; Picture 2 (from Shot N) aligns with the S.SS-second mark of the target video.`
  - **L2VA:** `How the reference pictures align with the target video — <Picture 1> (from [Shot N]) aligns with the S.SS-second mark of the target video.`
- **Part 2 — Three core fields:**
  ```text
  integrated_multimodal_description: [Shot 1] ...

  overall_soundscape: ...

  non_diegetic_music: ...
  ```
- **Keyframe paths:**
  - **I2VA:** first-frame anchor (`<Picture 1>` at `0.00s` in `[Shot 1]`) -> action onset -> continuous development -> result/reaction; preserve identity, clothing, colors, objects, and spatial layout.
  - **FL2VA:** first-frame state -> observable intermediate changes -> progressively narrowing differences -> last-frame state. Prefer a single shot (`[Shot 1]`) for smooth interpolation unless multi-shot is explicitly requested; land on `Picture 2` by the end of `[Shot N]`.
  - **L2VA:** plausible preceding state -> explicit action and transition path -> gradual convergence -> last-frame landing on `<Picture 1>` in `[Shot N]`.

### 2. Full-Reference Mode Format (`Ref2VA` / `R2V`)

Use this format for `video_pika_h3_flex_ref2va` and `video_minimax_h3_r2v` (see [VIDEO_PROMPT_WRITING_GUIDE_ref_en.md](./references/VIDEO_PROMPT_WRITING_GUIDE_ref_en.md) for full details):

- Six sections in order:
  1. `subject_definitions:` — define `<Subject N>` for reusable characters/scenes/styles (cite source `<Picture N>` inside `<Subject N>` instead of creating a standalone `<Picture N>` unless it is a concrete frame/storyboard anchor; also define `<Video N>` / `<Audio N>` when used). Explicitly note elements to preserve and avoid unwanted reference studio backdrops.
  2. `summary:` — short English paragraph starting with a bracketed task-type prefix (`[reference generation]`, `[keyframe completion]`, `[video editing]`, `[video continuation]`, `[audio reuse]`, `[audio reference]`, joined with ` + ` when combined).
  3. `retention_analysis:` — one line per label using fixed markers (`fully_preserved`, `partially_preserved`, `attribute_transfer`, `weak_reference` for visuals; `fully_copy`, `partially_copy`, `reference`, `weak_reference` for audio).
  4. `detailed_description:` — establish overall style in 1–2 English sentences *before* `[Shot 1]` (unlike Base mode, where style follows `[Shot 1]`), then describe shots in playback order (~350–500 words for generation), using `<Subject N> (Sx)` when a referenced subject speaks.
  5. `overall_soundscape:`
  6. `non_diegetic_music:`

### 3. Shared Rules (Base & Full-Reference)

- **Shots & cuts:** Start `[Shot 1]` with style (e.g., `Live-action, cinematic`, `2D-animated`, `3D CG`, `claymation`, `watercolor`, `vintage film`) and initial composition (in Base mode) and **no timestamp**. Start later shots with sequential numbers and strictly increasing cut timestamps inside clip duration: `[Shot 2] At 00:03.500, the camera cuts to...` (or `the shot cuts to` / `transitions to` / `changes to` / `switches to`). Prefer camera motion over a cut for small distance/angle shifts.
- **Camera motion (`Motion Type + Amplitude + Speed` in natural English prose, never stacked tags):**
  - Motion types: `Zoom In / Zoom Out`, `Push In / Pull Out`, `Pan Left / Pan Right`, `Truck Left / Truck Right`, `Tilt Up / Tilt Down`, `Pedestal Up / Pedestal Down`, `Arc Shot`, `Tracking Shot`, `Static Shot`, `Shake Slightly / Shake Strongly`, `POV`, `Roll Clockwise / Roll Counterclockwise`.
  - Optional amplitude (`with small amplitude`, `with large amplitude`) and speed (`at slow speed`, `at fast speed`); omit medium amplitude and normal speed.
  - Example: `The camera pushes in with small amplitude at slow speed toward the folded letter in her hands.`
- **Speakers, dialogue, singing & voiceover:**
  - Assign stable IDs `(S1)`, `(S2)` only to vocalizing sources (unison: `(S1,S2)`); keep IDs consistent across shots. Establish visual/vocal traits outside `<d>` on first appearance.
  - Inside `<d>`, put only the language tag and verbatim user-provided words/punctuation (do not translate or rewrite): `<d>[English] I get off at the next station.</d>`.
  - Voiceover: use `says in an off-screen voiceover:` and immediately after `</d>` state that the on-screen character's lips remain closed (e.g., `while his lips remain completely closed`).
  - Use `<scenetrans>` at both connecting points + an explicit continuity phrase (e.g., `continues seamlessly across the cut`) when a line crosses a cut; use `<cutoff>` when speech is truncated at clip end.
- **On-screen text:** Enclose visible signs, banners, labels, subtitles, or neon text in English double quotes `"..."`, preserving original text and punctuation verbatim without translation.
- **Positive phrasing & micro-scale prop restraint:** Never describe unwanted particles or motion negatively (e.g., *"no falling ash"*, *"no rain"*, *"no sparks"*) — video models frequently hallucinate the named element. Describe the desired state positively instead (*"still, clear night air; motionless ash settled on the ground"*), or use locked `FL2VA` (`first_frame == last_frame`) if `Ref2VA` persists in inventing environmental motion on a static composition. Similarly, avoid forceful motion adjectives (*"vigorously"*, *"prominently"*) on tiny distant objects (`~4–8 px` tall in a wide/aerial shot) — H3 frequently **inflates tiny props 2–4× larger** to visibly satisfy the prompt; inspect zoomed 1:1 crops and use locked-tripod compositing when strict miniature scale must hold.
- **`overall_soundscape`:** 1–4 English sentences in one continuous paragraph covering ambient, physical action, and non-verbal human sounds across the clip. Never repeat dialogue, singing, or diegetic music here. Use `N/A` only when explicit complete silence is requested. For multi-shot films using a separate `A2` scene ambience bed (see [multi_clip_production.md](./references/multi_clip_production.md)), favor dry, close, action-synced spot foley and keep continuous background wash subtle on dialogue shots.
- **`non_diegetic_music`:** 1–3 English sentences describing audience-only score by instrumentation, tempo, rhythm, and dynamic changes — do not use abstract mood words or explain emotional function. Put diegetic music (radio, singing, instruments) in the main visual description. Use `N/A` when there is no score.

### 4. In-Workspace Prompt Tracking (Model-Scoped)

- **Never rely solely on scratch workflow JSONs for prompt provenance.** Per-conversation `scratch/` directories are fragile and hard to browse or diff.
- **Recommended layout:** Save every active clip's exact prompt inside the project workspace under `prompts/clips/<model>/<scene>/<NN_Sxx_slug>.md` — for MiniMax H3 / Pika H3 Flex, use **`prompts/clips/minimax-h3/<scene>/<NN_Sxx_slug>.md`** (with a `README.md` index table). Grouping by `<model>` lets future ports or A/B conversions for other video models live cleanly beside `minimax-h3/`.
- **Suggested format:** YAML frontmatter recording `shot`, `scene`, `clip_file`, `model`, `mode`, `duration_s`, `resolution`, `fps`, `audio`, `seed`, `ref_images`, `ref_audios`, and `source_workflow`, followed by the verbatim prompt text.
- Whenever a clip is rendered or revised, update its matching `prompts/clips/<model>/` file alongside `edit_order.md` and `render_log.json`.
- **When retrofitting prompts from existing ComfyUI workflow JSONs:** Handle all three layouts — (1) API format (`MiniMaxH3*.inputs.prompt`, following linked `[node_id, slot]` sources), (2) UI linked format (`MiniMaxH3*` `prompt` input linked to `PrimitiveStringMultiline`), and (3) UI inline/subgraph format (`widgets_values[0]` on `MiniMaxH3*` inside `nodes` or `definitions.subgraphs`). Exclude `audio_vae` when collecting `ref_audios` links.

## Git & Large Media Hygiene (GitHub / Git LFS)

- **Configure Git LFS before committing media:** For any project backed by Git/GitHub, run `git lfs install` and track `*.mp4` and `*.wav` in `.gitattributes` (`git lfs track "*.mp4"` and `git lfs track "*.wav"`) so large video/audio files don't hit GitHub's 100 MB file limit or bloat clone history.
- **Ignore previz, drafts, previews, and archives:** Add `clips_previz/`, `clips_draft/`, `*_preview.mp4`, `archive/`, and `**/archive/` to `.gitignore` to avoid burning through GitHub's 10 GB LFS storage / 10 GB/month bandwidth quota on throwaway renders.
- **Retroactive cleanup (if already committed):** If drafts/previews or large `.mp4`/`.wav` files were already committed without LFS, strip ignored paths from history (`git filter-branch` or `git filter-repo`), run `git lfs migrate import --include="*.mp4,*.wav" --everything`, and force-push (`git push --force origin <branch>`).
