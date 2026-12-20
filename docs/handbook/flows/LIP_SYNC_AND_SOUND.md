# Lip-sync, voices and scene sound

How to make people sing or speak to a given track, generate dialogue in a chosen voice, add scene sound, and change
what someone says.

Sources: `WORKFLOW_GUIDE.md` ("Quick pick", "Locked soundtrack", "Change what they say", "H3 dialogue and scene-sound
passes", "Context Loop audio choices"), `H3_VOICE_TUTORIAL.md`, `MUSIC_VIDEO_PLAYBOOK.md`, `journey/`.

## Which flow

| I want | Flow | Measured |
| --- | --- | --- |
| A person singing in a world, keeping their look | **Ref2V + locked soundtrack** (`audio` upload, #109): single take uses Native AudioLock, long take uses the Context-Loop source timeline | Kage: 52 sources, song correlation 0.997-0.998, lips on the vocal |
| A face close-up singing or talking to a track | **H3 lip-sync** (most natural mouth): Singularity God int8 or Turbo v4 int8 | God lip-sync 432 s (int8); Turbo v4 351 s, 1.5 MP 9:16 |
| The same, faster | **LTX lip-sync**, Balanced 896x1600, close-up opening image | 2:54-3:46; mouth less natural, can warp a face for a frame on a 7 s clip |
| New dialogue in a reference voice | Ref2V with an **Audio reference** (`<Audio 1>` in the prompt) | Close to the voice, not exact; "Generate audio" in long takes |
| Two recorded voices in one scene | Voice lock of both lines + an H3 ambience branch | Tutorial lesson 1a, 8:55 |
| One generated + one recorded voice | Voice lock of the recorded line, H3 speaks the other | Tutorial lesson 1b, 8:44 |
| Voice + model-made scene sounds that match the action | First + last frame lip-sync (so the action happens), then a sound pass | Test 4 (12-02): "sounds match"; lab only |
| A person in a finished clip saying something else, own voice | **Change what they say** (edit sheet) | ~6 min per 5 s; "these look good" |

## Music and lip-sync rules

- Every music-video job carries its song window. A limit that would drop the song means stop and ask.
- Trim the song window to start where the take starts and cover the whole take. A long take covers what it delivers
  (part 1 plus each later part's new frames).
- To keep a mouth shut over sung words, swap the vocals in the window for the instrumental stem. Never mute the
  window: the clip goes silent and the mouth still moves (Kage packs rejected).
- H3 mouths scratches and breaks in its audio window: silence non-vocal breaks in the H3 input, keep them in the mix.
- Dance shots of a singer: lip-sync mode with the song window, prompt dancing to the rhythm only, mouth closed.
- Wordless passages: no singing face; give instrumental parts other shots.
- Check sung shots against Whisper word times: no lips moving without words.
- Instrument close-ups: LTX lip-sync with the instrument's stem (drums: low-passed at 2.5 kHz), not the full mix.
- Omni follows a song too (correlation 0.70); standard Ref2VA without the lock does not (0.03).

## Dialogue scenes with sound

- Picture pass with the voice locked from a set time, plus a separate **H3 ambience branch** in the same graph (text-only
  Image To Video at 864x480, audio decoded only) merged under the dialogue. Lesson 1: -3 to -7 dB on the branch.
- A sound pass over finished frames (frozen video latent, fresh audio) makes a voice of its own where lips move;
  MelBand removes it and the background under it with it. Lesson 2 fixed this with the ambience branch at 0 dB.
- Keep the bed 8-10 dB under the voice and measure RMS after the mix.
- Lesson 2 at 5 s, one continuous shot, never into the lens, line at 0.9 s: approved (`a5c962b8`), 16.5 min from a cold start.
- Run heavy two-pass graphs from a freshly started ComfyUI: the same graph took 74-79 s per step fresh against
  759-861 s after heavy work.
- Workflow pack for all of this: `shambik/comfyui-tutorials: 04-voice-lock-sounds-redub` (public repo, README there).

## Change what they say

- Pick the clip (first 5 s), tap the face, the new English line (2-3 s of speech), when it starts, a few words about
  the person, strength 0.7 or 0.9.
- Face: H3 Face Refine with a SAM 3.1 face mask, Singularity God int8, 8 steps cut to 0.7/0.9, whole face redrawn
  (masked or pasted eyes looked worse).
- Face pictures: three tight crops from the clip itself (frames 6, 62, 118).
- Voice: MelBand vocals of the part being replaced as the voice reference; "exactly the voice from <Audio 1>, only the
  words are new".
- Sound: original background all through, old voice until the start, new voice from 0.25 s before it (the overlap
  keeps the first word, #104). Pass the background through MelBand twice: one pass leaves the old words audible on
  headphones.
- New words on a character swap need this too: a swap keeps the source's lips.
- Limits: 5 s, up to 1664x928 / 928x1664, the line starting at 0.3-4 s. Only faces and voices you have the right to use.

## Delivery tags and lines

See [../PROMPTING.md](../PROMPTING.md) "Dialogue and delivery". In short: `<pause>` after a full stop, `<long pause>`
after an ellipsis, `<inhale>` opens a line, never `...` + `<pause>`, 1-2 tags a line, lines end ~1 s before the clip
ends.
