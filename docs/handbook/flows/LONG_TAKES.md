# Long takes: one continuous scene in one job

A long take is one Singularity job rendered part by part through Context-Loop (ethanfel/ComfyUI-MiniMaxH3-Context-Loop).
Each part is a full H3 pass with the same pictures; later parts are guided by the previous part's last frames of
picture and sound, and the parts are joined at the end. Use it for any scene longer than one shot can hold, and for ads
and vlogs (one job with Part buttons, never separate jobs cut by hand).

Sources: `CONTEXT_LOOP_LONG_TAKES.md`, `WORKFLOW_GUIDE.md` (issues #65, #80, #84, #86, #88, #91, #93, #95),
`HARDWARE_AND_VRAM.md`.

## Options

| Option | Choices | Notes |
| --- | --- | --- |
| Mode | text, opening frame, first + last, reference, lip-sync | Reference is the one used most |
| Part length (`part_seconds`) | 5, 7, 10, 15 s | 10 s = 1 MP only; 15 s = 0.8 MP only, with Hard picture |
| Parts | up to 9 (15 s parts: up to 6) | More than 3 run as batches of 3 inside the job (15 s: 2) |
| Continuity | Visual (default) or Hard picture | Visual guides with 22 frames; Hard picture locks 39 frames |
| Per-part start (`part_cuts`) | continue, cut, cutback | Cut back = return to the wide; the app adds the master frame |
| Locked soundtrack | an `audio` file covering the whole take | Each part gets its window of the song |

Delivered length: part 1 is 124 frames (5 s); every later 5 s part adds 119 frames (Visual) or the same with Hard
picture. 3 x 5 s = 362 frames = 15.08 s; 4 x 5 s = 481 frames = 20.04 s; 4 x 7 s Hard picture = 583 frames = 24.3 s.

## The recipe that held

| What | Setting |
| --- | --- |
| Engine | Singularity God int8 (Pika LoRA + flow for moving shots) |
| Size | 1.5 MP with 5 or 7 s parts; 1 MP with 10 s; 0.8 MP with 15 s |
| Continuity | Hard picture when a join visibly jumps (it moved ~30 % less, joins steadier); Visual for calm scenes |
| Pictures | Small: face crops (~0.25-0.35 MP, taken in the scene, not studio portraits) + one layout still (~0.33-0.5 MP), ref size match |
| Prompts | One per part, joined with a line `---` |

Measured runs that held (no spill):
- 3 x 5 s at 1.5 MP 9:16, the redhead vlog: 15.08 s in 29 min, joins invisible (user: "It actually looks good with
  context loop").
- 9 x 7 s at 1.5 MP, rainy café dialogue: 52.6 s in 3 batches of 44-46 min, peak RAM 47-51 GB, all 8 joins smooth.
- 3 x 10 s at 1 MP, small pictures: 28.5 s in 38 min.
- 2 x 15 s at 0.8 MP, face / face / layout: 28.5 s in 32-34 min, one continuous take, no studio background.
- 4 x 7 s wide -> close-up -> cut back -> continue at 1.5 MP, 4 small pictures: 27 min, right scene on return.

## Continuous dialogue scenes (film scenes, book trailer)

The takes that stayed continuous, with the voices and background carrying from part to part, all used one recipe. Two
working templates:

| Template | What it is | Result |
| --- | --- | --- |
| **Film: the rainy café** (`<lab>/tests/longtakes_multishot/prompts_h60.py`) | A man and a woman talking across a café table at night, 50 mm, camera at table height, cinematic film-still look | 9 x 7 s at 1.5 MP: 52.6 s, all 8 joins smooth, layout held. 2 x 15 s at 0.8 MP (app `963d6fcb`): one continuous take, both people and outfits held |
| UGC: the influencer ads (`<lab>/tests/aibrief_dual_sampling/velora_ad_v3.py`, the recipe of `3d77d3c7`) | One person talking to a phone on a tripod | Velora 20 s, Lilavie 30 s: continuous; `3d77d3c7` "very good" |

**For book-trailer scenes use the film template, not the UGC one.** The UGC prompts describe a phone camera and the
person talks into the lens; a film scene never does either ("it's a movie scene": actors never look into the lens).

What makes a scene continuous (when the goal is one unbroken take; for a scene with cuts see the next section):
- **One place, one camera position, no hard cuts or new angles inside the take.** This is the rule for a single
  continuous take like the café and the ads, where the user wanted no cuts.
- **The same SETTING, CAMERA, AMBIENT and SOUND text, word for word, in every part.** The café's camera line: "The camera
  is locked off at table height on a 50mm lens and never moves, never cuts and never moves closer: the whole wide
  two-shot stays exactly as in <Picture 3>, both of them seen from the waist up, the table, both cups and the window
  always in frame." Name a real camera position and lens; never "a phone" or "selfie".
- **The same `overall_soundscape` in every part** (café: "Rain drumming softly on the window, a quiet café murmur and
  the hiss of an espresso machine far off, a car passing on the wet street now and then, and their two voices close
  and clear."). A new sound in one part becomes a new background from that part on.
- Parts 2+ open with "Continuing the same take without any cut", then the same SETTING and CAMERA text, then the exact
  pose the previous part ended on.
- With Hard picture continuity, new actions start at 00:01.800 (the first ~1.6 s is the carried end of the last part).
- H3 voices the lines itself, each speaker described at first appearance, as in every continuous take above (the café,
  Velora, Lilavie). With a voice reference the lake vlog was clean only once its lines ended before the joins, and
  Astra's voice-reference takes broke at the joins (see `../PROMPTING.md`).
- Every line ends about 1 s before its part ends.
- Both people and their props stay in view; hands at table height; no face-only beats (a face-only action made H3 cut to
  a close-up and the next part re-invented the layout).
- Small pictures: a face crop per person + the scene's opening frame as the layout picture (`<Picture 3>`), ref size
  match. Continuous small movement written in every part (breathing, blinks, rain, steam, passing headlights).

The café and the ads used locked-off cameras. Slow camera moves were used in Kage long takes with a locked song. In
the book trailer, moving cameras held in long takes too: a Steadicam chase up the stairs (`96b93266`), a dolly into the
anchor (`3a6572a2`, no picture), a forward glide past a woman on a rooftop (`87ec9eca`).

## Scenes with cuts inside one take (tested on the book trailer, 12-19)

Earlier tests wanted one unbroken take, so their prompts kept one camera. For the trailer the user wanted cuts and new
angles inside a long take ("we want to use context loop as well and make it work correctly looking cinematic"), and it
works. Two ways:

| Way | How | Tested | Result |
| --- | --- | --- | --- |
| Cut written in the prompt | `part_cuts` continue; the part's prompt describes the new angle from its first beat | `96b93266` (3 x 5 s, T8, one 1344x768 sheet at max): stairs chase, door opens onto sky, then a 180° reverse to her face at the second join | Join 1 invisible, join 2 a clean reverse cut; no spill, 287-290 W, 9.7 GB, 32 min; in the final cut |
| Hard cut between parts | `part_cuts` cut (context 0, nothing carried over) | `9e7c5c07` (3 x 5 s, cut at part 2) | The cut left a 4-frame blend (frames 124-127, 5.17-5.33 s), trimmed in the edit; the continue join after it was invisible |

`9e7c5c07` was rejected as a shot (flat daylight, a pet-ad beat), not for the cuts. `765b1064`, Astra's five shots and
six pictures in one 3 x 5 s take, failed on the posed stills and the prompt, not on the cuts (see [REF2V.md](REF2V.md)).
Pick the kind of take per scene: one unbroken take with the café recipe, or a cut scene with the cuts written in.

## Writing the part prompts

- The same setting, camera and ambience paragraph, word for word, in every part.
- Parts 2+ start with "Continuing the same take without any cut", and the summary says the recording continues.
- One small action per part. Open each part on the exact end pose of the previous one with the action still running
  ("she is still rubbing her palms... keeps rubbing for one more second, then..."). A part that opens on a new pose
  makes the picture jump. With Hard picture, new actions start from about 00:01.800.
- End every part on an exact pose that the next part names.
- Track every prop's place and state at each join; end a part with empty hands if the next part should not hold
  the prop.
- Keep hand actions at chest height inside the framing. An action that needs both hands and an object held low (tipping
  a tube over the palm) made H3 cut to a new framing three times; "no cut" in the prompt did not stop it.
- Speech: about 1 s of silent action before the first word of a part (words at frame 0 fall into the trimmed guide
  frames), and every line ends about 1 s before its part ends (a line across a join loses words).
- With face pictures and a layout picture, add to every part: "<Picture 1> and <Picture 2> are only for their faces:
  they are always in the place from <Picture 3>, never against a plain or studio background". The app adds this line.

## Known problems

- **Skin tone and freckles drift** over many parts (each part copies the previous part's look). The assembler's
  `color_stabilization: scene_1_anchor` pulls exposure and saturation back to part 1.
- **A held prop can be duplicated** if a part asks for it ("glances at her phone" added a second phone).
- **Batch joins:** the joins inside a batch were continuous; one batch-boundary join (Lilavie) cut hard. Check the first
  25 frames of every part: a single frame-to-frame difference of 40 or more between quiet neighbours is a cut.
- **Cut back to the wide:** the first frames of the cut-back part showed the sheet picture for 2 frames; the worker now
  drops the first 8 frames of every cut-back part.
- **Quality bar:** in the Kage final review, 1632x928 long-take singer footage looked soft and waxy next to fresh single
  5 s Ref2V takes with the frame as Picture 1. For a music video's main performer, prefer single takes.
- **Locked audio in a long take** ran much slower on the 3-part hiker test (middle part 9:52 -> 33:20 at 168 W), with
  memory pressure. Keep pictures small when the song is locked.

## Resume and checkpoints

- Each part is saved under `state/output/h3_chains/<run>/` (segment video, wav, a ~425 MB checkpoint at 1.5 MP).
- A failed or cancelled take with every part saved gets **Join all N parts** on its card.
- Context-Loop resumes from checkpoints (`start_clip`, `scene_range`). The checkpoints are deleted after a full
  assembly, so redoing later parts of a finished take needs a fresh render with the same prompts and seeds.
- Seeds: part k uses seed + 7919 x (k - 1).
