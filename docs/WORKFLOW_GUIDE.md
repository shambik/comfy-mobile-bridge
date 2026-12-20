# Workflow guide

Times below were measured on ComfyUI 0.33. Since 2026-11-04 the app runs ComfyUI 0.44, which was faster or equal on
every flow (`LAB_2026-11_COMFYUI_044.md` has the per-flow numbers).

## H3 dialogue and scene-sound passes (2026-12-04)

The approved setups and the three tutorial lessons are documented in
[MiniMax H3 voice tutorial](H3_VOICE_TUTORIAL.md).

For the three-angle Juno picture pass at 1.5 MP, run it from a fresh, idle
ComfyUI process when the lab has been doing heavy work. Lab job `9d5b2101`
repeated the exact picture graph and seed from interrupted job `59b85dc1`
after a Windows reboot, on a freshly started ComfyUI 0.45.6. It kept
1632×928, 158 frames at 24 fps, Singularity Ref2VA int8, Realism People and
Turbo v4 at 1.0, eight T8 Dual-Clock steps, and the locked Juno voice. It
finished in 676.7 s, passed full FFmpeg decode, and stayed within the job's
guard for sustained spill and low system memory headroom.

Steady sampling steps took 74–79 s on the fresh run versus 759–861 s on the
interrupted run. Peak Windows commit dropped from 71,056 to 57,947 MiB, while
peak dedicated GPU use reported by `nvidia-smi` was 9,838 and 9,925 MiB,
respectively. During healthy sampling, Windows still reported about 25.6 GiB
of shared GPU memory for the ComfyUI process. Check sampling speed and GPU
utilization, power, and memory-controller activity together with Windows
commit. These signals help distinguish H3's normal host memory use from a
stall. This run validates the clean-start procedure for this graph. It leaves
the cause of the Windows crash undetermined.

For one job that renders both picture and ambience, Juno job `9768d85d`
uses the separate H3 ambience branch from `0eeb4df0` in the same graph as
the revised 1.5 MP picture and locked dialogue. The 864×480 ambience branch
generates 158 frames' worth of audio. The final graph applies −7 dB to that
bed and mixes it with the original Juno WAV placed at 1.3 s. It saves one
1632×928, 158-frame MP4. The revised picture holds the closer angle through
the ending. The job took 733.0 s, showed no sustained spill, and passed full
FFmpeg decode. The generated ambience in the mix measured about −34 to
−40 dBFS RMS across the dialogue windows, with the quietest window near the
end of the line.

Two local lab jobs generated 1632×928 video with 124 frames at 24 fps. The
first H3 pass generated the picture and the blue alien's line while using a
timed audio lock for the supplied stone alien line. The second pass encoded
those frames, froze the video latent, and generated fresh audio with eight
dual-clock steps. MelBandRoFormer removed foreground speech before the graph
mixed the effects with the first-pass dialogue.

| Lab job | Runtime | Peak VRAM | Opening effects, 0–2.1 s |
| --- | --- | --- | --- |
| `bbc3aae8` | 947.1 s | 9576 MiB | −28.7 dBFS RMS stereo. The user heard market sound only near the end. |
| `99e5d058` | 945.1 s | 9550 MiB | −50.9 dBFS RMS stereo after prompting for market activity from the opening frame. |

Both jobs passed a full FFmpeg decode. The rerun used the same settings and
seeds outside the sound prompt. Its fresh render produced different decoded
frames. Speech recognition detected unintended dialogue in the opening of
both raw second passes and the intended two lines in the rerun's final mix.
Neither job established audible market ambience under the opening dialogue.
Keep the raw sound pass and separated effects available for audio review.

Job `1f7bcd70` kept the 1.5 MP picture and two-pass Juno sampler settings,
requested market sound alongside the opening H3-generated line in pass one,
and added a visible bowl contact to that shot. The final mix used the first-pass
audio for the blue alien, the original timed recording for the stone alien, and
the second-pass H3 effects. The run took 954.3 s with 9530 MiB peak VRAM and
passed a full FFmpeg decode. The separated effects measured −29.5 dBFS RMS
across the opening 2.1 s, with lower levels during the first half of the blue
line. The rendered stone line aligned with the source at its 2.2 s cue.
Continuous market ambience still needs listening review.

The next comparison held the prompts, scene seed, sound seed, output size,
and Juno effects pass constant. Job `cdaa7d3e` generated the blue line and locked
the recorded stone line. Job `d18e955c` locked both lines, using the blue line
from `4436cce3` as a prerecorded input and the same stone recording. The fresh
picture renders differed. Both finished at 1632×928, 124 frames at 24 fps, and
passed full FFmpeg decode. In the two-recording mix, both source waveforms
aligned with their scheduled positions.

| Voice setup | Runtime | Peak VRAM | Opening effects, 0–2.1 s | Effects during stone line, 2.1–4.9 s |
| --- | --- | --- | --- | --- |
| `cdaa7d3e` · H3 blue, recorded stone | 951.9 s | 9555 MiB | −31.6 dBFS | −66.7 dBFS |
| `d18e955c` · both recordings | 917.1 s | 9557 MiB | −31.6 dBFS | −33.6 dBFS |

These levels are stereo RMS from the separated H3 effects. The two-recording
run retained more signal during the stone line and its effect track fell quiet
at the tail. Confirming continuous crowd ambience requires listening review.

Jobs `1238e965` (both voices locked, 479.5 s) and `0eeb4df0` (H3 blue voice,
locked stone voice, 453.8 s) used a dedicated H3-generated market crowd track.
Both ran a fresh 1632×928 scene
sampler with the same crowd sample generated in the lab audition. ComfyUI
served the crowd sampler and decoder from its cache in each full workflow.
The in-graph crowd mix used −7 dB gain and no dialogue separator. Both outputs
passed full FFmpeg decode, and the stone source aligned at 2.2 s in both.
The recovered crowd contribution in each finished mix measured about −32.6
dBFS RMS under the blue line, −32.5 under the stone line, and −33.3 at the tail.

## LTX 2.5 nine-second production comparison (2026-10-25)

Two native-audio opening-frame jobs on the RTX 3080 10 GB used the same
1600×896 image, seed 1060001, Balanced quality, 8 steps, sharp decode on,
calm sampler off and 9-second request. Only the action/camera prompt changed.
Job `1d40b1ba00b8465593ce567998f2c63f` took 540.9 seconds of generation;
job `b120685b9f33412fa061c8d2be7abc42` took 835.4 seconds. Both produced
217 frames at 24 fps with native audio and passed ffprobe/full FFmpeg decode.
Peak recorded VRAM was 9893 and 9877 MiB respectively. In the slower run,
sampling reached step 8 after approximately 371 seconds and decoding/finishing
occupied approximately another 464 seconds, including several minutes on one
spatial decode tile. This is evidence of a decode bottleneck; memory pressure
is plausible but the logs do not establish why the repeat was slower.

The second source lowered the kite but had user-reported rope defects and did
not establish a reliable internal hard cut. Neither run is artistic approval.
The revised episode uses separate camera-angle clips and explicit first/last
frames for selected prop-state transitions, through the existing bridge queue.
No model, environment, tiling or runtime flags were changed. Per-shot durations
and queue requests are recorded under the ignored production state directory;
the queued batch is not yet proof of a faster or defect-free recipe.

## MiniMax pinwheel recovery measurement (2026-10-23)

On the RTX 3080 10 GB, a five-second **H3 Fused SLA Direct** opening-frame job
at **1.5 MP**, six steps, native encoder/audio and sparse 0.90/64 completed in
**597.9 s**, job `212e3b3be95748cf92f4294fec7b09d9`. Actual output: 1664×928,
24 fps, 124 frames, 5.167 s. The lab used legacy loading with dynamic VRAM,
async offloading and pinned memory disabled. Peak GPU use was 9851 MiB and
system RAM 64174 MiB. Actual SLA execution: 300 calls, zero dense fall-throughs;
effective sparsity was 83.5% after protecting the audio/conditioning prefix.

The eight-second 1.5 MP attempts stalled or advanced too slowly with GPU
allocations spilling into shared memory. Use the tested five-second production
request for this scene; the recovery settings are not proof that longer clips
fit. Both native and music-mixed MP4s passed full FFmpeg decode. The mixed file
adds an original mallet/plucked-string cue while retaining generated foley and
copying the picture stream. Artistic review remains with the user. Exact
requests, repair comparisons and restart instructions:
`docs/ltx25_test/TUMBLE_PUFFS_HANDOFF_PLAN.md`.

A repeat through the main bridge with seed 1023611 completed in **660.3 s**
(job `93c2578c1bdb4a0e9b0da3738b01a516`), with the same dimensions, frame count
and actual SLA call/fallback results. Peak GPU/system RAM was 9845/64801 MiB.
Native and music-mixed files passed full decode; the mixed repeat is also
stored in the main bridge's Video Vault.

Which workflow to use for what, the settings that worked best, and how long
each takes. Every time and finding below was measured on the reference machine
(RTX 3080 10 GB, 64 GB RAM; see `docs/HARDWARE_AND_VRAM.md`) with real jobs.
Test IDs in brackets point to the speed-lab and app test runs behind each claim.
Anything marked **untested** is a reasonable default, not a measured result.

## Quick pick

