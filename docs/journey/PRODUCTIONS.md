# Productions

Every film, clip and tutorial of the period, in order. For each: how it was made, what the user liked, what they
rejected and why, and where its files are. User quotes are verbatim, with harsh wording left out.

## Shadow On The Block (music video, H3) — published

- **When:** 10-27 to 10-29. Folder `<app>/state/productions/shadow_on_the_block_v3_20261027`
  (`storyboard/RESUME.md`, `fixes.md`, `assemble.py`).
- **How:** H3 Turbo v4, opening-frame and lip-sync shots with Codex frames, assembled with the song.
- **Cut 1** (Vault 355e38a1): all approved except four shots. **Cut 2** (Vault f2f748a8) was final and went to YouTube.
- **What the user rejected and why:**
  - the same opening frame used for two shots: never use the same opening frame for different shots;
  - a frame with his eyes closed: H3 opened them brown instead of his golden eyes;
  - first+last frames of two different places: H3 melted one street into the other;
  - him mouthing record scratches: H3 lip-syncs to whatever is in the audio window, so instrumental stretches were
    silenced in the H3 input only;
  - a dance shot rendered as silent B-roll: "This should be a lipsync shot but ask the model only to make him dance to
    the rhythm";
  - an LTX 2.5 High retake of a blurry-hands shot: "Stop using ltx go back to minimax."
- **Also learned:** "skanks hard" and "jumping" gave silly poses (a relaxed upright groove worked); never frame a
  lip-sync singer from behind; an end frame that adds nothing makes H3 finish early and freeze.

## Fluffies (cartoon series, LTX)

- **Episode 01 (10-23):** sound design template (three-layer location bed, foley, short stings, no score inside clips)
  in `state/claude_ltx/episode/EPISODE_01.md`.
- **Episode 06 (10-27):** the user was angry that every scene had the characters laughing, with too few gestures and
  interactions. Also: closing frames in mid-motion freeze; first+last with identical backgrounds froze a waterfall;
  LTX drew a zipper on a character named "Zip"; LTX ignores negative prompts at CFG 1.
- **Episode 07 *Forest Rave* (10-31, final v6 Vault e8dd6921):** folder
  `<app>/state/fluffies_ep07_forest_rave`.
  - Look: cute 3D, "mature" 3D and trippy fur were rejected; approved gross-out 3D caricatures ("like Ren and Stimpy"
    but 3D).
  - Engine: I queued it on H3 and the user stopped it: "do it using LTX not minimax".
  - Six cuts in one day. LTX lessons: group dances move every character in sync, so group slots became trios; a
    character drawn mid-air floats the whole clip; dense far crowds freeze; LTX lip-sync mostly ignores camera prompts
    (camera moves were added in the edit); never muffle the audio fed to lip-sync ("it won't follow the sound").
  - "we are done with this episode".

## The Last Rune (LTX film) — paused

- **11-12:** a film from the user's cats-and-wizard painting. Rejected in turn: hard cuts inside one LTX clip, first+last
  clips that freeze 1.5-4 s at the end, music inside LTX clips ("music is not consistent"), creatures appearing where
  they don't belong, cats laughing with human voices, shots "not related to one another". Then: "stop everything,
  delete everything from LTX you made today, research how to master LTX prompts and start over". All 49 jobs deleted.
- **v4:** one take per clip, chained from real last frames, rules in
  `state/productions/ltx_film_v4_20261112/LTX_PROMPTING.md`. Pilot 1-3 (Vault 11025d0e): one camera move per clip "is
  not good", the user wants multi-shot scenes. Paused by the user for a swap video; waiting for the user.

## Talk tests (dialogue, lab) — 11-05 and 11-06

- Two 15 s dialogue scenes (Vex and Doc, and a pirate and an inventor). Turbo regular / K3 / K4, then Pika, then
  Singularity Ref2V God.
- When a face first appears after a cut, it was invented unless a last frame showed it: "if the opening frame doesn't
  contain a face that comes later u should also use last frame."
- Pika v1 cuts were "static, frozen"; v2 with timed beats moved 25-95 % more.

## Alien Delivery (60 s one-take, Pika) — 11-18 and 11-19

- Folder `state/productions/alien_delivery_oner_20261118`; later tutorial 02.
- First try: every shot first+last between Codex keyframes. The camera snapped where the next keyframe disagreed:
  the user found a jump in the first clip. My per-second averages hid a single-frame jump.
- "these look too plastic": the user wanted a live-action look, not glossy CGI. Quality bar: "I want it to be like the
  missed bus quality" (`<lab>/tests/missed_bus`).
- v5 crisp but "shots doesn't seem related"; v6 one continuous wide: looks very bad.
- What worked (11-19, "Yes"): every shot of a scene cut from one master Codex view, each shot acting toward the next
  shot's pose or eyeline, short English lines for aliens. Fix rounds (cuts 2-4, Vault 96d1bb4d, 0df190ba, 3e0c3dd9):
  story logic, eyelines pinned in the frame, no steam near faces, bites that grow back, bags that vanish on a turn,
  end frames built from the start frame with only the changed object edited.
- Prompts must use the official MiniMax H3 format: "why arnt u sticking with minimax prompting... after all we've been
  through".

## HANDOFF (action short) — 11-19 and 11-20

- "this time I want u to show me the frames, and I want u to create a story board mockup for me to see before we start
  rendering" (`state/productions/handoff_action_20261119`).
- v1 storyboard: "Where is the action here? Where is the shooting?" v2 added gunfire, cover, a disarm and a car escape.
- Opening-frame gunfire pilot: "No these looks bad, we need to try and get this kind of quality using ref2v". Then "dont
  use the regular flow": Singularity God + Pika, 6 steps, 1.5 MP, int8.
