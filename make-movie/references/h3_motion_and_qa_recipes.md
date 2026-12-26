# MiniMax H3 / Pika H3 Flex Motion, Keyframe & Local-First QA Recipes

Field-tested fixes for recurring MiniMax H3 and Pika H3 Flex motion, physics, audio, and continuity failure modes across multi-act productions, paired with zero-cloud-token local QA routing.

---

## 1. Local-First Visual & Video QA Routing (Minimizing Cloud Vision Tokens)

1. **Tier 1 & Tier 2 — Local Keyframe Gate (`local-visual-qa` / `inspect_local.py`, 0 cloud tokens):**
   - Before rendering video from new or regenerated keyframes (`Sxx_kf.jpg`, `Sxx_kfA.jpg → Sxx_kfB.jpg`), run `inspect_local.py` via ComfyUI's `.venv` Python to verify OpenCV `LAB` exposure/color deltas against the master anchor (`--ref`), Grounding DINO `--forbidden` / `--required` / prop-scale tolerances, and local `Qwen3-VL` affirmative rubric checks (`--check` / `--rubric`).
   - **Static-obstacle permanence check on `FL2VA` `kfA → kfB` pairs:** Whenever `kfB` moves a character off or past a foreground structure (gangplank, threshold, table, bench, doorway), include an affirmative `--check` confirming 100% of that static structure's beams, rails, and planks remain intact in `kfB`. If `image-generator` accidentally erases part of a static rail when moving the character off it, `FL2VA` interpolates the disappearing rigid wood/stone directly into the character's leg or boot.
2. **Serialize Local GPU VLM Runs on 16 GB VRAM:**
   - Never run two `--vlm-backend transformers` jobs concurrently on a 16 GB GPU (e.g., `inspect_local.py` alongside `check_clip_consistency.py`, or while ComfyUI holds H3 weights in VRAM). Two concurrent `Qwen3-VL-4B-Instruct` instances (`~8.9 GB` each = `~17.8 GB`) spill unified CUDA memory over PCIe and stall `10×` slower (`>3 min` vs. `~2.2s` sequential load). Call `free_memory(unload_models=True)` in `comfy-mcp` before local GPU QA and run local VLM batches sequentially.
3. **Tier 3 — Token-Efficient Cloud Video Escalation:**
   - Escalate to cloud vision (`read_file` with `VideoOptions`) only when local QA flags `WARN`/`FAIL` or when auditing subtle physical gait/motion not captured by static frames:
     - **Silent / foley / action clips:** Use `VideoOptions={"FPS": 2, "MediaResolution": "low", "ContentLayers": ["frames"]}` (~6× fewer tokens than `4 FPS` `medium` `frames+audio` while still exposing 10–12 motion frames per 5–6s clip).
     - **On-camera `<d>` dialogue / lip-sync clips:** Reserve `VideoOptions={"FPS": 4, "MediaResolution": "medium", "ContentLayers": ["frames", "audio"]}` for verifying exact syllable articulation, lip-sync, and reference-audio bleed.
4. **Canonical Slug Permanence Across Re-Renders:**
   - Always preserve the exact canonical clip filename (`NN_Sxx_<canonical_slug>.mp4` / `PREVIZ_NN_Sxx_<canonical_slug>.mp4` matching `prompts/clips/<model>/<scene>/`) when re-rendering a shot. Changing the descriptive slug mid-iteration leaves both the old and new `.mp4` files in `<scene>/`, causing glob-based preview stitchers (`sorted(sc_dir.glob("*.mp4"))`) to silently concatenate duplicate takes of the same shot.

---

## 2. Five Recurring H3 Motion & Physics Failure Modes (and Proven Fixes)

### A. Dialogue Dead-Air Gibberish & Reference-Audio Bleed (`Ref2VA + <Audio N>`)
- **Symptom:** In 6-step distilled `Ref2VA` (`video_pika_h3_flex_ref2va`) conditioned on a `ref_audios` voice clip, leaving `> 2.0–2.5s` of silent pre-speech lead-in or mid-sentence pause causes H3 to hallucinate unscripted prefix murmurs (e.g., `"tomorrow..."` at `1.0s` before a short line) or garbled filler syllables spliced from the voice reference's cadence.
- **Fix:** Match quantized `17k+5` clip duration tightly to spoken word count (`~2.2–2.5 words/sec` for normal dialogue, `~1.8–2.1 words/sec` for hushed/reflective delivery, plus `0.5–0.8s` closed-lip reaction tail — e.g., `5.17s` / `124f` for a 7-word line; `10.83s` / `260f` for a 25-word 3-sentence speech) rather than padding single dialogue shots with multi-second silence.

