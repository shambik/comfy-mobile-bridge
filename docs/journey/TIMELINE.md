# Timeline, October to December 2026

Dates are when things happened. PR numbers are on `shambik/comfy-mobile-bridge`. "Lab" means a test run through the
lab bridge; "app" means it shipped to the app's `main`.

## Before this period

The bridge was created on 2026-08-13 and grew through August to October: general ComfyUI workflows, H3 Turbo modes,
LTX 2.5 modes and attention options (2026-10-21), the hardware and VRAM guide (2026-10-22). Qwen Image and the Frame
Review page were removed on 2026-10-22.

## Week of 2026-10-19

- 10-19: an H3 slowdown was blamed on RAM, then on clip length, without evidence. A replay of an identical older job
  showed the environment was at fault; a reboot fixed it. The user asked why I was assuming instead of checking.
- 10-19: SageAttention 1.0.6 installed into the app venv with the user's approval (the only app-venv install of the
  period that was not part of a PR).
- 10-21: three ComfyUIs were alive at once during an image test; RAM ran out.
- 10-22: issues #3 to #5 were opened on the upstream repo by mistake (`gh` defaults to upstream).
- 10-23: an LTX two-stage graph was posted straight to ComfyUI; the user could not see it in the app.
- 10-23 to 10-28: `comfy.memory_mode` was `legacy` (set by a Codex session repairing a frozen 8 s shot). H3 Turbo v4
  lip-sync went from a median of 798 s to 1,081 s. Found and reverted on 10-28.
- 10-23: Fluffies Episode 01 sound design (layered beds, foley, short stings).

## Week of 2026-10-26

- 10-27: lab test of ComfyUI 0.35.2 (and 0.42.1) with the lightx2v FL2V/REF2V LoRAs. Faster, but the user judged
  quality worse in every flow. The app stayed on 0.33.
- 10-27: Fluffies Episode 06 (LTX). The user was angry that every scene had the characters laughing.
- 10-27 to 10-29: *Shadow On The Block* v3 (H3). Cut 1 on 10-29 01:10, cut 2 on 10-29 09:25, published on YouTube.
- 10-28: LTX 2.5 High take of a Shadow shot rejected: "Stop using ltx go back to minimax."
- 10-30: skin lab results (Singularity tiers, Pika H3 Flex, official LTX templates) in a separate skin lab folder.
- 10-31: Fluffies Episode 07 *Forest Rave*, six cuts in one day, final v6 approved: "we are done with this episode".

## Week of 2026-11-02

