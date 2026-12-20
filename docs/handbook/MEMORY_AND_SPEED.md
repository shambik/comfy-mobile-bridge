# Memory and speed on 10 GB

The card has 10 GB. A 1.5 MP H3 job already sits at about 9.5 GB. When a job does not fit it does not fail: it
**spills** into system RAM and runs 2-10x slower with the same output. Most "why is it so slow" questions are a spill.

Sources: `HARDWARE_AND_VRAM.md`, `WORKFLOW_GUIDE.md` (long-take sections, "Picture roles"), `H3_PERFORMANCE_TESTS_RTX3080.md`.

## What fits

### Size and length (Singularity, one H3 pass or one long-take part)

| | 1.5 MP (1632x928) | 1 MP (1344x768) | 0.8 MP (1184x672) |
| --- | --- | --- | --- |
| Single take | up to 7 s | up to 10 s | up to 15 s |
| Long-take part 5 s | yes | yes | yes |
| Long-take part 7 s | yes (memory nodes added) | yes | |
| Long-take part 10 s | spills (refused) | yes (memory nodes) | |
| Long-take part 15 s | | spills | yes (Hard picture, 2 parts a batch) |

Pika and Omni: 2-7 s at 1.5 MP. Over 7 s the app inserts the MiniMax Chunk FeedForward and Low VRAM Attention nodes,
which save VRAM, not RAM.

### Reference pictures

| Pictures | Job | Result |
| --- | --- | --- |
| 1 full + 1 face crop | single 5 s, 1.5 MP, max | 6 min |
| 1 full sheet | single 5 s, 1.5 MP, max | 417 s, 9.48 GB |
| 2 full sheets | single 7 s, 1.5 MP, max | stuck in step 0 for 70 min |
| 4 small, ~1.2 MP in all | long take, 7 s parts, 1.5 MP, match | 27 min, no spill |
| 4 full | the same | spilled |
| 4 full + 1 face | long take 3 x 5 s, 1.5 MP, max | 107 min, 74 of them spilling |

- One full picture at most. Characters as face crops (role "face", at most 0.3 MP). The place as one layout picture
  (~0.33 MP). Ref size "match" when there are several pictures.
- Under ~1.5 MP of pictures in a long take. The app form shows the total and warns; the API does not.
- Pad a picture to the video's shape (e.g. 1672x941) before using it at "max": an odd shape is encoded bigger.
- A **reference video** costs about as much as the clip itself: 52 min for Turbo at 1 MP. Use 0.6 MP with one.

### RAM

- A long take caches every part's frames: about 2.5-3 GB per part, 47-51 GB peak for 3 x 7 s at 1.5 MP. More than 3
  parts run as batches of 3 inside the job; 15 s parts run 2 per batch.
- The lab runs ComfyUI with `--cache-ram 20`, which frees results between parts.
- H3 detail at 15 s used 61 of 64 GB.
- **ComfyUI's RAM grows over a long day (12-19).** One process ran from 12:02 to 21:30 UTC, about 32 jobs, without a
  restart. Idle it held 31 GB; single 5 s takes peaked at ~44 GB in the afternoon and 52.7 GB from 19:54 for the same kind
  of job. Part 2 of a long take needs ~3 GB more than part 1, which tipped the PC into paging: `b018a04e` (no picture)
  went from 49 s a step in part 1 to 230 s, `87ec9eca` from 48 s to 117, 159, 320 s, at 139 W with 0 % memory load.
  The same 3 x 5 s setup had run healthy at 15:44 (`96b93266`). After a restart 44.6 GB were free and the next jobs ran
  normally. Restart ComfyUI before a long take or a finishing batch when it has run many jobs; the bridge's spill check
  did not flag these two jobs.

## Before a batch

1. Close other GPU programs (games, launchers, browsers, the NVIDIA overlay). They push H3 past ~9.7 GB.
2. If the previous job spilled, restart ComfyUI before the next one (user rule, 11-24).
3. Check the pictures and size against the tables above.

## Is it spilling?

```powershell
nvidia-smi --query-gpu=utilization.gpu,utilization.memory,power.draw,memory.used --format=csv
```

| | GPU busy | Power | Memory load |
| --- | --- | --- | --- |
| Healthy H3 | ~100 % | ~270-280 W | ~35-40 % |
| Spilling | ~100 % | under ~180 W (often ~135-140 W) | under 10 % |

Hold it for about 60 s before calling it. Windows' shared-memory counter is useless here (models stream from RAM even
when healthy). The bridge records a detected spill in the job's `runtime.spill`. The lab never cancels a job by itself;
report what you see and ask.

## Expected times (healthy, God int8)

| Job | Time |
| --- | --- |
| Single 5 s Ref2V, 1.5 MP, 8 steps | ~7 min (417 s keeper) |
| The same with Pika LoRA + flow, 6 steps | ~6 min |
| Long take 3 x 5 s, 1.5 MP, small pictures | ~25-35 min |
| Long take 4 x 7 s, 1 MP, small pictures | ~30 min |
| Long take 9 x 7 s, 1.5 MP | ~2.3 h in 3 batches |
| 2 x 15 s at 0.8 MP | ~32 min |
| Pika engine 5 s, standard attention | 10.5-13 min |
| Omni 5 s at 1.5 MP | ~5-6 min |
| LTX 5 s | 3-4 min |
| H3 detail on 5 s at 1920 | 5.5-6 min |

Per long-take part (the form's estimate): 5 s 1 MP ~5 min, 5 s 1.5 MP ~10 min, 7 s 1 MP ~7.5 min, 7 s 1.5 MP ~15 min,
10 s 1 MP ~13 min. Full-size pictures, standard attention or a spill take longer.

## Speed options

| Option | Effect | Use |
| --- | --- | --- |
| **int8 attention** | ~2x faster than standard, ~17 % faster than Sage; same look, slightly different take on the same seed | Every Singularity mode (user decision 11-29); Turbo and LTX where tested |
| Sage | 25-35 % faster than standard, same image | Pika with the Steady Memory node |
| Sparse (SLA) | 55-75 % faster, changes the image | Check faces, lips, hands first |
| Pika speed LoRA + flow | 6 fixed steps, ~23 % faster than 8 steps | Moving shots, Kage |
| Pika Turbo 4-step | ~25-30 % faster | Opening frame, first + last, lip-sync only; not reference |
| Int8 VAE decode (Turbo) | 63 s -> 27 s | Goes with int8 on Turbo |
| Ref size "match" | ~20 % faster than "max" | Several pictures, long takes |

Rejected: block skipping (softens motion), Turbo LoRAs from lightx2v, the legacy memory mode (~35 % slower), INT4.
