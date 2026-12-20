# How to set up a Singularity Ref2V job on this PC

The practical version of what the tests found, for the flow used most for realistic people and music videos:
Singularity reference mode (Ref2V), single takes and long takes. Every number here was measured on this PC (RTX 3080
10 GB, 64 GB RAM). The source sections are in `WORKFLOW_GUIDE.md` ("Picture roles", "Long-take part length",
"Per-part cuts") and `HARDWARE_AND_VRAM.md`.

## 1. The memory budget comes first

The card has 10 GB. A 1.5 MP H3 job already uses about 9.5 GB before any reference pictures. Every reference picture
adds tokens, and a full-size picture adds a lot. When the job no longer fits, it does not fail: it **spills**, running
2-10x slower with the same output.

### Reference pictures: what fits

| Pictures | Setup | Result |
| --- | --- | --- |
| 1 full picture + 1 face crop | single 5 s, 1.5 MP, ref size max | **6 min** (Astra's `d8a008a1`, 2026-12-18) |
| 1 full sheet | single 5 s, 1.5 MP, max (realism keeper `a6331f7f`) | 417 s, 9.48 GB: near the edge already |
| 2 full sheets | single 7 s, 1.5 MP, max, memory nodes on | Stuck in step 0 for 70 min, cancelled |
| 4 small (2 face crops 0.24/0.31 MP + layout + master frame, ~1.2 MP in all) | long take 7 s parts, 1.5 MP, ref size match | 27 min, 88-90 s/step, **no spill** |
| 4 full | the same long take | **Spilled** |
| 4 full + 1 face crop | long take 3 x 5 s, 1.5 MP, max (Astra's `ca5b2a8b`, 2026-12-18) | **107 min, 74 of them spilling**, RAM 56 of 64 GB |
| 4 full | long take 3 x 5 s, 1.5 MP, max (Astra's `16c9e043`, 2026-12-18) | Spilling on part 3 |

What that means for a job:
- **At most one full-size picture** (usually the storyboard frame as Picture 1, for the world, outfit and composition).
- **Characters as face crops**: picture role "face", at most 0.3 MP, cropped tight to the face. A whole character
  sheet shrinks every face and loses likeness. A crop that still shows a backdrop or a jacket leaks both into the video.
- **The place as one layout picture**: picture role "layout", about 0.33 MP (768x436 at 16:9).
- **Ref size "match"** scales pictures to the output size; "max" keeps them up to 2048 px on the short side. With
  several pictures, use "match".
- For a long take, keep the total under about **1.5 MP of pictures**. The app form shows the total and warns above
  that; a job sent through the API gets no warning.
- Pad a reference photo to the video's shape (e.g. 1672x941 for 16:9) before using it at "max". A photo of another
  shape was encoded larger and made parts 2+ overflow.

The trade-off: a full-size frame as Picture 1 gives the best look (Kage: single 5 s takes with the frame at 1672x941
and a tight face crop beat the softer long-take footage). Small pictures fit and make every step faster. So: one full
picture, everything else small.

### Length and size: what fits

| Job | 1.5 MP (1632x928) | 1 MP (1344x768) | 0.8 MP (1184x672) |
| --- | --- | --- | --- |
| Single take | up to 7 s | up to 10 s | up to 15 s |
| Long-take part of 5 s | yes | yes | yes |
| Long-take part of 7 s | yes (memory nodes added automatically) | yes | |
| Long-take part of 10 s | spills, refused | yes (nodes automatic) | |
| Long-take part of 15 s | | spills | yes (Hard picture, 2 parts a batch, up to 6 parts) |

Long takes of more than 3 parts run as batches of 3 inside one job, because RAM climbs about 2.5-3 GB per part
(47-51 GB peak for 3 x 7 s at 1.5 MP). Up to 9 parts.

### Expected times (healthy, God int8)

- Single 5 s at 1.5 MP: about 6-8 min (6 steps with the Pika speed LoRA; 8 steps without it).
- Long take 3 x 5 s at 1.5 MP with small pictures: about 25-35 min.
- 4 x 7 s at 1 MP with small pictures: about 30 min. 9 x 7 s at 1.5 MP: about 2.3 h in 3 batches.

If a job runs far past these, check for a spill (below) before waiting longer.

## 2. Before you queue

1. Close other programs that use the GPU (games, launchers, browsers): they push H3 past ~9.7 GB and cause spills.
   `nvidia-smi` should show well under 1 GB used with ComfyUI stopped.
2. If the previous job spilled, restart ComfyUI before the next one (lab bridge `POST /api/comfy/stop`, then
   `/api/comfy/start`). The user asked for this on 2026-11-24.
3. Count the pictures and their sizes against the table above.
4. Give the job a new random seed and file it in its own Studio project.

## 3. While it runs: how to tell a spill

```powershell
nvidia-smi --query-gpu=utilization.gpu,utilization.memory,power.draw,memory.used --format=csv
```

| | GPU busy | Power | Memory load |
| --- | --- | --- | --- |
| Healthy H3 | ~100 % | ~270-280 W | ~35-40 % |
| Spilling | ~100 % | under ~180 W (often ~135-140 W) | under 10 % (often 0-1 %) |

The lab bridge records a detected spill in the job's `runtime.spill`. The lab runs with no limits, so it never cancels
a job by itself; don't cancel one either without the user's OK. Tell the user what you see and what you would change.

## 4. The recipe that works (Kage singer, realism)

- `mode=reference`, `workflow_variant=skin_god`, `attention_mode=int8`, 1.5 MP 16:9 (1632x928).
- Pika speed LoRA + Pika flow, 6 steps (or 8 steps without Pika), shift 12/3, beta scheduler.
- Picture 1 = the storyboard frame at 1672x941 (full); Picture 2 = a tight face crop (~0.25 MP).
- A song or voice goes in as `audio` (the locked soundtrack, #109): the lips and movement follow it, and the take keeps
  it.
- Storyboard frames are references only; H3 froze when it started from posed stills as opening frames.

Prompts use MiniMax's structured format, or people get duplicated:
`subject_definitions` (`<Subject 1> is ... from <Picture 1>`), `summary`, `retention_analysis`, a timed
`detailed_description` (`[Shot 1, 00:00-00:02.700] ...`), then the sound lines; dialogue as
`(S1) says: <d>[English] ...</d>`. The realism keeper's full prompt is in `APPROVED_LOOKS.md`.

For long takes, from the tests (details in `CONTEXT_LOOP_LONG_TAKES.md`):
- the same setting, camera and ambience text in every part, one action per part, and an exact end pose that the next
  part opens on;
- every prop's place and state at each join (which hand, cap open or closed); nothing appears without an action;
- no words for a later event in an earlier part: H3 ignores negations and makes it happen early;
- Hard picture continuity holds sharpness better at the joins; a part that cuts away uses `part_cuts` "cut", and a
  return to the wide uses "cutback" (the app adds the master frame).
