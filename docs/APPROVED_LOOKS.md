# Approved looks: what the user liked, and how it was made

Read this before any realistic H3 render. Start from the closest approved clip, change one thing at a time, and watch a
contact sheet of the whole clip (plus the first and last 12 frames) before showing it.

Built 2026-12-03 from the user's own messages in the session transcripts (2026-11-24 onward), the lab and app job
databases, `WORKFLOW_GUIDE.md` and the lab test notes. Settings, prompts, reference pictures, clips and (for lab jobs)
the exact graph are copied to `state/approved_looks/clips/<level>_<job id>/` on this PC (not in git).

Levels, from the user's wording: **keeper** ("very good"), **good** ("looks good", "both are good"), **ok** ("it's ok",
"we can work with that"). *Ok* clips are not a quality bar.

## The engine behind the approved realism clips (Singularity God)

| What | Setting |
| --- | --- |
| Model | `Minimax-h3_Singularity_ref2va_Pruned_v1.3_int8`, reference mode |
| LoRAs | `h3-realism-people-t2v-i2v-r2v` 1.0 + `minimax_h3_turbo_v4_step600_ema` 1.0 (low VRAM on) |
| Sampler | T8 Dual-Clock, 8 steps, `dual_clock_euler`, scheduler `beta`, shift 12 video / 3 audio |
| Attention | int8 (Comfy Kitchen). Sage looked equal and was ~17 % slower |
| Text encoder, VAEs | Qwen3-VL 32B nvfp4; video VAE int8; audio VAE fp32; tiled decode 512 / 64 / 64 / 16 |
| Size | 1.5 MP (1632x928 or 928x1632), 5 s (124 frames), 24 fps |

Checked 2026-12-03 node by node: the voice-tutorial lesson 1 graph loads exactly this engine. What differed from the
approved clips, and got it rejected, was the **pictures, the prompt and the shot**.

## Keepers

### `a6331f7f` — man crying by a window (user 11-24: "This one is very good")

App job, 417 s, 9.48 GB. One photo-style character sheet, **reference size `max`**, seed 8230861506706621414. Full
prompt: "Realism reference" in [`WORKFLOW_GUIDE.md`](WORKFLOW_GUIDE.md).

Reference sheet (Image Lab, `krea_t2i_workflow.json`, 1344x768, seed 6208274360000591):

```text
Photographic character reference sheet of one man in his early thirties on a plain light grey studio background, four views side by side: a head-and-shoulders close-up facing the camera, a full-body front view, a full-body three-quarter view and a full-body side profile. Shoulder-length straight dark brown hair parted in the middle, short dark stubble beard and moustache, brown eyes, olive skin, slim build. He wears a plain black crew-neck t-shirt, black jeans and dark boots, arms relaxed at his sides, no tattoos, nothing on his shoulders. The same person, face, hair and outfit in every view. Shot on a 50mm lens, soft even studio light, natural unretouched skin with visible pores, true-to-life colour, high detail, no text, no labels, no watermark.
```

### `3d77d3c7` — 15 s phone vlog long take (user 11-20: "This one is very good", "It actually looks good with context loop")

Lab job, 928x1632, 3 parts through Context-Loop ("Visual continuity"), 1969 s. Same engine, one sheet at `max`.
Same camera paragraph in every part, "Continuing the same take without any cut", one small action per part. The three
part prompts are in `state/approved_looks/clips/keeper_3d77d3c7/prompt.txt`; recipe notes in the lab's
`CONTEXT_LOOP_LONG_TAKES.md`.

### `5160e230` — Kage no Yaiba creature: embroidered crescent-moon face (user 12-13: "This is also a keeper")

Lab job, 1632x928, 3 x 5 s through Context-Loop with the song locked as the source timeline (Ref2V + song, the lab's
locked soundtrack), Singularity God, int8, T8, 8 steps, shift 12/3, beta, ref `max`, seed 7610008876661376115, one
reference picture. Close-up of the red crescent-moon face in a teal textile forest; a gold thread embroiders across
the face and spreads into flowers and loose threads; part 3 pushes into the eye and the red cloth. The prompt names
what the thread does in each part ("passes in and out of the fabric quickly, leaving an obvious growing line"),
keeps "the eyes stay clear", and ends with "sharp clear facial features and fabric fibers".

### `48382e46` — Kage no Yaiba: cloth musician plays a bamboo flute (user 12-16: "Good")

