# Book trailer: *A Slightly Better World* (12-18 to 12-20)

A cinematic trailer for Gregor Simson's sci-fi novel (author's OK given). Started by Astra (Codex) on 12-18, taken over
by agy (Antigravity CLI, Opus 5.5) on 12-18 23:01, finished 12-20. Written from agy's full session
(`~/.gemini/antigravity-cli/brain/42fe882d-.../logs/transcript_full.jsonl`, 103 user messages), the lab jobs database
and the production folder. A record of what happened, with the user's words and dates.

- Folder: `<lab>/book-trailer-a-slightly-better-world/production-v1` (own git; `PLAN.md`, `GRAVITY07-TAKES.md`,
  `submit_*.py`, `cuts/`, `refs/`, `hf-trailer-v2/` for the HyperFrames cards, `YOUTUBE.md`, `share/`).
- Studio project "A Slightly Better World" in the lab bridge, folders 01-08.
- **Final: Director's Cut v2, Vault `d9bfcfce`**, 113.96 s, 2560x1440, 48 fps (`cuts/master/ASBW_Final_2K_48fps_DirectorsCut_v2.mp4`).
- Thumbnails: `production-v1/thumbnail/out/` (the user picked option H).

## How it went

| When | What | User |
| --- | --- | --- |
| 12-18 | Astra: single shots and long takes from the book; scene stills as references, small strips | Several rejected; Astra's long takes looked low quality (pictures 0.05-0.12 MP) |
| 12-19 morning | agy fixes Astra's "Gravity-07" shots on God + Pika 6 steps: roof astronomer (`94e96b04`, `127c1632`, `aaca1d36`, `7f683613`), grit `2a513c4b`, coffee `47e02410` | Roof shots kept. Then: "boring", "we have no talking at all?", "at least 90 sec" |
| 12-19 midday | Astra's cat sequence `765b1064` (5 shots, 6 posed pictures, one take) | "not natural movements" |
| 12-19 midday | agy's neutral-still cat retries (`9e7c5c07`, `08851b17`, `0ab1ea09`, `d40f50c0`, `e2e27924`); start/end-picture Ref2V (`5a8e6836`, `ab5888b8`); first + last (`87605554`, `0a82aa4d`) | Rejected: "she changes", "double door", a car from nowhere. The user asked for Singularity Ref2V realism only |
| 12-19 14:47 | agy copies the realism keeper exactly: T8 8 steps + Turbo EMA-600, one neutral sheet at max, long physical prompt (`9363bf83`, `9a05de97`) | **"these 2 looks much better"** |
| 12-19 afternoon to night | Batches 1-7 on that recipe; trailer v1 (84 s) to v4 (103.8 s) | v1-v3: two anchor voices, out-of-sync voices, the edge-tts narrator rejected, "boring", repeated shots, same-sound transitions, broken glass. v4: "i can live with that" |
| 12-20 morning | 2K: H3 detail started on all shots, then RTX VSR 2K -> RIFE x2 | "i dont see any diff in the H3 flow" -> straight to RIFE. Master `cad5e28e` |
| 12-20 11:09-13:30 | HyperFrames cards fixed, calm cold open (`f73b99ee`), cover end card, Director's Cut `80b5e6db`, then v2 `d9bfcfce` | Fixed: loud first frame, cut-off father line, jumping bricks, narrator stutter |
| 12-20 afternoon | A GUI guide for another user, uncommitted app-doc notes, thumbnails, YouTube text, licence questions | Guide on hold ("we will do more tests"); thumbnails "a bit simple" -> bolder set, H picked |

## The takes in the final cut

All Singularity God reference, T8 8 steps, Turbo EMA-600, int8, 1632x928, ref size max, one picture (two for
two-person shots), unless noted.

| Take | What | Notes |
| --- | --- | --- |
| `f73b99ee` | Night street, the calm opening | Picture = a still matched to the book cover |
| `9363bf83`, `9a05de97` | Margo waking in her bed in the street | The breakthrough pair |
| `ca184a99` | 30 m crane up from the bed over the street | Camera move from one sheet and the prompt |
| `96b93266` | Long take 3 x 5 s: stairs chase, door onto sky, reverse cut | Cut inside a long take works, see `handbook/flows/LONG_TAKES.md` |
| `3a6572a2` | Anchor news desk, long take 2 x 5 s | No picture (text); dolly in. An earlier anchor take changed voice between parts ("2 diff voices") |
| `b407347d` | Long take 2 x 5 s | No picture (text); joins invisible |
| `65743a39` | Greg on the radio phone-in | |
| `280516ed` | Eye to tunnel | Liked |
| `07f2c79a` | City anchor | "i wouldnt call it 10/10" |
| `87ec9eca` | The ring, long take 2 x 5 s | Part 2 paged (RAM creep), finished |
| `15d84367` | Skyscraper | "pretty good" |
| `74e854ee`, `b8688189` | Bridge, smokestacks | |
| `acfb243b` | The house with a missing bedroom, crane | RIFE warped the bricks; rigid blend instead |
| `311477b4` | Night argument, two sheets | Standout |
| `898b9d27`, `9d07b092` | Michael, investigation (two sheets) | |
| `7f915a36` | A small everyday miracle (the cane) | User 12-19 07:21: "doesnt look good, low quality and boring"; stayed in v4 and the final without a new verdict |

