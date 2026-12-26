---
name: local-visual-qa
description: >-
  Local-first visual inspection, prop-scale checking, zoomed crop comparison, and structured
  pass/fail rubric auditing for keyframes, reference images, and contact strips using
  Grounding DINO, OpenCV LAB metrics, and local VLMs (Ollama Qwen3-VL-8B/30B-A3B or ComfyUI
  Qwen3-VL-4B/8B). Use whenever inspecting generated images, keyframes, paired kfA/kfB frames,
  or zoomed prop crops locally to minimize cloud VLM / Gemini token usage.
---

# Local Visual QA

Run deterministic computer-vision checks and local Vision-Language Model (VLM) audits **before** escalating to Gemini vision. Only escalate `WARN`/`FAIL` crops or final hero sign-offs to the cloud.

## 3-Tier Inspection Flow

1. **Tier 1 — Deterministic CV (instant, 0 tokens):**
   - OpenCV `LAB` mean/std deltas vs. master anchor (`REF-*`) to catch exposure/grade drift.
   - `Grounding DINO` (`IDEA-Research/grounding-dino-base`) open-vocab object detection for:
     - **Forbidden objects** (hard `FAIL`, e.g. `"walking staff"` in a staff-free scene).
     - **Required objects** (`WARN`/`FAIL` if absent).
     - **Scale drift** — bounding-box area ratio compared against `--ref` (catches diffused props inflating/shrinking across cuts).
   - Automatic **zoomed side-by-side crop strips** (`[REF crop | target crop]`) saved to `--out-dir/crops/`.
2. **Tier 2 — Local VLM Rubric Audit (0 cloud tokens):**
   - Default backend: **Ollama** (`http://127.0.0.1:11434`, default model `qwen3-vl:8b` — fast, 100% VRAM-resident on RTX 4080 16 GB; optional `qwen3-vl:30b-a3b` MoE for deep single-image escalations when VRAM is free).
   - Fallback backend: **Transformers** (loads local `Qwen3-VL-4B-Instruct` or `Qwen3-VL-8B-Instruct-FP8` from `ComfyUI/models/LLM/Qwen/`).
   - Outputs structured JSON (`verdict`, `checks[]`, `summary`) + Markdown report.
3. **Tier 3 — Escalation to Gemini:**
   - Only read/attach the `WARN`/`FAIL` images or zoomed crop strips from `--out-dir/crops/` when local QA flags something ambiguous or fails.

## Quick Usage

Run via ComfyUI's `.venv` Python (has `torch`, `transformers`, `cv2`, `PIL`, `numpy`, `requests`):

```powershell
# Single keyframe vs. reference anchor using a project rubric
& "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
  "$env:USERPROFILE\.gemini\config\skills\local-visual-qa\scripts\inspect_local.py" `
  --images "keyframes/prologue/P01_kfA.jpg" `
  --ref "anchors/REF-13_alexandria_tower_interior.jpg" `
  --rubric "qa/rubrics.json" --rubric-key "prologue" `
  --vlm-backend ollama --ollama-model "qwen3-vl:8b" `
  --out-dir "experiments/qa_local"