Lab job, LTX lip-sync mode, 1888x1056, 5 s, 8 steps, native encoder, seed 871149096. The first frame is a Codex still
(the horn-masked band member with a shakuhachi on the rug of the kept desert band take). The audio is the song window
75.0-80.0 s, where the flute plays the lead. The prompt makes the fingers "lift and cover the holes in time with the
notes", has the shoulders rise with each breath, and has the camera push in slowly toward the flute and the hands. It
ends with the textile rules: cloth hands with four clear fingers, nobody sings, dances or looks into the camera.

### `bd4c8339` — Kage no Yaiba: cloth oud player plucks (user 12-16: "Good")

Same LTX lip-sync recipe as `48382e46`, seed 1291418496. The song window 94.0-99.0 s starts where the plucked
strings return; the stem was mapped every 0.25 s, and the earlier take `ca603599` was rejected because it covered a
gap with no plucks. The fix that worked: a locked camera, both hands kept fully in frame, slow single plucks by the
index finger over the rosette, the fretting fingers moving one fret at a time, and "exactly four whole cloth fingers
and a thumb that keep their shape" spelled out.

## Good

| Job | What | Notes |
| --- | --- | --- |
| `0fb6bae9` (int8) | 5 s phone vlog, 9:16, same sheet type | 422 s. "The last 2 with int8 looked good" |
| `75e52673` (Sage) | same vlog scene, Sage | 518 s. "Skinlab looks good". It copies the sheet's heavy freckles |
| `3956c1bf` | close-up, the AI Brief two-sampling graph (full Singularity, Ref2V Turbo 4-step, 1344x736) | 352 s. "The 16:9 clip looked good". A different flow; the user preferred `a6331f7f` |
| `36055061`, `588b73b1` | Change what they say on `a6331f7f`, strength 0.7 / 0.9 | "These looks good". 12-03: the old words are faintly audible on headphones (see below) |
| `b0b93072`, `feec26b7` | Change what they say on a two-shot, 0.7 / 0.9 | "Both are good" |

The phone-vlog prompt (`0fb6bae9`):

```text
r34l1sm

subject_definitions:
<Subject 1> is the young woman from <Picture 1>, preserving her facial identity, long wavy auburn/red hair, green-hazel eyes, natural freckles across her nose and cheeks, athletic build, wearing a black cropped hoodie with drawstrings, dark gray high-waisted leggings, white sneakers, and a silver watch on her left wrist. Her identity and appearance remain consistent throughout.

summary:
[reference generation] Create a 5-second casual vlog-style clip where <Subject 1> is recording herself on a mobile phone camera, telling the audience in a calm, unhurried voice that she can no longer tell if videos are real. The aesthetic is intentionally handheld, slightly imperfect, with natural lighting.

retention_analysis:
<Subject 1>: fully_preserved - facial identity, red hair, freckles, green eyes, black cropped hoodie, gray leggings, silver watch, and athletic build remain consistent.
<Picture 1>: fully_preserved - visual identity reference.

detailed_description:
[Shot 1] From 00:00.000, a handheld mobile phone camera perspective held at arm's length by <Subject 1> herself, a medium close-up, slightly off-center, in her bedroom with soft natural window light from camera-left. The camera shakes slightly with natural handheld movement.

She looks into the lens, takes a breath and speaks slowly and calmly, with a relaxed pace and a natural pause:
<d>[English] Okay so... <pause> I honestly can't tell what's real anymore.</d>

After the line she gives a small amazed shake of her head and keeps looking at the camera until 00:05.000. Her hair moves naturally as she shifts her weight.

The image quality should feel like a modern smartphone camera - clear but not cinematic, with natural depth of field.

overall_soundscape:
Natural room tone with very subtle ambient background noise. Her voice is clear, with the slight compression of a phone microphone. Occasional subtle clothing rustle as she moves.

non_diegetic_music:
N/A. A raw, unedited vlog recording with no added music.
```

## Ok (usable, not a bar)

`a5c962b8` (voice tutorial lesson 2 at 5 s, user 12-09: "Ok now its ok"): pack workflow `2_juno_voice_and_sounds`
at 124 frames, one continuous 50mm three-quarter shot from her knees up, Juno speaks her locked line to Bolt and "never
looks into the lens", "her lips, jaw and cheeks move clearly with every word", line at 0.9 s, lean and release after it;
`H3 Voice Mix` background +8 dB so the bed stays audible under the voice.

