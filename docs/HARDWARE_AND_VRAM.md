# Hardware and VRAM tuning

This app was built and tuned on **one machine: an NVIDIA RTX 3080 with 10 GB
of VRAM, 64 GB of system RAM, Windows 10**. Every default below was chosen so
that video jobs fit in 10 GB without crashing, and most were measured on that
card. They are safe, not optimal: a card with more VRAM can run faster, larger,
or at higher quality by relaxing them. Nothing here was tested on other GPUs.

If you are a person, read "What the 10 GB tuning means for you". If you are an
agent asked to adapt the app to different hardware, follow "Moving to a bigger
card" and "How to verify a change" exactly.

## What the 10 GB tuning means for you

- **One job at a time.** The worker runs one video job at a time. Image Lab
  runs and H3 stills use the same ComfyUI on port 8190 and are refused while a
  video job is running, so the GPU never runs two jobs at once.
- **One ComfyUI only.** Two ComfyUI processes cannot take GPU memory from each
  other, so a second instance (a lab copy, an old image server) slows or breaks
  the app's jobs. Stop extra instances before generating.
- **Size limit of 2.0 MP per frame** for every engine.
- **Quantized models.** H3 and LTX run INT8, FP8 or 4-bit weights so they fit;
  this costs a little quality compared with BF16 weights.
- **Other GPU programs hurt.** Games (the app warns when Fortnite is running),
  browsers with video, or another ComfyUI can make a job slow or look stuck.
- **System RAM matters too.** LTX 2.3 reference mode stages about 43 GB of RAM;
  on a 32 GB machine it is likely to fail.

## Where each low-VRAM choice lives

