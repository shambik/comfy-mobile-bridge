# Prompting H3

What the approved prompts have in common, and the rules the user gave after rejected takes. LTX prompts are in
[flows/LTX.md](flows/LTX.md); long-take part prompts are in [flows/LONG_TAKES.md](flows/LONG_TAKES.md).

Sources: `APPROVED_LOOKS.md`, `MUSIC_VIDEO_PLAYBOOK.md`, `CONTEXT_LOOP_LONG_TAKES.md`, `journey/`.

## The structured format (use it for every Ref2V prompt)

A plain prompt duplicated people (11-16: the same man in the shot twice). The official structured format fixed it:

```text
r34l1sm

subject_definitions:
<Subject 1> is the man from <Picture 1>, preserving his facial identity: <age, hair, beard, eyes, skin, clothes>. His identity and appearance remain consistent throughout.

summary:
[reference generation] A five-second cinematic close-up of <Subject 1> <doing what, where>.

retention_analysis:
<Subject 1>: fully_preserved - facial identity, <hair>, <clothes> remain consistent.
<Picture 1>: fully_preserved - visual identity reference.

detailed_description:
[Shot 1] From 00:00.000, <shot size>, <lens>, <light>. <A chain of small timed movements>. At 00:01.500 he <action> and says quietly:
<d>[English] The line.</d>
At 00:04.000 <what ends the shot>. Natural unretouched skin with visible pores; true-to-life colour.

overall_soundscape:
<Three or four quiet, specific sounds.>

non_diegetic_music:
N/A
```

- `r34l1sm` is the People realism LoRA's trigger. The bridge puts it on the top line of every prompt (and of every
  long-take part) whenever the People LoRA is on.
- **H3 can read the trigger aloud** ("LSM", "34 LSM") at the start of a long-take part when the previous part's line
  was still being spoken at the join: the part starts from the carried sound mid-speech and voices the first prompt
  line, the trigger. Found 11-22 (lake vlog `66553062`, pool vlog `a19f9d0d`). Moving the trigger fixed it
  (part 1 only `2e7f30e4`, after `detailed_description:` `b85853c6`), but the same prompt with the trigger kept on top
  and every line ending before the join was clean on a new seed and on the same seed (`4f6c5dde`, `d3f3d4fc`). The user
  chose to keep the trigger on top, so **the rule is: every line ends about 1 s before its part ends**. Velora and
  Lilavie followed it and were clean.
- Astra 12-18 broke that rule: lines ended 0.15-0.4 s before the joins (`42e92df6`, `9917a5cf`), and the trigger was
  spoken at both part starts, even in a part that said "No speech". One single 5 s take with a voice reference
  (`d8a008a1`, the line at 3.5 s) also said it at 0.0 s; that case is not explained yet. Check every take with a
  transcript.
- Define every person and name their picture, with position if a picture holds several: "<Subject 1> is the man from
  <Picture 1> (left): ...".
- Ref2V keeps the subject from the picture; it does not take the place, the framing or the action from it unless the
  text says so. Name the place in every shot, or a close-up shows the reference photo's studio wall.
- The app's prompt box once had a 4,000-character cap that cut a three-person prompt (11-16). Check long prompts arrive whole.

## What the approved clips have in common

1. One shot, close framing (close-up or medium close-up), a named lens or camera, one clear light source.
2. A chain of small physical movements with times: swallows, jaw tightens, lip trembles, slow blink, hair moves,
   handheld breathing. Something is always moving.
3. One short line in `<d>[English] ...</d>` with a delivery ("quietly, his voice breaking").
4. A skin and colour sentence at the end of the shot.
5. A short soundscape of quiet, specific sounds.

## What got takes rejected