`9c3b107f`, `92010ba3`, `a9a7c6c7` (two aliens, night market, 12-03), `f4746ee2`, `95a803fe`, `30a4fb0c` (Mars outpost),
`1c16eefa` (redub), `39498d00`, `614975c1`, `8f2dbcb6`, `8303e99f` (voice plus model sounds), `21ab911c`, `16d90bf4`
(mouth redub). The user later rejected `92010ba3`'s tutorial version as far below the quality wanted.

Kage no Yaiba Ref2V + locked song (Singularity God, 3 x 5 s, 1632x928, 12-13): `0c36c598` (Kage desert walk v2, user 12-13: "Yes this looks better ... I liked the camera movements and angels"): medium tracking walk, the camera beside him, an arm sweep into the wind, the world described material by material plus its own motion (drifting clouds, flowing river, rippling dunes); H3 still moved between medium and close framings, which reads as music-video cuts while the world stays the same. Faults: "looks empty" (add background life) and a small jump at ~14 s. `e5c40085` (Kage street walk v2, "Looks nice but has some issues"): frame 1 shows Picture 1's face and hair (trim ~1 s), a hand raise in the old place before the part-2 scene appears (use part cuts for place changes), part 3 mouthed the flute after the last sung line (silence non-sung stretches in H3's input). `ec0c66cb` (shadow double, "also ok") and `0f7a50b5` (shadow double, world described material by material, "ok"; the outfit switches at ~11 s). `8147fd12` (desert, "o..k"): good face and sharp textile world, but the world stood still while the camera pushed in, so the world needs its own motion. Prompts: production-v1/tests-v1/submit_tests.py.

The walking-shot prompt (`a9a7c6c7`, "New A1 is ok") is the best of the multi-character ones: continuous movement,
what stays silent is said, small actions with times:

```text
r34l1sm

subject_definitions:
<Subject 1> is the stone-bodied alien from <Picture 1>, preserving his identity: a heavy body of rough grey-brown stone plates with green moss in the cracks, a pointed stone head, deep-set eyes, a wide lipless mouth, round pink-tinted sunglasses with thin gold frames and a loose rainbow tie-dye tank top. His identity and appearance remain consistent throughout.
<Subject 2> is the tall blue-skinned alien from <Picture 2>, preserving his facial identity: smooth blue skin with faint darker blue stripes, a long face, high cheekbones, pale yellow eyes, a wide mischievous grin, a knitted beanie with red, yellow, green and black zigzag stripes, two thin dark braids with red beads, a small red tassel necklace, bare chest, baggy beige cargo trousers. His identity and appearance remain consistent throughout.

summary:
[reference generation] A five-second cinematic fast tracking shot in a crowded smoky night street-food market on an alien world: neon signs in pink, green and blue, warm string lights, steam rising from pots and grills, shoppers drifting past out of focus: <Subject 1> and <Subject 2> walk briskly along the food stalls, grinning, without a word, and the camera follows them.

retention_analysis:
<Subject 1>: fully_preserved - stone body, pink sunglasses, tie-dye tank top remain consistent.
<Subject 2>: fully_preserved - blue striped skin, striped beanie, braids, cargo trousers remain consistent.
<Picture 1>: fully_preserved - visual identity reference.
<Picture 2>: fully_preserved - visual identity reference.
<Picture 3>: fully_preserved - the place and the opening framing.

detailed_description:
[Shot 1] From 00:00.000, one continuous fast tracking shot at eye level with no cuts, shot on a 35mm handheld gimbal camera that moves quickly from left to right beside <Subject 1> and <Subject 2>, keeping pace with them. <Picture 3> shows the market, the light and how the shot starts: the cook stirring a steaming pot in the foreground and the two friends behind the counter. Right away <Subject 1>, holding a glowing green drink, and <Subject 2> walk briskly from left to right, long quick strides, weaving through the crowd; the cook and the stall slide out of frame to the left and new stalls, neon signs and shoppers rush past in the foreground and background as the camera follows them. Nobody speaks: all mouths stay closed. <Subject 2> grins and nudges <Subject 1> with his elbow; at 00:02.500 <Subject 1> chuckles silently, his shoulders shaking, and takes a quick sip of his drink without slowing down. Natural motion blur in the background. Real practical creature-effects detail: textured blue skin with fine pores and a faint sheen, rough stone with moss, true-to-life colour.

overall_soundscape:
A busy night market with no dialogue: sizzling grills passing by, a distant crowd murmur, faint music from a far stall, their quick footsteps on wet pavement, the clink of bowls, steam hissing.

non_diegetic_music:
N/A
```