| You want | Use | Settings that worked best |
| --- | --- | --- |
| A person singing or talking to your audio track | **H3 lip-sync** (most natural mouth) or **LTX lip-sync** (faster) | H3: Turbo + Sage + sparse attention. LTX: face close-up as the opening image, Balanced size, a prompt that describes that same close-up |
| A video from a text prompt only | **Text** mode, H3 Turbo or LTX | H3 Turbo + Sage + sparse is fastest; LTX also generates matching sound |
| Animate one still image | **Opening frame** mode | H3 Turbo + sparse, or LTX with "sharp decode" on |
| Move from one image to another | **First + last frame** (I2V) | H3 Turbo + Sage + sparse, Fused SLA I2V/FL2V, or LTX |
| End on a chosen image | **Closing frame** mode | H3 or LTX |
| Keep a character, outfit or place from reference images | **Reference** mode: H3 Ref2VA, Omni (follows a song or a video's moves), or LTX with one reference sheet | H3: Turbo Ref2VA + sparse, or Fused Ref2VA (multi-reference takes up to 9 images, 3 videos and audio). LTX: landscape only, up to 5 s. A reference video makes H3 much slower (see below) |
| A vertical clip of characters from a sheet | Make a vertical still from the sheet (any image tool), then **LTX opening frame** | LTX reference does not do vertical (see below) |
| Several clips that must continue one another (only when you ask for continuity) | **Connected sequence** (2–20 text prompts, H3 engines only) | From the second clip on, each starts from the previous clip's last frame. Independent clips do not need this |
| A bigger or smoother copy of a finished shot | The **הגדלה** / **החלקת תנועה** buttons on its card | RIFE for 48/60 fps, Lanczos, Real-ESRGAN ×2 or RTX VSR for 2560 px; sources up to 1080p, any length (long clips run in chunks inside one job), uploads too (see below) |
| More real detail in any finished shot | **RTX VSR** to 1920, then **פרטים H3** on that card (the button is on every finished video since issue #69) | Strength 0.45 (recommended) or 0.30-0.75; about 5.5 min per 5 s at 1920; best results on Pika and Turbo v4 lip-sync shots (see "H3 detail" below) |
| Real texture (fabric, threads, stitches) on a shot without faces | **הגדלה** → **LTX ×2 + ליטוש** on its card, or on an upload | 0.80 (recommended, the Kage fabric finals) or 0.725; 1920 on the long side; about 4.5 min per 5 s; changes faces (see "LTX x2 + refine" below) |
| Change clothes, style or a head in a finished or uploaded video | **עריכה** on its card, or **עריכת וידאו** in the results header | 480×864 (default, ~2 min per 5 s) or 704×1280 (~5.5 min, sharper); 10 s at 480 only; outfit from photos at 480 only (see "H3 video edit" below) |
| A character doing the moves of a video in a new place | **עריכה** → **העברת תנועה** | A library character or a sheet photo, three short boxes (character, what they do, new place); 480 (~3.5 min) or 704 (~6.5 min), 5 s (see "Motion transfer" below) |
| A person in a finished clip saying something else, in their own voice | **עריכה** → **לשנות מה הוא אומר** | Tap the face, the new line, when it starts, a few words about the person; 0.9 (lips move most) or 0.7; 5 s, about 6 min (see "Change what they say" below) |
| The most realistic person on camera (skin, tears, talking to the lens) | **Singularity** reference, God tier, int8 attention, from a photo-style character sheet | Keeper `a6331f7f`: 1.5 MP, 8 steps, the official structured prompt; about 7 min per 5 s (see "Realism reference" below) |
| Still images | **Image Lab** or **H3 still** | Recipes listed per workflow in the Image Lab page |

## H3 engines

| Engine | Steps (recommended) | Best for | Notes |
| --- | --- | --- | --- |
| Turbo v1 (default) | 4 (4–12) | Fast everyday clips | Steadier with fast motion |
| Turbo v4 | 6 (4–8) | Faces and fine detail | Uses its own Turbo LoRA; needs it installed |
| Standard | 20 (8–30) | Reference mode without Turbo; maximum fidelity | Slow; **untested** for speed in the lab |
| Spectrum | 16 (8–30) | Native sampling with its own acceleration | **Untested** for speed or quality in the lab |
| H3 Fused SLA | 4 (4–8; some variants fixed at 4) | Low-VRAM official graphs with sparse attention built in | 8 steps is slower and can sharpen detail |

Fused SLA variants: **Direct** (text or images, 4–8 steps), **I2V/FL2V**
(opening/closing frame), **Ref2VA** (exactly one reference image),
**Ref2VA multi-reference** (up to 9 images, 3 videos, one audio), **De-rope**
(two-pass recovery) and **DyRoPE** (temporal adapter). Measured: Fused SLA
first + last frame 2:41, Fused SLA reference 6:44 [Results by mode].

Lip-sync with H3 uses the native 32B text encoder and Native AudioLock, which
keeps the uploaded audio exact. The music-video skills
(`lipsync-skill`, `agy-turbo-lipsync-pipeline`,
`realistic-rap-turbo-music-video`) cover song analysis, shot planning and when
to use lip-sync versus regular Turbo; `h3-prompt-writing-master` covers prompt
structure for every H3 mode.

### Reference videos are slow (2026-11-05)

Until 2026-11-05 the Standard, Turbo, Spectrum, Singularity and Pika reference graphs sent their
references in a form ComfyUI ignores, so those jobs rendered from the prompt alone (issue #20). With the
references wired, a reference video adds about as many tokens as the clip being generated. Measured on
the 3080: Turbo reference at 1 MP (1344x736) with one 5 s reference video ran about 375 s per step
(3,147 s, 52 min, for 8 steps) at 9.9 GB, against 452 s in total when the video was ignored. Omni ran a
reference video at 0.6 MP in 721 s. The app does not limit the size: the form warns when a reference
video is attached. Recommended: 0.6 MP with a reference video, and close other GPU apps first.
Reference images and audio add far less.

### Turbo reference LoRA (2026-11-05)

Until 2026-11-05 Turbo reference loaded Lightx2v/ModelTC's Ref2V Turbo 4-step LoRA through larryvrh's
`MiniMaxH3TurboLoRA` node, which patched none of its weights (issue #25): Turbo reference ran on the plain Ref2VA
model, so 4 steps came out smeared and 8 steps looked fine only because the plain model nearly converges in 8. It
now follows ModelTC's own graph (`LoraLoaderModelOnly`, shift 12/3, euler, simple); the ComfyUI log shows "208
patches attached". Lab A/B, fighter sheets, 1 MP 16:9, 5 s, one seed, about 9.5 GB:

| Setup | Time | Result |
| --- | --- | --- |
| no LoRA, 4 steps (old) | 306 s | smeared |
| no LoRA, 8 steps (old) | 534 s | clean |
| **Ref2V 4-step LoRA, 4 steps** | **302 s** | **clean** |
| Ref2V 4-step LoRA, 8 steps | 539 s | clean, a little more detail |
| Ref2V 8-step v1.0 LoRA, 8 steps | 540 s | clean, slightly cleaner fast motion |
| larryvrh v4 (EMA-600), 8 steps | 534 s | clean, close to the old 8-step take |

Use 4 steps: same look as 8 in about 40 % less time. The old "Results by mode" Turbo reference times above were
measured without the LoRA. H3 reference stills (Turbo, 8 steps) take the same path: 56 s against 61 s before.

## H3 speed options: attention modes

Same job, same seed, re-rendered with each mode on Turbo (5 s clips, 6 steps,
around 0.7–1.5 MP) [Results by mode, job45cc]:

| Mode | Original | Sage | Sparse (SLA) | Sage + sparse |
| --- | --- | --- | --- | --- |
| Lip-sync | 12:17 | 9:13 | 8:43 | **5:01** |
| Opening frame | 12:12 | 7:48 | **4:58** | 5:06 |
| First + last frame | 12:17 | 7:53 | 4:58 | **4:51** |
| Text to video | 17:33 | 7:09 | 4:29 | **3:55** |
| Turbo reference | 7:55 | 5:42 | **3:32** | 3:37 |
| Fused SLA reference | 6:44 | 9:03 (slower) | built in | — |
| Fused SLA first + last | 2:41 | 2:07 | built in | — |

- **Sage** keeps the same image and is about 25–35% faster.
- **Sparse (SLA)** is about 55–75% faster but changes the image slightly;
  compare faces, lips and hands against the original before trusting it.
- **Sage + sparse** is the fastest on most modes; on opening frame and Turbo
  reference, sparse alone is as fast.
- **Do not use Sage on Fused SLA reference** (slower there), and check Sage on
  Fused SLA at 1.5 MP against the standard mode; its speed is inconsistent.
- **Chunked feed-forward** was tested and gave no speed-up (it only saves
  memory), so it is not offered [C].

### Int8 attention (opt-in, 2026-11-06)

ComfyUI 0.44's built-in Comfy Kitchen INT8 attention (`ModelAttentionBackend`,
"comfy kitchen attention"). No install, launch flag or restart; the FastH3 Omni
graph already uses it. Offered as attention mode **Int8** only where the lab
tested it; the defaults did not change. Same seeds per row, ComfyUI 0.44:

| Engine and mode | Before | Int8 | Look |
| --- | --- | --- | --- |
| Turbo v4 lip-sync, 1.5 MP 9:16, 5 s (with the INT8 decode VAE) | 722 s standard | **351 s** | same character and performance |
| Turbo v4 two-character scene, 3 shots (opening, first + last, opening), 1.5 MP 9:16 | 2,208 s standard | **1,086 s** | same |
| Singularity Ref2V God, 3 shots, 1.5 MP 9:16 | 1,612 s Sage, 2,648 s standard | **1,348 s** | same faces and performance |
| Singularity Pika flow opening frame, 1.5 MP 9:16 | 413 s Sage, 666 s standard | **348 s** | same performance |
| Singularity God lip-sync (Native AudioLock), 1.5 MP 9:16, 5 s (2026-11-20, issue #67) | 584 s Sage | **432 s** | frames practically identical |
| LTX lip-sync, 1600×896, 6 s | 259 s standard | **153 s** | frames nearly identical (PSNR 28) |
| LTX two-character scene at 2 MP (1056×1888), 3 shots | 910 s standard | **667 s** | same motion |

- **Where it is offered:** Turbo opening frame, lip-sync and first + last
  frame; Singularity reference, opening frame and lip-sync; LTX lip-sync, opening frame
  and first + last frame. Everything else refuses it until it is tested.
- **On Turbo, Int8 also decodes with the INT8 video VAE**
  (`minimax_h3_video_vae_int8_convrot`): 63 s -> 27 s at 1.5 MP, PSNR 42-47 dB
  against the fp16 VAE on the same latent. Turbo was tested that way.
- **Memory:** the same GPU peak as standard (9.4-9.8 GB at 1.5 MP and 2 MP).
- **Same seed, slightly different take:** like Sage, it changes the numerics,
  so the same seed gives the same scene and beats with small differences in
  motion (PSNR 21-29 against standard).
- **At LTX 2 MP the decode dominates:** sharp decode takes 86 s per shot with
  either attention, so the gain there is 27% instead of 41%.
- **Not offered:** block skipping. Skipping 6 or 12 quiet transformer blocks
  saved another 10-20% on Turbo but softened fine detail in motion (lab
  K2/K4).
- **ClipProj 4B** is a lighter text encoder, marked experimental in the app;
  its quality and speed are **untested** in the lab.
- **Full lab write-up:** `docs/H3_PERFORMANCE_TESTS_RTX3080.md` has every
  measurement (one-step profile, VAE decode, block probe and skipping, what did
  not help) and a checklist for repeating the tests on another machine.

## LTX

LTX 2.5 runs one distilled 8-step pass and generates sound with the video. All
modes accept 1–10 s, except reference (up to 5 s).

| Mode | Size | Time for 5 s | Source |
| --- | --- | --- | --- |
| Text | 1600×896 (Balanced, 16:9) | 3:25–3:45 | app T10, T7 |
| Opening frame | 896×1600 (Balanced, 9:16) | 2:49 (4:50 with both options on) | app T11, lab AV1 |
| Closing frame | 896×1600 | 3:50 | app T8 |
| First + last frame | 896×1600 | 3:45 | app T9 |
| Lip-sync | 896×1600 | 2:54–3:46 | app T12, lab D2 |
| Reference, LTX 2.5 | 1536×896 | 3:12–4:21 | app T1–T3 |
| Reference, LTX 2.3 | 1536×896 | 5:08–5:23 | app T4, T5 |
| Opening frame, 10 s | 896×1600 | 7:23 with both options on | lab AV2 |

### LTX lip-sync

- Use a **close-up opening image** (face filling most of the frame) and a
  prompt that describes **that same framing** with a **static camera**. A
  prompt asking for different framing (for example "knees to head") made the
  camera pull back and the face drift [T2 vs T3]; close-ups made the mouth
  movement big and clear on every seed [C1, C2].
- **Balanced (896×1600) is the sweet spot**: lip-sync as good as the 1 MP run
  and clearly sharper [D2]. **High (1056×1888)** is sharper but the mouth moves
  less [D1]. Upscaling a finished clip adds sharpening, not detail [D3].
- One full-size pass, no latent upscaler: the two-stage graph loosened lip
  timing [C3, C4].
- Compared with H3 on the same audio: LTX is faster, but H3's mouth movement
  was more natural, and LTX occasionally warped the face for a frame or two on
  a 7-second speech clip [E-D1, E-D2].

### LTX text and image-to-video

- **Describe motion, camera and sound** in the prompt; LTX makes the audio.
- **Keep actions gentle.** A fast spin made the character's parts pop between
  frames; removing the spin cut flicker by 25% [V4 vs V7].
- **"Sharp decode"** removes the soft frames that the default decode leaves at
  every 2-second mark (seen at 4 s on [T11], absent on [T6]). It was slower in
  the app while another ComfyUI held GPU memory [T6]. Turn it on for anything
  you will watch closely.
- **"Calm sampler"** reduced detail flicker by 14% in the lab [V6], but only
  1–4% in the app tests [T6 vs T11, T7 vs T10]. Optional.
- Both options apply to text, opening, closing and first + last frame only.

### LTX reference

- **One reference sheet** (characters, props and location laid out in panels).
  Describe each element by its position on the sheet, then the scene, motion,
  camera and sound.
- **Landscape only, 1536×896, up to 5 s.** The Ingredients LoRA was trained only
  at 768×448; vertical sheets [R8] and other sizes [R15, R16] animated the sheet
  instead of making a scene, and 10 s clips cut to a new shot halfway [R13, R14].
- **2.5 or 2.3:** 2.5 kept every character in frame in the lab where 2.3 lost
  one [R9 vs R21, R22] and is faster; 2.3 is a separate checkpoint that needs
  about 43 GB of RAM.
- **Both models sometimes open on the sheet** before cutting to the scene
  (2.5: [T1, A1]; 2.3: [T4, T5]). The app checks every reference clip and
  re-renders it with a new seed, up to three times
  (`backend/reference_check.py`). The reference times in the table are single
  renders measured before that check existed; a re-rendered clip takes
  proportionally longer.
- For 2.5, prompts in the `### Reference Sheet Description` /
  `### Target Description` format needed fewer re-renders than
  `Reference sheet:` / `Generated video:`.
- **Vertical character scenes:** make a vertical still from the sheet, then use
  opening-frame mode. That route gave the cleanest vertical clips [V1, AV1, AV2].

Details of each LTX recipe: `docs/ltx-2.5-ia2v-workflow.md`.

### High-resolution comedy production measurement (2026-10-22)

The first Snack Cartel opening-frame job (`a1e979661e104d909841d09a91acff9f`)
used LTX 2.5, High landscape 1888×1056, 8 steps, sharp decode and calm
sampler enabled, native generated audio, and an 8-second request. Generation
took **574.4 seconds (9:34)** on the reference machine. The actual file had
193 decoded frames at 24 fps (8.041667 seconds), with one audio stream
(8.010 seconds). FFprobe and full FFmpeg audio/video decode passed. This is
one measured run, not a timing guarantee for all clips or a quality benchmark.

For a native last-frame continuation, preserve the source and extract frame
`nb_read_frames - 1` by decoded frame index. The current `backend/media.py`
helper seeks 0.20 seconds before EOF and takes the first frame there, so it is
a near-end frame rather than the exact final decoded frame. The production
uses a project-local exact-frame extraction without changing the app helper.

### Night Train image preparation (2026-10-23)

Through the app's Image Lab on the same RTX 3080 10 GB, Flux Krea's
`krea_t2i_simplified_workflow.json` made 1600×896 masters in **63.6–71.2 s**
(20 steps; corridor, dining car and luggage van). A character sheet took
50.9 s. These are render timings, not perceptual-quality acceptance.

Qwen Image Edit 2509's `qwen2509_i2i_1input.json` defaults to the encoded
source-image latent scaled to about 1 MP, even when the app's output size is
1600×896. Select its exposed **Switch latent** option (`boolean=true`) so the
empty-latent width and height govern the output. An actual native 1600×896
edit completed in **165.2 s**, seed 102302, app run
`4e15201822e74eb18f6a16ff625875f0`. This used normal per-run controls; no
saved workflow or runtime was modified. The app currently treats an integer
default for the image-scale megapixel field as an integer-only override;
do not pass a fractional override for that field.

Night Train's user performs visual/listening review and requested that strict
inspection gates be skipped. Exact submissions and timing records are in
`state/night_train/execution.json`; pilot comparisons are documented in
`docs/ltx25_test/PILOT_RESULTS.md` once rendered.

The first real Night Train LTX first+last-frame pilot
(`2ba038d02a8c458ebac5f9e279bfe4df`, seed 102351) took **262.1 s** at
Balanced 1600×896, 5 s, 8 steps, sharp decode on and calm sampler off.
App-recorded peak VRAM was **9908 MiB / 10240 MiB**. Its file has 121 frames
at 24 fps, duration 5.041667 s and AAC audio; ffprobe and full FFmpeg decode
passed. This is a technical result; visual acceptance belongs to the user.

### Tumble Puffs opening-image sample (2026-10-23)

The six-second Tumble Puffs opening-image job
(`a857ca583bce433a9389470ae6736820`, seed 1023603) used **LTX High
1888×1056**, 8 steps, sharp decode on, calm sampler off and generated audio.
It took **415.8 s (6:56)**, with app-recorded peak VRAM **9339 MiB** and RAM
37641 MiB. The file has 145 frames at 24 fps, duration 6.041667 s and AAC
audio. FFprobe and full FFmpeg decode passed. This is a technical proof;
the user supplies visual feedback.

The selected cast and opening images were generated directly with **Codex
built-in ImageGen**, following the user's correction. Their source files
are 1672×941; the LTX job used the app's High landscape output size. Exact
image prompts and video settings are retained under `state/tumble_puffs/`.
The Tumble Puffs runner refuses app image submissions. Use built-in ImageGen
for future stills and the bridge app for LTX video generation.

### Fluffies native-audio production measurements (2026-10-23)

The main bridge rendered Fluffies using **LTX 2.5 Balanced landscape
1600×896**, eight steps, sharp decode enabled, calm sampler disabled and
native audio enabled. These measurements used the existing legacy ComfyUI
memory mode on the RTX 3080 10 GB; no model, workflow or environment change
was made for production.

| Job / mode | Request | Generation time | Peak VRAM | Source file |
| --- | --- | --- | --- | --- |
| `b3f6adb0caf7449d9a600d6085adf638` / first + last frame logo | 8 s | 433.0 s | 8817 MiB | 193 frames, AAC |
| `2405e969351044bb97f9b7c465eb84b2` / opening image E01 | 8 s | 402.8 s | 8817 MiB | 193 frames, AAC |
| `043411bc0ea54de6a13254fcdb3c98ea` / opening image E02 | 6 s | 285.0 s | 7825 MiB | 145 frames, AAC |
| `2630d65f261044d98a21cf0e1c3c5181` / opening image, eight-character intro | 10 s | 519.5 s | 9755 MiB | 241 frames, AAC |

All four passed ffprobe and full FFmpeg audio/video decode. Sources have
one extra video frame at 24 fps; exact edits use 192 frames for eight seconds
and 144 for six. The 22-second intro/E01/E02 preview has exactly 528 frames
and preserves native sounds with an original instrumental score mixed below
them. These are measured technical results; the user reviews movement,
character sounds and creative quality.

Production handoff: `docs/ltx25_test/FLUFFIES_PRODUCTION_PLAN.md`. The
native-audio editor is `docs/ltx25_test/fluffies_shortcut_finish.py`; do not
use the older silent-source assembler for this episode.

User feedback on the initial 22-second preview identified posed opening holds
and an unstable generated logo letter. A corrected nine-second demonstration
cuts 2.5 seconds off each of the first two story sources. The active episode
revision renders ten-second sources and uses eight-second cuts after a
two-second lead-in. The eight-character intro v4 preserves the selected full
RGBA wordmark as a separate animated foreground layer over app-generated
character motion; the model does not synthesize letters. See
`docs/ltx25_test/FLUFFIES_MOTION_REVISION.md` for current manifests, exact trims,
output IDs and resume commands.

The later **Wobbly Surprise** production keeps the user's uploaded ten-second
1080p opener and uses variable-length story cuts with a 2.5-second source
lead-in removed. Same main-app LTX Balanced settings, native audio, sharp
decode and legacy runtime. Measured source renders:

| Job | Request | Generation time | Peak VRAM |
| --- | --- | --- | --- |
| `8f444a1475f34d8a829fcba6f77ec006` / C01 | 9 s | 498.2 s | 9639 MiB |
| `78772d66eb6b4c318b9b107ecdc86677` / C02 | 9 s | 462.2 s | 9637 MiB |
| `e3f3e26368a04e3798db1e980810ff03` / C03 | 7 s | 345.2 s | 8904 MiB |
| `d80cd147d7824bc18f8e39ffb92c1795` / C04 | 8 s | 401.8 s | 9159 MiB |

All four source renders passed ffprobe and full decode. The 31.5-second
1080p preview has exactly 756 frames at 24 fps and includes the selected
opener plus all eight characters across four settings. The story source
frames are normalized from native 1600×896 into the opener's 1920×1080 canvas
in post; the app generation size was not changed. Current production plan:
`docs/ltx25_test/FLUFFIES_WOBBLY_SURPRISE_PLAN.md`.

### Rainbow Engine source measurement (2026-10-24)

Fluffies Episode 05 uses the existing main-app LTX 2.5 Balanced landscape
recipe (1600×896, eight steps, sharp decode and calm sampler enabled, native
audio, existing legacy runtime). Its first nine-second source, job
`ea741934e07d4b5c8d75fb00cfe21325`, took **555.3 seconds** and peaked at
**9711 MiB** of VRAM and 46273 MiB of system RAM. The actual file has 217
frames at 24 fps, duration 9.041667 seconds, and AAC audio. FFprobe and full
FFmpeg audio/video decode passed. This is one measured source, not a timing
guarantee for every shot.

The superseded draft authored 100 seconds of story plus the selected ten-second intro
and outro. Each story source includes three extra seconds; the initial edit
begins two seconds into the source and retains its authored six or seven
seconds. This reserves room for removing reference-pose holds without
shortening the story action. The first cut's body/foot changes were inspected
at 0.125-second intervals; camera/water pixel changes alone are not accepted
as evidence of character motion. Remaining sources and the final master
require their own checks. Plan, exact in-points and evidence:
`state/fluffies_ep05_rainbow_engine/`.

**Creative correction, 2026-10-25:** the user rejected the initial sources
for green ribbon-like intrusions, inconsistent wheel motion, opening holds
and an unstable indigo character. The narrow onset checks above did not
establish full action quality. Technical decode proofs remain valid; the
original scenes are not approved final footage. Full production is held
while prompt revisions are researched and tested. See
`docs/ltx25_test/FLUFFIES_LTX25_PROMPT_REVIEW.md`.

**Revised production, 2026-10-25:** the active plan is
`state/fluffies_ep05_rainbow_engine/review_v3/`. The user clarified **120
seconds of story excluding bookends**, so the master target is **140 seconds /
3360 frames** at 24 fps. The wheel is removed entirely; a stationary stone
basin supplies the obstruction. Lumi now has an upright two-arm/two-leg body
without a tail. A wheel-free test that duplicated its tail was rejected.

With the same Balanced/eight-step/sharp/calm/native-audio recipe, accepted
Lumi source `6e8f3312bbf94113908f228c54e2f593` requested nine seconds and took
**520.6 seconds**, peaking at **9384 MiB VRAM / 44397 MiB system RAM**.
Delivery source `723397d02f0f400cbcd8c7fbfb7385cd` requested ten seconds and
took **597.9 seconds**, peaking at **9867 MiB VRAM / 46551 MiB system RAM**.
They contain 217 and 241 frames respectively, with AAC audio and passed full
FFmpeg decode. These are individual measured runs, not a duration or memory
guarantee for other settings.

The actual delivery cut starts at frame 90 for six seconds; the Lumi cut
starts at frame 18 for seven seconds. A replacement arrival source, job
`8dcc30610333441786dba8a2ba6d34c2`, also passed frame-based motion/anatomy
review with a frame-18 six-second cut; a preceding side-profile walk was
rejected for an invented Bobo tail. Do not apply a universal two-second trim
or count water/camera pixel changes as body motion. The complete source and
the chosen action window both require inspection. The original Python score
was regenerated to the corrected timeline. The full episode remains in
production and has not yet been assembled or uploaded.

**Story replacement, 2026-10-25:** the user subsequently rejected the entire
basin treatment for repetitive staging, one location and weak storytelling.
Its sources remain preserved but must not be assembled or published. The
active production is now `state/fluffies_ep05_runaway_light_seed/`: 32 shots
across six sequences and five connected locations, retaining exactly 120
seconds of story plus the selected 10-second intro and 10-second outro.

The new lighthouse establishing source, job
`94cf6ae4b0e749a2875d16f523d30f39`, requested eight seconds using the unchanged
Balanced 1600x896/eight-step/sharp/calm/native-audio recipe. App metrics report
**432.8 seconds**, peaking at **8939 MiB VRAM / 44041 MiB system RAM**. Its
193 frames at 24 fps, H.264 video and AAC audio passed ffprobe and full FFmpeg
decode. A frame-based review selected source frames 48-131 for the 3.5-second
establishing cut. This is an environment-only shot: its moving camera and
clouds establish no evidence about character animation. The complete new
episode is still in production; no replacement master has been published.

## Upscale and motion smoothing (finished or uploaded videos, 2026-11-08)

Every finished video card has two buttons, **החלקת תנועה** (motion smoothing) and **הגדלה** (upscale).
The **עיבוד וידאו חיצוני** button above the results does the same for an uploaded video (MP4, MOV, WebM
or MKV, up to 500 MB and 60 s). Each request queues a new job (engine `post`). A job made from a card is
filed in the same project folder as its source and never changes the source.

Uploads are first re-encoded with FFmpeg (H.264 CRF 10, AAC). That applies a phone's rotation flag and
turns a variable frame rate into a constant one.

Measured through the lab bridge on the RTX 3080. Every output passed `ffprobe` and a full FFmpeg decode
with its sound:

| Method | Result | 5 s, 1632×928, 24 fps | 5 s, 1920×1080, 30 fps (upload) |
| --- | --- | --- | --- |
| RIFE 4.26 | 2× frames (24 → 48 or 30 → 60 fps), same size | 21 s · 2.1 GB | 31 s · 2.5 GB (also 1080×1920) |
| FILM | the same, a little smoother on large motion | 78 s · 7.4 GB | 123 s · **9.77 GB**, so the app refuses it |
| Lanczos | resize to a 1920 or 2560 long side; adds no detail | 23 s to 1920×1080 · 1.5 GB | 42 s to 2560×1440 (also 1440×2560) |
| Real-ESRGAN ×2 | sharpens edges and textures, then Lanczos to the target | 232 s to 2560×1456 · 4.7 GB | 378 s to 2560×1440 · 6.1 GB |
| Lanczos on 299–300 frames | a smoothed clip or a 60 fps clip to 2560×1440 | 62 s (48 fps, 247 frames) | 73 s (60 fps, 300 frames) |
| Real-ESRGAN on a smoothed shot | 247 frames, 48 fps, to 2560×1440 in one pass | 454 s · 6.8 GB VRAM · 31 GB ComfyUI RAM | not allowed (not tested) |

**No limits since 2026-11-29 (user decision):** the sizes, frame rates and lengths below are what the lab measured, not
limits. The server refuses only impossible requests (an unknown method, a target that is not bigger, a clip already at the
chosen rate); past the measured ones the job is queued with a note (`post_options.warnings`, also shown in the sheet).
Every finished card offers upscale and smoothing, also an upscaled or smoothed one. App runs 2026-11-29 (test copy):
RIFE 60 fps on a 15 s 2560×1440 24 fps clip (8 chunks of ~46 frames, ×5 then every second frame): 903 frames at 60 fps in
5.4 min, every chunk seam as smooth as the frames around it; RTX VSR to 2560 on a 48 fps 1632×918 clip (723 frames): 75 s.

Measured (earlier these were limits):

- Real-ESRGAN measured on sources up to 1920×1080 (either way round). RIFE and FSR 3 up to 2560×1456, so an
  upscaled clip can be smoothed too (issue #41). FILM up to 1632×928:
  at 1080p FILM peaked at 9.77 GB, the edge where this card spills into shared memory, and at 2560 it spilled.
- Any length (issue #44). One pass of the 18 s character-swap clip (432 frames, 736×1280, 24 fps)
  worked for every method on the 3080: RIFE 42 s / 1.5 GB, FILM 143 s / 4.7 GB, Lanczos 110 s / 1.1 GB,
  Real-ESRGAN ×2 to 1472×2560 530 s / 6.8 GB, RTX VSR 48 s / 1.9 GB, FSR 3 14 s / 1.3 GB. RIFE, FILM,
  Real-ESRGAN and Lanczos keep the whole clip in RAM, so one pass takes up to that many frame-pixels
  (432 frames at 736×1280, about 270 at 1632×928, never fewer than 150); a longer clip is cut into chunks
  inside one job, each processed like a short clip, and joined in order with the source's sound. Smoothing
  chunks also read the next chunk's first frame, so the frame between two chunks is still made. RTX VSR and
  FSR 3 stream frame by frame and never split for length (FSR 3 splits at hard cuts, see below). The job card shows the chunk count (for example 2/3).
- Smoothing was measured on 24 and 30 fps sources. A 48 fps clip can now be smoothed again (×2 = 96 fps), with a note.
- **RIFE 60 and 120 fps** (issue #52): extra choices next to the usual ×2. RIFE ×5 turns 24 fps into 120 fps (four new
  frames between each pair); 60 fps keeps every second frame of that (an FFmpeg step on the CPU), which lands on exactly
  60 fps. Lab 2026-11-10, Missed Bus face and the rooftop jump (1632×928, 124 frames): 36 s and 42 s, 3.7 GB, 616 frames at
  120 fps; the user watched 24, 48, 60 and 120 fps side by side and rated 60 and 120 good. ×5 holds 5× the frames in RAM,
  so the tested size was **24 fps clips of up to 124 frames (5.2 s) at up to 1632×928** in one run. Since 2026-11-29 any
  clip: longer or bigger clips run in chunks sized from that run (124 × 1632×928 frame-pixels at ×5, about 50 frames at
  2560×1440), joined at the RIFE rate and then stepped to 60 fps; other source rates get the multiplier and step that land
  exactly on 60 / 120 (30 fps: ×2 / ×4; 48 fps: ×5 every 4th / every 2nd), or a resample when none does. 120 fps
  files are 9-42 MB; most sites play 60 fps at most.
- **Hard cuts** (issue #43, 2026-11-30): RIFE, FILM and FSR 3 blend the last frame of one shot into the first of the next
  at a hard cut, one ghost frame (FSR 3 a warped close-up with the wide still showing through). Before a smoothing job
  is queued the bridge finds the cuts on the CPU (under a second for a 27 s take): a frame is a cut when FFmpeg's scene
  score is at least 0.2 AND its PSNR to the previous frame is at most 15, on small copies, and no other such frame is
  within 8 frames. Each shot is then smoothed on its own (a chunk edge at every cut), and the place of the ghost frame
  holds the shot's last real frame (RIFE/FILM: one padded copy; FSR 3 already ends each shot on a copy of its last
  frame), so the frame count and the sound stay as before. The card shows "3 shots · cuts at 7.3 s, 14.6 s". If the
  check cannot read a video, the job still runs as one shot and its notes say so.
  The rule was checked on every finished lab clip (773): the plain rule flagged 17 clips with a "cut" every 4 frames
  (a sprint, a man sitting down: fast moves jump at the video VAE's 4-frame steps), which the 8-frame check removes; of
  the weakest detections left, 6 of 8 were real cuts on the frames and 2 (one uploaded clip that jumps by itself) cost
  one held frame each. App runs on the cut-back take (653 frames, cuts at 175 and 350), test copy: RIFE ×2 105 s,
  RIFE 60 fps 237 s, FSR 3 27 s (one run: 23 s), FILM on the PRISM take (cuts 124, 248) 148 s, RIFE on a 5 s sprint
  with one real cut 22 s. At every cut the frame before it equals the shot's last frame (48-55 dB) and the next one is
  the new shot's first (48-57 dB); frame counts, sound length and full decodes as one run.
- Upscale targets have a 1920 or 2560 long side. Near-16:9 and near-9:16 sources get the standard sizes
  1920×1080 / 2560×1440 (or 1080×1920 / 1440×2560). The app's frame sizes are 1.75–1.83 wide, not
  exactly 1.78, so up to 2.6% is cut from the center to fit; 1632×928 loses 1.1%. Standard sizes keep
  every upscaled shot the same size, whatever engine made it, and match what video sites expect. Other
  shapes (1:1, 4:3) keep their own proportions.
- To do both on one shot, either order works with RIFE or FSR 3: smooth first, then upscale the result (Lanczos,
  or Real-ESRGAN up to 1632×928), or upscale first and smooth the 2560 clip. Whole 2560×1440 shots, measured in the
  lab on 2026-11-09: RIFE 37–47 s at 2.3 GB, FSR 3 13–16 s at 1.5 GB (124–141 frames, 24 → 48 fps). FILM at
  2560×1456 used 9.8 GB plus 4 GB of shared memory (about 1 h 16 min per 15 s cut), so it is not offered there.
  In the lab, smoothing first was about 10× faster than upscaling first.

Why these limits: FILM at 2560×1456 spilled past 10 GB (12+ minutes per window), and longer clips need
the lab's frame windows, which the app does not have. The models are in `models/frame_interpolation`
and `models/upscale_models` of the app's ComfyUI.

### RTX VSR and FSR 3 through Visual Enhancer (issue #39, 2026-11-09)

Two more choices appear in the same sheet when Visual Enhancer is set up: **RTX VSR** (upscale) and
**FSR 3** (smoothing). They are not ComfyUI nodes. The worker runs the user's own `VE_CLI.exe` from
[Visual Enhancer](https://github.com/Merserk/dlss5-visual-enhancer) v22.0 in the same job queue, after
freeing ComfyUI's models, with a 15-minute limit; a cancel stops the process.

Setup: Visual Enhancer's license forbids redistributing it, so the app never downloads or ships it.
Download it yourself and set `visual_enhancer_cli` in the ignored `config.local.json` to the full path of
`VE_CLI.exe`. Without it the choices are hidden and the server refuses them with that reason.

Measured as app jobs on the RTX 3080 (uploads to an isolated test instance, 2026-11-09). Time is the
whole job, VE plus the crop and encode; VRAM is the whole-GPU peak. Every output passed `ffprobe` and a
full FFmpeg decode with the source's sound:

| Method | 5 s, 1632×928, 24 fps | 5 s, 1920×1080, 30 fps (also 1080×1920) |
| --- | --- | --- |
| RTX VSR to 2560 wide | 16–18 s · 1.6 GB → 2560×1440 | 18 s · 1.7 GB → 2560×1440 / 1440×2560 |
| RTX VSR to 1920 wide | 10 s · 1.5 GB → 1920×1080 | not offered (already that size) |
| FSR 3 frame generation ×2 | 6–10 s · 0.9 GB → 48 fps, 248 frames | 13 s · 1.0 GB → 60 fps, 300 frames |

For comparison on the same 1632×928 shots: Real-ESRGAN takes about 232 s and RIFE about 21 s.

- RTX VSR kept natural skin where Real-ESRGAN retouched it, and it is about 20× faster. It is the
  recommended upscaler when Visual Enhancer is installed.
- FSR 3 is four times faster than RIFE, but on fast action (the Pika jump) the face smeared and edges
  broke into blocks, and a slow face showed small specks. It looked good on the slow Missed Bus shot.
  Check fast shots before using it; RIFE stays the default.
- Limits: RTX VSR takes sources up to 1920×1080, FSR 3 up to 2560×1456 (so it can smooth an upscaled clip,
  issue #41); both up to 30 fps and 150 frames, the tested range. RTX VSR does not run on a smoothed clip (not
  tested): upscale first with RTX VSR, then smooth the 2560 clip with RIFE or FSR 3.
- RTX VSR can return 1-4 frames short at the end (Kage 2026-12-16: 117 and 120 of 121). Since issue #108 it
  runs on the clip plus 8 spare frames (its last frames played backwards) and the result is cut back to exactly
  the source's frame count, holding the last frame if VE is still short. Tested 2026-12-17: 121 in, 121 out, 19 s.
- VE stretches to the size it is given, so the app renders RTX VSR at the source's own shape (for example
  2560×1456) and then cuts the center to the standard size like the other upscalers. VE re-encodes the
  sound at a lower bitrate, so the app copies the source's original track back. The final file is H.264
  CRF 12 like the ComfyUI jobs.
- Not offered: DLSS frame generation (refused on RTX 30 cards), PeakMagnetar (about 2.5 hours per shot),
  DLSS Super Resolution (its modes fix the output at 2× or more, so it needs another resize).

## LTX x2 + refine (issue #111, 2026-12-17)

A generative upscaler for shots **without faces**. It is a choice in the **הגדלה** sheet (finished cards and uploads):
the clip goes in at half size (960 on the long side), the LTX 2.5 latent spatial upscaler doubles it, and the 22B
distilled int8 model refines it lightly (euler_ancestral, explicit sigmas) with the clip's own prompt led by a
sharp-detail line, the clip's sound held fixed. The result is 1920 on the long side, 24 fps, with exactly the clip's
frames and sound.

- **Where it came from:** the lab upscaler A/B on the Kage no Yaiba clips (2026-12-01): it was the only upscaler the
  user rated better than the source on fabric, but it changes faces. The Kage final used it at 0.80 on the pure fabric
  shots only (the characters went through RTX VSR + H3 detail instead).
- **Strengths:** 0.80, 3 steps (recommended, the Kage finals) or 0.725, 2 steps (closer to the source, a bit softer).
- **Length:** up to 121 frames (5 s) in one run. Longer clips run as chained pieces of at most 97 frames that overlap
  by 9 frames; every piece after the first pins its frame 0 to the previous piece's refined frame
  (`LTXVImgToVideoInplace`, strength 1) so the design carries over, and the pieces are joined with a crossfade over
  each overlap. A random seed per piece (recorded in the run details).
- **Measured** (RTX 3080 10 GB): lab runs 121 frames 182-239 s, 97-frame pieces 138-193 s, peak 9.5-9.75 GB, no spill.
  App test 2026-12-17 (test copy, Kage "world tear" fabric shot, 1632x928, 0.80): 72 frames in one run 96 s; 124
  frames as two 73-frame pieces 281 s; both 1920x1080 with the clip's frame count and sound, full decode, no jump at
  the join (Vault: b1d26ed2, 5d71c473).
- **Warnings, never refusals:** faces change; measured on 16:9 landscape clips; past 15 s; non-24 fps clips are
  converted to 24 fps.

## H3 detail (2026-11-10, issue #50; on any video since issue #69)

RTX VSR, Real-ESRGAN and Lanczos only sharpen what is in the clip. The **פרטים H3** button (on every finished video
card since issue #69; best on an **RTX VSR 1920** card) runs a short second H3 pass that redraws real detail (fabric, skin, eyes, hair, background) with the original
clip's prompt and model, keeping its motion, face, lips and sound. It uses bbaudio-2025's MMH3 Ultimate Upscale node
(time chunks of 68 frames with 17 frames of overlap; the sound passes through untouched).

Lab A/B on the RTX 3080, 2026-11-10, against RTX VSR alone on the same frames
(`D:\h3-omnilab\tests\h3_detail_pass\RESULTS.md`). The user rated every one of these good:

| Clip | Source | Time | Result |
| --- | --- | --- | --- |
| Missed Bus S02, slow face | Pika flow 1632×928, 5 s | 332 s | same face; 0.30 slightly crisper lips and lashes, 0.60 starts to retouch the skin |
| The Package rooftop jump | Pika flow 1632×928, 5 s | 332 s | the clearest gain: RTX VSR leaves motion smear, the pass redraws the bag, fabric, sweat, hair and the town |
| Yoni lip-sync | Turbo v4 928×1632, 4.5 s | 275 s (2 steps), 331 s (3 steps) | mouth shapes match RTX VSR at every checked frame up to 0.75 × 3 steps; 0.75 starts to change painted patterns |
| The Last Fold | Pika flow 1024×576, 15 s, two hard cuts | 901-913 s | clean at both cuts, no chunk seams; the close-up's lashes, iris and pores clearly sharper than RTX VSR |

Peak VRAM was 9.5-9.7 GB in every run, peak RAM 47-58 GB for 5 s and 61 GB of 64 for 15 s.

Strengths (explicit noise levels; a scheduler "denoise" at shift 6 starts much higher and redrew mouths in the lab):
**0.30** (light), **0.45** (recommended), **0.60**, and with 3 steps **0.60** or **0.75** (the sharpest).

Lesson 1 night market A/B (2026-12-04): `ac6085c3` at 0.45 took 369.9 s and `4f53f881` at 0.60 took
498.2 s. Both used the same 1080p RTX VSR input, seed, prompt, and two steps. The stronger pass slightly
redrew the stone texture and the glasses reflections. At the sampled frames the detail gain over 0.45
was modest, and the foreground finger stayed blurred at both strengths. The 0.60 clip passed a full
FFmpeg decode at 1920×1080, 24 fps, and 124 frames, with audio present.

**No limits (user decision 2026-11-24, issue #69).** The button is on every finished video card, uploads included;
nothing is refused except an unknown strength or a clip under 5 frames. The sheet warns instead:

- **Size:** measured at 1920×1080 / 1080×1920. Above 1920 on the long side the frames do not fit in 10 GB and spill
  into system RAM, so it runs very slowly; upscale to 1920 with RTX VSR first for the tested result.
- **Length:** measured up to 362 frames (15 s, 61 GB of 64 GB RAM); longer clips are accepted with a RAM warning.
  H3 needs 17n+5 frames, so the clip is padded up to the next such length with its last frames played
  backwards, and the result is cut back to the clip's own frame count (issue #108: a 121-frame clip used to lose
  14 frames). A clip without sound gets a silent track for the graph and comes back silent.
- **Frame rate:** clips that are not 24 fps (for example smoothed 48 fps cards) are converted to 24 fps first.
- **Model:** the Pika flow (FL2VA int8 + Pika Flex LoRA) for every clip, Turbo v4 for Turbo v4 lip-sync clips. It was
  measured on Pika-flow opening-frame and Turbo v4 lip-sync clips; other engines and uploads get a note on the card.
- **Prompt:** the original clip's prompt (followed back through upscale and smoothing cards), or the one typed in the
  sheet; uploads without one get a neutral "keep everything, sharper detail" prompt.
- **To 2560:** press **הגדלה** on the H3 detail card and choose RTX VSR (about 17 s, 2.3 GB). Lab 2026-11-10, same two
  clips: H3 detail at 1920 then RTX VSR to 2560 took about 6 min and added almost no flicker (+0.014 on the face, against
  +0.12 for native 2560 with 512 px tiles, which also left a blue streak on the rooftop arm). Native 2560 is not offered:
  the pack's seam-free tiling removed the flicker (+0.006) in 12 min but used 62 of the PC's 64 GB of RAM.
- **Lab 1440p retry (2026-12-04):** `7c9c676c` finished 2560×1440 H3 Detail 0.45 at 24 fps, 124 frames, using 34-frame
  sampling chunks, 17-frame overlap, and no spatial tiles. It took 812.7 s, peaked at 9,532 MiB VRAM and 55,277 MiB
  system RAM, and the worker reported no spill. The same input at 68 frames (`eba46119`) spilled before its first
  sampling step finished and was canceled on request. The 34-frame output passed a full decode and retained the cut
  at frame 52. This is a measured lab result for this clip, with visual and audio preference pending.
- **158-frame Juno master (2026-12-05):** RTX VSR dropped tail frames from the unpadded 1632×928 input. Padding
  eight frames before RTX VSR and trimming afterward restored the exact 158-frame, 2560×1440 timeline. The first
  H3 Detail attempt `665e91fb` spilled in model initialization. The retry `18fb2165` used the same input, seed,
  0.45 strength, and 34-frame chunks with 17-frame overlap. It changed the video encoder to `VAEEncodeTiled`
  with 512 px tiles, 64 px overlap, and 64-frame windows with eight frames of overlap. It finished in 966.6 s
  with 9,528 MiB peak VRAM and no detected spill. The tutorial master passed full decode and kept the source
  dialogue stream bit for bit. The same tiled settings also completed the split-workflow clip (`f98b920e`,
  966.3 s) and the one-workflow clip (`0bc05ee5`, 962.1 s), each with 9,528 MiB peak VRAM. Both masters
  retained 158 frames and their source audio streams and passed full decode.
- Not offered (rejected in the same lab): the "draft, then latent upscale" two-pass route (10 s clips came out "not
  good") and RelayVSR ("low quality" on The Last Fold).

## Character swap (2026-11-09/10, issue #46)

Swap people in a finished job (its card's **החלפת דמות** button) or an uploaded video (the button in the results
header) with characters from a library. How it works, the API and how to make painted frames:
[`CHARACTER_SWAP_GUIDE.md`](CHARACTER_SWAP_GUIDE.md).

| Flow | Result on the 3080 (10 GB) | Time per ~5 s | Notes |
|---|---|---|---|
| Viggle, painted frames per part | best: 2 people on an 18 s stage clip right in every part, helpers untouched, window joins seamless | ~9 min (+ painting) | 1280×736 / 736×1280, int8 attention, 9.5 GB; up to 4 windows per job, longer clips chain jobs and join them. App run: 18 s (432 frames, 4 windows) in 2067 s; re-rendering one window 519 s plus a few seconds to stitch, every frame on time |
| Viggle, character picture only | good for one person close to the camera; with two look-alike people the characters blended, a far person kept the original face | ~8-9 min | the app run on a 5 s shot: 491 s, 9.5 GB |
| akatz V1.5 | one person; follows them through cuts and camera swings, but swaps whoever matches the description when they leave the shot | ~6 min | 512×928 at its "480" setting; the app run on a 5 s shot: 351 s, 9.5 GB; up to 149 s |
| Openjutsu (issue #58) | 1-3 people from one clean picture each, no painting; pieces without them keep the source; the user still prefers Viggle's look | 7-8 min at 736p | lab, 2026-11-12: The Last Fold 15 s at 736p (1312×736) 1640 s, 9.5 GB, bald throughout with the hair eraser; boxing (2) 434 s, beach party (3) 496 s, all right; café (4): one person started wrong, so the app allows 3; 480p is a draft (about half the time); up to 15.1 s |

Painted frames: Codex refuses frames it classifies as showing a public figure; use another image editor or a frame
from another render of the same clip (an akatz run) for those parts. Paint each later part from the first painted
frame of the same character, or he changes look at the window join.

## H3 video edit (2026-11-11, issue #54)

Edit a finished job (its card's **עריכה** button) or an uploaded video (**עריכת וידאו** in the results header) with
the Alissonerdx H3 edit LoRAs: the pixaroma Ep41 setups on Ref2VA int8 + Kijai's DMAD 4-step speed LoRA, 4 steps
euler simple, shift 12/3. The source's motion, face, lip movements and sound stay; the result is its own post job,
filed next to the source.

| Edit | What to write | 480×864 5 s | 704×1280 5 s |
|---|---|---|---|
| Text edit (`vfx_edit`) | One English sentence: change X into Y, while preserving Z. Point at things the way you see them | 133 s, flannel shirt exact | 322 s, sharper |
| Outfit from photos | 1-2 photos (one piece each, plain background) and a sentence that names them as @1 / @2 | 133 s; 3 seeds: jacket and cap, jacket and cap plus a stray arrow and text drawn on the wall, no change. Queue it again when it misses | **no change** on 2 seeds (576: cap only), so 480 only |
| Style | Anime, comic, manga or cartoon, or your own sentence (drawn styles with lines work best) | 128 s, clean cartoon, background colours shift | 314 s, finer lines |
| Head swap | One photo of the whole head and a short description of it; only faces you have the right to use | 138 s, identity held | 331 s, identity held |

- 10 s (243 frames) works at 480 (286-295 s, 9.9 GB). 704 at 10 s failed in the sampler on the 3080, so it is refused.
  A 10 s head swap turned the navy polo maroon on 1 of 2 seeds; every job gets its own random seed, so queue it again.
- App runs (lab bridge, project "H3 edit app test", 2026-11-11): text edit on a landscape clip 864×480 133 s and
  1280×704 313 s (coat changed, face and street kept); anime at 704×1280 on a portrait lip-sync clip 317 s.
- The clip is scaled and centre-cropped to the size (landscape clips get 864×480 / 1280×704), made 24 fps, and the
  first 5 or 10 s are used; a clip up to 0.5 s short gets its last frame held.
- Sharper 480 results: **הגדלה** → RTX VSR on the edit's card (about 10 s; it keeps the skin texture). In the lab,
  RTX VSR + the H3 detail pass at 0.45 was crisper but smoothed skin and cut the clip to 4.5 s; the detail pass is
  not offered on edit cards yet. 704 native looked the most natural where it works.

## Motion transfer (2026-11-11, issue #56)

In the edit sheet: **העברת תנועה**. Only the body pose comes from the video (one person, whole body or knees up); the
person, clothes, place and light come from the character (a library character or a sheet photo) and three boxes:
the character, what they do, the new place. Pixaroma Ep41 workflow 06: RT-DETR person box → SDPose whole-body stick
figure → Comfy-Org H3 Fun ControlNet Union (int8) on Ref2VA + DMAD 4-step at 0.7, 8 steps.

| Lab run (project "Motion transfer test") | Size | Time | Result |
|---|---|---|---|
| Tai chi, pixaroma sheet, temple courtyard | 704×1280 | 388 s, 9.9 GB | follows the hand moves |
| Same | 480×864 | 204 s, 8.9 GB | same, softer |
| Dance, "Suit man (me)" library character, neon rooftop | 704×1280 | 397 s, 9.96 GB | dances; full body (the clip is full body) |
| Dance, "Record-store man", beach boardwalk | 480×864 | 210 s, 9.0 GB | dances |

App runs (lab bridge, "H3 edit app test"): a library character dancing at 480 219 s, an uploaded sheet doing tai chi in
a new place at 704 380 s, both good. A fast rooftop jump (landscape 864×480, 210 s) did not hold: the character
crouched and ran but never leapt, and a bag became a board. Use clear, slower moves (dance, tai chi, gestures).

5 s only (10 s was not run). Pixaroma's notes: blurred fast hands come out smeared; the last half-second is the
weakest; another seed gives another take.

## Change what they say (2026-12-02, issue #99)

In the edit sheet: **לשנות מה הוא אומר**. The person's face is redrawn so they say a new line in **their own voice from
the clip**; the rest of the picture and the sound stay. Pick the clip (one shot, the first 5 s are used), tap the
speaker's face (needed when there is more than one person), choose man / woman / other, type the new line (English,
about 2-3 s of speech), set when it starts (the original sound, other people's lines included, plays until then;
start it in a quiet moment just before the old words), describe the person in a few words, and pick the strength.

Recipe (lab D:/h3-omnilab/tests/swap_redub, approved by the user on two scenes):

| Part | Setting | Why |
|---|---|---|
| Face redraw | H3 Face Refine track + 1024 canvas, SAM 3.1 face mask, Singularity Pruned v1.3 int8 + People + Turbo v4, int8 attention, T8 Dual-Clock beta 12/3, 8 steps cut to 0.7 or 0.9, tiled decode, stitched back | the whole face in one render; masking the eyes out or pasting the original eyes back never blended ("looks like shit") |
| Face pictures | three tight crops of the person from the clip (frames 6, 62, 118) | one photo copied that frame's look-down eyes; no photo changed the person |
| Voice | MelBandRoFormer vocals of the part being replaced as the H3 voice reference, audio stream starting from silence, prompt: "exactly the voice from <Audio 1>, only the words are new" | a voice from another clip "doesn't sound like her"; the stronger wording made the voice right |
| Sound | the original background for the whole clip + the original voices until the start + the new voice from 0.25 s before the start (both overlap for that moment) | H3's whole new soundtrack had quieter zaps and noise; a hard switch at the start cut the first word when H3 began it a little early ("So" lost in 44fe0711 and 1abb584a, back with the overlap on the same seed; issue #103) |
| Polish | none (no VOSR2) | the same look in 5.8 min instead of 13.4 (VOSR2 alone took 7.5 min at 1024) |

| Lab run | Source | Time | Verdict |
|---|---|---|---|
| Man by the window (realism keeper a6331f7f), "I should have stayed with you." | 1632×928 | 0.7: 359 s; 0.9: 395 s, 9.86 GB | "these look good" |
| Vex beside Doc (talk test 8cf46137), "Wait... Doc, is it breathing?", Doc's own line kept | 928×1632 | 0.7: 359 s; 0.9: 392 s | "both are good" |

Limits (the server refuses the rest): 5 s, sources up to 1664×928 or 928×1664, a sound track, strength 0.7 or 0.9, the
line starting between 0.3 and 4 s. Not run: 1080p sources, 10 s, other languages in `<d>`.
Only faces and voices you have the right to use: your own, invented characters, or people who agreed.

## Singularity, Pika and the official LTX templates

Ported from the H3 skin lab (October 2026). Each job is a single shot; none of these work in connected jobs.

**Singularity** (engine `singularity`, realistic skin): Prompt Mastery's model on the T8 Dual-Clock sampler, or on the
app's Turbo v4 graph (tier App flow). 0.8, 1.0 or 1.5 MP; up to 7 s at 1.5 MP, 10 s at 1 MP, 15 s at 0.8 MP (issue #97,
the measured long-take part lengths; over 7 s the memory nodes are added), 9:16 or 16:9, 4-16 steps (default 8), Sage or standard
attention, native encoder. The tiers pick the LoRAs: God (People + Turbo v4), Balanced (People + Ref2V 8-step), Max
(Ref2V 8-step), App flow (People on the Turbo v4 graph, no reference). Well tested: reference (about 40 jobs) and
lip-sync (8 jobs, keepers `cef0958e`, `d8dd0490`). Until 2026-11-05 every Singularity reference job ran without its
pictures (issue #20), which is why reference mode "never held" the singer's face and paint. With the fix, God and
Balanced kept the Shadow singer's face, paint and jewellery at 9:16, 1.5 MP (lab, 623 s and 621 s).

Sampler (advanced panel): T8 Dual-Clock (default, steps/scheduler/shift apply) or Pika (lcm on Pika's 6 fixed steps; the
other sampling controls are locked). Lab A/B 2026-11-05, Shadow reference, God Tier, 9:16, 1.5 MP, same seed: T8 8 steps
623 s, Pika 6 steps 480 s (23% faster), the same likeness; the Pika run opened in profile with the face visible where
T8 opened on the back of his head. Text mode, two characters, same seeds: T8 473/468 s, Pika 366/361 s; Pika gave a
different take of each (same description, different face and framing) and softer, less defined hands on the
fisherman. One seed per case. App flow keeps its own Turbo sampler.

**Singularity long take** (issue #65, skin option `parts` 2 or 3, reference mode): 10 or 15 s as 2 or 3 continuous
~5 s parts through Context-Loop (ethanfel/ComfyUI-MiniMaxH3-Context-Loop @ 43afeff). Each part is the normal
Singularity graph (same tier, LoRAs, sampler, attention, VAE and references); "Visual continuity" guides every later part
with the previous part's last 22 frames of picture and generated sound, so parts 2+ render 141 frames and keep ~5 s.
Write one full prompt per part in the prompt box, separated by a line with only `---` (each part can be a structured H3
prompt with blank lines inside; without `---`, blank lines separate the parts). Lab 2026-11-20 (God, int8, 1.5 MP 9:16,
3 parts, the redhead vlog): 15.08 s, 928x1632, 29 min (73.7 s/step), joins invisible (frame-to-frame change at both joins
1.1-2.5 against a clip median of 2.75); user: "It actually looks good with context loop". Only that case was tested;
16:9, 10 s and the other tiers are allowed by the user's choice and the form says so. A single 15 s pass does not fit
10 GB: the same setup with sol-attn sparse attention never finished its first step in 25 min (spilling at 9.96 GB).
A held prop can be duplicated if a part asks for it (the lab's "glances at her phone" added a second phone).

**Long-take continuity** (issue #80, skin option `continuity`, the user's choice per job; "המשכיות בין החלקים" under
the long-take buttons): **Visual continuity** (default) guides each later part with the previous part's last 22 frames
of picture and sound and lets it move freely; **Hard picture** (Context-Loop "Hard picture + protected audio") locks the
last 39 frames of picture and sound, so later parts render 158 frames and still deliver 119. Lab A/B 2026-11-24, same
seed, Singularity God int8, 1344x768, 2 x 5 s (text mode, `b08f8802` vs `d2a3e0ae`): part 1 identical, both joins
invisible (sharpness change at the join +4.0 % vs +3.1 %, brightness step -0.09 vs +0.46), part 2 moved about 30 % less
with Hard picture, 612 s vs 592 s, 9.5 GB each. On the PRISM beast (2 x 10 s, heavy fur and grade) Visual continuity
jumped +97 % in sharpness at the join and Hard picture +41 %. So: keep Visual continuity for normal scenes; switch to
Hard picture when a join visibly jumps. One seed per setting.

**Long-take part length and up to 9 parts** (issue #84, skin options `part_seconds` 5 / 7 / 10 and `parts` up to 9;
"אורך כל חלק" under the long-take buttons). Frames per part: 5 s 124 then 141 (Visual) or 158 (Hard picture); 7 s 175
every part; 10 s 243 then 260. 7 and 10 s parts get the Chunk FeedForward + Low VRAM Attention memory nodes
automatically. A take of more than 3 parts runs as batches of 3 on the same Context-Loop run inside the one job (RAM
climbs ~2.5-3 GB per part within one prompt and drops between prompts); each batch resumes the saved parts before it,
and only the last one deletes the checkpoints. Lab 2026-11-24/25 (God int8, man + redhead, rainy-café dialogue):
- 7 s at 1.5 MP: 9 parts, Hard picture, the man, the redhead and a small layout still, the long prompts below: 52.6 s in
  3 batches of 44-46 min (~2.3 h), no spill, peak RAM 47-51 GB, all 8 joins smooth including the batch boundaries;
  layout held, one unrequested cutaway inside part 4 that came back to the wide by itself.
- 10 s at 1 MP: 3 parts, Hard picture, 3 small pictures (face crops + layout): 28.5 s in 38 min, 79-90 s/step, no spill,
  joins smooth, no mid-part cut. 60 s = 2 batches of 3 joined smoothly at 30 s (53.6 min batch). With big sheets and
  short prompts a 10 s part cut mid-part (outfit and background changed at 5.2 s), so use the recipe below.
- 10 s at 1.5 MP sat in step 1 for ~29 min at 135 W (a spill) even with the nodes, so the app refuses it. 10 s without
  the nodes spilled in part 2 (594 s for step 1 at ~150 W). 15 s parts at 1 MP spilled with 3 pictures (see below).
- **15 s parts at 0.8 MP** (issue #95; the 15 s button sets 0.8 MP, 1184x672 or 672x1184, and Hard picture; up to 6
  parts, 2 per batch). Lab 2026-11-25: 2 x 15 s at 0.8 MP with the sheets' face crops: 31 min, no spill, but part 2 cut
  away for 4.7 s to his portrait on its grey studio background. v2 (`r15x2_08mp_v2`): face pictures cropped from
  close-ups taken in the café (~0.35 MP), the location picture at 944x536 (~0.5 MP) and a line in every part, "<Picture 1>
  and <Picture 2> are only for their faces: they are always in the place from <Picture 3>, never against a plain or
  studio background": 28.5 s (685 frames) in 32 min, VRAM 9.9 GB, peak RAM 45 GB, no spill; H3 cut to close-ups by
  itself and back to the right wide, no studio background. The app does the same: with 15 s parts a layout picture is
  sent at ~0.5 MP, and with face pictures and a layout picture every part gets that line. Take face pictures in the
  scene, not studio portraits. App run 2026-11-30 (test copy, job `963d6fcb`, the lab's pictures and prompts, a new
  seed): 2 x 15 s at 1184x672, God int8, face / face / layout = 28.5 s (685 frames) in 33.6 min, VRAM 9.9 GB, RAM peak
  46 GB, no spill, full decode. One continuous take in the café, both people and outfits held, no cut and no studio
  background; the join is smooth; in the last ~9 s the camera slowly pushes in to a closer two-shot although the prompt
  asks for a locked-off camera.
- The recipe that held the layout: Hard picture; small pictures (face crops of the sheets, a small layout still as
  `<Picture 3>`, ref size match), which also make every step faster; the same SETTING / CAMERA / AMBIENT text in every
  part, new actions from 00:01.800 (Hard picture carries ~1.6 s), no face-only actions, and an exact end pose per part
  that the next part opens on (`D:/h3-omnilab/tests/longtakes_multishot/prompts_h60.py`).
- App run 2026-11-26 (test copy, job `13aa2cfa`): 4 x 7 s at 1 MP 16:9, Hard picture, the 3 small pictures and the
  first 4 prompts of `prompts_h60.py` = 2 batches in one job: 24.3 s (583 frames = 175 + 3 x 136) in 30.3 min, ~6-7 min
  per part, VRAM peak 9.6 GB, RAM peak 47 GB, no spill. Frame change at the joins 2.3 / 1.9 / 1.8 against 2.54 at most
  elsewhere in the take; the batch boundary (frame 447) +0.6 % sharpness. Layout held in all 4 parts.

**Long takes in every mode** (issue #88). The Singularity long take runs in text, opening frame, first + last (I2V),
reference and lip-sync modes, with the same parts, part lengths, continuity and batches; closing frame and App flow are
not offered. Wired as the lab's per-mode test (2026-11-24, "Context-Loop per mode test", God int8 1 MP, 2 x 5 s, Visual
and Hard picture on one seed; joins invisible in all four, Hard picture steadier at the join in all):
- **Text / frame modes:** H3's Image to Video node takes the reference node's place in the loop.
- **Opening frame:** the image opens part 1 only (Chain First Scene Image); later parts continue from the carried frames.
- **First + last:** the opening image starts part 1 and every part ends on its own end image (Frame Index Switch, up to
  8, so at most 8 parts). Pick the end images together in the form; they are ordered by file name (part 1 = first).
- **Lip-sync:** built in text mode; Context-Loop feeds each part its window of the voice track (Source Timeline, "Lip-sync
  to source audio") and the final MP4 keeps that track (lab: correlation 0.999). Context-Loop locks the track to the
  take's clock, so the voice window is the length the take delivers (part 1 plus each later part's new frames), e.g.
  4 x 5 s = 481 frames = 20.0 s, 4 x 7 s Hard picture = 583 frames = 24.3 s; the form trims to it and shows it. No
  opening or closing frame (not tested).
int8 attention works in every Singularity mode (user decision 2026-11-29; until then it was limited to reference,
opening frame and lip-sync, although the lab's long takes used it in text and first + last too).
App runs 2026-11-29 (test copy, queued from the form, God, 1 MP 16:9, Hard picture; inputs taken from the lab's 9 x 7 s
café take `0316cb18`):
- First + last 3 x 7 s (job `0d8d4783`, standard attention): opening frame 0 and the take's part ends (frames 174, 310,
  446) as end images, the lab prompts without picture references: 18.6 s (447 frames) in 42.4 min, VRAM 9.6 GB, RAM
  37 GB, no spill. Every part landed on its end image (mean pixel difference 5.3-5.6 against 10-15 for unrelated frames,
  opening 3.9); joins +1.0 % and -0.3 % sharpness, frame change 2.21 / 1.79 against 2.58 at most elsewhere. Standard
  attention ran 101.7 s/step (healthy, 276 W) against ~47 s with int8, so the form's estimate scales by attention
  (int8 x1, Sage x1.16, standard x1.8).
- Lip-sync 4 x 5 s (job `bf94f9a6`, int8, 2 batches): the first 20.04 s of the café take's dialogue as the voice track,
  four café prompts saying who speaks: 20.04 s (481 frames) in 22.2 min, VRAM 9.5 GB, RAM 52 GB, no spill. The final
  soundtrack is the voice track (correlation 0.999); joins +0.8 / +5.1 / +5.2 % sharpness; the batch boundary
  (frame 362) is the take's largest frame change (2.0 against 1.72), which is his arm lowering the cup there, not a jump.

**Per-part cuts and the automatic master frame** (issue #91; "איך כל חלק מתחיל" under the long-take buttons). Each part
after the first starts one of three ways:
- **Continue** (default): picks up from the previous part (Visual continuity or Hard picture).
- **Cut**: a hard cut, nothing carried (Context-Loop `context_length` and `audio_context_length` 0), for a close-up or
  another angle; the part renders a first part's length. Every mode.
- **Cut back to the wide**: a hard cut back (reference mode, up to 8 of your own pictures). Before that part the bridge
  starts a new batch inside the job, takes the last frame of the latest wide part (the master frame), saves it at
  ~0.33 MP like the lab's 768x436 frame and adds it as the last reference picture for the rest of the take. The cut back
  and the wide parts after it get a line naming it ("<Picture N> is the exact wide shot this moment cuts back to...").
  With a layout picture, close-up parts get a layout line that keeps the place but not the framing (the first lab
  close-up came out wide because the line locked the framing to the layout still).
Lab 2026-11-25 ("Cut back in one Context-Loop take", fix 2c): wide -> close-up -> back -> continue, 7 s parts at 1632x928,
Hard picture, 4 small pictures (two face crops 0.24/0.31 MP, the layout still and the master frame at 768x436, ref size
match): 27 min, ~88-90 s/step, no spill, right scene on return with a slight flicker, camera held. With 4 full-size
pictures the same take spilled.
App runs 2026-11-30 (test copy; queued from the form, then re-queued with the same options):
- God, int8, 1632x928, Hard picture, 4 x 7 s wide -> close-up -> back -> continue, the two sheets with faces marked and
  the café still as layout (0.87 MP, plus the master frame 766x436): 27.5 s (661 frames) in 54 min, VRAM 9.9 GB, RAM
  51 GB, no spill. The master frame was part 1's last frame; the return matched it (pixel difference 8 against 45-93
  for other shots), the close-up cut was clean. The first frames of the cut back showed the man's sheet picture for
  2 frames and cross-faded into the wide over 4 more, so the worker now drops the first 8 frames of every cut-back
  part from the joined video (picture and sound; at a hard cut that is invisible): 653 frames, clean cut.
- PRISM + Pika sampler, int8, 1344x768, 3 x 5 s wide -> close-up -> back: 15.2 s (364 frames after the trim) in 11 min,
  VRAM 9.5 GB, no spill, a clean cut back to the right wide.
Three earlier runs of the first take were cancelled by the spill rules although the GPU was healthy (85-88 s/step);
fixed here, see HARDWARE_AND_VRAM.md "Spill rules".

**Rerun** (issue #93): הרצה מחדש on a Singularity card brings back its options too: model, sampler, parts, part length,
continuity, the per-part cuts, the advanced settings, the size (1 or 1.5 MP) and the steps. With "load files" it also
brings back a first + last take's end images in part order, and the picture roles. The stored reference pictures are
already the cropped and scaled ones, so the crop marks are not brought back (a second crop would cut into the crop).
The prompt comes back as it was sent, with its layout and master lines; they are not added twice. Test copy
2026-11-30, from the form: a PRISM + Pika cut-back take (1.5 MP, 4 x 7 s, face / face / layout) and a first + last
take (3 x 5 s, three end images) were queued again with identical options, size, steps, seed and prompt, and
pixel-identical pictures.

**PRISM** (issue #91, model choice "PRISM" next to Pruned and Full). `PRISM_DMAD_PDMD_int8` (Singularity x 10Eros-Max merge),
run as its author recommends: no speed or People LoRA (so no trigger word), euler/beta57, shift 12/3, 8 steps; the app
applies those whatever the advanced panel says. The Pika sampler (6 fixed steps) stays available as a speed option; the
Pika LoRA on top made it softer and is not offered with PRISM. Lab 2026-11-25 ("PRISM engine test", 5 s at 1.5 MP, same
prompt, inputs and seed as God): 413-456 s vs God 423-464 s, about 2x the motion, crisper, brighter scenes in text mode,
lip-sync follows the voice; with the Pika sampler 346 s (23 % faster). The model is a hard link of the lab's file in the
app's `diffusion_models` (the same file, nothing copied). The default stays Singularity Pruned until the user picks one;
the side-by-side God/PRISM comparison is `state/test-renders/prism_vs_god_side_by_side.mp4`.

**Picture roles: face crops and the layout picture** (issue #86, Singularity reference mode; "תפקיד לכל תמונה" under
the reference pictures). Each picture gets a role:
- **Full**: sent as uploaded (as before; H3 scales the short edge down to 2048 with ref size "max", or to the output
  size with "match").
- **Face**: mark the face view on a character sheet with "סמן אזור" (drag a box; head and shoulders, as in the lab), or
  upload a portrait. The bridge sends only that area, at most 0.3 MP, never scaled up. A whole sheet shrinks every face
  and loses likeness.
- **Layout**: one picture of the place, the table and who sits where, sent at about 0.33 MP (768x436 at 16:9). Every
  part of the prompt gets a line saying the place, the light and everyone's places stay as in that picture, at the end
  of `subject_definitions` (as in the lab prompts), unless the part already names that picture. The card shows the
  prompt with the line.
The form shows each picture's size and the total, and warns above ~1.5 MP of pictures for a long take (lab
2026-11-25: 4 full-size pictures spilled a 7 s part; 4 small ones, ~1.2 MP, fit and ran 88-90 s/step). The lab recipe
crops were 440x540 and 520x592 of the 1344x768 sheets and a 768x436 layout still.
App run 2026-11-29 (test copy, job `0bc2d56f`, queued from the form): the full man and redhead sheets with their face
views marked (sent as 440x536 and 516x580) and the café still as the layout picture (766x436), 0.87 MP in all; the lab's
café prompts with every `<Picture 3>` line removed, so the bridge added the layout line to both parts; 2 x 7 s at 1 MP,
God, int8, Hard picture: 13 s in 15.1 min (~7.5 min per part), VRAM 9.5 GB, RAM 40 GB, no spill. Layout held in both
parts, both faces matched the sheets, the join changed 1.76 against 2.14 at most elsewhere (sharpness +9.8 %).

**Long-take time estimate and RAM-aware batches** (issue #86). The form shows the estimated time of a long take
before it is queued, per part from the measured runs (God, int8, small pictures): 5 s 1 MP ~5 min, 5 s 1.5 MP ~10 min,
7 s 1 MP ~7.5 min, 7 s 1.5 MP ~15 min, 10 s 1 MP ~13 min. Full-size pictures, other tiers or a spill take longer.
Batches are 3 parts; when a batch goes over ~55 GB of RAM (measured peaks 47-51 GB of 64 for 3 parts), the rest of the
take runs 2 parts per batch, and the card's run details record it (`long_take.batch_parts`, `batch_ram_gb`). That
switch is unit-tested only: no measured batch has reached 55 GB yet.

All the clips the user approved, their settings and prompts, and what was rejected:
[`APPROVED_LOOKS.md`](APPROVED_LOOKS.md).

**Realism reference** (keeper `a6331f7f`, 2026-11-20; user 2026-11-24: "This one is very good"). Start realistic
people from this flow and change one thing at a time:

| What | Setting |
| --- | --- |
| Engine and mode | Singularity, **reference** mode, tier **God** (People realism LoRA `h3-realism-people-t2v-i2v-r2v` 1.0 + Turbo v4 step-600 EMA 1.0 on `Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8`) |
| Sampler | T8 Dual-Clock, **8 steps**, scheduler `beta`, shift 12 video / 3 audio, no tail steps |
| Attention | **int8** (opt-in, Comfy Kitchen backend) |
| Size | **1.5 MP**, 16:9 = 1632x928, 5 s (124 frames), 24 fps, native generated sound; reference size `max` |
| Reference | One **photo-style character sheet**: Image Lab, Krea text-to-image (`krea_t2i_workflow.json`, Flux Krea dev fp8, 20 steps, euler/simple, guidance 3.5) at 1344x768, four views of the same man on a plain light grey studio background, prompt ending "Shot on a 50mm lens, soft even studio light, natural unretouched skin with visible pores, true-to-life colour, high detail, no text, no labels, no watermark." |
| Prompt | The official structured format below: `r34l1sm` trigger first, the subject defined from his picture with his full look, one shot with lens, light and small physical beats on a timeline, the line in `<d>[English] ...</d>` at a set time, a skin sentence at the end, and a short soundscape |
| Seed | 8230861506706621414 |
| Measured | 417 s generation, peak 9.48 GB VRAM, 49 GB RAM, no spill (ComfyUI 0.44, PyTorch 2.11) |

The same prompt and sheet with Sage attention (`fd55f3f2`, another seed) took 503 s. The AI Brief dual-sampling graph in
the lab (`3956c1bf`, `b0a4c50b`, Turbo-based, 1344x736) made the same scene; the user picked this one. One seed per
setting, so this is a keeper, not a measured quality ranking.

```text
r34l1sm

subject_definitions:
<Subject 1> is the man from <Picture 1>, preserving his facial identity: a man in his early thirties with shoulder-length straight dark brown hair parted in the middle, a short dark stubble beard and moustache, brown eyes and olive skin, wearing a plain black crew-neck t-shirt. His identity and appearance remain consistent throughout.

summary:
[reference generation] A five-second cinematic close-up of <Subject 1> sitting by a window at golden hour, fighting back tears as he quietly admits something painful.

retention_analysis:
<Subject 1>: fully_preserved - facial identity, dark shoulder-length hair, stubble beard and moustache, brown eyes, black t-shirt remain consistent.
<Picture 1>: fully_preserved - visual identity reference.

detailed_description:
[Shot 1] From 00:00.000, a locked-off cinematic close-up, the face of <Subject 1> filling the frame, shot on an 85mm lens with shallow depth of field. Warm golden sunlight comes through a window behind him, rimming his hair and shoulders with glowing light and leaving soft blurred window blinds in the background. His eyes are red and wet; a single tear runs slowly down his left cheek. He swallows, his jaw tightens, and his lower lip trembles. At 00:01.500 he looks straight into the lens and says quietly, his voice breaking:
<d>[English] I didn't mean to leave like that.</d>
At 00:04.000 he blinks slowly, another tear falls, and he takes an unsteady breath. Natural unretouched skin with visible pores, fine stubble and real tear tracks; true-to-life colour.

overall_soundscape:
Quiet room tone, a faint breeze through the window, his shaky breathing and a soft sniff.

non_diegetic_music:
N/A
```

**Pika** (engine `pika`, action): H3's own pruned base + the matching Pika H3 Flex LoRA, Pika's fixed 6 knots, ref size
`match`. 1.5 MP, 9:16 or 16:9, 2-7 s. Standard attention by default: a 5 s job takes about 10.5-13 min (reference 630 s,
text 667 s, lip-sync 713 s, opening 692-734 s, first + last 780 s). Clearly ahead of LTX for fights (keeper `620f17b2`), but
standard-attention quality has not been compared with that Sage keeper. Closing frame is refused because it was never
tested. Use timed beats ("0-1 s: ...") and "NO slow motion" in prompts. Never stack it with a Turbo LoRA.

Pika with Sage runs with the Steady Memory node (see `HARDWARE_AND_VRAM.md`) and is faster than standard: 453-501 s for
an opening frame or reference, 516-582 s for first + last (2026-11-03, 5 s, 1.5 MP). Sparse attention is still refused for
opening frame and first + last. Close games, launchers and browsers before long H3 batches: other programs on the GPU
make H3 jobs spill and run 2-4x slower.

**Pika Turbo 4-step** (engine `pika`, workflow variant `turbo4`; the "Turbo · 4 steps" switch under Pika): Pika-Labs'
Pika H3 Flex Turbo 4-step FL2VA LoRA at strength 1 on H3's pruned FL2VA base, T8 Dual-Clock sampler, scheduler `simple`,
shift 12 video / 3 audio, 4 steps, Sage with the Steady Memory node. Lab-tested 2026-11-03/04 at 1.5 MP and 5 s, all approved
in review: opening frame `24af717b` 341 s, `8cb338ce` 326 s, `b2d4b58c` 321 s (Pika 6-step about 459-470 s); first + last
`cac8dc06` 377 s (vs 488 s), `2ae0ff85` 356 s (vs 483 s); lip-sync `566ccb0d` 321 s (vs 442 s), `78605697` 326 s (vs 480 s).
Fast moves blur a little more than with Pika 6-step. The code allows only what was tested: opening frame, first + last and
lip-sync, Sage, up to 5 s. Refused, with the reasons: reference (every Turbo reference job looked bad: keep Pika 6-step),
text and other attention modes (not tested). The model card's shift 6 broke fight anatomy, so shift is fixed at 12. The
8-step HD LoRA was slower than Pika 6-step (544-575 s) and is not used. App replays with the lab inputs and seeds
(2026-11-04): first + last `e21d9b34` (346 s) and lip-sync `5cded6ab` (316 s) came out bit-identical to the lab jobs;
the opening frames `9134a451` (rerun `1d8fb64d`, identical) and `8da3a670` (316 s) differ from their lab jobs, which ran
right after 8-step HD jobs on the same cached base model, so those lab renders likely carried the previous LoRA's changes.

**Omni** (engine `omni`, reference mode only): Comfy-Org's FastH3 OmniRef 8-step template
(`video_fasth3_ominiref_r2v`): `fasth3_omniref_8step_pruned_int8_convrot.safetensors`, 8 steps, euler + simple, shift 12/3,
Comfy Kitchen attention with VSA sparse attention (keep 10 %). 0.6, 1.0 or 1.5 MP at 9:16 or 16:9, 2-7 s, up to 9 images,
one reference video and one audio reference; a reference video goes in without its soundtrack. Measured on the 3080 at
5 s (ComfyUI 0.44 + PyTorch 2.11, lab bridge, 2026-11-05): two image sheets at 1.5 MP 351 s; sheet + song at 1.5 MP
300 s, and it follows the song (envelope correlation 0.70); sheet + reference video at 0.6 MP 722 s, copying the video's
moves; all at about 9.5 GB. Same results as the earlier PyTorch 2.14 lab runs. A reference video at 1 MP or more spills
past 10 GB (about 11 min a step); the app allows it and the form warns, recommending 0.6 MP.

**Reference prompts:** define each person and name their picture ("<Subject 1> is the man from <Picture 1> (left): ...").
The earlier evidence for this is void: `985f52a1`, `a6732612`, `cab0a33f` and `8c355493` all ran without their pictures
(issue #20), so the subject definitions helped only as text. Still define each person; it costs nothing. Many hard cuts and whip pans in 5 s look
chaotic; prefer one or two shots.

**LTX recipe** (`ltx_recipe=official`, opening frame and first + last): ComfyUI's own LTX-2.5 templates instead of the app's
one-pass recipe. i2v is two-stage; both run about 5-15% faster. No consistent quality gain: official i2v was fine on two
Fluffies shots; official first + last was rejected in review.

LTX group dances: LTX moves everyone in a group with one shared motion, so give each of 2-3 characters a physically
different move; a character drawn mid-air floats for the whole clip; a dense far crowd freezes, so draw a few big close
extras; low-passed lip-sync audio makes characters freeze, so always send the real track.

**Locked soundtrack** (issue #107, Singularity reference, single take or long take): upload a song in the "פסקול נעול
(שיר)" box and the take moves, and the singer lip-syncs, to it; the take keeps the song as its sound. A single take locks
it with Native AudioLock on the Ref2V latent, as lip-sync does; a long take uses it as Context-Loop's source timeline,
each part getting its window. The file starts where the take starts and must cover the whole take (a long take covers
what it delivers: part 1 plus each later part's new frames); trim the song window before uploading. Measured in the lab:
every Ref2V shot of the Kage no Yaiba music video (52 sources, 1632x928, God and Pika flow, single 5 s takes and 2-3 part
long takes, 2026-12-13..17), lips on the vocal, dancers and players on the beat. To keep a mouth shut over sung words,
upload the window with the vocals swapped for the instrumental stem; muting the window leaves the take silent and the
mouth still moves.

## H3 Context Loop audio choices on the RTX 3080

Use **Generate audio** in the three-part Singularity Reference Context Loop when
H3 should speak new dialogue in the reference voice and generate the surrounding
sound during the same take. Attach the character image and an **Audio reference**,
and use `<Audio 1>` for the speaker's voice in each part. Put the exact dialogue
in the prompt and describe location sound in `overall_soundscape`. Review the
result for pronunciation, accent, voice consistency, and A/V sync.

The Lab Bridge's **Locked soundtrack** is useful when a delivered performance
must keep its original voice, words, and timing, such as ADR or vocals. The audio
starts at frame zero and must cover the full 362-frame, 15.083-second output for
the three-part preset. Mix any known ambience into that soundtrack in advance or
mix an effects track with it at finishing. The Context Loop's optional vocal
mask can open gaps for audio denoising, while stock locked assembly still exports
the source soundtrack. Generated effects under protected dialogue would need
their own pass and a mix. See the [Context Loop audio guide](https://github.com/ethanfel/ComfyUI-MiniMaxH3-Context-Loop/blob/main/docs/AUDIO_AND_CONTINUITY.md).

The original generated-audio job `3d77d3c7` finished in 32:49. The locked-audio
hiker job `15f30218` kept the same 928×1632, 24 fps, eight-step, INT8 God settings,
seed, and 22-frame overlaps. The character image and prompts changed as well as
the audio profile, so this is a diagnostic comparison. Middle-part sampling went
from 9:52 to 33:20, with median VRAM rising from 9,643 to 9,889 MiB and median GPU
power falling from 326 W to 168 W. The locked path encodes each source window
before sampling. The measurements show the slowdown coincided with memory
pressure. They do not isolate the contribution of the audio encoder. The user
canceled the run after 1:57 at step 7 of the third part. The first two parts were
fully decoded and a 10.125-second preview was verified with the dialogue and a
separately mixed forest and footstep track.

After a ComfyUI restart, Lab Bridge job `a9d1c645` replayed the original
30-node graph with only the character image and prompts changed. It used the
original generated-audio profile with one image input. It completed in 36:18
with sampling times of 7:22, 11:51, and 12:05 across the three parts. The
15.083-second MP4 contained 362 frames at 928×1632 and stereo AAC, and passed
ffprobe and full FFmpeg decode.

For a 35-minute budget on the same GPU, the English pool vlog was retried at
1.0 MP (768×1344) with the reference size set to `match`. H3 scaled the same
photo proportionally to the output pixel area. The English prompts, seed,
God INT8 tier, eight steps, overlaps, and native generated audio were preserved.
Lab job `29b946df` finished in 16:48 wall time (16:44 generation). Its sampler
times were 3:23, 5:16, and 5:17. The 362-frame MP4 and stereo AAC passed ffprobe
and full FFmpeg decode. The original 1.5 MP attempt was canceled after it crossed
the budget. These timings describe this run on the 10 GB RTX 3080.

The 1.5 MP repeat used the same English prompt, uploaded image, seed, and
sampler. It kept `match` and encoded the portrait reference at 992×1504. At
928×1632 output, Lab job `e9339ffc` finished in 30:17 wall time (30:12
generation), with 6:17, 9:57, and 9:57 of sampling across the three parts. The
original 1.5 MP attempt used `max` and encoded the image at 1696×2528. The
completed repeat passed ffprobe and full FFmpeg decode.

With the same 1.5 MP `match` setup, Lab job `a19f9d0d` added a 4.74-second
voice reference from a Hebrew recording to guide newly generated English speech.
It kept the English lines and location sounds in the prompt. H3's native audio
profile generated the soundtrack. The job finished in 30:41 wall time (30:35
generation) with sampler times of 6:23, 10:06, and 10:07. The MP4 passed ffprobe
and full FFmpeg decode. The automated English transcript recovered all three
lines and flagged extra syllables around both joins, so review the voice and
joins before using this take.

## Not tested yet

- Standard and Spectrum engine speed and quality on this card.
- Int8 attention on Turbo text and reference, Singularity first + last and
  closing frame, the Pika engine, Fused SLA, Standard, Spectrum, LTX text, closing
  frame and reference, and H3 stills (the app refuses Int8 there until tested).
- ClipProj quality versus the native 32B encoder.
- "Sharp decode" and "calm sampler" on closing and first + last frame beyond a
  single app run each [T8, T9].
- LTX 2.5 reference in vertical (2.3 vertical failed [R8]).
- Any GPU other than the RTX 3080 10 GB.

When you test one of these, add the result here with the test conditions.

## H3-generated ambience with a locked line (lab, 2026-12-04)

Lesson 1 test `6a0aeab4` uses two H3 samplers in a single ComfyUI graph. The
dialogue branch retains the hard audio lock from 2.1 s. The second branch
generates a night-market soundscape from a text prompt at 864×480 and
decodes only its audio. Audio Adjust Volume sets it to −3 dB before Audio
Merge. No ambience file is supplied. The separate stem and 1632×928, 124-frame
MP4 were saved in the lab. FFmpeg decoded the whole clip, and the generated
stem was measurable on both sides of the cut. The first run with the same
branches took 134.9 s with the dialogue branch cached. The level adjustment
took 7.7 s with both branches cached. User listening review is pending.

## Realistic cinema Ref2V & 2K 48 fps finishing lessons (lab, 2026-12-20)

Measured during the 22-shot *A Slightly Better World* book trailer (`d9bfcfce`,
`2560×1440 @ 48 fps`, `113.96 s`). See `docs/APPROVED_LOOKS.md` ("Which flow to
pick for realistic looks & natural movement") for the full engine/reference
selection table and what was rejected (first + last frames, start and end
pictures, posed mid-action stills, flat-lit stills).

- **Pictures:** neutral pose (seated or standing, hands resting, lips closed) in
  cinematic light; the action goes in the prompt. Posed mid-action stills froze
  people and props (`765b1064`, `23425ecc`, `f71c2440`). Long takes: about
  1.5 MP of 16:9 pictures in all; 0.05-0.12 MP strips looked low quality
  (`22f38c95`, `d7780fae`).
- **Start and end pictures (Picture 1 = start, Picture 2 = end) are untested on
  the T8 recipe.** The two tries on God + Pika 6 steps (`5a8e6836`, `ab5888b8`)
  were rejected for face changes and a double door.
- **Direct RTX 2K → RIFE 4.26 ×2 over H3 Detail:** For realistic live-action
  shots, `H3 Detail 0.45` (`1c3ff630`, `~6.2 min` per 5 s at `1080p`) showed no
  user-visible gain over direct **RTX VSR `2560×1440`** (`~20–24 s` per 5 s) →
  **cut-aware RIFE 4.26 ×2** (`~52–58 s` per 5 s at `2560×1440`).
- **Trim long takes before heavy post-process:** Before running `h3detail` or
  `rife` on 10–15 s Context-Loop takes (`CTX_15S`, `B3_MARKS`, `B5_RING_10S`),
  trim to the exact used frame window (with a 4-frame safety margin) and store
  `frame_offset`. RAM and post-process time shrink with the frames removed.
- **Video-only post-process uploads (`-an`) to bypass PyAV `SaveVideo` crash:**
  On ComfyUI `0.45.6` with `av==19.0.2`, `32 kHz` AAC audio whose sample count
  is not a multiple of `1024` aborts `avcodec-63.dll` inside `SaveVideo` (see
  `docs/HARDWARE_AND_VRAM.md`). Stripping audio (`-c:v copy -an`) before
  submitting `h3detail`/`rife` jobs and reading audio from the untouched 24 fps
  originals during assembly eliminated crashes across all 22 RIFE `2560×1440`
  clips while preserving clean original audio.
- **RIFE repeating-architecture artifact:** On fine repeating brick courses
  during a vertical crane (`acfb243b`), RIFE 4.26 warped mortar lines at H3's
  24-frame VAE steps (`24f = 52, 76, 100`), worsened by `1.15×` frame-dropping.
  Keep `1.00×` speed and use rigid `phaseCorrelate` half-step `48 fps`
  interpolation from the pre-RIFE RTX 2K clip on rigid architectural moves.
- **Zero-drift 2K 48 fps assembly & motion graphics:**
  - Decode exact integer frame ranges (`select='between(n,f0,f1-1)'`) and slice
    audio output-side (`-i src -ss -t`) to eliminate cumulative A/V drift
    (reduced `+485 ms` input-seek drift down to `+1.3–18 ms` across `114 s`).
  - Stream frames directly into FFmpeg stdin with a small rolling tail buffer
    for transitions (`< 1.5 GB` peak RAM at `2560×1440 @ 48 fps`, vs `~55 GB`
    buffering all frames in memory).
  - Author HyperFrames title cards and broadcast HUDs directly at native
    `2560×1440` coordinates (`24` or `48 fps`) rather than CSS-wrapping a
    `1632×928` template (which clipped the background canvas and shrank HUDs),
    and composite cards/HUDs after upscaling/interpolation so text stays sharp.
  - Keep on-screen dialogue 100% native H3 audio; place external narrator TTS
    only in clean non-dialogue runways (`≥ 0.5 s` air). When using Gemini 3.8
    Flash TTS via `gemini-tts.mjs`, put acting guidance in bracketed
    `[Director note: ...]` inside the prompt instead of `--style` (which the
    script prepends unbracketed and the model reads aloud). Avoid repetitive
    filtered-noise whooshes on every cut; prefer beat-locked hard cuts with a
    few slower (`0.42–0.62 s`) visually motivated transitions.