| Prompt choice | What happened |
| --- | --- |
| A held or frozen expression ("stares, his mouth open ... frozen") | The character froze for the whole clip |
| Two actions crammed into 6 s, a held pose | "Unnatural movement" |
| "Camera locked" on a performer shot | "Boring", "we need camera movement": write one slow named move (arc, crane up and push in) and say it keeps moving |
| Facing the camera in a film scene | "It's a movie scene": actors never look into the lens |
| A bare phrase for the world ("preserve the woven digital desert") | A flat navy and gold backdrop |
| Words for a later event in an earlier part ("before he drinks") | H3 ignores negations and makes it happen early |
| Many hard cuts or whip pans in 5 s | Chaotic; prefer one or two shots |
| A full-body walk toward the camera with a song | H3 cut to face close-ups on a flat backdrop to show the singing |
| A small face in a full-body opening | Face not good at the start |
| Spins and very fast moves | Blur and smear (Pika on God did not fix spins) |
| Opening a shot on closed eyes | H3 lost the golden eye colour |
| A posed mid-action picture, or "In the position of <Picture 1>" | The pose and any held prop froze (trailer cat, clipboard, runner; see `flows/REF2V.md`) |
| No timed blinks, breathing or "full real-time speed" | "Not natural movements", slow drifting acting (trailer `765b1064`) |
| A cat on screen and no word about its voice | H3 added loud meows and howls with the cat's mouth shut ("houling but his mouth is shut") |
| A mundane beat in a trailer (a cat jogging, a pat on the head; floating keys held out like a magic trick) | Looked like a pet commercial: every trailer shot needs an impossible image or real tension |
| The same impossible-event idea repeated (three broken-glass heals) | The user asked for no more of them |

## Dialogue and delivery

- Line format: `The young woman with a warm, bright voice (S1) says: <d>[English] ...</d>`. Give each speaker an ID
  and a voice description at first appearance.
- About 12-14 words plus one short tag per 5 s.
- Start a line after about 1 s, and end it about 1 s before the clip (or part) ends.
- The speaker faces the other person (not the lens) while speaking; an action during the line can turn it into a
  voice-over with closed lips. Do the action silently first, then the line.
- Delivery tags: `<pause>` after a full stop; `<long pause>` after an ellipsis; `<inhale>` opens a line; never `...`
  followed by `<pause>` (H3 babbles in the gap); one or two tags per line.
- Check every line with a word-timestamp transcript (Whisper small.en) before sending.

## Story facts

- Use only what the source says. The trailer moved the book to London because the cover shows a British street; the book
  never names a city (user 12-19). The lines and graphics were made city-neutral.
- Scenes must come from the book, and a trailer still needs more than its two leads: the user rejected a set of only
  Margo and Michael scenes ("i want more scenes but in the same vibes of the book yet SCIFI").

## Sound

- Every scene prompt gets layered sound: ambience plus foley for every visible action, occasional musical stings, no
  continuous score (Fluffies and LTX rules).
- For a song: `overall_soundscape: The uploaded song is locked.` and `non_diegetic_music: The uploaded song is the only
  soundtrack.`
- Describe the sound as precisely as the picture (user 12-19: "some H3 sounds are not that good u might want to
  elaborate about the sounds to the model as well"): every surface and action gets its own sound, plus the room or
  street around it.
- Animals: say outright that they stay silent ("the cat stays completely silent, no meowing, its mouth closed") unless
  they should make a sound, and strip leftover yowls in the edit.
- On-screen characters speak with H3's own voice. Outside voices (Gemini TTS through the Morpheus/ChatCut scripts) are
  for the narrator only, and only when the user agreed (user 12-19: "dont use morpheus for inside the film voices").
- Keep the background bed about 8-10 dB under dialogue; measure RMS after every voice mix (at 0 dB it sat 18 dB under
  the voice and vanished).

## Acting (Fluffies and the films)

- Every shot: a new expression, a gesture, an interaction with someone or something, and sounds that match.
- Laughs only when earned by something on screen.
- Side characters are big and close and in frame from the first frame, or walk in with visible steps. Nothing pops
  in, fades in, slides or stands frozen.

## Props and continuity

- Track every prop per shot or part: where it is, which hand holds it, open or closed, sheathed or drawn. Every change
  is an action in the prompt; nothing appears without one.
- A product within reach gets picked up. Give each hand one job and say "she has exactly two hands and two arms".
- Product on the hands is used up on screen.
- Never describe the camera as an object ("a phone on a tripod" put a phone on a tripod in the shot). Write "filmed
  from the viewpoint of ...; it is behind the camera and never visible".
- No steam or smoke near faces; bitten food regrows and bags vanish on turns, so keep such details simple.
