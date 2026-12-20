# LTX 2.5

One distilled 8-step pass that makes the video and its sound together. Faster than H3. Used for the Fluffies cartoons,
LTX tests of stylized films, and the Kage instrument close-ups. The user rejected LTX for realistic people
(Shadow On The Block) and H3 wins for realism.

Sources: `WORKFLOW_GUIDE.md` ("LTX"), `ltx-2.5-ia2v-workflow.md`, `MUSIC_VIDEO_PLAYBOOK.md`, `journey/`.

## Modes and times

| Mode | Size | Time for 5 s |
| --- | --- | --- |
| Text | 1600x896 (Balanced 16:9) | 3:25-3:45 |
| Opening frame | 896x1600 (Balanced 9:16) | 2:49 (4:50 with sharp decode + calm sampler) |
| Closing frame | 896x1600 | 3:50 |
| First + last | 896x1600 | 3:45 |
| Lip-sync | 896x1600 | 2:54-3:46 (int8 at 1600x896, 6 s: 153 s) |
| Reference (2.5) | 1536x896, landscape only, up to 5 s | 3:12-4:21 |
| High 1888x1056 opening frame, 6-8 s | | 6:56-9:34 |

All modes take 1-10 s except reference (5 s).

## Lip-sync

- A close-up opening image (face filling most of the frame) and a prompt that describes the same framing, static
  camera. Asking for a different framing made the camera pull back and the face drift.
- Balanced (896x1600) is the sweet spot; High is sharper but the mouth moves less.
- Always send the real track: low-passed audio made characters freeze. For instruments, send that instrument's stem.
- Kage instrument shots: LTX lip-sync, quality high (1888x1056), 5 s, 8 steps, native encoder, the frame as the first
  frame. The player faces the sounding part; plain drum skins (woven skins flicker); check hits against the measured
  kicks.
- LTX shots came out ~15-20 % more saturated and brighter than Ref2V shots: grade them down before cutting them together.

## Text and image-to-video

- Describe motion, camera and sound; LTX makes the audio. Layered ambience + foley + occasional stings, no continuous score.
- Keep actions gentle: a fast spin made parts pop between frames.
- **Sharp decode** removes the soft frames at every 2 s mark; turn it on for anything watched closely.
- Calm sampler: optional (1-14 % less flicker).
- One continuous take per LTX clip; chain the story from last frames. Use the official prompt order.

## Reference

- One reference sheet with panels; describe each element by its position on the sheet, then scene, motion, camera, sound.
- Landscape 1536x896 only, up to 5 s. Vertical sheets animated the sheet; 10 s cut to a new shot halfway.
- It sometimes opens on the sheet: the app checks every reference clip and re-renders up to three times.
- For vertical: make a vertical still from the sheet, then opening frame.

## Group dances (Fluffies Ep07)

- LTX moves a group with one shared motion: give each of 2-3 characters a physically different move; trios, not groups.
- Feet on the ground: a character drawn mid-air floats for the whole clip.
- A dense far crowd freezes; draw a few big close extras.

## Other notes

- The official two-stage i2v template was fine on two Fluffies shots; the official first + last was rejected.
- LTX x2 + refine is also the finishing upscaler for shots without faces ([FINISHING.md](FINISHING.md)).
