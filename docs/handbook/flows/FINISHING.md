# Finishing: 2K, detail and 48 fps

Every approved clip is upscaled and interpolated as bridge post jobs (`POST /api/jobs/{id}/post-process`), filed next
to its source in the Studio. Finals are **2560x1440 at 48 fps**. Ask for the size before any finishing run; never stop
at 1080 ("I said 2k").

Sources: `WORKFLOW_GUIDE.md` ("Upscale and motion smoothing", "RTX VSR and FSR 3", "LTX x2 + refine", "H3 detail"),
`MUSIC_VIDEO_PLAYBOOK.md` ("Finishing and delivery").

## The chain that made the Kage final

| Shot | Chain |
| --- | --- |
| Characters, faces | RTX VSR to 1920 -> **H3 detail 0.45** -> RTX VSR to 2560x1440 -> RIFE x2 (48 fps) |
| Pure fabric, no faces or hands | **LTX x2 + refine 0.80** (1920) -> RTX VSR to 2K -> RIFE x2 |
| Composites (splices, morphs) | Rebuilt at 2K 48 fps from the finished sources, never upscaled from 24 fps versions |

## The chain that made the book trailer final (12-20, `d9bfcfce`)

RTX VSR straight to 2560x1440 -> RIFE x2 (48 fps), no H3 detail. H3 detail 0.45 was started on all 22 shots at 1920;
after the first clips the user said "i dont see any diff in the H3 flow, u can stop and go straight to interpolation".
So on realistic Singularity T8 shots H3 detail added nothing visible; on the Kage shots (Pika flow) it was liked. Try
one shot both ways before running a whole film through it.

## The tools

| Tool | What it does | Time (5 s) | Notes |
| --- | --- | --- | --- |
| **RTX VSR** (Visual Enhancer) | Upscale to 1920 or 2560 | 10-18 s | Keeps natural skin; the default upscaler. Alone it looked "blurry" on the Kage clips: it sharpens, it adds no detail |
| **H3 detail** (`h3detail`) | A short second H3 pass that redraws fabric, skin, eyes, hair with the clip's own prompt; keeps motion, face, lips, sound | 5.5-6 min at 1920 | 0.30 light, **0.45 recommended**, 0.60 starts to retouch skin; 3 steps for 0.60/0.75. Run at 1920, not 2560 (spills) |
| **LTX x2 + refine** (`ltxup`) | Generative upscale to 1920 | 96-280 s | 0.80 (3 steps) or 0.725 (2 steps). **Changes faces**: shots without faces only |
| **RIFE** | 2x frames (24 -> 48), or 60/120 fps | ~21 s | The default smoother; cut-aware since #94 |
| FSR 3 | 2x frames | 6-10 s | 4x faster but breaks on fast action |
| FILM | 2x frames, smoother on large motion | 78 s | Up to 1632x928 only |
| Real-ESRGAN x2 | Sharpens edges, retouches skin | ~232 s | Rarely used now |
| Lanczos | Resize only | ~23 s | No detail |

## Rules

- Upscale first with RTX VSR, then smooth the 2560 clip (RTX VSR does not run on a smoothed clip).
- RTX VSR could return 1-4 frames short; since #110 it runs on 8 spare reversed frames and trims back to the exact
  count. H3 detail pads to 17n+5 frames and trims back too.
- Non-24 fps clips are converted to 24 fps before H3 detail and LTX x2.
- Smoothing finds hard cuts first and smooths each shot on its own, so no ghost frame blends two shots.
- 48 fps assembly: snap every in-point to `round(t*48)/48` and put `setpts=N/48/TB` first in each segment's filter, or
  one frame repeats at the joins.
- Repair repeated frames with an optical-flow in-between, never across a cut.
- **Post jobs on raw H3 clips could crash ComfyUI while saving (found 12-20, fixed in #120 the same day).** Every step
  finished, then `SaveVideo` wrote a 0-byte MP4 and ComfyUI died in `avcodec-63.dll`; its process lingered (one thread,
  no CPU, GPU idle at ~26 W, its port refusing connections) holding ~18-20 GB of RAM until its process tree was killed,
  and the bridge kept waiting until the job was canceled by hand. Seen on `f793f4d9` and `6fd9bcdd` (H3 detail, lab
  ComfyUI 0.45.6). Cause, reproduced on the CPU: SaveVideo re-encoded the clip's sound with FFmpeg's built-in AAC encoder
  at its default rate, and on some quiet stereo sound that encoder fails its own check (`Assertion diff >= 0 && diff <=
  120 failed at aacenc.c`) and aborts. It depends on the sound, not its length; the first explanation (sample counts that
  are not a multiple of 1024) was wrong. Since #120 post graphs save the picture alone and the bridge copies the source's
  sound back untouched, so no `-an` upload is needed. Generation jobs and Change what they say still encode their sound in
  ComfyUI (no crash seen). If a job hangs after every step finished, check the event log and the 0-byte file.
- **RIFE bends fine repeating lines.** On the brick crane `acfb243b` RIFE warped the mortar lines (worst at frames 52,
  76, 100), and a 1.15x speed-up dropped one frame in seven ("the bricks jumping"). Fixed with speed 1.00 and a rigid
  half-step blend (OpenCV phaseCorrelate) from the 2K clip before RIFE. Watch brick, tiles, railings and blinds after
  RIFE.
- Check the finished file: ffprobe (size, rate, frames, duration), a full decode, a repeated-frame scan, a cut scan
  against the rough cut, and a blend scan. Look at every flagged spot.

## Tried and rejected

| Tool | Verdict |
| --- | --- |
| SeedVR2 (one-pass patch) | "Upscales not sharp enough"; smudgier; spills on 0.45 |
| LBH 3D latent upscaler | "Pupils look more AI, still blurry" |
| HY SR | Slow |
| RelayVSR | "Low quality" |
| FlashVSR | Dropped and removed |
| Two-pass draft + latent upscale | 10 s "not good" |
| Native 2560 H3 detail with tiles | Tiles flicker; seam-free tiling took 62 of 64 GB RAM |
| Upscaling as the fix for a soft source | Does not work: fix the source (pictures, prompt) instead |

The user wants Topaz-like (Starlight) quality; nothing local has reached it yet.
