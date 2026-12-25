# Multi-Clip Film & Video Production Playbook

Use this playbook alongside [SKILL.md](../SKILL.md) (and [requirements_and_setup.md](./requirements_and_setup.md) for required nodes/models) whenever a local `make-movie` project spans **multiple cuts** (short films, trailers, commercials, animated stories, explainers, or music videos) that exceed a single 5–9 second generation window and must stay visually consistent across shots.

---

## Standard Project Layout

Keep all assets organized inside the user's project workspace.

### Option A — Compact Layout (Short / Single-Scene Projects, `<= ~12–15` Shots)

```text
<project-root>/
├── storyboard.md           # Living bible: global style tag, anchor prompts, shot list, timing
├── anchors/                # REF-01..REF-N locked master character, prop & location sheets
│   └── anchors_review.md   # Co-located visual review & locked anchor prompts
├── voice_refs/             # VOICE-01..VOICE-N approved 5-10s dry solo audition stems (dialogue projects)
│   └── voice_auditions.md  # Audition notes & locked speaker registry
├── keyframes/              # S01_kf.jpg .. SNN_kf.jpg (+ Sxx_kfA.jpg / Sxx_kfB.jpg pairs)
│   └── keyframes_review.md # Keyframe gallery & prompts for review
├── clips_draft/            # Numbered draft renders: 01_S01_<slug>.mp4 .. NN_SNN_<slug>.mp4
│   └── qa_review.md        # Consistency QA summary & retake notes
├── clips_hero/             # Selective seed re-rolls, 20-step Base H3, or upscales (exact same paths!)
├── score.md                # Optional cue sheet (tempo/meter/key/mood/silence gaps)
├── render_log.json         # Accepted-take metadata: {shot, seed, workflow_path, mode, duration}
└── edit_order.md           # Assembly order sheet for DaVinci Resolve / NLE handoff
```

### Option B — Act/Scene-Organized Layout (Recommended for Multi-Act / Multi-Scene Scripts)

For longer scripts spanning multiple acts and/or scenes, **organize `keyframes/`, `clips_draft/`, and `clips_hero/` into `act<N>/scene<NN>/` subfolders** (or `prologue/`, `act1/scene01/`, etc.) and **co-locate Markdown review and storyboard docs directly inside the folders they describe**:

```text
<project-root>/
├── script.md                       # Source script / treatment
├── storyboard.md                   # Master index: global [STYLE_TAG], cast/prop ledger, links to act/scene docs
├── anchors/
│   ├── anchors_review.md           # Anchor gallery, locked prompts & visual traits (relative links ./REF-*.jpg)
│   └── REF-01_<name>.jpg ...
├── voice_refs/                     # Dialogue projects
│   ├── voice_auditions.md          # Candidate takes, vocal notes & locked VOICE-*.wav selections
│   └── VOICE-<CHAR>.wav ...
├── keyframes/
│   ├── act1/
│   │   ├── scene01/
│   │   │   ├── keyframes_review.md # Scene keyframe gallery, prompts, blocking/prop notes (./S01_kf.jpg)
│   │   │   └── S01_kf.jpg ...      # (+ Sxx_kfA.jpg / Sxx_kfB.jpg pairs)
│   │   └── scene02/
│   │       ├── keyframes_review.md
│   │       └── S09_kf.jpg ...
│   └── act2/
│       └── scene01/ ...
├── clips_draft/
│   ├── act1/
│   │   ├── scene01/
│   │   │   ├── qa_review.md        # Scene QA metrics, VLM notes & retake log (./01_S01_<slug>.mp4)
│   │   │   └── 01_S01_<slug>.mp4 ...
│   │   └── scene02/
│   │       ├── qa_review.md
│   │       └── 09_S09_<slug>.mp4 ...
│   └── act2/ ...
├── clips_hero/                     # Mirror the exact act/scene subfolder & filename structure for 1-click NLE relink!
├── clips_previz/                   # Per-scene previz clips + <scene>_previz_preview.mp4
├── clips_draft/                    # Per-scene draft clips + <scene>_draft_preview.mp4
├── clips_hero/                     # Per-scene hero clips + <scene>_hero_preview.mp4
├── score.md                        # Optional cue sheet (tempo/meter/key/mood/silence gaps)
├── render_log.json                 # Accepted-take metadata: {shot, seed, workflow_path, mode, duration}
└── edit_order.md                   # Master assembly sheet linking directly to each clip's act/scene path
```

- **Why co-locate Markdown files in each folder?** Opening `keyframes/act1/scene02/keyframes_review.md` or `clips_draft/act1/scene02/qa_review.md` lets the user inspect prompts, images, QA scores, and clip links right beside the media in one folder using clean relative links (`./S09_kf.jpg`, `./09_S09_slug.mp4`) instead of hunting through a single massive file or flat directory. For very long scripts, you can also split act-level shot breakdowns into `keyframes/act1/act1_storyboard.md` linked from root `storyboard.md`.
- **Script & NLE compatibility:** Keep globally ordered zero-padded prefixes (`01_S01_<slug>.mp4` … `NN_SNN_<slug>.mp4`) even inside nested act/scene folders, mirror the exact subfolder paths in `clips_hero/`, and link each clip's real path in `edit_order.md`. **Active-only `keyframes/` hygiene:** move any cut or superseded keyframes into `keyframes/archive/` (and cut clips into `<scratch>/archive_cut_clips/`) immediately so batch QA and preview scripts never pick up stale shots. All `make-movie` scripts (`check_clip_consistency.py`, `audit_audio_tails.py`, `build_act_previews.py`) support both flat and nested `act*/scene*/` folders automatically.

Use `<Artifact Directory>/scratch/` for temporary workflow JSONs, `jobs_tracker.json`, `archive_prev/` (backups before overwriting any approved keyframe/clip), audio listening chunks, and contact sheets (`preview_Sxx.png`).

---

## Phase 1 — Treatment, Timing & Storyboard (`storyboard.md`)