- After the pilot passed and the user said "lets do the whole thing", I kept finishing the storyboard instead of
  queueing: "Why i don't see any jobs in the app".

## Velora and Lilavie ads (long takes, lab) — 11-22 and 11-23

- Velora v4: 20 s in 4 parts (Vault c7491124), the reference long take. A bottle appeared from nowhere in part 4: "be
  very accurate in the prompts so we won't have glitches like artifacts appear suddenly".
- Lilavie 30 s: H3 drew "the camera is a phone on a tripod" as a phone on the vanity in every frame; a hand action that
  showed both hands and the tube made H3 cut; skin redness compounded across parts.

## Realism keeper — 11-24

App job `a6331f7f`, a crying man close-up: "This one is very good I want u to document it for realism so we would know
which one to reference to". Recipe in `docs/APPROVED_LOOKS.md` and `WORKFLOW_GUIDE.md`.

## Voice tutorial (tutorial 04) — 12-03 to 12-12, published

- Folder `<app>/state/productions/tutorial_voice_20261203`; repo `shambik/comfyui-tutorials`, folder 04.
- Clip A (street-food market aliens) approved; the engine-bay Clip B was dropped after many rejections ("AI sloppy") and
  replaced by a Mars outpost with a real-location look.
- Film v1 rejected: clip quality far below the Kage singer (references had been cut to 0.3 MP), too fast, not every
  connection explained, no generation times, the narrator's pitch drifted between lines.
- "We already did 3 tutorials before all of them had a voice explaining the tutorial" (a silent draft had been sent).
- 53-minute version "too long": one video with only key nodes explained, plus a detailed GUIDE.md.
- v6: every line began with the TTS style instruction read aloud ("read this in a relaxed voice"); the transcription
  check had skipped it.
- Lesson 2 shortened to 5 s: the first try had "no lipsync", because I moved the line onto the cut and turned the face
  away. Then "we dont want her to look at the camera its a movie scene" and "there is no background sound when her voice
  is playing". Approved `a5c962b8`: "Ok now its ok".
- v9: "it looks ok". Pushed on 12-12 with an installer. Thumbnails: no lock icons, "VOICES ON MINIMAX H3".

## Kage no Yaiba (music video, Singularity Ref2V) — published 12-17

- Folder `<lab>/music-video-kage-no-yaiba` (`production-v1/PLAN.md`, `YOUTUBE.md`); handoff from Codex
  sessions 11-26 to 11-29. 4:09 psychedelic dubstep/oud song, a fabric world, a realistic singer in three outfits,
  fabric alien creatures. YouTube: 1440p48.
- Engine: Singularity Ref2V God + realism, song locked, storyboard frames used only as references (H3 froze when
  started from posed stills).
- **The user's direction, in their words, by date:**
  - 12-13: "it should look like a professional music video clip"; the singer may sing into the lens here. Never place
    clips the user didn't approve. A face reference that still showed a backdrop and jacket leaked both into the clips.
  - 12-13: never remove anything without asking (the locked soundtrack had been left out of a lab rebuild).
  - 12-14: "It has no song sound" (14 shots sent without the song).
  - 12-14: direct it as a music video. An oud insert sat on a drums-only
    window; alien line-ups in a row looked wrong; single 5 s inserts are too short alone.
  - 12-14: "too boring ... better camera movement maybe in circle and also the character moving ... I told u to be a
    music video director".
  - 12-15: "Yes for the movements, but why only 5 seconds we need continuous clips": more camera angles, multi-shot
    scenes and camera moves; then hip-hop modern ballet, not classic ballet; then real
    festival raving (Moksha, Boom), not tricks; creatures that "come out of nowhere" or slide while frozen.
  - 12-15: instruments: "there is no oud playing in this section", drummers "hit at the non drum part".
  - 12-16: "Boring" on shots prompted "camera locked"; "background too simple decoration".
  - 12-16: "Show me the shots even u think they're rejected".
  - 12-16: the finished cut was upscaled to 1080 instead of the 2K the user asked for.
- Liked along the way: `c51e9fc2` "good direction", tear drop `b8e62534` "very nice", the band splice "looks good",
  half moon creature `5160e230` (a keeper I once dropped from a board by mistake).
- Full direction notes: `MUSIC_VIDEO_PLAYBOOK.md`.

## *A Slightly Better World* (book trailer, Singularity Ref2V) — finished 12-20

- Folder `<lab>/book-trailer-a-slightly-better-world/production-v1`; started by Astra 12-18, finished by agy
  (Antigravity CLI). Final: Director's Cut v2, Vault `d9bfcfce`, 113.96 s, 2K 48 fps.
- Turned around when agy copied the realism keeper exactly (T8 8 steps + Turbo EMA, one neutral sheet at max): "these 2
  looks much better" (12-19). Long takes with written cuts worked (`96b93266`). Finished with RTX VSR 2K -> RIFE x2
  (H3 detail: "i dont see any diff").
- Rejected: posed mid-action stills, flat-lit neutral stills, tiny picture strips, start/end pictures, first + last,
  text-only crowd shots, silent clips, repeated broken-glass beats, an invented London.
- Full record: [BOOK_TRAILER_2026-12-20.md](BOOK_TRAILER_2026-12-20.md).

## Tutorials repo (`shambik/comfyui-tutorials`, public)

01 character swap (Viggle/akatz, our ComfyUI-Viggle-Remake-Long pack), 02 Alien Delivery, 03 upscale and smoothing
(11-24), 04 voice (12-12). Viewer questions on 12-02, 12-06 and 12-08 led to a 480 option, an "edit what" option and
missing painted frames being shipped. Answer viewers from the repo's own README and nodes, and test before claiming
what a node can or can't do.
