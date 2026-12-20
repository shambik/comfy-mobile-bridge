# Images: character sheets, storyboard frames, thumbnails

Stills feed every video flow: they decide the look more than any video setting. Ref2V copies the picture's skin, so
glossy AI pictures give waxy faces.

Sources: `APPROVED_LOOKS.md`, `MUSIC_VIDEO_PLAYBOOK.md`, `WORKFLOW_GUIDE.md` ("Realism reference", "Night Train image
preparation"), `journey/`.

## Which tool

| Need | Tool | Notes |
| --- | --- | --- |
| Storyboard frames, character and outfit sheets, thumbnails | **Codex image tool** (`codex exec` with `-i` refs) | The user's choice since 12-02. Kage: `storyboard/codex_frames.py`. Several frames in parallel via `thread_id` |
| A photo-style character sheet for realism | Image Lab, **Flux Krea** (`krea_t2i_workflow.json`, fp8, 20 steps, euler/simple, guidance 3.5), 1344x768 | The realism keeper's sheet; ~50-70 s |
| An edit of an existing still | Image Lab, Qwen Image Edit 2509 (`qwen2509_i2i_1input.json`) | Turn on "Switch latent" so the output size applies; ~165 s at 1600x896 |
| H3 stills | Image Lab "H3 still" (Turbo reference, 8 steps) | ~56 s |

## Character sheets that work

- Photo-style: four views of the same person (head-and-shoulders close-up, full-body front, three-quarter, side) on a
  plain light grey background, ending: "Shot on a 50mm lens, soft even studio light, natural unretouched skin with
  visible pores, true-to-life colour, high detail, no text, no labels, no watermark."
- Large faces. Small faces on a sheet lose likeness; mark the face view as a "face" crop in the app.
- For Ref2V, crop face pictures tight to the face (no backdrop, no jacket) or both leak into the video.
- Stylized worlds (Kage): an outfit sheet plus a face crop; the storyboard frame carries the world.

## Storyboard frames

- One new frame per shot; never the same image for two shots.
- Size 1672x941 for 16:9 (it becomes Picture 1 at full size).
- Show all frames on one storyboard page (time, shot, camera, action per panel) and get the user's OK before rendering.
- People with eyes open; large faces; crisp light; no haze in the foreground ("photorealistic-natural", a lens and shot
  size in the prompt).
- Only the main character and the world in the frame: characters painted into Picture 1 froze in place. Others come
  from their own sheets.
- Realistic means a live-action film still with natural skin: no glossy CGI, plastic, glow or blur. A rejected frame
  was "AI slop" (`6499c09b`).

## Thumbnails

- Codex, with stills from the final as refs, 1920x1080. Show several versions.
- Spell-check every word on each image.
- Kage: the user's own reference layout (big stacked title, the singer on the right) without genre tags won.
