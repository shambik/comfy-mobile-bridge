# Reference video (Ref2V): Singularity, PRISM, Pika, Omni

Reference mode makes a new clip that keeps people, outfits, props and places from pictures you give it, with no opening
frame. On this PC it is the flow for realistic people and for the Kage music video. Long takes (several parts in one
job) are in [LONG_TAKES.md](LONG_TAKES.md); songs and voices are in [LIP_SYNC_AND_SOUND.md](LIP_SYNC_AND_SOUND.md).

Sources: `WORKFLOW_GUIDE.md` ("Singularity, Pika and the official LTX templates", "Picture roles", "Realism
reference"), `APPROVED_LOOKS.md`, `MUSIC_VIDEO_PLAYBOOK.md`, the lab tests in `journey/TESTS_AND_RESULTS.md`.

## Which engine

| Engine | What loads | Speed (5 s, 1.5 MP, int8) | Use it for |
| --- | --- | --- | --- |
| **Singularity God** (`skin_god`) | Singularity ref2va Pruned v1.3 int8 + People realism LoRA 1.0 + Turbo v4 EMA 1.0; T8 Dual-Clock, 8 steps, beta, shift 12/3 | ~7 min (`a6331f7f` 417 s) | Realistic people; the realism reference |
| **God + Pika speed LoRA + Pika flow** | the same + Pika sampler (6 fixed steps) | ~6-7 min | Kage singer, HANDOFF; the user picked "god and pika" over plain God on 11-20 |
| Singularity Balanced / Max | People + Ref2V 8-step / Ref2V 8-step only | similar | Less tested |
| **PRISM** (model choice) | PRISM_DMAD_PDMD_int8, no LoRA, euler/beta57, 8 steps | about God's speed (-2 %); with the Pika sampler -23 % | About 2x the motion of God, crisper. The default choice between PRISM and God is still waiting for the user's verdict |
| **Pika** (engine `pika`) | H3 pruned base + Pika H3 Flex LoRA, 6 fixed steps, ref size match | ~10-12 min standard, 7.5-8.5 min Sage | Action and fights (clearly better than LTX there). Never stack with a Turbo LoRA |
| **Omni** (engine `omni`) | FastH3 OmniRef 8-step int8, VSA sparse | 130 s at 0.6 MP, 206 s at 1 MP, 346 s at 1.5 MP | Fast; follows a song (envelope correlation 0.70) or a reference video's moves. Waxy skin in the realism A/B |
| Standard, 20 steps | plain Ref2VA | ~21.5 min at 1344x768 | Better than Omni for skin, but slow |

Pika Turbo 4-step is not used for reference: every Turbo reference job looked bad in the lab (11-03/04).

## The recipe the user approved for realism

Keeper `a6331f7f` (crying man close-up, 2026-11-20; user 11-24: "This one is very good"):

| What | Setting |
| --- | --- |
| Engine and mode | Singularity, reference, God |
| Sampler | T8 Dual-Clock, 8 steps, beta, shift 12 / 3 |
| Attention | int8 |
| Size | 1.5 MP 16:9 (1632x928), 5 s, ref size max |
| Reference | One photo-style character sheet (Krea, four views, "natural unretouched skin with visible pores") |
| Prompt | The official structured format with `r34l1sm` first (full prompt in `APPROVED_LOOKS.md` and `../PROMPTING.md`) |
| Measured | 417 s, 9.48 GB VRAM, 49 GB RAM |

**Book trailer, 2026-12-19:** this exact recipe, with only a character sheet as the picture, is what turned the
trailer around. The takes before it used God + Pika 6 steps with ref size match, several scene stills, or start and end
pictures, and were rejected one after another (unnatural, low quality). The first two takes on T8 8 steps + Turbo
EMA + one sheet at max (`9363bf83`, `9a05de97`) got "these 2 looks much better", and every later keeper used it. Not a
clean A/B (pictures and prompts changed at the same time), but for realistic people start here, not on Pika 6 steps.
Two people: two sheets at 1024x576 each (1.18 MP), `311477b4` and `9d07b092`. Full story:
`../../journey/BOOK_TRAILER_2026-12-20.md`.

The Kage singer used the same base with the Pika LoRA and flow, 6 steps, Picture 1 = the storyboard frame at 1672x941,
Picture 2 = a tight face crop (~0.25 MP), and the song locked. Every approved clip and its settings: `APPROVED_LOOKS.md`.

## Reference pictures

### Roles

| Role | What the bridge sends | When |
| --- | --- | --- |
| Full | The picture as uploaded; ref size "max" keeps up to 2048 px on the short side, "match" scales it to the output size | The one main picture: a storyboard frame or a character sheet |
| Face | Only the marked area, at most 0.3 MP, never scaled up | Each character's identity |
| Layout | About 0.33 MP (768x436 at 16:9); every part of the prompt gets a line keeping the place and positions | The place and who stands where |

### Budget on 10 GB

| Pictures | Job | Result |
| --- | --- | --- |
| 1 full + 1 face crop | single 5 s, 1.5 MP, max | 6 min (`d8a008a1`) |
| 1 full sheet | single 5 s, 1.5 MP, max | 417 s, 9.48 GB |
| 2 full sheets | single 7 s, 1.5 MP, max, memory nodes | stuck in step 0 for 70 min |
| 4 small, ~1.2 MP in all | long take, 7 s parts, 1.5 MP, match | 27 min, no spill |
| 4 full | the same long take | spilled |
| 4 full + 1 face | long take 3 x 5 s, 1.5 MP, max | 107 min, 74 min of it spilling (`ca5b2a8b`) |

So: one full picture at most; characters as face crops; the place as one layout picture; ref size "match" when there
are several; under ~1.5 MP of pictures in a long take. The form shows the total and warns; the API does not.

### What the pictures carry into the video

- Ref2V copies the picture's skin and look. Glossy AI sheets with small faces give waxy faces; photo-style pictures
  with large faces and real skin gave the clearly best result in the 11-17 A/B.
- A face crop that still shows a backdrop or a jacket brings both into the clip (Kage 12-13: a navy and gold backdrop
  became the background; the jacket switched the outfit). Crop to the face only.
- Full-size sheet crops leaked their grey studio background into the first and last frames (12-03); small crops did not.
  A blurry first frame or two can also depend on the seed (about 1 in 4 seeds in the voice tutorial).
- A close-up that does not name a place shows the reference photo's studio wall. Name the place in every shot, and add
  "never against a plain wall".
- Take face pictures in the scene, not as studio portraits, when you can.
- **Posed mid-action stills freeze.** A reaching arm, a clipboard in mid-fall, a runner leaning back: H3 holds the
  pose and glues the prop in the air (trailer `765b1064`, `23425ecc`, `f71c2440`; all rejected). Give a neutral pose
  (seated, standing, hands resting, lips closed) and write the action in the prompt. Never write "In the position of
  <Picture 1>". An open-mouth still gives a stuck open mouth (`4d610a95` before the fix, `d7780fae` part 2).
- **Neutral means the pose, not flat light.** The trailer's neutral cat stills were shot in flat grey daylight and the
  whole batch was rejected (12-19). Keep cinematic light: a low, directional key, deep shadows,
  depth, a real lens.
- **Too small is as bad as too big.** Astra's long takes shrank the pictures to 2.75:1 strips of 0.05-0.12 MP
  (`22f38c95`, `d7780fae`): "the latest clip looks low quality". A 4 x 1672x941 + face job (6.54 MP) would have spilled.
  16:9 pictures, about 1.5 MP in all for a long take, one full picture plus a face crop for a single take.
- **A picture's mistakes come along.** A doubled tyre in the reference still came out in the clip (`a63a46bd`); fix the
  picture, not the prompt.
- **Shots with no picture (text mode) came out softer.** User 12-19: "when u do text jobs sometimes the quality is not
  so good maybe we should stick with ref2v". The crowded foggy wide `35870ee8` was "very smudgy and blurry". Give every
  shot a picture: a sheet, or one calm, sharp still of the place.
- Characters painted into Picture 1 freeze in place (Kage rope scene). Picture 1 holds only the main character and the
  world; other characters come from their own sheets.

## Prompts

Use the official structured format, or people get duplicated (11-16: a plain prompt put Tobias in the shot twice):
`subject_definitions`, `summary` (`[reference generation] ...`), `retention_analysis`, a timed `detailed_description`,
`overall_soundscape`, `non_diegetic_music`. Define every person and name their picture: "<Subject 1> is the man from
<Picture 1> (left): ...". Details and examples: [../PROMPTING.md](../PROMPTING.md).

## Reference videos and audio

- A reference video adds about as many tokens as the clip itself: Turbo reference at 1 MP with a 5 s video took 52 min
  (375 s a step). Omni at 0.6 MP: 722 s. At 1 MP or more Omni spills. The form warns and recommends 0.6 MP; the user
  decided reference videos are never refused.
- A reference video copies body motion, not mouth shapes (Omni O4/O5, 11-04).
- Omni with video and audio: motion transfer works; continuing from a last frame works; a video edit applied the outfit
  but ignored a night and rain change; voice-reference lines are spoken; `fully_copy` keeps a song; dialogue always
  starts at 0 s.
- Standard Ref2VA does not copy a song (correlation 0.03); Omni does (0.70). For a song with Singularity, use the locked
  soundtrack (#109).

## Start and end pictures (not first + last)

Two scene pictures in one reference job, Picture 1 = how the shot should start and Picture 2 = how it should end. Both
are only references: neither is placed into the video, so nothing guarantees the start or end will match, and faces can
drift. First + last (the frames mode) is different: the pictures are the clip's actual first and last frames, and if
they disagree H3 morphs between them.

Tested once, on the trailer (12-19), both rejected: `5a8e6836` (bed close-up to an overhead view: "she changes in the
transition and also the quality is not good") and `ab5888b8` (hallway to an open door: "the door opens from the wrong
way and it has double door"). Both ran on God + Pika 6 steps with ref size match, and their two pictures did not match
each other (car position, wallpaper, door hinge side). **Not tested with the T8 recipe.** The camera moves that worked
in the trailer came from one picture and the prompt: the 30 m crane up from the bed (`ca184a99`) used only Margo's sheet.
The user wants more tests before a guide (12-20).

## Things that went wrong before

- Until 2026-11-05 every reference job ran on the prompt alone (nested inputs dropped, fixed in #22), and the Ref2V
  Turbo LoRA patched no weights (fixed in #26). Results from before that date say nothing about the pictures.
- Posed storyboard stills used as opening frames froze; as references they work.
- Spin moves blur; Pika on God did not fix it (6daeca16 vs 6c35684a, 12-13).
- The app's prompt box had a 4,000-character cap that cut a three-person prompt (11-16).