### B. `FL2VA` Walking Stride-to-Distance Mismatch (Treadmilling vs. Freeze-Stutter)
- **Symptom 1 (Single-keyframe treadmilling):** Unpinned `I2VA` / `Ref2VA` on wide or rear walking shots often keeps background pebbles/rocks nearly stationary while the character executes 6 full strides in place (moonwalking/skating backward across static ground).
- **Symptom 2 (Under-displaced `FL2VA` `kfB` freeze-stutter):** Deriving `kfB` with only `~2–2.5` steps of translation on a locked background over `5.5–6.0s` forces `FL2VA` to take one step, freeze motionless in a split-legged stance for `~1s`, execute an aborted back-foot hover stutter, and freeze again to avoid overshooting `kfB`.
- **Fix:** Calibrate `kfB` ground displacement to natural walking cadence (`~1.0–1.2 strides/sec` → **`5–6` full strides across the path for a `5.17s` / `124f` clip**), and explicitly prompt *"walks continuously at one steady, even, unbroken pace without pausing"*. Alternatively, for short transition beats (`2–3s` of motion), choreograph a **deliberate decelerating stop onto both planted boots** in `kfB` so post-step stillness is physically motivated.

### C. Ghostly Alpha-Dissolve on Doorway / Frame Exits (`FL2VA`)
- **Symptom:** When `kfA` shows a character walking away through a doorway/hall and `kfB` shows the empty doorway after they have exited, `FL2VA` frequently **alpha-fades the character transparent in place** like a vanishing ghost instead of translating them out of frame.
- **Fix:** Keep the departing character **100% solid and opaque walked deeper in perspective** inside the hall/corridor in `kfB` (smaller by natural perspective foreshortening, never erased). `FL2VA` will then translate the solid character physically forward on grounded footsteps.

### D. Mid-Air Frozen 2D Blast Rings & Splayed Cloaks (`FL2VA`)
- **Symptom:** Painting a bright 2D circular magic/shockwave hoop inside `kfB`'s frame border (or posing a cloak horizontally splayed mid-billow in `kfB`) causes the ring to expand to `kfB`'s radius by `~65%` duration and then **park completely frozen in mid-air** alongside a gravity-defying frozen cape for the final `1.2–1.5s`, creating a jarring VFX jump on the outgoing cut.
- **Fix:** Make `kfB` the **post-shockwave settled state**—no 2D circular hoop painted inside the frame (the radial wave has already expanded completely past the outer screen edges, leaving only warm ambient light spill and 2–3 dying outer-corner embers) and clothing draped naturally downward under gravity. If an explicit mid-clip ring shape is required, pin the expanding-ring frame at `~40–50%` duration via `MiniMaxH3AddGuide` (`kfMid`) while landing `last_frame` on the settled post-wave `kfB`.

### E. Multi-Subject Static-Decal Freeze vs. Nocturnal Pull-Out Drift
- **Symptom 1 (Frozen secondary entities in `Ref2VA`):** When a `Ref2VA` shot focuses on a speaking protagonist (`<Subject 1>` + `<Audio 1>`) and mentions background wisps, ghosts, or crowd figures only parenthetically, H3 puts 100% of motion attention on the speaker and freezes the secondary figures pixel-for-pixel like a static PNG cutout.
- **Fix 1:** Promote secondary entities to an explicit **`<Subject 2>`** in `subject_definitions` and `retention_analysis`, and dedicate an active primary clause in `detailed_description` (`"Throughout the entire shot from 0.00s to the end, <Subject 2> continuously curls rising plumes upward while drifting weightlessly sideways..."`).
- **Symptom 2 (Nocturnal-to-daylight bloom & unwanted walking legs on unpinned pull-outs):** Unpinned `Ref2VA` camera pull-outs on starry/moonlit keyframes with a bright moon hotspot can bloom rapidly into sunny daytime exposure mid-clip while making stationary distant hooded wisps grow articulated arms/legs and walk forward.
- **Fix 2:** Attenuate bright upper-edge moon hotspots slightly and build a **deterministic `94% → 100%` Lanczos zoom-out `FL2VA` pair (`kfA_zoom -> kfB_full`)** directly from the single approved night keyframe in OpenCV/PIL (`0` extra `image-generator` calls). Pinning both endpoints locks the starry nocturnal grade and keeps distant figures weightlessly at bay while allowing subtle internal smoke/flame/cloth motion.