Rejected along the way: `6d8a1a5d`, `35870ee8` (crowded fog, no picture: "smudgy and blurry"), `feaab407` ("idea ok
execution bad"), `23425ecc` and `f71c2440` (posed stills froze), `86dd288c`, `b018a04e` (cancelled, paging), coffee
`1a4c1786` (first "looks good", later rejected and cut), glass heal `8a0d2fe3` (cut with every broken-glass beat).

## What worked

- The realism keeper recipe, copied exactly, with one clean neutral sheet in cinematic light. Pages:
  `handbook/flows/REF2V.md`.
- Long takes on that recipe, both unbroken and with written cuts (`96b93266`).
- Prompts with a start pose, an action and an end pose per beat, one job per hand, blinks and breathing, full speed,
  every sound spelled out.
- On-screen voices from H3; narrator from Gemini 3.8 Flash TTS (Enceladus, hushed) through the ChatCut
  `gemini-tts.mjs`, with the user's OK; score from Lyria 3 Pro (`lyria-generate.mjs`; Lyria 3.5 returned nothing).
- Frame-exact assembly (v1 drifted +485 ms by the end; integer-frame cuts brought it to ~0.01 s), frames streamed to
  FFmpeg in under 1.5 GB of RAM, HyperFrames cards authored at native 2560x1440.
- Finishing: RTX VSR 2K -> RIFE x2; the saving crash found and worked around (`handbook/flows/FINISHING.md`).

## What went wrong

| What happened | User | Lesson |
| --- | --- | --- |
| Posed mid-action stills as pictures (Astra and agy, 3 times) | Rejected | Neutral pose, action in the prompt |
| Neutral stills in flat daylight | Rejected | Neutral pose, cinematic light |
| Pictures shrunk to strips (Astra) or stacked to 6.54 MP (agy, caught before start) | "low quality" | ~1.5 MP of 16:9 pictures per long take |
| Start/end pictures and first + last tried after "only Singularity realism" | Rejected: Singularity Ref2V only | Follow the stated flow; untested ideas go to the lab first |
| Text-only shots for crowds and fog | "stick with ref2v" | Every shot gets a picture |
| Silent clips, no dialogue planned | No talking, no sound | Plan the lines and sound before rendering |
| Cat meowing with its mouth shut | Sound with a closed mouth | Say animals stay silent; strip in the edit |
| Invented London | The book names no city | Only facts from the book |
| Same idea repeated (broken glass), scenes not from the book, only two characters | The user asked for no more of them | Vary the impossible images; draw from the whole book |
| Reviews oversold | "i wouldnt call it 10/10" | Report flaws plainly |
| A rejected take (`7f915a36`) kept in later cuts | (no new verdict) | Drop rejected takes or ask |
| Letterbox bars added unasked | Not asked for | Change only what was asked |
| Custom preview pages, a python server on :8790 and a tailscale path | "just add the final cuts to the vault page" | Use the Vault |
| `pip install google-genai`; Morpheus used for images and in-film voices | Not allowed: existing scripts were there | Existing scripts first; Morpheus only for the narrator, only with the user's OK |
| A job stuck "running" after it finished (`a63a46bd`); agy edited the jobs database by hand (backup first) | | Bridge bug: a late progress poll overwrites "completed" (not fixed yet) |
| Duplicate Vault uploads of v4 (`9d24f265`, `9b1b0684`) | | One upload per cut |
| App docs drafted with untested claims (start/end pictures "85-95 %", "no cuts in long takes") | | Only what was tested; corrected 12-20 |

## Open after the trailer

- Start/end pictures on the T8 recipe: untested; the user wants tests before any guide (that guide
  waits).
- The saving crash: worked around in the edit with video-only uploads; the cause turned out to be FFmpeg's AAC encoder,
  not the sample count, and #120 fixed it in the bridge on 12-20 (post jobs keep the source's sound untouched).
- The bridge's spill check missed RAM paging (`87ec9eca`, `b018a04e`).
- The "running after completed" status bug.