## The other approved realism recipe: "Missed Bus" (action and multi-character scenes)

User 11-18: "I want it to be like the missed bus quality". It loads stock H3 FL2VA pruned int8 + the Pika H3 Flex
FL2VA LoRA (no Singularity weights): app engine `singularity`, variant `skin_max`, model `base`, speed LoRA `pika`,
flow `pika`, 6 steps, int8, 1.5 MP, 5 s, **opening frame**. Frame prompts: "photorealistic-natural", a stated lens and
shot size, large faces, crisp light, no haze in the foreground. Video prompts: "begins exactly from <Picture 1>", beats
timed to two decimals, one short line and one small action, slight handheld breathing. Files:
`D:/h3-omnilab/tests/missed_bus`.

## What the approved prompts have in common

1. `r34l1sm` first, then the official sections: `subject_definitions`, `summary`, `retention_analysis`,
   `detailed_description`, `overall_soundscape`, `non_diegetic_music: N/A`.
2. The subject is defined from the picture with their full look.
3. **One shot, close framing** (close-up or medium close-up), a named lens or camera, one clear light source.
4. **A chain of small physical movements** with times (swallows, jaw tightens, lip trembles, slow blink; hair moves,
   handheld shake). Something is always moving.
5. One short line in `<d>[English] ...</d>` with a delivery ("quietly, his voice breaking"; `<pause>`, `<inhale>`).
6. A skin and colour sentence at the end of the shot.
7. A short soundscape of quiet, specific sounds.

## Rejected: do not repeat

| Job / thing | What the user saw | Cause |
| --- | --- | --- |
| Voice tutorial lesson 1 (`4ff59199`) and film v1 | bad quality; the alien frozen with his mouth open | three pictures cut to ~0.3 MP, a busy hazy night market in a medium shot, "stares, his mouth open ... frozen" in the prompt, and "everyone's places stay exactly as in <Picture 3>" |
| `28be0f57` | "unrelated frames at the beginning and at the end" | bigger reference pictures (the place picture went from 0.33 to 1.5 MP) and frames of the blue alien's reference showed up at both ends; the exact cause is not proven |
| `1977329c` | slow-motion walk, a voice with nobody matching it | |
| `50b39e33` | unnatural movement | a held pose, two actions crammed into 6 s |
| `6499c09b` (frame) | "AI slop" | |
| Mouth redraw with masked or pasted eyes | "looks like shit" | redraw the whole face |
| RTX VSR, SeedVR2 as the quality fix | blurry / smudged | upscaling does not fix a soft source |
| Omni for realism (11-17) | waxy | |
| Two full sheets at `max`, 7 s | stalled (spill) | reference budget on 10 GB |
| `799825d0` (lesson 2 at 5 s) | "This one has no lipsync" | more than the length changed: a camera cut on the line and her face turned away |
| `97180cd4` (lesson 2 at 5 s, fix 1) | looks into the camera ("its a movie scene"); no background under her voice | prompt had her face the camera; the bed sat ~18 dB under the voice |
| `329b9d63` (Kage desert walk) | "the scene changes in between" and "too boring" | a full-body walk toward the camera with the song: H3 cut to face close-ups on a flat backdrop to show the singing; a plain walk with nothing else happening |
| `663c6013` (Kage street walk) | face not good at the start; a flying object at the end | the face was small in the full-body opening; a lantern floated loose in the last part |
| Kage packs muted in the instrumental (`26228d21`, `1705ff5d`, `80a43c8e`) | "loses the sound", lips still move with no words | silencing non-sung stretches in H3's input leaves the clip silent at the end and does not stop the mouth; keep the full song and give instrumental parts shots without a singing face |
| Kage creature packs (`390fd9c6`, `d129c256`) | creatures "look stupid" | ordinary felt animals (camels, lizards, foxes) instead of the approved embroidered alien creatures (`5160e230`, `837c56e2`, `044457fa`) |
| Kage spins (`6c35684a` part 2, `390fd9c6`, `34feeb63`) | blurry/smudged on the spin | fast moves with the 8-step God flow; next: Pika LoRA + flow on top |
| `65da4a6b` (Kage desert, face fix only) | "background and scene is not good" | the bare phrase "preserve the woven digital desert" gave a flat navy and gold backdrop |

## Audio note: removing a voice

One MelBand pass leaves the old words faintly in the "background" track. Pass that track through MelBand a second time
before mixing the new voice over it (verified 2026-12-03 on `588b73b1`). The app's "Change what they say" still uses one
pass.

