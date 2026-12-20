# Opening frame, first + last, closing frame

Shots that start from an image (opening frame, I2V), go from one image to another (first + last), or end on one
(closing frame). Use them when the exact composition matters, for action, and to chain shots.

Sources: `WORKFLOW_GUIDE.md` ("Quick pick", "Pika", "Pika Turbo 4-step", int8 table), `APPROVED_LOOKS.md` ("Missed
Bus"), the user's rules collected in `journey/`.

## Which engine

| Engine | Time (5 s, 1.5 MP) | Use |
| --- | --- | --- |
| **Missed Bus recipe**: Singularity `skin_max`, model base, Pika speed LoRA + Pika flow, int8, 6 steps | ~6 min | The approved realism recipe for action and several characters |
| Singularity Pika flow opening frame, int8 | 348 s | The same family |
| Pika Turbo 4-step (opening, first + last, lip-sync; Sage; up to 5 s) | 321-377 s | ~25-30 % faster than Pika 6-step; fast moves blur a little more |
| Pika 6-step, Sage + Steady Memory | 453-582 s | Fights and action (keeper `620f17b2`) |
| Turbo v4, int8 (+ int8 VAE) | ~351 s for lip-sync | Faces and fine detail |
| H3 Fused SLA first + last | 2:41 | Fastest |
| LTX opening frame / first + last | 2:49 / 3:45 | Cartoon and stylized, see [LTX.md](LTX.md) |

Pika closing frame is refused (never tested). LTX's official first + last template was rejected in review.

## The Missed Bus recipe (user 11-18: "I want it to be like the missed bus quality")

- Engine `singularity`, variant `skin_max`, model `base` (stock H3 FL2VA pruned int8 + Pika H3 Flex FL2VA LoRA), speed
  LoRA `pika`, flow `pika`, 6 steps, int8, 1.5 MP, 5 s, opening frame.
- Frame prompts: "photorealistic-natural", a stated lens and shot size, large faces, crisp light, no haze in the
  foreground.
- Video prompts: "begins exactly from <Picture 1>", beats timed to two decimals ("0.00-1.20 s: ..."), one short line
  and one small action, slight handheld breathing, "NO slow motion".
- Files: `<lab>/tests/missed_bus`.

## Rules for the frames

- **Every shot gets its own new opening frame.** Never reuse an image across shots.
- **Eyes open** in every opening frame of a person: H3 lost the golden eyes when a shot opened on closed eyes.
- **No posed stills as opening frames.** H3 froze when it started from posed storyboard stills. For stylized shots use
  Ref2V with the frame as Picture 1 ([REF2V.md](REF2V.md)).
- **First + last frames must show the same place.** Two frames of different places morph. Compare both with the location
  reference before queueing.
- **A face that only appears after a turn or a cut** needs first + last, so the last frame pins it.
- Large faces in the frame; a small face in a wide opening came out bad.

## Chaining shots (one-take joins)

- Chain from the real last frame of the previous render (extract by decoded frame index, `nb_read_frames - 1`), not from
  a generated keyframe: Codex keyframe chains snapped the camera at every join.
- Camera moves only in the opening shot of a chain; later shots keep the camera still so the joins match.
- Check every join frame by frame for a jump before passing a chain on.
- For a long continuous scene, a long take ([LONG_TAKES.md](LONG_TAKES.md)) is usually better than a chain.

## Things to check in the result

- The first frame matches the given image (H3 can soften or relight it).
- Hands and props through the whole clip; fast moves smear.
- With first + last: the clip lands on the end image (mean pixel difference ~5 against 10-15 for unrelated frames).