1. **Lock Aspect Ratio & Global Style Tag (`[STYLE_TAG]`):**
   Confirm target **aspect ratio** upfront (`16:9`, `9:16`, `2.39:1`, `4:3`, `1:1`) so `image-generator` framing, `ResolutionSelector`, and `edit_order.md` delivery dimensions match throughout. Define a reusable 1–2 sentence visual specification appended to *every* anchor and keyframe prompt: medium/stock (e.g., 16mm film, 2D cel animation, claymation, anamorphic digital), lens character, color palette, lighting contrast, target aspect ratio, and clean-frame guardrails (`no text overlays, no watermarks` — plan **title cards, lower-thirds, and end credits as NLE overlays**).

2. **Define Master Anchor Sheets (`REF-01` – `REF-N`, typically 4–8 images):**
   - **Protagonist / Co-Stars:** Multi-view turnaround sheet (front, three-quarter, side profile) on a clean neutral backdrop so wardrobe, face, and silhouette stay locked across angles.
   - **Hero Props:** Single styled still-life grouping recurring tactile props.
   - **Core Locations:** Wide empty establishing shots of each recurring setting (locked lighting, time of day, architectural motifs).

3. **Design Beat-Sized Shots (`4–8s` timeline slots), Cut Contrast & Route Modes:**
   Every shot must fit comfortably inside H3's RTX 4080 safe window (`5.0–8.71s` rendered):
   - **Enforce Shot-to-Shot Cut Contrast (Anti-Jump-Cut Rule):** Because AI video generators rarely merge two adjacent clips seamlessly across a similar camera setup, small temporal shifts in line art, lighting, proportions, or background geometry become glaring jump-cuts when two consecutive shots share a similar view. **Avoid cutting between adjacent shots with similar framing, camera angle, or location composition.** Plan deliberate visual contrast across *every* cut by alternating **shot size** (Wide ↔ Close-Up / Insert), **camera angle & axis** (Front 3/4 ↔ Reverse Angle / Over-the-Shoulder / Side Profile / Low-Angle / High Aerial / Overhead), or **environment** (Interior ↔ Exterior).
   - **Script vs. Storyboard Camera Rule (1 Move + 180° Axis):** Keep `script.md` camera notes light and motivational (e.g., *"reveal the valley behind her"*, *"linger on the charm"*) so dialogue stays readable and angles stay flexible. Lock concrete camera specs in `storyboard.md` per shot: shot size, angle/elevation, lens/DoF feel, **180° screen-axis side & travel direction** (e.g., *landmark left, ship right, travel L→R*), and **one clean camera move per shot** (or `Static Shot` for heavy dialogue/acting — never stack conflicting moves inside a 5–13s clip).
   - **`Ref2VA` (`<Picture 1>` = shot keyframe, `<Picture 2>` = master anchor *or* `<Picture 1>` self-ref):** Best for character acting, camera moves/orbits, performance, environmental motion, and scenes needing strict identity lock. **Two `<Picture 2>` traps:** (1) passing a `REF-LOC-*` image framed at a different spot/angle as `<Picture 2>` can cause `Ref2VA` to open on the anchor location and **hard-cut mid-clip** to `<Picture 1>`; (2) pairing a **character-occupied** `<Picture 1>` with an **unoccupied** wider shot of the same location in `<Picture 2>` causes `Ref2VA` to smoothly **fade/erase the character out of frame** near the end of pull-outs or holds. When `<Picture 1>` already locks the setting (wides, establishing shots, departures, or pull-outs behind a character), **self-reference `<Picture 1>` in both slots**.
   - **Duration headroom & speaking-rate budget:** Budget **`~2.2–2.5` spoken words/sec** for brisk dialogue and **`~1.8–2.1` words/sec** for slow, reflective first-person narration/V.O., plus `0.5–1.0s` of action/reaction tail when sizing slots (split long speeches across contrasting cuts rather than rushing H3; test unusual proper nouns with phonetic spelling inside `<d>` if mispronounced). Leave **`~1.5–2.5s` of pure visual/ambient lead-in** at the start of a new scene before overlaying opening V.O. so the location and mood can breathe, and measure exact active speech bounds (`silencedetect` / amplitude threshold) so V.O. clears adjacent diegetic dialogue by `>= 1.2s` and lines land cleanly on intended shot cuts. Pad clip length by `+0.7–1.2s` over the timeline slot for clean NLE edit handles (e.g., render `8.5` → `8.71s` for an `8.0s` slot; `5.0` → `5.17s` for a `4.0s` slot), leave `0.3–0.8s` of closed-lip/reaction tail after the final syllable, and add `+2–4s` of clean un-faded motion/ambience tail on act- or film-closing shots for an optional post fade-out.
   - **`FL2VA` (Start Keyframe `kfA` → End Keyframe `kfB`):** Best for *within-shot* controlled visual transformations, dramatic reveals, camera tilts/pans between two specific states, and timed mid-clip hits. Match the H3 `17k+5` frame grid (e.g., `8.0` → `8.00s` exact) so both endpoints land cleanly without cutting off the payoff. When an `FL2VA` shot needs to cut smoothly on active motion into the next shot (avoiding `FL2VA`'s `~1.2–1.5s` deceleration/freeze tail), render **1–2 grid steps longer** (up to `15.08s` / `362f` single-pass — *never* with `MiniMaxH3ContextWindows`) and trim `Out` early at peak motion.
   - **Unbroken Long Takes (`> 9s`, continuous action without cuts):** For `9–15s` (`226–362f`) **`FL2VA`**, run single-pass with the INT8 video VAE (*do not* attach `MiniMaxH3ContextWindows`, which causes a mid-clip double-loop). For `9–15s` **`Ref2VA`/`I2VA`** single-speaker or action beats, use `MiniMaxH3ContextWindows` if needed (avoid unpinned multi-speaker `<d>` scripts across overlapping windows — seam collisions swap lines and garble words). For `> 15s`, chain `Ref2VA` + `MiniMaxH3AddGuide` (`22–39f` tail clip + audio overlap at `frame_idx: 0`, keeping `REF-*` anchors or `ComfyUI-MiniMaxH3Mod` RefMods active) so motion momentum and identity hold without a freeze-tail seam (see [SKILL.md](../SKILL.md)).

4. **Choose Audio & Dialogue Strategy Early (Prompt User When Dialogue Spans Clips):**
   - **Default for Recurring Dialogue — External Cloned TTS + Audio-Driven Video / Lip-Sync:** Generate all character dialogue stems *first* using a locked voice profile per character (local **Chatterbox TTS** templates `audio-chatterbox_tts` / `audio-chatterbox_tts_dialog`, Gemini TTS, or ElevenLabs) so voice timbre/accent never shifts between shots. Drive talking shots with `video_ltx2_3_ia2v` / `video_ltx2_3_id_lora` or `video_humo`, or render H3 with closed-lip VO cues / follow with a lip-sync pass (`api_minimax_h3_max_lipsync` / `api_veed_lipsync_2_0`), then mix clean dialogue stems + foley + score in the NLE. *(Avoid `video_wan2_1_infinitetalk` `two_speakers` for stylized/3/4 non-human casts: slow `~18 min/15s` angle, `25 fps` mismatch vs `24 fps`, untrimmed chunk overlaps, weak puppet lip movement. Always confirm disk budget before downloading multi-GB weights for an untested PoC.)*
   - **Optional Alternatives (ask the user before locking Phase 1/3):**
     - **Native single-pass `Ref2VA` (`<Audio N>`):** Best when organic H3 facial acting/lip-sync outweighs strict vocal cloning. Supply one clean 5–10s solo voice clip per character via `MiniMaxH3ReferenceToVideo.ref_audios` (`<Audio N>`), script `<Subject N> (Sx)` + `<d>[Language] ...</d>`, set `non_diegetic_music: N/A`, and prefer 20–30 step Base `Ref2VA` (`video_minimax_h3_r2v`) over Turbo/Flex LoRAs (avoid `ComfyUI-MiniMaxH3Mod` Audio RefMods for speaker cloning, and do *not* split unpinned multi-speaker scripts across `MiniMaxH3ContextWindows`). *Experimental note:* pinning one locked master WAV via `MiniMaxH3AddGuide` (`frame_idx: 0`) + `ContextWindows` across camera angles holds exact sync (`~3–4 min/15s` at `864×480` 4-step Turbo) but remains unvalidated for final visual quality — treat as an opt-in experiment, not default.
     - **Hybrid Native H3 + Post Voice Conversion:** Render dialogue natively with `Ref2VA` (`<Audio N>`), then run speech-to-speech voice conversion on the extracted dialogue stems in post to snap timbre to each character's master voice while keeping H3's lip-sync timing.
   - **External master audio track (music videos, pre-recorded narration/VO):** Local H3 does not lip-sync to an external audio file. Avoid dead-center frontal talking/singing — direct around visual storytelling, silhouettes, side profiles, glass reflections, obscuring props (megaphone/mic), choreography, and explicitly write closed-lip cues (`lips remain closed without speaking`) in prompts (or route talking shots through an audio-driven lip-sync model above).
   - **4-Track Audio Continuity Rule (Hybrid Ambience + Native Spot Foley & Loudness Matching):** Native H3 clips vary widely in ambient floor (`-40` to `-55+ LUFS`), causing jarring `10–15 dB` room-tone drops/jumps at hard cuts. Do *not* try to replace all frame-synced spot foley separately — keep H3's native A/V sync for tight impacts/splashes/footsteps, and glue cuts cleanly across `audio/<scene>_ambience/`:
     - **`A1` — Dialogue / V.O. + subtle dry spot foley:** Native H3 audio (use `audio_melbandroformer_audio_separation` or light high-pass/de-noise if baked-in room tone clashes with `A2`), plus locked external V.O./dialogue stems. Because TTS stems routinely swing `4–5 dB` across takes and sit `~8–12 dB` quieter than native H3 diegetic speech, **measure every V.O. stem and diegetic clip with `ebur128`** and level-match them to a unified target (e.g., `~ -20.5` to `-22.5 LUFS`, trimming `-1.5 dB` for hushed/grief beats and gently pulling loud diegetic clips to match).
     - **`A2` — Scene ambience / room-tone beds (highest continuity win):** Never bake a shared background loop starting at `t=0` into individual clips (creates cut-boundary dips and mechanical phrase restarts) — keep `clips_draft/` clips dry `A1` spot foley and strip any stray off-pitch native chimes/ambience that would clash with `A2`/`A3`. Build zero-download, scene-matched seamless **equal-power `60–90s` stereo loops** (`48 kHz` 16-bit WAV, normalized `-30` to `-32 LUFS`) directly from the cleanest non-speech segments of the scene's own rendered H3 clips (or `audio_stable_audio_3_medium`), trimming quiet fade-in heads and slicing out sharp repeating transients (e.g., gull cries, distant shouts) using varied pockets with subtle L/R flips and `±3%` rate variation so there is zero periodicity. Derive **phase-aligned perspective EQ/reverb variants** (e.g., exposed exterior vs. low-passed interior/porch) from the *exact same* underlying bed timeline so interior↔exterior cuts crossfade `1–2s` with smooth cosine S-curve envelopes and zero rhythmic restart, dropping to faint acoustic room-tone (not dead digital zero) on `score_silence` beats. Always audition the stitched mix end-to-end (`read_file` audio) — RMS dB logs hide subtle repeating transients.
     - **`A3` — Spanning / hero spot SFX & recurring motifs (selective):** J/L-cut bridges (cold drafts, footsteps, wind swells, mechanical ticks), replacements for glitchy H3 SFX, and **cross-scene sonic callbacks** (reusing/sculpting a raw ambient motif from an earlier scene to unify recurring entities or themes). **Post-transient impact bridge rule:** when building an `A3` reverb/ring bridge across a cut from an impact inside Clip A (e.g., dropped metal prop or slam), trim **after the initial attack transient** and anchor the decay tail to Clip A's exact native impact timestamp so one physical hit rings across the cut rather than creating a phantom double-hit.
     - **`A4` — Non-diegetic score:** External score cues ducked `-18 to -22 dB` under `A1` dialogue (`non_diegetic_music: N/A` in H3 prompts).
     - **Master Remix & Audition Hygiene:** Export timeline-aligned `*_A2_bed_full.wav`, `*_A3_sfx_full.wav`, and `*_A2_A3_continuous_mix.wav` plus an `ambience_manifest.json`; target unified scene preview loudness (`~ -24 to -26 LUFS`, true peak `<= -3 dBFS`) and **always stream-copy video (`-c:v copy`)** when remixing audio into previews. Because `1080p` CRF 16 hero previews often exceed `100 MB` (above `read_file`'s limit), retain and audition the muxed `<scratch>/<scene>_master_audio.wav` directly via `read_file` (`AudioOptions`) to verify sync, bridges, and foley timing.

5. **Optional Audio / Music-Sync Module** *(only when the project is driven by an audio file)*:
   - Run [analyze_audio.py](../scripts/analyze_audio.py) on the user's audio file (`mp3`/`wav`/`m4a`):
     ```powershell
     python "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\analyze_audio.py" "<path-to-audio>" --slice-dir "<scratch-dir>"
     ```
   - Review its exact duration, estimated BPM / bar length, and RMS energy peaks/drops, and listen to the sliced audio chunks (`read_file` on `chunk_*.mp3`) to verify lyric/VO timing and musical hits.
   - Snap every shot boundary to exact musical downbeats (e.g., 4-bar / 2-bar blocks) or voiceover sentence pauses, noting exact `In → Out` timecodes in `storyboard.md`.

6. **User Review Gate 1:** Present `storyboard.md` (with every image prompt preserved in copyable code blocks) and get user approval before generating images.

---

## Phase 2 — Master Anchor Generation (`anchors/`)

1. Generate `REF-01` – `REF-N` first via `image-generator` subagents.
2. **Concurrency throttle:** Launch at most **1–2 `image-generator` subagents in parallel** (3+ regularly triggers HTTP 503 capacity errors). Retry any failed single shot solo.
3. Save approved images into `anchors/` (`REF-01_<name>.jpg`, etc.) and copy them into the artifact directory if embedding in a review doc.
4. **User Review Gate 2:** Save `anchors/anchors_review.md` right inside `anchors/` (and mirror into an artifact if presenting inline) showing every anchor image alongside its exact prompt. Iterate until every recurring character, entity, prop, and location is locked before generating any shot keyframes.

### Phase 2B — Character Voice Auditions (`voice_refs/`, Dialogue Projects)

Treat voice references like visual master anchors: **audition and lock them before rendering dialogue video clips.**

1. **Generate 3–5 short candidates per speaking character (`5–10s` solo, dry, neutral-to-expressive read, zero music/SFX/heavy reverb):**
   - **New/original character voice:** Use external voice design (e.g., Gemini TTS / ElevenLabs) to audition distinct pitch, age, accent, and cadence profiles from text descriptions — or record clean dry mic takes. *(Local ComfyUI `audio-chatterbox_tts` clones from an existing seed sample rather than designing from text.)*
   - **Promoting a great H3 take:** If an early PoC render nails a voice, extract its speech cleanly (via `audio_melbandroformer_audio_separation` if ambient noise is audible) and trim to `5–10s` dry speech.
   - **Spec:** `48 kHz` (or `24 kHz+`) mono/stereo `.wav`, no overlapping speakers, no clipped peaks, minimal silence at head/tail.

2. **Expected Reliability When Feeding Audition Stems Into Video Generation:**
   - **Highest (`~95–100%` lock) — External TTS (`audio-chatterbox_tts` / `audio-chatterbox_tts_dialog` / Gemini TTS):** Generate *all* dialogue lines from the locked stem first, then drive lip-sync (`video_ltx2_3_ia2v`, `video_ltx2_3_id_lora`, `video_humo`) or post lip-sync.
   - **High (`~90–95%` lock + native H3 acting) — Hybrid `Ref2VA` + Post Voice Conversion (`audio-chatterbox_vc`):** Render organic H3 acting/lip-sync with `<Audio N>`, then run speech-to-speech voice conversion against the locked `voice_refs/VOICE-*.wav` to snap timbre tightly while keeping H3's original timing.
   - **Moderate (`~70–85%` timbre match, best single-pass workflow) — Native `Ref2VA` `<Audio N>` (`ref_audios`):** Bind the clean audition `.wav` as `<Audio N>` for `<Subject N> (Sx)` (`retention_analysis: reference`), set `non_diegetic_music: N/A`, and prefer **20–30 step Base `Ref2VA`** (`video_minimax_h3_r2v`) — 6-step Flex / Turbo LoRAs drift timbre much more noticeably across shots. Expect minor cadence/pitch drift over long films.
   - **Unreliable (avoid):** `FL2VA` (no audio ref input), `ComfyUI-MiniMaxH3Mod` Audio RefMods for speaker cloning (music conditioning only), or noisy/music-backed audition clips (leaks ambience/music into renders).

3. **User Review Gate 2B:** Document candidate `.wav` clips side-by-side in `voice_refs/voice_auditions.md` (character, source tool/seed, brief vocal notes) and lock the user's chosen take as `voice_refs/VOICE-<CHAR>.wav` before Phase 4 dialogue rendering.

---

## Phase 3 — Reference-Conditioned Keyframe Batching (`keyframes/`)

> **Image Sourcing, Resolution & Sketch Isolation Rule (All Visual Styles):** Always generate **final** characters, props, locations, and keyframes with **`image-generator`** (`~1344×756` / `~1.0 MP` native — already exceeds H3's `0.6 MP` draft size and feeds `1.0–1.5 MP` hero passes cleanly; do *not* regenerate higher-res from scratch just to feed ComfyUI, and use a local ComfyUI upscale only if `1440p/4K` or heavy punch-ins are needed). To save vision tokens during review, screen batches with labeled `4×3` contact sheets first and open full-res files only for final approval or small-detail checks. Optional low-res local ComfyUI drafts (`832×480`–`960×544`, e.g., `z_image_turbo_bf16` / `krea2_turbo`) are strictly for **throwaway framing/blocking/angle exploration**: save them *only* under `<Artifact Directory>/scratch/blocking_sketches/` with a `SKETCH_` prefix, **never** copy them into `anchors/` or `keyframes/`, and **never** upload or feed any `SKETCH_*` file into Phase 4 video rendering or the finished film.

Generate storyboard keyframes in reviewable **Act or Scene batches** (typically 4–8 shots per review gate):

1. **Condition every keyframe on locked anchors (while breaking anchor camera lock!):** Pass up to **3** approved anchor images (`ImagePaths` limit = 3) to `image-generator` (choose the most relevant character + co-star/prop + location anchors for that shot). **Crucial anti-jump-cut rule:** When consecutive shots share the same location anchor (`REF-XX`), image generators tend to clone `REF-XX`'s exact wide camera angle verbatim. Explicitly direct a **dramatically different camera angle, lens distance, or reverse perspective** (e.g., *"steep upward worm's-eye view"*, *"high aerial bird's-eye angle"*, *"tight 180-degree reverse close-up"*, *"perpendicular 90-degree side profile"*) and explicitly tell the model *not* to copy the reference's wide camera framing whenever an adjacent shot already used that view.
   - **Subject-Scale Rule (Establishing Push-Ins):** In establishing shots that push toward characters, frame **medium-wide** rather than extreme distant aerials so every named lead stays large enough to retain signature silhouettes (headgear, horns, facial hair, carried props) — tiny subjects morph unpredictably during video generation.
2. **Scene Master Stage & Blocking Ledger (Multi-Shot Shared Spaces):**
   - When multiple consecutive shots share the same physical set (dialogue coverage, group ensemble, tabletop exchange), **never** generate every angle independently from `REF-*` alone — props rotate/resize, characters teleport across boundaries, and unscripted extras appear.
   - Instead, generate **one locked multi-character master stage keyframe** first, and record a short **Blocking & Prop-State Ledger** in `storyboard.md`:
     - Exact left-to-right cast order and total headcount (*"zero unscripted background extras"*).
     - Physical boundaries (e.g., who stands off-set/outside across a clear gap vs. inside).
     - Prop state transitions by shot ID (e.g., *"object open/flat in S03–S06; closed/rolled starting S08"*).
     - **In-Scene Scale-Anchor Keyframes:** Designate one concrete approved shot keyframe as the relative **scale anchor** for any major set landmark or handheld prop (e.g., a fallen statue/bell or handheld instrument) and pass that exact shot keyframe — not just the generic `REF-*` turnaround sheet — whenever regenerating another shot showing the same landmark/prop so scale never shrinks or bloats across cuts.
     - **Anatomical + screen-space handedness** for asymmetric props (e.g., *"tool on anatomical left hip / viewer's right"*).
     - **Multi-stage character transitions** (for characters whose appearance changes mid-story): record the **exact transition shot ID** and invariant traits per stage (eye color, scars, hair, wardrobe) so neither image nor video prompts drift back to a default look.
   - Chain coverage keyframes (`OTS`, `MCU`, reverse angles) **off that master stage keyframe** while **explicitly changing focal length, camera elevation/angle, and depth of field** so geometry and cast stay locked *without* creating a jump-cut.
   - **Surgical Single-Detail Edit Rule:** When editing one localized detail on an already-approved keyframe (eyes, prop color, small artifact), pass **only `[target_kf.jpg]`** to `image-generator` — omit `REF-*` turnaround sheets, which often hijack the subject's pose or framing.
   - **180° Reverse-Angle Blocking & Facing Rule:** When staging a 180° reverse shot from a prior shot, explicitly direct **both** mirrored screen-left/right character positions *and* each character's exact head/torso orientation relative to the camera (e.g., *"both seen strictly from behind, backs of heads and shoulders facing camera, zero faces visible"*), plus any props set down between shots. Visually verify both screen-side mirroring and every character's facing direction before rendering video.
   - **Day-to-Night / Lighting-Shift Pre-Grade Rule:** Image editors lock geometry and darken skies reliably on day-to-night edits, but stay conservative on ground/wall midtones. Rather than burning extra image-gen retries fighting exposure, lock geometry and sky in 1–2 passes, then apply a quick FFmpeg pre-grade (`eq=gamma=...` + `hue=s=...` + `colorbalance=...`) to the keyframe *before* ComfyUI video generation so the render starts from true night exposure.
3. **Chained `FL2VA` pairs (`kfA` → `kfB`, plus optional `kfMid` obstacle waypoint):**
   - Generate `Sxx_kfA` first from the anchors (or scene master stage).
   - Once `Sxx_kfA` is saved, generate `Sxx_kfB` passing `Sxx_kfA` as a reference image so camera angle, furniture/street geometry, lighting, and proportions remain pixel-locked between start and end states *within that single clip*.
   - **Mid-walk / obstacle-avoidance waypoint (`kfMid`):** Whenever a subject must walk around a solid foreground obstacle between `kfA` and `kfB` (e.g., behind a table → in front of it) and `FL2VA` clips straight through it, generate a pixel-locked `Sxx_kfMid.jpg` conditioned on *both* `[Sxx_kfA.jpg, Sxx_kfB.jpg]` placing the subject clearly outside the obstacle, and anchor it at midpoint via `MiniMaxH3AddGuide` on `MiniMaxH3ImageToVideo`.
4. **Adjacent-Cut, Chronology & Physics Audit (Before Review Gate / Rendering):**
   - Never rely on two adjacent clips seamlessly merging across a similar view or slight zoom-in/out; do **not** copy `S(N)`'s camera angle into `S(N+1)` unless a deliberate cross-dissolve or unbroken static-camera effect is explicitly required (chaining off a master stage always requires a strongly contrasting angle/lens).
   - Visually audit **every** consecutive pair `S(N)` (or `S(N)_kfB`) → `S(N+1)` (or `S(N+1)_kfA`) side-by-side **and** verify zoomed character/prop crops against `REF-*` anchors (handedness, silhouette features, solid wall/rail/hull closure with no phantom cutouts, exact cast headcount).
   - Sanity-check **chronological action order**, **screen direction**, and **solid prop physics** (avoid thin, fast-moving free-hanging ropes/cables or complex fragile handoffs when a gravity-hung catenary or clear solid-object lift reads cleaner). If any shot fails, rewrite and regenerate *before* Phase 4 GPU rendering.
5. **User Review Gate 3 (per Act/Scene):** Save a co-located `keyframes_review.md` inside each scene's keyframe folder (e.g., `keyframes/act1/scene01/keyframes_review.md`, or `keyframes/keyframes_review.md` on short projects) linking every generated frame alongside its exact prompt and blocking notes (and mirror in a review artifact when helpful) so the user can review scene-by-scene and approve or request targeted tweaks before GPU rendering starts.

---

## Phase 4 — Model-Grouped Local Batch Rendering (`clips_draft/`)

1. **Preflight & Stage Once:**
   - Call `server_info` + `system_stats`; call `free_memory(unload_models=True)` if VRAM is tight (`< 12 GB` free).
   - Upload all approved anchors (`anchors/*.jpg`) and keyframes (`keyframes/*.jpg`) to ComfyUI in batches using `upload_file(paths=[...], overwrite=True)`. Confirm **zero `SKETCH_*` or `blocking_sketches/` files** are staged or referenced by any render workflow.

2. **Proof-of-Concept Gate (1–2 shots first):**
   - Render 1 representative `Ref2VA` shot and 1 `FL2VA` shot first.
   - Fetch, inspect `preview_media` contact sheets, and confirm prompt adherence, lighting continuity, and `0.55–0.65 MP` quality before launching the remaining shots.

3. **Prompting Best Practices for Multi-Shot Consistency:**
   - **`Ref2VA` Self-Ref vs. Location Anchor:** If `<Picture 2>` is a studio turnaround anchor (`REF-01`, `REF-02`), explicitly strip the backdrop in `subject_definitions` (*"Discard the neutral studio backdrop of `<Picture 2>`"*) AND `retention_analysis` (*"`<Picture 2>` studio backdrop: weak_reference - discarded completely"*). If `<Picture 2>` would be a *location* anchor framed differently from `<Picture 1>` — **or an unoccupied shot of the same location while `<Picture 1>` has a character** — **self-reference `<Picture 1>` in both slots** instead to prevent mid-clip hard cuts or late-clip subject fade-out.
   - **Invariant-Trait Reinforcement:** When a keyframe carries a rare or non-default character trait (e.g., solid pupilless white eyes, scars, missing limbs, cursed markings) that video models tend to "normalize" back to default, append an explicit sentence locking that trait across every frame (e.g., *"IMPORTANT: eyes MUST remain solid luminous pale white pupilless spheres matching `<Picture 1>` in EVERY frame"*).
   - **Positive Phrasing & Static-Lock `FL2VA`:** Avoid negative ("pink elephant") wording like *"no falling ash"* or *"no rain"* in H3 prompts — it often induces the unwanted particles. Describe still air/motionless surfaces positively, or switch stubborn static shots to locked `FL2VA` (`first_frame == last_frame`).
   - **`FL2VA` Exact `S.SS` Alignment:** Always match the `S.SS`-second mark in Line 1 to the actual `17k+5` quantized 24 fps length (see table in [SKILL.md](../SKILL.md)), not the raw float input.
   - **External-Audio Projects:** Set `non_diegetic_music: N/A` and keep `overall_soundscape` to natural foley/room tone so the model stays focused on physical motion (the clip's audio track will be muted in the NLE).
   - **Multi-Shot Ambience Continuity (`overall_soundscape`):** On dialogue shots paired with a separate `A2` scene ambience bed, favor **dry, close, action-synced spot foley** (footsteps, cloth rustle, splashes, breaths) and keep continuous background wash (heavy wind, surf, crowd roar) subtle so `A2` carries the steady room tone without doubling up.

4. **Programmatic Workflow Generation Safety:**
   - When cloning a validated base template across many shots via Python:
     - **Strip `widgets_values_named`** from every node (ComfyUI reads `widgets_values_named` ahead of `widgets_values`, causing silent cache replays of the template's original prompt/images!).
     - Verify representative generated workflows with `list_workflow_slots` and run `validate_workflow` confirming `valid: true` and `spends_credits: false` before queueing.

5. **Model-Grouped Batch Queueing (Major Speedup on 16 GB VRAM):**
   - Queue **all `Ref2VA` shots back-to-back first**, then **all `FL2VA` shots back-to-back second**. This avoids swapping ~19.5 GB UNet weights back and forth between shots (1 swap total instead of 10+).
   - Persist every queued `{shot, target_filename, prompt_id}` into `<scratch>/jobs_tracker.json`.
   - Poll with `job(action="queue")` / `job(action="wait")` or a `schedule` timer; **never re-submit an already-queued or running job**.

6. **Sequential Fetch → Rename → Automated QA & Scene Review:**
   - Download completed clips with `fetch_outputs(prompt_id=..., out_dir="<project>/clips_draft/act<N>/scene<NN>")` (or `<project>/clips_draft` for short single-scene projects).
   - Rename each file cleanly into zero-padded playback order inside its act/scene folder: `01_S01_<slug>.mp4` through `NN_SNN_<slug>.mp4`.
   - **Windows rule:** Finish all `Move-Item` renames *before* calling `preview_media` (never in parallel, to avoid file-lock races).
   - **Automated Consistency QA & Self-Correction Gate (Run Before Human Handoff):**
     1. Free ComfyUI VRAM (`free_memory(unload_models=True)`) and run [check_clip_consistency.py](../scripts/check_clip_consistency.py) across the rendered clips (scans flat or nested `act*/scene*/` folders automatically; write each scene's Markdown summary directly to `clips_draft/act<N>/scene<NN>/qa_review.md` or `<project>/clips_draft/qa_review.md` so reviewers can inspect QA notes alongside the `.mp4` files):
        ```powershell
        & "$env:USERPROFILE\ComfyUI-Installs\ComfyUI (1)\ComfyUI\.venv\Scripts\python.exe" `
          "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\check_clip_consistency.py" `
          --clips-dir "<project>\clips_draft\act1\scene01" --anchors-dir "<project>\anchors" `
          --keyframes-dir "<project>\keyframes\act1\scene01" --cut-boundary-dir "<scratch>\cut_boundaries" `
          --run-vlm flagged --md-out "<project>\clips_draft\act1\scene01\qa_review.md" `
          --json-out "<scratch>\qa_report_act1_scene01.json"
        ```
     2. Review `qa_review.md` and the generated `<scratch>\cut_boundaries\*.png` strips alongside contact sheets (`preview_media(..., grid="4x3")`).
     3. **Two-way trait check (full-res confirm + video mid-frame check):** Never trigger a regeneration from a thumbnail grid or single score alone — inspect **full-res crops** first to rule out false positives on stylized/profile angles or tiny details (eyes, charms, rings, scars). Conversely, always audit **rendered video mid-frames** (not just keyframes) to catch model drift during animation against `REF-*` anchors (handedness, silhouette/headgear, solid set/wall/hull closure, zero unscripted extras, no unintended mid-clip hard cuts).
     4. **Auto-correct before handoff (cap at 2–3 retries/shot):** Back up any failing clip to `<scratch>\archive_prev\`, apply the matching fix from [SKILL.md](../SKILL.md) (e.g., `VideoDeflicker` for mild flicker, self-ref `<Picture 1>` for unintended mid-clip cuts, seed re-roll / stronger invariant-trait prompt / Base 20-step `Ref2VA` for drift, exact `S.SS` alignment for missed `FL2VA` landings, contrasting keyframe re-stage for accidental jump-cuts), update `render_log.json`, and re-run `check_clip_consistency.py` on the updated clip and its adjacent neighbors.
     5. **Audio completeness & tail:** listen to dialogue clips end-to-end (or run [audit_audio_tails.py](../scripts/audit_audio_tails.py)) to confirm verbatim words, **no clipped final syllables**, clean closed-lip hold after speech, and no metallic hum/drone artifacts. Flag bad seeds or clipped endings early.

---

## Phase 5 — Final Audit, NLE Handoff & Selective Hero Polish

1. **Automated `ffprobe` Verification:**
   Verify exact clip count, non-zero file sizes, resolution (`1056×608` or `1088×608` at `0.6 MP` — note mixed widths across workflows/modes!), native `24 fps`, codec (`h264`), and exact rendered duration of every clip (`>=` target slot duration) across flat or nested `act*/scene*/` folders:
   ```powershell
   Get-ChildItem -Recurse "<project>\clips_draft\*.mp4" | Sort-Object Name | ForEach-Object {
     $p = ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,codec_name -show_entries format=duration,size -of default=noprint_wrappers=1 $_.FullName
     Write-Host "$($_.Name) :: $($p -join ' | ')"
   }
   ```

2. **Deliver `edit_order.md` (Always Produce for Multi-Shot Projects):**
   Include:
   - **NLE Setup Notes:** `24 fps` timeline; `1920×1080` with **Scale full frame with crop** (since `1056×608` is `1.737:1` and `1088×608` is `1.789:1` vs `16:9` `1.778:1`, avoiding thin side or top/bottom bars); lay out audio on the **4-track continuity stack** (`A1` H3 dialogue + tight spot foley, `A2` continuous scene ambience beds with `1–2s` crossfades, `A3` spanning/hero SFX replacements, `A4` score ducked `-18 to -22 dB` under dialogue — or mute `A1` if pairing with a master soundtrack); note any `FL2VA` speed-fit clips (padded endpoints needing constant speed-fit so `kfB` lands on the cut); place one **Adjustment Clip** across the entire timeline for shared grain, halation, and color grade (the single strongest visual glue across AI-generated shots).
   - **Ordered Assembly Table (`01` – `NN`):** Clickable `file://` links, `In → Out` timecodes, target slot vs. actual clip duration (with exact trim handle), `Ref2VA`/`FL2VA` mode, and sync/transition notes (hard cuts, dissolves, mid-clip hits, match-cuts, final fade-out). **Never blindly trim dialogue-active `Ref2VA` clips to pre-render `storyboard.md` slots** — H3 routinely places final syllables inside the `+0.7–1.2s` handle. Whenever QA extends, replaces, or reorders shots, recalculate **not only** row `In → Out` timecodes, **but also** `Target Cut Duration`, `Total Source Media`, every `###` scene header span, and the score-cue table.
   - **Structured Post-Production Hints (Parseable by FFmpeg *and* NLEs):** Prefer consistent, machine-parseable tokens over vague prose so the same `edit_order.md` (or an optional companion `edit_manifest.json`) can drive `build_act_previews.py`, `audit_audio_tails.py`, FFmpeg final renders, and DaVinci Resolve MCP / FCPXML assembly:
     - *Timing:* `trim In: X.Xs → Out: Y.Ys`, `FL2VA speed-fit`
     - *Audio roles:* `Dialogue stem active`, `ambience_bed: <id>`, `duck_score`, `score_silence`
     - *Transitions:* `hard_cut`, `fade_out: 2.0s`, `crossfade: 0.5s`, `j_cut: 0.3s`
     - *Look / polish:* `scene_id`, `lighting_group`, `lut`/`grain`, `upscale: seedvr2|latent`, `crop: 1.25x`

3. **Run Automated Audio-Tail Audit (Catch Cutoffs Before Re-Rendering):**
   Run [audit_audio_tails.py](../scripts/audit_audio_tails.py) across `edit_order.md` to separate **trim-only cutoffs** (fixable instantly by extending `Out` inside `src_dur`) from **source-end hot** clips (export `3.5s` tail `.mp3` extracts and listen to distinguish SFX/impacts or deliberate interruptions from true mid-sentence model cutoffs):
   ```powershell
   python "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\audit_audio_tails.py" --edit-order "<project>\edit_order.md" --export-tails-dir "<scratch>\audio_tails"
   ```

4. **Assemble Stitched Act/Scene Previews & Full Cut (Always Recommended Before Declaring Done):**
   Isolated clip reviews hide pacing, cut rhythm, audio-seam pops, and continuity drift. Run [build_act_previews.py](../scripts/build_act_previews.py) to render normalized per-act preview `.mp4` files from `edit_order.md` (normalizes mixed `1056×608`/`1088×608` widths & `24 fps`, applies `setpts`/`atempo` speed-fit to padded `FL2VA` shots, adds `anullsrc` silence fallback for silent clips, and applies `30–40 ms` audio micro-fades at cut seams); pass `--concat-full` to stitch every act into `full_episode_preview.mp4` automatically. *(Avoid `-f concat -c copy` across separately AAC-encoded clips, which triggers `Non-monotonic DTS` warnings — use single-pass `filter_complex` `concat` or lossless video concat + external sample-accurate 48 kHz master `.wav` mux.)*
   ```powershell
   python "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\build_act_previews.py" --edit-order "<project>\edit_order.md" --dry-run
   python "$env:USERPROFILE\.gemini\config\skills\make-movie\scripts\build_act_previews.py" --edit-order "<project>\edit_order.md" --concat-full
   ```

5. **Respect User's Editing Preference:**
   - If the user wants to edit manually in DaVinci Resolve (or another NLE), stop cleanly after delivering `clips_draft/`, act preview `.mp4`s, and `edit_order.md`.
   - If the user asks you to assemble the timeline automatically, hand off to the `davinci-resolve` MCP server or `ffmpeg-skill`.

6. **Selective Hero Upgrade & Surgical Post/DI Fixes (`clips_hero/`):**
   Once the user reviews their rough cut and identifies favorite or problematic shots (or approves a full scene for 1080p finish), offer to upgrade those shot IDs (new seed, 20-step Base MiniMax-H3, latent upscale, or the **Filmic Optical-Blend SeedVR2 1080p** recipe in [SKILL.md](../SKILL.md)) into `clips_hero/` using the **exact same act/scene subfolder paths and filenames** so they can relink effortlessly in their NLE. If a single hero clip needs saturation color-matching to its neighbors, always re-grade from the ungraded raw source using FFmpeg `hue=s=<factor>` (never `eq=saturation=`, which shifts TV-range shadow chroma non-linearly). **Prefer surgical post/DI fixes over risky full re-rolls:**
   - **Localized lighting / timing tweaks:** When a rendered take nails acting, camera motion, and framing except for a localized lighting artifact (e.g., an unwanted pale sky/edge halo during a night pull-out) or needs a small `+10–15%` duration stretch on atmospheric B-roll to fit narration cleanly, fix it in post (a smooth time-ramped cool-selective outer power-window vignette that protects warm practical light, or a subtle `~0.88–0.92×` `setpts`/`atempo` speed-fit) rather than re-rolling the entire shot.
   - **Locked-tripod region grafting & micro-scale VFX:** On locked-tripod static shots (`phaseCorrelate` drift `< 0.5 px`), if one take nails 98% of the shot (or a prior take nailed one small isolated animated region, e.g. distant swinging bells frozen by a `kfMid` guide), graft *only* that isolated bay with per-frame sub-pixel `phaseCorrelate` alignment + feathered alpha mask + border-ring exposure match. Likewise, when prompting motion on tiny `~4–8 px` distant props causes diffusion **scale inflation** (ballooning the prop 2–4× larger), animate the tiny element directly on the approved locked-tripod base at 8× supersampling with 180°-shutter motion blur, occlusion masks, atmospheric haze, and matching 35mm grain — verify both zoomed 1:1 crops and full-frame playback before hero upscaling.

7. **Active-Change Re-Check Rule (During Script, Keyframe & Shot Iteration):**
   Whenever you revise `script.md`, `storyboard.md`, keyframes, or individual clips — even for a "quick single-shot fix" — pause and re-check the neighboring shots and downstream docs across all consistency layers before declaring done:
   - **Story, scale & prop-state ripple:** blocking/headcount, physical boundaries, in-scene scale anchors, **downstream prop-state ripple** (whenever a prop's physical state changes in one shot — e.g., crushed vs. intact — sweep every downstream keyframe and clip before hero upscaling), anatomical + screen-space handedness, multi-stage character traits (confirmed at full res *and* in video mid-frames), and chronology.
   - **Camera & cut continuity:** 180° axis / travel direction, 1 move per shot, anti-jump-cut contrast across adjacent cut-pair boundary grids, `<Picture 2>` self-ref vs. location-anchor cuts, and re-running [check_clip_consistency.py](../scripts/check_clip_consistency.py) on any modified clip plus its immediate neighbors.
   - **Audio & voice continuity:** approved `voice_refs/` stems, dry `overall_soundscape` foley compatible with `A2` ambience beds, and re-running [audit_audio_tails.py](../scripts/audit_audio_tails.py) on any modified dialogue clip.
   - **Editorial & post-production hints:** updated `In → Out` trims, `Target Cut Duration`, `Total Source Media`, `###` scene headers, score-cue spans, structured post-production tokens, and rebuilt act/full previews.
   - **Backups, active-only hygiene & cleanup:** Move cut/superseded keyframes into `keyframes/archive/` (keeping `keyframes/` strictly active-only), back up prior approved clips to `<scratch>/archive_prev/` before overwriting, and record `{shot, seed, workflow_path, mode, duration}` in `render_log.json` for easy rollbacks/hero re-runs. Once the final film ships, remove stale scratch intermediates and offer to clean up unused multi-GB PoC model weights.