- 11-01: full production snapshot before the skin-lab port; T8 node A/B passed (identical outputs).
- 11-03: the skin lab went into the app: Singularity, Pika and official LTX templates (**#12**). The Pika stall was
  traced to other programs using the GPU.
- 11-03 to 11-04: Pika Turbo LoRA lab test; 4 steps at shift 12 approved; **#14** Pika Turbo 4-step.
- 11-04: all 42 app flows replayed on a ComfyUI 0.44 lab: faster or equal, user: "They all look identical, that's very
  good." The app moved to ComfyUI 0.44 on PyTorch 2.11 (**#18**, merged 11-12). **#16** finished jobs stay visible.
- 11-04: FastH3 Omni lab: "Omni reference looks better than what we tested in the lab."
- 11-05: nested reference inputs found to be dropped by ComfyUI (**#22**); Ref2V Turbo LoRA patched 0 weights
  (**#26**). Omni engine (**#24**), Singularity sampler choice (**#23**), queue folder on phones (**#28**).
- 11-05: talk tests (Vex and Doc; a pirate and an inventor). Yoni's speed-ups
  lab: int8 attention + int8 VAE kept, block skipping rejected (softens motion). Attention timing study.
- 11-06: int8 attention as a per-job option (**#30**); performance test workflows published (**#32**).
- 11-07 and 11-08: upscale and interpolate finished or uploaded videos (**#38**); Load more and Vault fixes
  (**#34**, **#36**).

## Week of 2026-11-09

- 11-09: FlashVSR dropped; Visual Enhancer RTX VSR + FSR 3 (**#40**); smoothing up to 2560x1456 (**#42**).
  Character swap lab: Viggle Remake beats akatz on 10 GB.
- 11-10: chunked upscale and smoothing (**#45**), character swap Viggle + akatz (**#47**), model and node manifests
  (**#49**), RTX VSR + H3 detail pass (**#51**). RelayVSR and a ComfyUI 0.45 copy tested and removed.
- 11-11: RIFE 60/120 fps and upscale on H3 detail cards (**#53**), H3 edit LoRAs (**#55**), motion transfer
  (**#57**). Regenerate-2K and the LMS sharpen LoRA rejected. Both bridges died when the agent's session ended.
- 11-12: Openjutsu swap engine (**#59**). Klein sheet (verdict deferred) and H3 Timeline (not good enough) tests.
  *The Last Rune* LTX film: 49 jobs deleted at the user's request, restarted as v4, then paused.
- 11-15: Vault uploads of any size (**#62**).

## Week of 2026-11-16

- 11-16: TARA multi-character and Ref2V usage tests (the official structured prompt fixes duplicated people).
- 11-17: Ref2V quality A/B ("smudged"): photo-style references + skin wording win. SeedVR2 one pass fits 1080p on
  10 GB.
- 11-18: *Alien Delivery* one-take; first+last chains of Codex keyframes snap the camera. The "Missed Bus" quality bar.
  The user called the lab job cards "awful"; cards fixed to show what really ran.
- 11-19: *Alien Delivery* fix rounds (cuts 2 to 4); singularity cards name what ran (**#64**). HANDOFF action short:
  storyboard first, then Ref2V.
- 11-20: AI Brief dual-sampling flow; Singularity God at 1.5 MP preferred at half the time; int8 vs Sage on God
  (-17 % time). The app's long take path made 15 s in 33 min: "This one is very good".
- 11-22: Singularity long take through Context-Loop (**#66**), int8 for Singularity lip-sync (**#68**). H3 delivery
  tags studied (Velora ad).
- 11-23: Lilavie ad long takes; PRISM merge lab; lab moved to ComfyUI 0.45.6.
- 11-24: H3 detail on any video with warnings (**#70**), realism reference `a6331f7f` documented (**#74**), long-take
  parts on the card (**#75**), all jobs in the history (**#77**, **#79**). FaceFix, H3 Image, Sulphur tests; memory
  node spill retests.
- 11-25: long-take continuity choice (**#81**); long takes with 7 and 10 s parts, multi-shot and cut-back tests.
- 11-26: spill rules in the worker with a per-job no-limits switch (**#83**); 5/7/10 s parts, up to 9 parts (**#85**).

## Week of 2026-11-29

- 11-29: small reference pictures, layout picture, time estimate and RAM-aware batches (**#87**); long takes in every
  mode (**#89**); no int8, upscale or smoothing limits (**#90**). The lab was rebuilt on app main and the lab-only
  locked soundtrack was left in a backup patch without asking (found on 12-13).
- 11-30: per-part cuts, master frame, PRISM as a model (**#92**); cut-aware smoothing (**#94**); 15 s parts at 0.8 MP
  (**#96**). Upscaler A/B on Kage clips begins.
- 12-01: generative upscalers (LTX x2 + refine, HunyuanVideo SR, SparkVSR, LBH).
- 12-02: search by ID, file name, folder or words (**#100**); change what a person says, in their own voice
  (**#101**); longer single Singularity jobs (**#102**). The app bridge had been down since 11-30. Voice + model
  sounds lab test 4 worked.
- 12-03: voice tutorial production starts; APPROVED_LOOKS.md written; lab bridge set to "no limits" for lab tests.

## Week of 2026-12-06

- 12-06 to 12-09: voice tutorial film versions v3 to v9 (narrator, length, the TTS style line read aloud, 5 s lesson 2).
- 12-08: tutorials repo fixes for a viewer. 12-09: v9 "it looks ok".
- 12-11 and 12-12: voice tutorial
  (04) pushed to the public tutorials repo.

## Week of 2026-12-13

- 12-13: Kage no Yaiba production starts in earnest. The lost locked soundtrack is restored in the lab; from then on nothing is removed without asking.
- 12-14: CodecOPSD movie-edit test. Kage direction notes: direct it like a
  professional music video.
- 12-15: choreography tests (written per-beat moves beat dance videos and motion transfer). MUSIC_VIDEO_PLAYBOOK.md
  written so other agents can read the direction notes.
- 12-16: Kage finished at 1080 by mistake; the user had asked for 2K: "I said 2k ... u wasted all day".
- 12-17: Kage published on YouTube (1440p48). Docs (**#106**), locked soundtrack (**#109**), frame-count fix
  (**#110**), LTX x2 + refine upscaler (**#112**), first-word fix (**#104**) merged. The lab was merged with app main
  and old worktrees removed. C: drive cleaned from 18 GB to 120 GB free.