| Setting | Value on the 3080 | File | Why |
| --- | --- | --- | --- |
| ComfyUI memory flags | `--reserve-vram 0.9 --enable-dynamic-vram --async-offload 2` | `backend/comfy.py` (launch arguments) | Keeps 0.9 GB free for Windows and the desktop; lets ComfyUI stream weights between RAM and VRAM. These are the flags that behaved well in direct runs on this card (`docs/H3_RUNTIME_NOTES.md`) |
| Steady Memory node on Pika Sage jobs | async offload off and GPU waits in attention, for that job's sampling only | `backend/workflows.py` (`apply_steady_memory`), `custom_nodes/ComfyUI-H3-SteadyMemory` | Keeps Pika Sage near 9.2 GB instead of 9.7; above about 9.7 GB the card spills and runs 2-4x slower (see "H3 stall, other GPU apps") |
| Frame size cap | 2,000,000 pixels | `backend/generation.py` (`MAX_PIXELS`), the `jobs` table CHECK in `backend/db.py`, and the UI | Larger frames ran out of memory or became very slow |
| H3 video models | INT8 "convrot" FL2VA / Ref2VA / Fused SLA, INT8 video VAE | `backend/config.py` | The BF16 versions do not fit in 10 GB |
| H3 text encoder | Qwen3-VL 32B in NVFP4 (4-bit); optional ClipProj 4B FP8 | `backend/config.py`; ClipProj is a per-job choice | The 32B encoder is the largest model; ClipProj trades accuracy for memory |
| Encoder loading | `dynamic` (offloaded between uses); `resident` only where the reference node requires it | `backend/workflows.py` (`_clip_loader`) | Frees VRAM for sampling |
| Turbo LoRA | `low_vram: True` | `backend/workflows.py` | Applies the LoRA without a full extra copy of the weights |
| Fused SLA graphs | MiniMax's official `*_lowvram.api.json` graphs | `backend/config.py` (`FUSED_WORKFLOW_FILES`) | The official low-VRAM variants |
| Attention speed-ups | Sage and/or sparse (SLA) attention, per job | `backend/generation.py` (`ATTENTION_MODES`) | Faster and lighter attention on this card |
| Int8 attention (opt-in) | ComfyUI's built-in Comfy Kitchen INT8 attention (`ModelAttentionBackend`), per job; on Turbo also the INT8 decode VAE | `backend/generation.py` (`INT8_ATTENTION_TESTED`), `backend/workflows.py` | Fastest tested attention on this card (Ampere has INT8 tensor cores); same GPU peak as standard. Check `comfy_kitchen.int8_attention_is_available()` on another GPU |
| LTX models | LTX 2.5 transformer and Gemma encoder in INT8 | `backend/config.py` | BF16 does not fit |
| LTX sizes | Balanced 896×1600, High 1056×1888 (trimmed to fit 2.0 MP; the lab ran 1088×1920) | `backend/generation.py` (`LTX_SIZES`) | One full-resolution pass within the cap |
| LTX default decode | `VAEDecodeTiled` 512 px tiles, 64-frame chunks | `backend/workflows.py` | Fits in memory, but the chunk joins soften frames every 2 s |
| LTX "sharp decode" | `LTXVTiledVAEDecode`, 4×2 tiles up to 121 frames at ≤1600×896, else 6×4 | `backend/workflows.py` (`_ltx_seam_free_decode`) | Seam-free. Peaks measured on the 3080: 7.9 GB (4×2, 1600×896, 5 s) and 6.6 GB (6×4, 1536×896, 10 s) |
| LTX reference size | Fixed 768×448 grid, upscaled ×2 to 1536×896, landscape, up to 5 s | `backend/generation.py` (`LTX_REFERENCE_*`) | **Not a VRAM limit**: the Ingredients LoRA was trained only at 768×448; other sizes failed in tests |
| Upscale / motion smoothing jobs | **No limits (user decision 2026-11-29, PR #90):** any size, frame rate or length; what goes past the measured values below is queued with a note (`post_options.warnings`). Measured: Real-ESRGAN and RTX VSR on sources up to 1920×1080, RIFE and FSR 3 up to 2560×1456, FILM up to 1632×928; one ComfyUI pass up to 432 frames at 736×1280 (fewer at bigger sizes, never below 150); longer clips run in chunks inside one job; RIFE ×5 (60/120 fps) chunks sized from its measured run (124 frames at 1632×928, ~50 at 2560×1440); RTX VSR / FSR 3 are never chunked | `backend/post_process.py` (`MAX_SOURCE`, `post_warnings`, `chunk_plan`) | FILM peaked at 9.77 GB on 1080p and spilled past 10 GB at 2560×1456. Whole 18 s clip (432 frames, 736×1280, issue #44): RIFE 42 s / 1.5 GB, FILM 143 s / 4.7 GB, Lanczos 110 s / 1.1 GB, Real-ESRGAN ×2 530 s / 6.8 GB; the ComfyUI methods hold the whole clip in RAM, which is what sizes one pass. RIFE 60 fps on a 15 s 2560×1440 clip: 8 chunks, 5.4 min. RTX VSR / FSR 3 (Visual Enhancer, outside ComfyUI) used 0.8–1.6 GB; the worker frees ComfyUI's models before running them |
| RIFE 60 / 120 fps (issue #52) | 24 fps clips of up to 124 frames (5.2 s) at up to 1632×928, one whole run, RIFE only | `backend/post_process.py` (`RIFE_HIGH_*`) | RIFE ×5 holds 5× the frames in RAM (616 frames at 1632×928, 3.7 GB of VRAM, 36-42 s); not tested on longer or bigger clips, so they are refused |
| LTX x2 + refine (issue #111) | One run up to 121 frames; longer clips in chained pieces of at most 97 frames with a 9-frame overlap; input at 960 on the long side, output 1920 | `backend/post_process.py` (`LTX_UPSCALE_*`, `ltx_upscale_pieces`) | Lab: 121 frames at 1920x1088 peaked at 9.5-9.75 GB with the 22B int8 model; longer single runs were not measured, so longer clips are pieces. The worker unloads other model families first |
| H3 detail (issue #50; any video since #69) | **No limits (user decision 2026-11-24, issue #69):** any finished video, any size, length or frame rate (converted to 24 fps, padded to 17n+5 frames and cut back after, issue #108); the sheet warns above 1920 on the long side and above 362 frames instead of refusing. Time chunks of 68 frames, overlap 17, no spatial tiles | `backend/post_process.py` (`H3_DETAIL_*`, `plan_h3_detail`, `h3_detail_warnings`) | Measured on RTX VSR 1920 clips: 9.5–9.7 GB of VRAM (the spill edge; close other GPU apps first), RAM 47–58 GB for 5 s and **61 GB of 64 for 15 s**. Above 1920 the frames do not fit in 10 GB and spill into system RAM (very slow); past 15 s RAM is tight. Do not re-add the old RTX-1920 / tested-source limits: the user asked for warnings only |
| H3 edit LoRAs (issue #54) | 480×864 or 704×1280 (turned for landscape), 24 fps; 5 s (124 frames) at both sizes, 10 s (243 frames) at 480 only; outfit from photos at 480 only | `backend/video_edit.py` (`EDIT_SIZES`, `EDIT_TASKS`, `plan_edit`) | Ref2VA int8 + DMAD 4-step + one edit LoRA, 4 steps. 480 5 s ~130 s / 9.5 GB, 480 10 s 286 s / 9.9 GB, 704 5 s 314–347 s / 9.5–9.9 GB (the spill edge). 704 at 10 s failed in the sampler ("CUDA error: device not ready"). At 704 the outfit-from-photos edit made no change (2 seeds) and at 576 only the cap appeared |
| Motion transfer (issue #56) | 480×864 or 704×1280 (turned for landscape), 24 fps, 5 s (124 frames) only | `backend/video_edit.py` (`EDIT_TASKS["motion"]`, `motion_workflow`) | Pose stick figure (RT-DETR + SDPose) → Fun ControlNet Union int8 on Ref2VA + DMAD 0.7, 8 steps. 704: 388-397 s, peak 9.87-9.96 GB (the spill edge, close other GPU apps); 480: 204-210 s, ~9 GB. 10 s was not run |
| Change what they say (issue #99) | The source's own size up to 1664×928 / 928×1664, 24 fps, 5 s (124 frames) only; strength 0.7 or 0.9 | `backend/video_edit.py` (`plan_words`, `words_workflow`) | The person's face is tracked and redrawn on a 1024 canvas (Singularity Pruned int8 + People + Turbo v4, int8 attention, T8 Dual-Clock 8 steps cut to the strength), three face crops from a 512 canvas as pictures, MelBandRoFormer vocals as the voice reference; tiled decode (FaceFix's one-piece decode stalled 11 min at 1024 and hit the 15 min rule). Lab: 307-401 s per 5 s, peak 9.52-9.89 GB (three pictures at 0.9 = 9.86 GB, near the edge). 1080p sources and 10 s were not run |
| Character swap (Openjutsu) | 1-3 people, up to 15.1 s, 480p or 736p (short side), 6 s pieces chained by Context Loop | `backend/openjutsu.py` (`RESOLUTIONS`, `MAX_SECONDS`, `MAX_CHARACTERS`) | 9.5-9.8 GB VRAM at both sizes; RAM 26-58 GB because the workflow loads 52 GB of models (Ref2VA int8 21, H3 text encoder 15.7, Qwen3-VL 8B describer 9.4, VAEs, SAM 3.1) and ComfyUI keeps them in RAM; not a GPU spill (276 W, ~7 s/step at 480p) |
| Character swap (Viggle) | ~5 s windows of up to 124 frames at 1280×736, 4 windows per job, longer clips as chained jobs | `backend/character_swap.py` (`MAX_FRAMES`, `SHORT_EDGE`, `SEGMENT_WINDOWS`) | 9.5 GB per window; 141 frames fit (9.9 GB), 175 frames streamed weights (~7.6 min/step), 1632×928 spilled into RAM and never finished a step; one job keeps all its frames in RAM |
| LTX 2.3 reference | Unload all models before the job | `backend/worker.py` | The 2.3 checkpoint stages about 43 GB of RAM |
| Idle unload | Unload models after 5 minutes without jobs | `backend/worker.py` (`free_models` on idle) | Gives the memory back to the rest of the PC |
| Engine-switch unload | Unload all models when the next job's engine family (LTX, H3, Fused SLA) differs from the last one, then wait 2 s before submitting | `backend/worker.py` (`_unload_other_engine_family`) | ComfyUI keeps every loaded model in RAM: after LTX and H3 jobs it held 88.9 GB committed on a 64 GB PC, and one H3 first step took 6:37 instead of about 2:15 (2026-10-27). The wait is needed because ComfyUI applies `/free` between prompts. Costs one model reload per switch |
| Load warning in the UI | Relative to 736×416, 5 s, 4 steps on Turbo | `src/main.tsx` (`relativeLoad`) | Calibrated on the 3080; asks for confirmation on heavy jobs |

`comfy.memory_mode` in local configuration defaults to `dynamic`, preserving
the launch flags above. The optional `legacy` recovery mode selects
`--disable-dynamic-vram --disable-async-offload --disable-pinned-memory` while
retaining the 0.9 GB reserve. This bypasses dynamic prefetch and CUDA host
registration when stack diagnostics show those calls blocking. It needs a
ComfyUI restart and may be slower. Disabling those paths does not reduce video
activation memory: an eight-second H3 Fused SLA 1.5 MP shot still spilled about
4 GB into shared GPU memory and advanced too slowly in the October 23 lab.
The five-second production recovery is tracked in
`docs/ltx25_test/TUMBLE_PUFFS_MINIMAX.md`; do not treat the legacy option as proof
that long, high-resolution clips fit this GPU.

Measured on the 3080 (5 s clips unless noted): H3 Turbo v4 at 0.7 MP, 6 steps
used about 7.35 GB. LTX 2.5 at 1600×896 peaked at 9.4–9.6 GB; LTX at 10 s peaked
at 9.2–9.8 GB. The worker records each job's peak in its metrics (see below).

## Moving to a bigger card (checklist for agents)

Do these in order, one change at a time, and verify each with the procedure in
the next section. Never change the app's ComfyUI or its Python environment
directly: test in a separate copy first, as the project rules require.

1. **Measure before changing anything.** Run the same jobs (same prompt, image,
   seed, duration, size, steps) on the new card with the current settings and
   record time and peak VRAM. These are your baselines.
2. **ComfyUI memory flags** (`backend/comfy.py`). With 16 GB or more, try
   removing `--enable-dynamic-vram` and `--async-offload 2`, then try
   `--highvram`. Lower `--reserve-vram` only if the desktop stays responsive.
   Keep whichever is fastest without errors.
3. **Decode tiling** (`backend/workflows.py`). Fewer tiles are faster: try
   2×1 or 1×1 tiles in `_ltx_seam_free_decode` and larger `VAEDecodeTiled`
   tiles or chunks. On a big enough card, "sharp decode" could become the
   default (it removes the 2-second blur).
4. **Frame size cap.** Raising `MAX_PIXELS` needs three coordinated changes:
   `backend/generation.py`, the `width * height <= 2000000` CHECK in
   `backend/db.py` (SQLite cannot alter a CHECK; the existing table-rebuild
   path in `init_db` must be triggered, and the database backed up first), and
   the UI limits in `src/main.tsx`. Then the LTX `High` sizes can return to the
   tested 1088×1920 or go higher.
5. **Model precision.** With 24 GB or more, BF16 versions of the LTX
   transformer, the Gemma encoder or the H3 VAE may fit and improve quality.
   This means new entries in the manifests (with sizes and SHA-256) and new
   names in `backend/config.py`; compare quality side by side before switching.
6. **Encoder loading and ClipProj.** With spare VRAM, `resident` text encoders
   avoid reloading between jobs; ClipProj (the memory saver) matters less.
7. **Official non-low-VRAM graphs.** The Fused SLA engine uses the
   `*_lowvram` official graphs; check whether higher-memory official variants
   exist and test them.
8. **Clip length.** LTX accepts 1–10 s and H3 up to 60 s via sequences. Longer
   single LTX clips are a memory question first; reference mode stays at 5 s
   regardless (a model limit, see above).
9. **UI load warning.** Re-calibrate `relativeLoad` thresholds in
   `src/main.tsx` so "heavy" still means heavy on the new card.
10. **Attention modes.** On newer GPUs, check which SageAttention build and
    kernels apply before trusting the Sage speed-ups measured on the 3080.

For a smaller card (8 GB): expect to lower sizes, prefer ClipProj, keep
"sharp decode" off for long clips, and avoid LTX 2.3 reference. Untested.

## How to verify a change

1. Use identical inputs and seeds before and after the change.
2. Read the job's metrics: `generation_seconds` and `peak_gpu.vram_used_mib`,
   stored in the job's `metrics_json` column (`state/jobs.sqlite3`).
3. Check the file: `ffprobe` (resolution, frame count, audio stream) and a full
   FFmpeg decode.
4. Compare the videos by eye, and for decode or sampler changes check for soft
   frames at 1-second marks and frame-to-frame flicker.
5. Run the test suite and `npm run build`. A unit test never proves a GPU
   result.
6. Record the new numbers in this file with the card name.

## Job diagnostics

Every generation job stores its evidence in `metrics_json` (`state/jobs.sqlite3`).
It is saved when the job is submitted, every 30 seconds while it runs, and at the
end, so stuck and failed jobs keep it too. The public job API never returns
`diagnostics` or `samples`.

| Field | Contents |
| --- | --- |
| `runtime_json.comfy.memory_mode` | `dynamic`, `legacy` or `default`, read from ComfyUI's launch arguments |
| `diagnostics.graph` | The exact graph sent to ComfyUI: every node with its input values; links are `[node id, output index]` |
| `diagnostics.host_at_start` | GPU name, driver, PCIe link and power limit; RAM, commit charge and page file; Windows power plan; the ten processes holding the most RAM |
| `diagnostics.timeline.nodes` | Each node as it starts executing, in seconds since the job started; `cached_nodes` lists nodes ComfyUI reused |
| `diagnostics.timeline.step_seconds` | Duration of each progress step per node; the sampler (node `14` in H3 graphs) shows slow first steps directly |
| `diagnostics.comfy_log` | ComfyUI log lines for this job about model loading, offload or staging, memory warnings and errors |
| `samples` | One sample every 5 seconds: VRAM, GPU load, power, SM clock, memory-bus load, PCIe generation, free RAM, commit charge, CPU load, and the ComfyUI process's working set, private memory, CPU time and page faults. The first 10 minutes and the last 50 are kept |

A slow first step with low GPU power, low free RAM and fast-rising
`comfy_page_faults` means offloaded weights are being read back from the page
file. Compare `memory_mode` before blaming the model: on the 3080, `legacy`
took about 35% longer than `dynamic` for the same 1.5 MP H3 Turbo shots.

## Singularity, Pika and the T8 node pack

Singularity's T8 tiers use `comfyui-minimax-h3-audio-T8`. On ComfyUI 0.44 it runs at `3a23f33`, where all 780 node classes load. On 0.33 it had to stay at `e576eba`, because newer versions need nodes that 0.33 lacks.
The notes below were measured on 0.33.
ComfyUI logs "IMPORT FAILED" for it (`io.Hidden.execution_list`), yet its 549 node classes load, including the Dual-Clock
sampler. Proof it does not change existing flows (2026-11-01, `h3-skinlab/tests/ab_t8.py`): four production jobs re-rendered
with the same inputs and seeds came out with identical full-size video and audio hashes, with equal times once warm and no
core sampler or scheduler definition changed. Peak VRAM varies by 300-400 MB with what else is open on the PC, with or
without T8. Pika 6-step and the Singularity App flow tier use no T8 node; Pika Turbo 4-step uses the T8 Dual-Clock sampler
(same size and Steady Memory setting as Pika Sage, peaks 9.19-9.59 GB in the lab). Both engines tile the decode at 512/64/64/16.
Singularity and Pika count as their own model families, so ComfyUI unloads when switching to or from them.

**H3 stall, other GPU apps, and the Steady Memory node.** An H3 job on this card can stay at 100% GPU util but 130-260 W
(healthy is about 320-335 W) and 0-4% memory util, with 6-18 GB/s over PCIe, while the output stays identical. Steps take
2-4x longer. It tracks VRAM level: clean runs stayed under about 9.6 GB, stalls started from about 9.7-9.75 GB (the
Windows budget for the card is about 8.7 GB, so above it the driver pages buffers to shared memory). The same weight copy
then took 0.25 s or 7-8 s depending only on its address.

The main trigger is other programs on the GPU. On 2026-11-03 the unchanged production app stalled on a Turbo first + last
job that took 807 s on 2026-10-28 (about 422 s per step, 9.70 GB); with Epic Games Launcher, Chrome, Telegram and other
unneeded programs closed, the same job and seed ran 810 s at 336 W, peaking at 9.50 GB, with bit-identical output. Before a
long batch, close games, launchers and browsers; check `nvidia-smi` shows well under 1 GB used with ComfyUI stopped.

Pika with Sage peaks right at the edge even on a clean PC (9.64-9.72 GB without help), so it gets `ComfyUI-H3-SteadyMemory`
(local node, `scripts/install-steady-memory.ps1`): for that job's sampling it turns off async weight offload and waits for
the GPU around H3's attention kernel, after each modulation step, and after each attention and MLP block. Without waits,
PyTorch cannot reuse a temporary buffer until the GPU is done with it, so its pool grows. The worker adds it after the
Sage node on Pika Sage jobs only (`steady_memory_needed` in `backend/workflows.py`). Measured 2026-11-03 on a clean PC,
same seeds: with the node Pika Sage first + last 516 s and opening 468 s at 9.17-9.29 GB; without it 525 s and 491-501 s
at 9.64-9.72 GB. Singularity God peaks at only 9.19 GB and is faster without the node (572 s against 633 s), with the same
decoded video and audio either way, so Singularity does not get it. LTX and Turbo do not get it either.

**Long clips: Context-Loop instead of one long pass (issue #65).** Attention cost grows with the square of the frame
count, so one 15 s pass at 1.5 MP is not usable on 10 GB: Singularity God int8 with sol-attn sparse attention, 362
frames at 928x1632, sat at 9.96 GB and about 108 W and never finished its first of 8 steps in 25 min (lab 2026-11-20,
PCIe was running at gen 3). The Singularity long take renders 2-3 parts of 124/141 frames instead, each at the
single-pass footprint (9.9 GB peak, 73.7 s per step at 1.5 MP), so time grows with the length: 15.08 s in 29 min.
Context-Loop keeps each part as a scene MP4 plus a ~0.4 GB latent checkpoint under `output/h3_chains/bridge_<job id>`;
the app asks Assemble to delete the checkpoints once the final MP4 exists, so a finished long take leaves only the
scene videos and metadata.

**Spill rules (issue #82, PR #83).** The worker watches every job: a spill is the GPU busy (≥ 90 %) but starved
(under 180 W and memory controller under 10 %) for 60 s; it ends after 30 s healthy. Under the rules a job is cancelled
when one sampling step runs past its limit (10 s at 1 MP 200 s, 10 s at 1.5 MP 450 s, 15 s at 1 MP 400 s, 15 s at 1.5 MP
1,000 s; shorter clips and long-take parts use the 10 s limits) or a single 5 s clip runs past 15 min, and ComfyUI is
restarted before the next job. The per-job "No limits" switch keeps the job running (the card still shows the spill).
Only a running sampler step is timed (issue #91, three false cancels of one healthy 1.5 MP long take, 85-88 s/step):
progress from node 14, or from its copies inside Context-Loop's loop (`310.0.0.14` for part 2 on), and only while
step < total. Before, the joined-batch video loader (node 312, e.g. 300/350 frames) overwrote the step, later parts'
sampler ids were missed, and a finished 8/8 was timed through decode, the batch join and the next batch's loading.
The run details list the nodes that reported progress (`runtime.progress_nodes`).

**Longer parts and more of them (issue #84).** 7 s (175 frames) and 10 s (243/260) parts fit 10 GB only with the
MiniMax Chunk FeedForward (4 chunks, threshold 2048) and Low VRAM Attention (4 head chunks) nodes, which the app inserts
after every model loader for those lengths; 10 s at 1.5 MP still spills, so 10 s is 1 MP only. The nodes save VRAM, not
system RAM: Context-Loop caches the decoded frames of every part in one prompt (~2.5-3 GB per part, 47-51 GB peak for
3 x 7 s at 1.5 MP), so a take of more than 3 parts runs as batches of 3 prompts in the same job, and RAM falls back
between batches. The total reference area matters too: four full-size pictures pushed a 7 s part into a spill, the
same four cropped small (~1.2 MP in all) fit and were faster.
Issue #86 puts this in the form: face crops (at most 0.3 MP) and a layout picture (~0.33 MP), the total shown and a
warning above ~1.5 MP for long takes; and a batch that goes over ~55 GB of RAM makes the rest of the take run 2 parts
per batch.
**15 s parts at 0.8 MP (issue #95).** A 15 s part (362 frames) at 1 MP sat in step 1 for 13 min at 134 W with the
nodes and 3 small pictures (a spill). At 0.8 MP (1184x672) two of them ran in 32 min, VRAM 9.9 GB, no spill, so the
app offers 15 s parts only at 0.8 MP, with Hard picture as tested. Two 15 s parts already
took 45 GB of RAM in one prompt, so 15 s takes run 2 parts per batch; at most 6 parts (90 s). Step limit 400 s.
**Single jobs by size (issue #97).** A single Singularity job is one H3 pass, like one long-take part, so it gets the
same limits: up to 7 s at 1.5 MP, 10 s at 1 MP and 15 s at 0.8 MP (single jobs may use 0.8 MP now). A single job over
7 s gets the two memory nodes, as long-take parts of 7 s or more do. Pika and Omni stay at 2-7 s (measured at 1.5 MP).
GPU check 2026-12-02 (lab bridge, God int8, text 16:9, each right after a ComfyUI restart): 10 s at 1 MP 1344x768,
243 frames, 82-83 s per step, 727 s, peak 9.76 GB; 15 s at 0.8 MP 1184x672, 362 frames, 119 s per step, 1040 s, peak
9.84 GB; both full-decoded. The same two jobs run right after heavy upscaler jobs without a restart spilled (step 3
past 200 s; step 1 past 400 s): restart ComfyUI before long single jobs after other heavy work.

Tried without effect on the stall: unloading before sampling, the fp16 VAE, `--reserve-vram 1.5` and `3`,
`--disable-nvml-pressure`, `empty_cache` on slowdown, a preallocated pool, a 0.2 GB VBAR cap, async offload off alone, and
waits only after each block. Sparse attention stays refused for Pika opening and first + last: it was not retested.

## Known runtime failure modes (measured 2026-12-19/20)

### `SaveVideo` crash on post-process jobs (FFmpeg AAC encoder; fixed in #120)

Seen on lab ComfyUI `0.45.6` (`av==19.0.2`, `avcodec-63.dll`) during `h3detail` `1920×1080` runs (`f793f4d9`, `6fd9bcdd`, 2026-12-20):

- **Symptoms:** every step (`MMH3UltimateUpscale`, `VAEDecodeTiled`, `ImageScale`, `CreateVideo`) finishes at full GPU speed. Then `SaveVideo` writes a **0-byte MP4** and ComfyUI dies inside `avcodec-63.dll` (Windows Event Log `0x40000015`). Its process lingers (one thread, no CPU, GPU idle at ~26 W, port refusing connections) and holds ~18-20 GB of RAM until its process tree is killed. The bridge did not notice, so both jobs waited until they were canceled by hand. It looks like a spill from outside, but it is a crash: check the event log and the 0-byte file.
- **Cause (reproduced on the CPU with the same source clip, issue #119):** SaveVideo re-encodes the clip's sound with FFmpeg's built-in AAC encoder at its default rate (~128k). On some quiet stereo sound that encoder fails its own check, `Assertion diff >= 0 && diff <= 120 failed at libavcodec/aacenc.c:655`, and aborts the process. It depends on the sound, not on its length: the same sound cut to 164,864 samples (161 × 1024) also aborts, noise of the original 165,333 samples does not, and the same clip encodes fine at 96k, 192k and 320k or with the fast coder. The FFmpeg 7.0.2 command line fails the same check at 128k. (An earlier note blamed sample counts that are not a multiple of 1024; that was wrong.)
- **Fix (#120, live 2026-12-20):** graphs that only pass the source's own sound through save the picture alone: upscale and smoothing (each chunk too), H3 detail, H3 edit tasks, motion transfer and the LTX upscale pieces. The bridge then copies the source's sound back without re-encoding it (`post_process.source_sound_commands`); it re-encodes at 320k, then with the fast coder, only when the MP4 cannot hold the sound as it is. Inputs that feed sound to a model are unchanged. Stripping the sound by hand (`-an`) before a post job is no longer needed.
- **Still exposed:** generation jobs and Change what they say save model-made or mixed sound through SaveVideo; no job has crashed that way yet. Since #123 the bridge notices a ComfyUI that dies mid-job even when its process lingers: when ComfyUI refuses every connection for 60 s in a row (a busy ComfyUI times out instead), the job fails with that message and ComfyUI is stopped and started again before the next job.

### Long-session ComfyUI RAM creep & Context-Loop Part 2 paging

Measured on 2026-12-19/20 (RTX 3080 10 GB, 64 GB RAM, `--cache-ram 20`):

- After ~32 jobs in one ComfyUI process without a restart, idle ComfyUI RAM climbed to `31 GB` and single 5 s peak RAM rose from `~44 GB` to `52.7 GB` for identical takes.
- Context-Loop Part 2 needs `~3 GB` more than Part 1 (carrying Part 1's frames and audio), which pushed the 64 GB host into Windows paging (`b018a04e` with no reference image: `49 s/step` in Part 1 → `230 s` on step 1 of Part 2; `87ec9eca`: `48 s/step` → `117 → 159 → 320 s/step`, GPU starved at `100%` / `139 W` / `0%` memory load).
- The same 3×5 s setup ran healthy earlier that day (`96b93266`, 15:44). After a restart 44.6 GB were free and the next jobs ran at normal speed. Only one long day was measured (trouble after about 32 jobs), so there is no tested job count: restart ComfyUI before a long take or a finishing batch when it has run many jobs. The bridge's spill check did not flag these two jobs.