### Kage no Yaiba v21 single Ref2V takes (user 12-16)
"Good": flute close-ups `7cef718f` / `81959097` (LTX, hands lift and wave, accepted), drop wide `0d9010e9` and the straight draw `c8446718` (one sword, sweep, blade upright), walk `086b1e6e` (also called "Boring").
Rejected: `e73cb8cc` look ("the background looks too simple decoration": plain drapes), `c7c500d1` / `068cd6dd` from behind ("bad physics on the hand and too boring WE NEED CAMERA MOVEMENT"), `53d774ce` close-up ("Boring"). All rejected prompts said "camera locked": write a named camera move instead.

### Kage no Yaiba final cut (user 12-17: "I can live with this final clip like that")
Published on YouTube at 2560x1440 48 fps (youtu.be/gabibsnrsoU). What made the cut (52 sources): Singularity God
Ref2V, pruned int8, int8 attention, 1632x928 — 27 with the 8-step T8 flow (long takes 3 x 5 s, 2 x 7 s, 2 x 5 s and
single 5 s takes) and 16 with the Pika H3 Flex ref2va LoRA, 6 steps, for the moving shots; 6 LTX 2.5 lip-sync shots
(1888x1056) for the band's instruments; 3 composited transitions. Finishing verdicts: LTX x2 + refine 0.8 only on
pure-fabric shots (it changes faces); characters RTX VSR 1920 -> H3 re-detail 0.45 (liked on `20adfa1d`,
`f80ef2e7`) -> RTX VSR 2K -> RIFE x2. Finals are 2K 48 fps, never 1080 (user 12-16: "I said 2k"). Recipe and
checks: lab docs/MUSIC_VIDEO_PLAYBOOK.md, "Finishing and delivery".

---

## Which flow to pick for realistic looks & natural movement (2026-12-20)

Learned on the *A Slightly Better World* 2K 48 fps book trailer (lab, final cut `d9bfcfce`). The turning point
(user 12-19: "these 2 looks much better", `9363bf83`, `9a05de97`) came when the takes switched from God + Pika 6 steps
with scene stills to the realism keeper recipe below with one neutral sheet; not a clean A/B (pictures and prompts
changed together). Full record: lab `docs/journey/BOOK_TRAILER_2026-12-20.md`.

