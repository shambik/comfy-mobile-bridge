# MiniMax H3 voice tutorial: the final workflows

The workflow pack is `D:/Repos/comfyui-tutorials/04-voice-lock-sounds-redub` (public repo `shambik/comfyui-tutorials`,
folder `04-voice-lock-sounds-redub`). Its README is the viewer-facing guide; this page records how each workflow was
checked and which lab jobs back the tutorial. Settings that every workflow shares: MiniMax H3 Singularity ref2va
Pruned v1.3 int8, realism-people LoRA 1.0, Turbo v4 LoRA 1.0 (low VRAM on), int8 attention, T8 Dual-Clock 8 steps
(`dual_clock_euler`, beta, shift 12 video / 3 audio), int8 video VAE, tiled decode 512 / 64 / 64 / 16, 1632×928, 24 fps.

## Verification (2026-12-07)

Each pack API file was run as shipped in the lab bridge, from a freshly started ComfyUI (models loaded inside the
timed run, nothing cached), RTX 3080 10 GB. Lab project "Voice tutorial final workflows". Script:
`state/productions/tutorial_voice_20261203/final/verify.py`.

| Workflow | Lab job | Time | Peak VRAM | Check |
| --- | --- | --- | --- | --- |
| `1b_market_h3_blue_voice` | `7f1fe6e7` | 8 min 44 s | 9.3 GB | Same seed as the approved take `0eeb4df0`: picture and sound identical |
| `1a_market_two_locked_voices` | `fabcb185` | 8 min 55 s | 9.3 GB | Same seed as the approved take `9fbc87d5`: picture and sound identical |
| `2_juno_voice_and_sounds` (6.6 s, replaced 2026-12-09) | `9e371f21` | 23 min 45 s | 9.6 GB | With the H3 outpost-ambience branch (2026-12-08); picture and sound identical to the approved A/B take `59cc293a`; line transcribed exactly; ambience has no words; no gap in the background under her line |
| `2_juno_voice_and_sounds` at 5 s (shipped since 2026-12-09) | `0bbc2727` | 16 min 32 s | 9.3 GB | Lab project "Voice tutorial 5 s timing test", fresh start, same graph as the pack file; the approved take `a5c962b8` (user 12-09: "Ok now its ok") is this graph with other seeds, 15 min 40 s warm |
| `3_change_what_they_say` | `c30f865a` | 7 min 03 s | 9.3 GB | Same face seed as `ec315da6` (picture within 0.4/255); new line transcribed; H3 crowd present at a steady −30 dB under the whole clip |

## What changed from the earlier tutorial (v3, 2026-12-06)

- **Lesson 2 at 5 s (2026-12-09).** The user asked why lesson 2 took 23 min 45 s. It runs H3 at full size twice
  (picture, then the sound against it), and at 158 frames. Shortened to 124 frames: 16 min 32 s from a fresh start. The
  first 5 s try (`799825d0`) lost the lip-sync because more than the length changed (a camera cut on the line, face
  turned away); `97180cd4` looked into the lens and the bed vanished under her voice (it sat ~18 dB under it). Shipped:
  one continuous shot, Juno talks to Bolt and never looks into the lens, line at 0.9 s, `H3 Voice Mix`
  background +8 dB (bed ~8-10 dB under the voice). Approved take `a5c962b8`.

- **Lesson 2 background (2026-12-08).** The user heard the outpost sound drop out while Juno talks (`8356c719`). Cause,
  measured: stage 2 sees her lips move and makes a voice of its own; Mel-Band RoFormer removes that voice and the
  background under it (above 250 Hz the effects fell 20-60 dB for exactly her line; H3's raw stage-2 sound had no gap).
  Fix: an H3 outpost-ambience branch in the workflow (text-only Image To Video 864x480, 158 frames, seed
  `140615176184221`) added under the effects with `Audio Merge`. A/B on the same seeds: -6 dB (`9cf0ee3d`) still left
  an ~8 dB dip under her words, 0 dB (`59cc293a`) matches the quiet moments; 0 dB ships. +2 min per run.

- **Lesson 3 sound.** v3's tutorial clip had lesson 1's crowd recording mixed on in editing (measured: subtracting it
  left −49.8 dB). The workflow now makes its own H3 crowd branch (the lesson 1 crowd prompt, seed `7293831554`,
  −7 dB) and adds it under the clip's background with `Audio Merge`.
- **Lesson 3 old voice.** The clip's background goes through Mel-Band RoFormer twice: one pass left the old words
  faintly audible on headphones (588b73b1, 2026-12-03).
- **Lesson 2 references.** One `Load Image` of the whole Juno sheet is `<Picture 1>`; the two crops of the same sheet
  were dropped. The location still goes through `H3 Reference Crop` (place preset) as `<Picture 2>`.
- **Lesson 1 part 2** uses the new blue-alien recording (`blue_alien_line.wav`), not a line cut from an H3 take.
- **Native Audio Lock** node: a transformer option that nothing in ComfyUI reads was removed (no behaviour change; the
  lock works through the audio noise mask, and the mix uses the node's exact-audio output).
- **Lesson 3 detector** is `face_yolov8m.pt` (resolves without the Impact pack, on every OS).
- Removed from the pack (kept in `final/pack_archive_2026-12-07`): the first lesson 1 workflow, 2a/2b, the old inputs
  and the old builder script.

## Crops

A whole character sheet works as a reference by itself (approved keeper `a6331f7f` used one sheet). `H3 Reference
Crop` only makes a reference smaller, which saves memory and time on every step and can keep a heavy graph from
spilling. Whether a crop holds a face better than a whole sheet was never tested; do not claim it.

## Tutorial masters (2K)

RTX VSR to 2560×1440, then H3 Detail at 0.45 with 34-frame chunks and 17-frame overlap (tiled VAE encode for Juno);
the source job's audio stream is carried over unchanged. Script: `tutorial_mastering.py`.

| Clip | Source | RTX VSR | H3 Detail |
| --- | --- | --- | --- |
| Lesson 1, H3 voice | `0eeb4df0` | `3aad3cba` | `aadd3eb8` |
| Lesson 1, both recorded | `9fbc87d5` | `50a17f98` | `7b3ea213` |
| Lesson 2, Juno (with ambience) | `9e371f21` | `e4f83674` (padded `b0945e54`) | `c657f830` |
| Lesson 3, original clip | `9c3b107f` | `0a2d83d0` | `75bf8fde` |
| Lesson 3, new line + H3 crowd | `c30f865a` | `bc7ea050` | `bf54448c` |
| Lesson 4, English scene (H3 voices) | `8f4cc352` | `bbc4bcc2` (padded `91904eb4`) | `f2a9925c` |
| Lesson 4, Spanish redub (v3 take 2) | `bcf1160b` | `6d50b5c4` | `bc83a7fe` |

Every result clip in the tutorial was compared with its workflow's own output: the sound matches (difference below
−60 dB), nothing is mixed in editing.
