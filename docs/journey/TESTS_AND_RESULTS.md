# Tests and results

Every test below ran on the RTX 3080 10 GB / 64 GB RAM PC. Times are for one 5 s clip (121 to 124 frames at 24 fps)
unless stated. "Spill" means the GPU is busy but starved (under ~180 W, memory controller under 10 %) because the job
no longer fits in VRAM; a healthy H3 job here draws about 275 W. Evidence for most tests is in
`<lab>/tests/<folder>/RESULTS.md` and the lab Video Vault.

Outcome key: **App** = shipped, with its PR. **Lab** = works but kept in the lab. **Rejected** = the user turned it
down. **Open** = no verdict yet.

## 1. Environment and speed

### ComfyUI versions

| When | Test | Result | Outcome |
| --- | --- | --- | --- |
| 10-27 | ComfyUI 0.35.2 and 0.42.1 + lightx2v FL2V/REF2V 4- and 8-step LoRAs | Faster, but quality worse in every flow; old flows slower on 0.35; 0.42 stalled twice | Rejected; the LoRA verdict still holds (`docs/LAB_2026-10_COMFYUI_AND_TURBO_LORAS.md`) |
| 11-04 | All 42 app flows replayed on ComfyUI 0.44 (same inputs and seeds) | All finished; every flow faster or equal (0-15 % on fair baselines); none bit-identical. "They all look identical, that's very good." | App on 0.44 since 11-04 (#18); rollback = 3 config values |
| 11-23 | Lab on ComfyUI 0.45.6 (needed for pi-H3, H3 Image, FaceFix) | Context-Loop works; SeedVR2 got twice as slow (652 s vs 336 s) | Lab only |

### Memory mode

`legacy` (`--disable-dynamic-vram --disable-async-offload --disable-pinned-memory`) ran from 10-23 to 10-28. On H3
Turbo v4 lip-sync 928x1632, 6 steps: dynamic median 798 s (103 jobs) vs legacy 1,081 s (24 jobs), with identical
ComfyUI, torch and packages. Back on `dynamic` since 10-28. When H3 is slow, check the ComfyUI command line in the job's
`runtime_json` first.

### Attention and VAE speed-ups (11-05 and 11-06)

Turbo v4 lip-sync, 1.5 MP 9:16, 6 steps, same seed:

| Arm | Time | Notes |
| --- | --- | --- |
| Standard attention, fp16 VAE | 722 s | Attention is 85 % of a standard step |
| K1: int8 attention ("comfy kitchen") | 382 s | Same look |
| K3: int8 attention + int8 VAE | 351 s | Same look (PSNR 41.7 vs K1); the quality-safe option |
| K4: K3 + skip blocks 6-11 | 310 s | Softer motion |
| K2: K3 + skip 12 blocks | 280 s | User: "a little blurry / less sharp when it flows" |
| sage_sla (Sage + sparse) | 286 s | Lip-sync motion diverges from standard |

Other measurements: int8 on Singularity Ref2V God -16 % vs Sage; int8 on LTX lip-sync 259 to 153 s; LTX 2.5 at 2 MP
910 to 667 s; Pika: standard 666 s, Sage 413 s, int8 348 s. The int8 video VAE decodes in 27 s vs 63 s for fp16.
`VAEDecodeTiled` does nothing for the H3 VAE.
**Outcome:** int8 attention is a per-job option (#30), with no Singularity limits since #90. Defaults stayed standard.
Block skipping was never shipped.

### Other programs on the GPU (11-03)

Epic Games Launcher, Chrome, Telegram and similar push H3 past ~9.7 GB, and a 10 GB card under Windows then spills:
2-4x slower, identical output. The same Turbo first+last job stalled at 422 s/step with apps open and ran 810 s with
them closed. `ComfyUI-H3-SteadyMemory` is used only for Pika + Sage. Close other GPU programs before long batches.

### Memory nodes (11-24)

`MiniMaxH3ChunkFeedForwardT8Advanced` (chunks 4, threshold 2048) + `MiniMaxH3LowVRAMAttentionT8Advanced` (4 head
chunks):

| Job | Without | With |
| --- | --- | --- |
| PRISM 15 s one pass at 1344x768 | 2 h 13 min (spilling) | 51 min |
| Turbo + SLA 8 s at 1.5 MP | Cancelled at 29 min | 592 s |
| Lip-sync long take 15 s at 1.5 MP | 250 to 750 s/step, cancelled | 2,214 s, 90 s/step |
| 5 s long-take parts | 839 s | 841 s (no effect) |

Still spill with the nodes: Viggle at 1.5 MP, LMS at 1.5 MP, refine pass 2, Omni + reference video at 1 or 1.5 MP,
one-pass 15 s God at 1.5 MP. Those flows carry the whole source clip as conditioning. Mistake in this test: one arm ran
a stand-in graph from the lab DB instead of the real job (a 5 s squeezed clip); real graphs come from the output MP4's
`prompt` tag.

## 2. Engines and reference video (Ref2V)

### The nested-input bug (11-05)

`MiniMaxH3ReferenceToVideo` reads its pictures, videos and audio only as flat keys (`ref_images.ref_image_0`). The app
sent them nested, and ComfyUI dropped them without an error. Every Standard, Turbo, Spectrum, Singularity and Pika
reference job since 2026-08-15 (Singularity since #12) had rendered from the prompt alone. That explains why "Ref2V
can't hold the singer" in the October skin lab. Fixed in #22; reference jobs became slower and started holding faces.
In the same week, the Ref2V Turbo LoRA (Lightx2v/ModelTC format) was found to patch 0 weights through larryvrh's node;
loaded with `LoraLoaderModelOnly` it gives clean 4-step output (302 s vs 534 s for 8 steps without it). Fixed in #26.

### Engines compared

| Test | Times | Verdict | Outcome |
| --- | --- | --- | --- |
| Skin lab (10-30): Singularity tiers, Pika H3 Flex, official LTX templates | | Pika Flex clearly better than LTX for fights; LTX i2v templates OK, flf2v not | App (#12) |
| Pika Turbo LoRA (11-03) | 4 steps shift 12: ~25-30 % faster (e.g. 377 vs 488 s) | Shift 6 = wrong anatomy; 4 steps approved for opening, first+last, lip-sync; not for reference | App (#14) |
| FastH3 Omni (11-04) | 130 s at 0.6 MP, 206 s at 1 MP, 346 s at 1.5 MP | "Omni reference looks better than what we tested in the lab." A reference video copies body motion, not mouth shapes | App (#24); reference videos warned, 0.6 MP recommended, never limited |
| Ref2V usage (11-16) | Omni ~6 min, Turbo ~9.5, God ~10, Pika ~12.5 at 1.5 MP | Plain prompts put a person in twice; the official structured format fixed it | Format adopted; the app's 4,000-character cap cut a 3-person prompt |
| Ref2V quality A/B (11-17), "AI slop, smudged" | Omni ~4 min waxy; Standard 20 steps 21.5 min better; + photo-style refs and skin wording clearly best; + RTX VSR + H3 detail +6 min | "D looks kinda decent" | Recipe in APPROVED_LOOKS |
| AI Brief dual sampling (11-20) | 1 MP to 1.5 MP two-pass ~10-16 min | 16:9 close-up "looked good"; App God at 1.5 MP "Skinlab looks good" at half the time; int8 on God "looked good" | Led to the realism reference |
| Realism reference `a6331f7f` (11-24) | 417 s, 9.48 GB | "This one is very good I want u to document it" | WORKFLOW_GUIDE + APPROVED_LOOKS (#73) |
| PRISM-DMAD merge (11-23, 11-25) | ~Omni speed; about 2 % faster than God in the app's flow; ~2x the motion | "they all looked pretty good, the beast clip was the best one"; follows the song in lip-sync | App as a model choice (#92); PRISM vs God default: **Open** |
| pi-H3 (11-23) | | "didnt like the quality" | Rejected |
| Sulphur 3 (11-24) | Same speed as base H3, 41 % less motion | "Yes" to dropping it | Rejected, deleted |
| HANDOFF (11-20): Singularity God + Pika speed LoRA and flow, 6 steps | ~6.5-7 min | User picked "god and pika" over plain God (8-9 min) | Used for that short |

Facts from these tests:
- Ref2V carries the reference photo's skin and background into the video. Glossy AI sheets with small faces give waxy
  faces; a face crop that still shows a backdrop or an outfit leaks both into the clip.
- 1.5 MP is above H3's native 1344x768. It is sharper but can hurt anatomy.
- What the "Missed Bus recipe" (Singularity skin_max + Pika flow) actually loads is stock H3 FL2VA + the Pika Flex
  LoRA with Pika's 6 sigmas, not Singularity weights. It was checked on all 17 shots on 11-19.

### Reference picture budget

| Setup | Result |
| --- | --- |
| 1 full sheet at "max", 1.5 MP, 5 s (`a6331f7f`) | 9.48 GB, fine |
| 2 full Codex sheets at "max", 1.5 MP, 7 s, memory nodes (12-02) | Sat in step 0 for 70 min at 134 W; cancelled with the user's OK. "you should already know that 2 full references are a lot on 7 seconds" |
| 4 refs at "max" or "match" in a long take | Spill |
| 4 small refs (face crops 0.24-0.31 MP + layout + master frame) | 27 min, ~88-90 s/step, no spill, likeness held, every step faster |
| Full refs vs 0.3 MP crops on the voice tutorial (12-03) | Full refs sharper (682 s vs 453 s); the user rejected the crop version's quality next to Kage |

## 3. Long takes (Context-Loop)

| Test | Result |
| --- | --- |
| AI Brief 15 s as 3 scenes, 22-frame carry (11-20) | 29 min, joins seamless; one prompt made a second phone appear |
| App code path 15 s (11-20) | 32.8 min, "This one is very good" |
| Velora ad v4, 20 s, 4 parts (11-22) | Reference run; in part 4 a serum bottle appeared from nowhere |
| Lilavie 30 s in batches (11-23) | A hard cut 4 frames into a part, missed because only boundary frames were compared; caused by a hand action that put both hands and the tube in view |
| 10 s parts, 1 MP + nodes (11-25) | 60 s in 2 batches, joins smooth, but a hard cut inside part 2 at 5.2 s; without nodes part 2 spilled |
| 7 s parts, 1.5 MP + nodes | Clean joins, no cut |
| 9 x 7 s, 1.5 MP, Hard picture, small refs + layout (h60) | 52.6 s in ~2.3 h, layout held in all 9 parts, all 8 joins smooth, one unrequested close-up |
| 3 x 10 s at 1 MP with the h60 recipe | 28.5 s in 38 min, no cut: the recipe fixes the mid-part drift |
| 15 s parts at 1 MP with 3 pictures | Spill |
| Visual vs Hard picture continuity | Both invisible joins; Hard picture holds sharpness better at the join |
| Cut back after a close-up | Master frame (part 1's last frame) as a small reference returns to the wide |
| PRISM beast 15 s: one pass vs 3-part loop | 2 h 13 min vs 13.1 min (10x faster); joins showed a one-frame colour step, eased by an 8-frame blend; colour match did not fix what the user saw ("its the same i still see the transition") |

Measured facts: peak RAM climbs about 2.5-3 GB per part inside one job (41.5 / 44.8 / 47.1 GB), and a part resumed as
its own job peaks like part 1, hence batches of 3-4 parts. Reference photos must be padded to the video's exact shape
(a wide photo made parts 2+ overflow VRAM). H3 ignores negations: words for a later event in an earlier part make it
happen early. Skin redness compounds across parts (`color_stabilization=scene_1_anchor` helps).
**Outcome:** shipped in steps: #66, #75, #81, #83, #85, #87, #89, #92, #96. Details in `CONTEXT_LOOP_LONG_TAKES.md`.

## 4. Upscaling, detail and smoothing

| When | Method | Result | Outcome |
| --- | --- | --- | --- |
| 11-07 | SeedVR2 in chunks | Smudging and ghosting from batching | Dropped |
| 11-08 | Real-ESRGAN, RIFE, FILM, Lanczos | | App (#38) |
| 11-09 | FlashVSR v1.1 | OOM at full size; at 60 % it spills, only 1920x1024, aging skin | Rejected, removed |
| 11-09 | Visual Enhancer RTX VSR / DLSS SR / FSR 3 | RTX VSR 11-13 s and natural skin; FSR 3 breaks edges on fast action | App (#40, #42) |
| 11-10 | H3 re-detail (RTX VSR 1920 + 2-3 H3 steps) | ~332 s per 5 s; big gain on fast action and low-res sources; "good on every clip" | App (#51) |
| 11-10 | Two-pass 0.4 MP draft + latent upscale | Civitai's "denoise 0.40" is sigma 0.774 and redraws the lips; 10 s two-pass "not good" | Rejected |
| 11-10 | RelayVSR x2 | 16-57 s, faces OK, motion weak; "low quality" | Rejected, removed |
| 11-10 | RIFE x5 (120 fps; 60 = every 2nd frame) | 36-42 s; 60 and 120 rated good | App (#53) |
| 11-10 | H3 detail at native 2560 | 512 px tiles flicker; seam-free tiling 12 min but 62 GB RAM | H3 at 1920 + RTX VSR to 2560 is the cheap route |
| 11-11 | Regenerate-2K LoRA (r128, then full 8.8 GB) | Changes faces; fast action ghosts | Rejected |
| 11-11 | LMS sharpen LoRA | Plastic via ESRGAN; spills at 1.5 MP; fine at 1 MP; "We dont need the lms" | Rejected |
| 11-17 | SeedVR2 7B one pass with a lab low-memory patch | 124 frames at 1080p in 336 s, most detail; 11-18: "its not sharp enough for 1080"; sharpen variants "all look bad" | Lab only |
| 11-18 | Sharp modern T2V prompt instead of a 90s-film prompt | Far cleaner before any upscale; most softness came from the prompt's style | Lesson |
| 11-30 | Kage clips: RTX VSR 1920 | "blurry" | Rejected for this use |
| 11-30 | SeedVR2 on 0.45 | "very bad, a lot smudgier" | Rejected |
| 11-30 | H3 detail 0.60x3 / 0.75x3 | Tile grid in hazy areas, hands not fixed; "Nothing worked" | Rejected at those levels |
| 12-01 | HunyuanVideo 1.5 SR | "turned him to 3D animated character" | Rejected |
| 12-01 | LBH 3D latent upscaler on a finished clip | "pupils look more AI, still blurry" | Rejected |
| 12-01 | SparkVSR | Needed a lab patch (meta-device crash); 1,610 s | **Open** |
| 12-01 | LTX 2.5 x2 + 3-step refine at 0.85 | "quality is looking better" on fabric, but faces redrawn ("changed the character entirely"); independent pieces jump | Not at 0.85 on faces |
| 12-01 | LTX chained pieces (pinned to the previous refined frame, overlap) at 0.725 / 0.8 | No join jump; 0.725 "somewhat identical ... quality went down a little"; 0.8 used for Kage | App as "LTX x2 + refine" (#112, 12-17) |
| 12-02 | GoldGazeR FLF lip-sync 2-pass, INT8 vs INT4 | INT4 1,925 s and "bad, stick with ours" | INT4 never |
| 11-30 | Cut-aware smoothing | RIFE/FILM blended a ghost across every hard cut; FSR 3 ghosts at cuts too | App (#94) |
| 12-17 | Frame loss in RTX VSR and H3 detail | Both dropped frames at the end; spare frames and padding keep them | App (#110) |

The user's goal for upscaling, in their words, is a free re-render that is "exactly the same but more detailed", like
Topaz Starlight (which needs 10-12 GB and runs ~0.3-0.5 fps on a 3080). Finals go out at 2560x1440, then RIFE x2 to
48 fps.

## 5. Character swap, edit and motion

| When | Test | Result | Outcome |
| --- | --- | --- | --- |
| 11-09 | Viggle Remake int8 + painted keyframes (Codex edits) | ~260 s at 480p, ~8.3 min per 5 s window at 1280x736; multi-character swaps at the same cost; true 1.5 MP does not fit | App (#47), default swap engine |
| 11-09 | akatz V1.5 (LoRA + Turbo 8 + SAM 3.1) | Needs only the sheet, but keeps the original person where no face shows | App (#47) |
| 11-09 | Shimmer fixes (attention, hold, keyframes, 480 + RTX VSR) | None fixed invented fine-detail shimmer; user kept 1 MP, int8, 1-2 keyframes per shot | |
| 11-12 | Openjutsu (D3voz) with lab fixes for empty masks and bald characters | 448 s at 480; "I think viggle looks better but lets slap add openjutsu" | App (#59), 1-3 characters |
| 11-16 | TARA multi-character | 2-3 characters fine at 0.6 MP; at 1.5 MP two boxers swapped places on the same seed | Lab only |
| 11-11 | H3 edit LoRAs (text, outfit, style, head swap) | Excellent at 480; outfit only works at 480 | App (#55) |
| 11-11 | Motion transfer (pose ControlNet) | 480 ~205 s, 704 ~390 s; 1.5 MP 3 s OK but "the time doesn't worth it" | App (#57), 480/704 |
| 11-12 | Flux Klein 9B 4-view sheets | 36-47 s per sheet | "Lets wait with it ill decide later" |
| 11-12 | H3 Timeline (pixaroma) | 480 "very low quality"; 704 sharper but "still not that good" | Pack kept in the lab for manual play |
| 11-24 | FaceFix (PixelAI Labs) | Melted small faces become clean (40-80 px); ~6 min per 5 s; "looks ok" | Lab only |
| 11-24 | Bonnie's reference trick (face photo + first frame) | Face closer to the photo; small faces still smudged | Lab only |
| 11-24 | H3 Image text-to-image and edit | "all bad quality" at 16 MP; the phone-photo prompt was the main cause; edit template works well | Lab only |
| 12-14 | CodecOPSD movie edit (video ref + sheet + shot-by-shot prompt) | 5 s fine; 15 s 4-shot took 1 h 58 min and spilled; "the opsd should get video reference not image" | Paused for later |
| 12-15 | Dance: motion transfer vs dance video as `<Video 1>` vs moves written per beat | Motion transfer "very bad quality"; video ref copies only the feel; written per-beat moves followed the sequence at full quality | **Open** verdict |

A swap copies the source's mouth movement; new audio on a swap does not lip-sync (`ae31eee2`).

## 6. Voice and sound

| When | Test | Result | Outcome |
| --- | --- | --- | --- |
| 11-22 | H3 delivery tags | `<pause>` after a full stop; `<long pause>` with an ellipsis; never `...` + `<pause>` (H3 babbles in the gap); `<inhale>` opens a line; 1-2 tags a line | Used in prompts |
| 12-02 | New words in their own voice | Voice from another clip "doesn't sound like her"; from this clip via MelBand "not exactly"; three face crops from the clip + own voice + "exact voice" wording: "these look good"; ~6 min per 5 s | App (#101) |
| 12-02 | Eye masks or pasting the original eyes back | Looked worse | Rejected |
| 12-02 | Voice + model-generated scene sounds | Tests 1-3 failed (sounds didn't match, actions missing); test 4 = first+last frame so the action happens, then a sound pass: "sounds better, the sounds match" | Lab only |
| 12-03 | MelBand background removal | One pass leaks the old words (audible on headphones); two passes clean | In the app's "change what they say" |
| 12-03 | First word lost in a redub | H3 starts the word ~0.1 s before the voice switch; a 0.25 s overlap fixes it | App (#104) |
| 12-09 | Background bed under dialogue | Mixed at 0 dB it sat ~18 dB under the voice and vanished; +8 dB fixed it | Measure RMS after every voice mix |
| 12-13 | Muting non-sung parts of the song in Ref2V | Rejected (silent clip end, lips still moved) | Keep the full song |
| 12-14 / 12-17 | Locked soundtrack in Ref2V (single take: Native AudioLock; long take: Context-Loop source timeline) | Song correlation 0.997-0.998, lips follow the vocal | App (#109) |
| 11-04 | Omni with a reference video and the song | Makes a new lip-sync performance; without the song the movement is right but lip-sync is lost | |