| Shot type | Recommended flow | Reference input | Notes / measured evidence |
| --- | --- | --- | --- |
| Single realistic character / dialogue / close-up (5 s, `1632×928`) | **Singularity God Ref2V** (`pruned int8`, `People Realism 1.0` + `Turbo v4 EMA-600 1.0`, `T8 8-step`, `beta`, `shift 12/3`, `int8`, `ref_size="max"`) | **Neutral 4-view studio character sheet** (`1344×768` for 1 person; two `1024×576` sheets = `1.18 MP` for 2 people) | Keeps identity, pores, natural breathing, and real-time gestures (`898b9d27`, `9d07b092`, `9363bf83`). Never use posed mid-action stills. |
| Establishing / architectural / sci-fi / human-action shot (5 s, `1632×928`) | **Same Singularity God Ref2V (`T8 8-step`)** | **One calm architectural or calm seated still** (`ref_size="max"`) | Text-only shots came out softer (user 12-19: "maybe we should stick with ref2v"; `35870ee8` "smudgy and blurry"). Used on `f73b99ee`, `74e854ee`, `15d84367` ("pretty good"), `acfb243b`. Keep cinematic light in the still: flat-lit neutral stills were rejected ("all looked like shit"). |
| Long take (`10–15 s`, `2×5 s` or `3×5 s`), one unbroken shot | **Singularity God Ref2V + Context-Loop** (`Visual continuity`, 22-frame overlap) | Same neutral character sheet(s) or calm scene still across all parts | Joins invisible on `311477b4`, `87ec9eca`, `b407347d` (no picture). Same setting, camera and sound text in every part (café recipe in `WORKFLOW_GUIDE.md`). |
| Long take with cuts and new angles inside it | **Same, cuts written in the part prompts** (`part_cuts` continue), or `part_cuts` cut | Same | The user wanted cuts inside the take for the trailer, and it worked: `96b93266` (3×5 s, one 1344×768 sheet) has an invisible first join and a clean 180° reverse cut at the second; no spill. `part_cuts` cut on `9e7c5c07` left a 4-frame blend at the cut (frames 124-127), trimmed in the edit. |
| Final 2K 48 fps realism finish | **Direct RTX VSR `2560×1440` → cut-aware RIFE 4.26 ×2 (`48 fps`)** | Finished 24 fps clips (the trailer used video-only `-an` uploads against a save crash; since #120 the bridge keeps the source's own sound itself) | User saw no worthwhile gain from `H3 Detail 0.45` (`1c3ff630`) vs direct RTX 2K on realism shots. |

Camera moves that worked came from one picture plus the prompt: the 30 m crane up from the bed (`ca184a99`) used only
Margo's sheet.

### Rejected on the trailer
- **First + last frames (frames mode)** (`87605554`, `0a82aa4d`, PRISM + Pika flow): impossible doors and a car out of
  nowhere, houses changing mid-clip. The user's rule for the project: "NO FIRST LAST FLOWS!!!!! ... ONLY SINGULARITY
  REALISM".
- **Start and end pictures in Ref2V** (`5a8e6836`, `ab5888b8`, God + Pika 6 steps, ref size match): both pictures are
  only references, so the start and end are not guaranteed. "she changes in the transition and also the quality is not
  good"; "the door opens from the wrong way and it has double door". Not tested on T8 8 steps; the user wants more tests
  before a guide.
- **PRISM** was tried only as first + last above; it was not compared with God on reference shots here.
- **Posed mid-action reference stills** (`23425ecc` frozen runner, `f71c2440` glued hospital clipboard): H3 locks limbs and held objects in place. Always start from neutral character sheets or calm seated/standing stills.
- **Crowded/foggy `T2V` wide shots & muddy outdoor close-ups** (`35870ee8` smudgy skygrid, `6d8a1a5d` foggy street Michael rejected in favor of indoor golden-window chiaroscuro `898b9d27`; `86dd288c` low quality).
- **Closed-mouth animal audio**: H3 often generates loud cat yowls while the animal's mouth stays shut; write explicit quiet ambient soundscapes (`no yowling/meowing`) or gate/strip animal tracks in assembly.

### Realism prompt & sound discipline
- Always use the structured Ref2V layout (`r34l1sm` on line 1 → `subject_definitions` → `summary` → `retention_analysis` → timed `[Shot 1]` `detailed_description` → detailed `overall_soundscape` → `non_diegetic_music`).
- Explicitly specify **full real-time 24 fps speed ("never slow motion")**, physical weight/micro-actions (hands, breathing, off-lens eyeline, footsteps), named continuous camera motion (Steadicam glide, crane rise, 180° orbit), and rich natural foley in `overall_soundscape` so native H3 audio sounds grounded.
- Keep on-screen character voices **100% native H3** (never swap on-screen actors to external TTS); reserve external TTS strictly for outside-the-film narrator voiceover in clean non-dialogue runways.

### *A Slightly Better World* — 2K 48 fps Book Trailer (user 2026-12-20)
Final master `ASBW_Final_2K_48fps_DirectorsCut_v2.mp4` (`2560×1440 @ 48 fps`, `113.96 s`, Vault `d9bfcfce`). Built from 22 unique zero-repeat Singularity God Ref2V / Context-Loop takes (`f73b99ee` rainy-night establishing glide, `311477b4` 2-char doorway row, `9ec1ed3b`, `9363bf83`, `ca184a99`, `3eb42d19`, `c2fafa6c`, `07f2c79a`, `7f915a36` (user 12-19: "doesnt look good, low quality and boring"; stayed in the cut without a new verdict), `b8688189`, `74e854ee`, `b087caec`, `b58b99c3`, `65743a39`, `b407347d`, `acfb243b`, `280516ed`, `15d84367`, `87ec9eca`, `9d07b092`, `96b93266`, `898b9d27`, `c2346808`), Direct RTX VSR 2K → RIFE 4.26 ×2, plus native `2560×1440 @ 48 fps` HyperFrames cards, broadcast HUDs, and a 3D hardcover book-cover finale.
- **RIFE repeating-brick caveat (`acfb243b` / `5a886163`):** RIFE 4.26 optical flow warped repeating horizontal brick mortar lines at H3's 24-frame VAE steps (`24f = 52, 76, 100`), compounded by `1.15×` frame-dropping. Fixed cleanly at `1.00×` by replacing RIFE on that single rigid crane shot with `phaseCorrelate` rigid half-step `48 fps` interpolation from the pre-RIFE RTX 2K clip (`f85087f5`).