```

### Common Flags

| Flag | Purpose |
| :--- | :--- |
| `--images <paths...>` | One or more images/keyframes to audit. |
| `--ref <path>` | Reference/anchor image for LAB color deltas, prop scale ratio comparison, and side-by-side crop strips. |
| `--detect <labels...>` | Ad-hoc Grounding DINO labels to detect/crop (e.g., `"bronze bell" "lantern"`). |
| `--forbidden <labels...>` | Labels that trigger a hard `FAIL` if detected above `--box-threshold`. |
| `--required <labels...>` | Labels that trigger a `FAIL` if missing. |
| `--check <questions...>` | Ad-hoc yes/no rubric checks sent to the local VLM. |
| `--rubric <json>` / `--rubric-key <key>` | Load reusable project checks, forbidden/required labels, and scale tolerances from a JSON file. |
| `--vlm-backend` | `ollama` (default), `transformers` (uses ComfyUI's local `Qwen3-VL`), `auto` (tries Ollama, falls back to Transformers), or `off`. |
| `--ollama-model` | Ollama vision model tag (default: `qwen3-vl:8b`; pass `qwen3-vl:30b-a3b` for deeper single-image audits when VRAM is free). |
| `--scale-tol <float>` | Allowed relative bounding-box area drift vs. `--ref` before `WARN` (default: `0.45`). |
| `--box-threshold` | Grounding DINO confidence threshold for general detections (default: `0.30`). |
| `--forbidden-threshold` | Higher threshold for `forbidden` objects (default: `0.45`) to avoid wide-shot false positives (e.g., `0.36–0.37` on dark columns/shelves). |
| `--no-detect` | Skip Grounding DINO (faster when running VLM-only or LAB-only checks). |
| `--out-dir <dir>` | Directory for `local_qa_report.json`, `local_qa_report.md`, and `crops/*.jpg`. |

## Rubric JSON Format

Projects keep their own scene/prop rules in `qa/rubrics.json` (never hardcoded inside this skill):

> **Rubric phrasing invariant:** Phrase every `vlm_checks` item affirmatively so **"yes" = `PASS`** (e.g., *"Confirm there is NO walking staff visible."*). Negative phrasing like *"Is there any walking staff visible?"* causes `qwen3-vl` to emit `FAIL: No walking staff visible`.

```json
{
  "prologue": {
    "forbidden": ["walking staff", "wooden staff"],
    "required": ["lantern", "open book"],
    "scale_checks": [
      { "label": "brass gear cage", "ref_image": "anchors/REF-05_hero_props.jpg", "max_ratio_diff": 0.45 }
    ],
    "vlm_checks": [
      "Is the character sitting on a backless wooden bench with NO chair back?",
      "Is the open book showing handwritten calligraphy lines (not gears)?"
    ]
  }
}
```

## Notes & Hardware Tips (RTX 4080 16 GB + 128 GB RAM)

- **Keeping Ollama running across sessions/reboots:** Ensure the Ollama daemon is listening on `127.0.0.1:11434` by launching the **Ollama** desktop app from the Start Menu (or running `ollama serve` in a terminal). If it isn't running, `--vlm-backend auto` automatically falls back to ComfyUI's local Transformers `Qwen3-VL-4B-Instruct` model.
- **Model selection:** Use **`qwen3-vl:8b`** (`~6 GB`, 100% VRAM-resident, ~20s per rubric audit) as the daily default. Reserve **`qwen3-vl:30b-a3b`** (`~19.6 GB`, spills to RAM on 16 GB VRAM) for deeper single-image escalations when ComfyUI VRAM is free.
- **Avoid `gemma4:26b` / `gemma4:31b` on 16 GB VRAM:** `gemma4:26b` (`26B-A4B`, ~18 GB) was benchmarked on `P01_kfA.jpg` and removed — **4.4× slower** than `qwen3-vl:8b` (`90.9s` vs. `20.6s`) and hallucinated a forbidden walking staff on a wide shot. Dense `gemma4:31b` (~18–20 GB) is even slower under RAM offload.
- **Check ComfyUI queue before GPU QA:** Before running CUDA Grounding DINO or Ollama VLMs, confirm ComfyUI has no running/pending jobs (`job(action="queue")` / `nvidia-smi`). Never call `free_memory` mid-queue; once idle, `free_memory(unload_models=True)` typically frees ~11+ GB VRAM.
- **Ollama `qwen3-vl` API gotchas (Windows `0.40.26`):**
  - **Avoid `format: "json"`:** Grammar-constrained decoding stalls `llama-server`'s single slot on `qwen3-vl:8b`. Prompt for JSON and extract it in code instead.
  - **Expect `<think>` output even with `"think": false`:** `qwen3-vl` thinking builds emit reasoning into `message.thinking`, which consumes `num_predict`. Keep `num_ctx: 8192`, `num_predict: 4096`, and fall back to parsing `message.thinking` if `message.content` is empty.
  - **Hardcoded `--image-min-tokens 1024`:** Ollama upsamples small inputs back to 1024+ vision tokens per image, making CPU/RAM-spilled models (`qwen3-vl:30b-a3b`, ~19.6 GB) take `~46s` per 512 tokens (`>3 min` for 2-image checks). Keep **`qwen3-vl:8b`** (~6 GB, 100% VRAM-resident, 53–92 ms image decode, ~20s rubric audit) as the daily driver.
- **VRAM contention:** If ComfyUI holds VRAM for H3 video rendering, prefer `--vlm-backend ollama` with `--device cpu` for Grounding DINO.
- **Serialize local GPU VLM processes (never run two `transformers` VLMs concurrently on 16 GB VRAM):** Two concurrent `Qwen3-VL-4B-Instruct` processes (`~8.9 GB` each = `~17.8 GB`, e.g. `inspect_local.py` alongside `check_clip_consistency.py`) spill unified CUDA memory over PCIe and stall `10×` slower (`>3 min` vs `~2.2s` sequential load). Always run local GPU VLM batches sequentially in a single queue.
- **Paired `kfA → kfB` static-structure permanence check:** Whenever `kfB` moves a character off or past a foreground structure (gangplank, threshold, table, doorway), add an explicit affirmative `--check` confirming 100% of that static structure's beams/rails remain intact and un-erased in `kfB` (preventing `FL2VA` prop-to-limb morphing).
- **Verify VLM actually ran:** If Ollama stops mid-session, `inspect_local.py --vlm-backend ollama` prints a warning and silently writes `"vlm_backend": "off"` with `rc=0`. Always verify `summary.vlm_backend != "off"` in `local_qa_report.json` after batch runs (and restart `ollama serve` if needed).
- **Scope rubrics to shot framing:** Do not apply full-room or ensemble rubrics (e.g., checking for seated character + desk props or hooded wisps) blindly to macro inserts or single-subject close-ups where those elements are intentionally off-screen.
- If a target prop is tiny (`< 12 px`), inspect the saved crop strip in `--out-dir/crops/` before trusting a single pass/fail.
