"""Edit a finished or uploaded video with the H3 edit LoRAs (issue #54), as a post job (engine "post", method "h3edit").

Graph (pixaroma Ep41 workflows 04/07/08/09, rebuilt and measured in the lab, D:/h3-omnilab/tests/h3_detail_pass): H3
Ref2VA int8 + Kijai's DMAD 4-step speed LoRA + one Alissonerdx edit LoRA (each 1.0), SigmaShift 12/3, comfy kitchen
attention; MiniMaxH3ReferenceToVideo with the prompt (and the photos), MiniMaxH3AddGuide with the source video and its
sound from frame 0; KSampler 4 steps euler simple CFG 1; the source's own sound on the result.

Only what the lab measured on the RTX 3080 10 GB (2026-11-11, project "Edit LoRAs test") is allowed:
- 480x864, 5 s (124 frames): all four tasks good, ~130 s, 9.5 GB.  10 s (243 frames): good, 286 s.
- 704x1280, 5 s: text edit, style and head swap good, ~5.5 min, up to 9.9 GB. Outfit from photos made NO change at 704
  (2 seeds) and only the cap at 576, so it stays at 480. 704 at 10 s failed in the sampler ("CUDA error: device not
  ready"), so 10 s stays at 480.
- Landscape sizes are the same sizes turned (864x480, 1280x704).

Motion transfer (issue #56, pixaroma workflow 06; lab 2026-11-11, project "Motion transfer test"): the moves of the
video (RT-DETR v4 person box -> SDPose whole-body stick figure -> the Comfy-Org H3 Fun ControlNet Union pose patch,
strength 1) drive a character from a sheet (Ref2VA <Picture 1>) in a new place; DMAD at 0.7, 8 steps. Tai chi and
dance clips with a pixaroma sheet and two app library characters followed the moves: 704x1280 388-397 s (peak
9.96 GB), 480x864 204-210 s (~9 GB). Only 5 s (124 frames) was run, so 10 s is refused.

Change what a person says (issue #99, lab 2026-12-02, D:/h3-omnilab/tests/swap_redub, approved by the user on two
scenes: a crying man in close-up 1632x928 and a woman in a two-shot 928x1632 where another man speaks first): the
person's whole face is redrawn so they say a new line in their own voice; everything else and the rest of the sound
stay. Face tracked (H3 Face Refine) and cut to a 1024 canvas, SAM 3.1 face mask, Singularity ref2va Pruned v1.3 int8 +
People + Turbo v4 with int8 attention and the T8 Dual-Clock sampler (beta, 12/3, 8 steps) cut to strength 0.7 or 0.9;
three tight crops of the person's face from the clip as <Picture 1-3> (one photo copied that frame's eyes, none
changed the person); the person's own voice (MelBandRoFormer vocals of the part being replaced) as <Audio 1>, the
audio stream starting from silence; tiled decode; stitched back. Sound: the original background for the whole clip
(MelBandRoFormer instruments) + the original voices until the new line starts + the new voice after (a fixed switch
cut a line that started early; the whole new voice track replaced another speaker's line). ~6-6.6 min per 5 s, peak
9.5-9.9 GB. Only 5 s and sources up to 1664x928 / 928x1664 were run.
"""
from __future__ import annotations

import re
from pathlib import Path

from .config import (AUDIO_VAE, FUSED_VIDEO_VAE, MODELS, REF2VA_MODEL, SINGULARITY_MODEL, SKIN_MODELS,
                     SKIN_PEOPLE_LORA, TEXT_ENCODER, TURBO_LORAS)

H3_EDIT = "h3edit"
EDIT_FPS = 24
EDIT_FRAMES = {5: 124, 10: 243}           # H3 takes 17n+5 frames: 5.2 s and 10.1 s at 24 fps
EDIT_MAX_PAD_FRAMES = 12                  # a source up to 0.5 s short is finished by holding its last frame
EDIT_SIZES = {"480": (480, 864), "704": (704, 1280)}   # portrait; a landscape source gets them turned
EDIT_DEFAULT_SIZE = "480"
EDIT_LORA_DIR = "h3_edit"
DMAD_LORA = "minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors"
EDIT_SEED_MOD = 2 ** 50
MAX_PROMPT = 1200
MAX_FACE = 400

# task -> LoRA, trigger, photos (min, max), sizes, lengths (seconds)
EDIT_TASKS = {
    "vfx": {"label": "Text edit", "lora": "minimax_h3_vfx_edit_v1.0_r128.safetensors", "trigger": "vfx_edit:",
            "photos": (0, 0), "sizes": ("480", "704"), "seconds": (5, 10)},
    "outfit": {"label": "Outfit from photos", "lora": "minimax_h3_vfx_edit_v1.0_r128.safetensors", "trigger": "vfx_edit:",
               "photos": (1, 2), "sizes": ("480",), "seconds": (5, 10)},
    "style": {"label": "Style", "lora": "minimax_h3_style_transfer_v1.0_r64.safetensors", "trigger": "style_transfer:",
              "photos": (0, 0), "sizes": ("480", "704"), "seconds": (5, 10)},
    "head": {"label": "Head swap", "lora": "minimax_h3_head_swap_v1.0_r32.safetensors", "trigger": "head_swap:",
             "photos": (1, 1), "sizes": ("480", "704"), "seconds": (5, 10)},
    "motion": {"label": "Motion transfer", "lora": None, "trigger": None,
               "photos": (1, 1), "sizes": ("480", "704"), "seconds": (5,)},
    "words": {"label": "Change what they say", "lora": None, "trigger": None,
              "photos": (0, 0), "sizes": ("source",), "seconds": (5,)},
}
WORDS_FRAMES = 124                        # 5.17 s, the only length the lab ran
WORDS_STRENGTHS = ("0.7", "0.9")          # both approved; 0.9 moves the lips more
WORDS_MAX_PIXELS = 1664 * 928             # the largest source the lab ran (928x1664 and 1632x928)
WORDS_LINE_START = (0.3, 4.0)             # seconds; the new line needs room after it in a 5.17 s clip
WORDS_VOICE_OVERLAP = 0.25                # seconds the new voice plays before the switch (issue #103)
WORDS_PEOPLE = {"man": "man", "woman": "woman", "person": "person"}
MAX_LINE, MAX_WHO = 240, 400
WORDS_CROP, WORDS_FACE_CROP = 1024, 512   # redraw canvas; the tight canvas the three face photos come from
WORDS_FACE_FRAMES = (6, 62, 118)          # three moments of the clip for the face photos
MELBAND_MODEL = "MelBandRoformer_fp16.safetensors"   # models/diffusion_models
SAM31_MODEL = "sam3.1_multiplex_fp16.safetensors"   # models/checkpoints
FACE_DETECTOR = "bbox\\face_yolov8m.pt"            # models/ultralytics
WORDS_NODE_CLASSES = {
    "VHS_LoadVideo", "UNETLoader", "LoraLoaderModelOnly", "MiniMaxH3TurboLoRA", "ModelAttentionBackend",
    "CLIPLoader", "VAELoader", "H3FaceTrackCrop", "ImageFromBatch", "ResizeImageMaskNode", "CheckpointLoaderSimple",
    "CLIPTextEncode", "SAM3_VideoTrack", "SAM3_TrackToMask", "MVEx_MaskCleanup", "MVEx_MaskToLatentSpace",
    "VAEEncode", "SetLatentNoiseMask", "AudioAdjustVolume", "VAEEncodeAudio", "SolidMask", "LTXVConcatAVLatent",
    "TrimAudioDuration", "MelBandRoFormerModelLoader", "MelBandRoFormerSampler", "MiniMaxH3ReferenceToVideo",
    "MiniMaxH3DualClockSamplerT8", "SplitSigmasDenoise", "DifferentialDiffusion", "BasicGuider", "RandomNoise",
    "SamplerCustomAdvanced", "VAEDecodeTiled", "VAEDecodeAudio", "H3FaceStitch", "AudioConcat", "AudioMerge",
    "CreateVideo", "SaveVideo",
}
WORDS_TEMPLATE = """subject_definitions:
<Subject 1> is the {person} from <Picture 1>, <Picture 2> and <Picture 3> (the same {person}), preserving {their} facial identity: {who}. {Their} voice is exactly the voice from <Audio 1>: the same timbre, pitch, texture and accent; keep {their} voice identical to <Audio 1>, only the words are new. {Their} identity and voice remain consistent throughout.

summary:
[reference generation] A five-second shot of <Subject 1> exactly as in the source video, saying a new line.

retention_analysis:
<Subject 1>: fully_preserved - facial identity, hair, expression style and clothing remain consistent.
<Picture 1>, <Picture 2>, <Picture 3>: fully_preserved - visual identity references of the same {person}; {their} eyes follow the source video, not the pictures.
<Audio 1>: fully_preserved - {their} exact voice timbre, pitch and accent; only the words are new.

detailed_description:
[Shot 1] From 00:00.000, <Subject 1> as in the source video, with the same framing, light, camera and expression. At {at} <Subject 1> says, in {their} own voice:
<d>[English] {line}</d>
Natural lip movement matched to the words. Natural skin with visible pores; true-to-life colour.

overall_soundscape:
The source video's own sound.

non_diegetic_music:
N/A"""
MOTION_CONTROLNET = "minimax_h3_fun_controlnet_union_pruned_int8_convrot.safetensors"   # models/model_patches
MOTION_SDPOSE = "sdpose_wholebody_fp16.safetensors"                                    # models/checkpoints
MOTION_RTDETR = "rt_detr_v4-x-hgnet_fp16.safetensors"                                   # models/diffusion_models
MOTION_DMAD_STRENGTH = 0.7
MOTION_STEPS = 8
MOTION_TEMPLATE = ("The {character}, the person shown in the character sheet <Picture 1>, {action} in {place}. "
                   "The character follows the moves exactly. The camera stays still at chest height, framing the "
                   "character from the knees up. Calm ambient music.")
MAX_MOTION_FIELD = 400
# Styles the LoRA's guide and the pixaroma tests name as working (drawn styles with lines; watercolor barely changes).
EDIT_STYLES = {
    "anime": "a 2D anime style with clean black line art, flat cel shading, soft gradients and vibrant colours",
    "comic": "a comic book illustration with bold black ink outlines, halftone shading and saturated flat colours",
    "manga": "a black and white manga drawing with crisp ink lines, screentone shading and no colour",
    "cel": "a cel-shaded cartoon with thick clean outlines, flat bright colours and simple hard-edged shadows",
}
NODE_CLASSES = {
    "LoadVideo", "GetVideoComponents", "VAELoader", "CLIPLoader", "UNETLoader", "LoraLoaderModelOnly",
    "MiniMaxH3SigmaShift", "ModelAttentionBackend", "MiniMaxH3ReferenceToVideo", "MiniMaxH3AddGuide",
    "ConditioningZeroOut", "KSampler", "VAEDecode", "CreateVideo", "SaveVideo",
}
NODE_CLASSES_WITH_PHOTOS = NODE_CLASSES | {"LoadImage"}
MOTION_NODE_CLASSES = {
    "LoadVideo", "GetVideoComponents", "VAELoader", "CLIPLoader", "UNETLoader", "LoraLoaderModelOnly",
    "MiniMaxH3SigmaShift", "ModelPatchLoader", "CheckpointLoaderSimple", "RTDETR_detect", "SDPoseKeypointExtractor",
    "SDPoseDrawKeypoints", "MiniMaxH3FunControlNetApply", "ModelAttentionBackend", "LoadImage",
    "MiniMaxH3ReferenceToVideo", "ConditioningZeroOut", "KSampler", "VAEDecode", "CreateVideo", "SaveVideo",
}

# The head swap LoRA's prompt template (Alissonerdx/Minimax-H3-ComfyUI docs/head-swap.md, as the lab ran it); the
# user's short description of the face photo goes in {face}.
HEAD_SWAP_TEMPLATE = """head_swap:

subject_definitions:

<Subject 1> is the reference head identity from <Picture 1>, including the complete head, facial identity, facial structure, head shape, hairstyle, hairline, skin appearance, proportions, and all distinctive visual features.

Facial details of <Subject 1>:
{face}

<Subject 2> is the original person in <Video 1>, whose body, neck, clothing, pose, physical proportions below the head, actions, motion, timing, and interaction with the environment must remain unchanged.

<Video 1> is the source video for the target video edit, providing the original body performance, motion, camera movement, framing, timing, lighting, environment, scene composition, and temporal structure.

summary:

[video editing + reference generation]

The target video is an edited version of <Video 1>. Replace only the entire head of <Subject 2> with the reference head identity defined by <Subject 1> from <Picture 1>. Preserve the source video's body, clothing, performance, motion, camera behavior, environment, lighting, timing, and composition.

retention_analysis:

<Subject 1> (appears throughout the target video): attribute_transfer - the complete head identity from <Picture 1>, including facial identity, facial structure, hairstyle, head shape, proportions, skin appearance, and distinctive features, is transferred consistently onto the body of <Subject 2>.

<Subject 2> (appears throughout the target video): partially_preserved - the original body, neck position, clothing, pose, motion, gestures, actions, and physical performance are preserved, while only the original head is replaced.

<Video 1> (entire target timeline): partially_preserved - the original video timing, body motion, camera movement, framing, lighting, background, environment, scene composition, and temporal structure are preserved; only the subject's head appearance is modified.

detailed_description:

Preserve <Video 1> as the complete temporal and compositional foundation of the target video. <Subject 2> retains the exact original body, clothing, pose, body proportions, movement, gestures, actions, speed, timing, and interaction with the environment.

Replace only the entire original head of <Subject 2> with <Subject 1>, the reference head identity from <Picture 1>. Preserve the complete recognizable identity of <Subject 1>, including facial structure, skull and head shape, hairstyle, hairline, skin appearance, facial proportions, eyes, eyebrows, nose, mouth, jawline, ears, and distinctive identifying features.

The transferred head follows the original head motion and performance of <Subject 2> throughout <Video 1>, including head rotation, tilt, pitch, yaw, natural translation, facial orientation, gaze direction, and perspective changes. Maintain anatomically correct head scale and a seamless connection between the transferred head and the original neck.

Preserve the lighting conditions of <Video 1> on the transferred head. The head naturally responds to changes in illumination, shadows, highlights, color temperature, exposure, depth of field, motion blur, occlusion, camera angle, and perspective while continuously maintaining the identity established by <Picture 1>.

Maintain strong temporal consistency across every frame. The identity, facial geometry, hairstyle, head size, skin appearance, and distinguishing features of <Subject 1> remain stable during motion and viewpoint changes. Prevent identity drift, facial morphing, hairstyle changes, head-size fluctuations, geometry instability, texture crawling, temporal flickering, frame-to-frame inconsistency, or sudden changes in facial appearance.

Do not alter the body, clothing, hands, pose, gestures, action, background, objects, environment, camera trajectory, framing, lens behavior, scene timing, or composition inherited from <Video 1>. The final result should appear as though <Subject 1>'s head naturally belonged to <Subject 2>'s body during the original recorded performance.

overall_soundscape:

Preserve the original audiovisual timing and visible action structure of <Video 1>. No visual modifications are made outside the head replacement.

non_diegetic_music:
N/A"""


def edit_lora_name(filename: str) -> str:
    """The name ComfyUI lists for a LoRA in models/loras/h3_edit (Windows separator, as the other LoRA subfolders)."""
    return f"{EDIT_LORA_DIR}\\{filename}"


def edit_size(size: str, source_width: int, source_height: int) -> tuple[int, int]:
    width, height = EDIT_SIZES[size]
    return (height, width) if source_width > source_height else (width, height)


def build_motion_prompt(character: str, action: str, place: str) -> str:
    """Pixaroma's motion transfer prompt with the three boxes filled (raises ValueError with the reason)."""
    values = {key: re.sub(r"\s+", " ", value or "").strip().rstrip(".")
              for key, value in (("character", character), ("action", action), ("place", place))}
    missing = [key for key, value in values.items() if not value]
    if missing:
        raise ValueError("Fill in " + ", ".join({"character": "the character", "action": "what they do",
                                                  "place": "the new place"}[key] for key in missing))
    if any(len(value) > MAX_MOTION_FIELD for value in values.values()):
        raise ValueError(f"Keep each box under {MAX_MOTION_FIELD} characters")
    return MOTION_TEMPLATE.format(**values)


def build_edit_prompt(task: str, prompt: str, style: str, face: str, photos: int) -> str:
    """The prompt the LoRA expects (raises ValueError with the reason)."""
    prompt = re.sub(r"\s+", " ", prompt or "").strip()
    face = re.sub(r"\s+", " ", face or "").strip()
    trigger = EDIT_TASKS[task]["trigger"]
    if task == "head":
        if not face:
            raise ValueError("Describe the face photo in a few words (for example: male, oval face, short blond hair, "
                             "trimmed beard)")
        if len(face) > MAX_FACE:
            raise ValueError(f"Keep the face description under {MAX_FACE} characters")
        return HEAD_SWAP_TEMPLATE.replace("{face}", face)
    if task == "style":
        if style == "custom":
            if not prompt:
                raise ValueError("Describe the style in one sentence")
            body = prompt
        elif style in EDIT_STYLES:
            body = f"Transform this video into {EDIT_STYLES[style]}."
        else:
            raise ValueError("Choose a style: " + ", ".join([*EDIT_STYLES, "custom"]))
    else:
        if not prompt:
            raise ValueError("Write the change in one sentence: change X into Y, while preserving Z")
        body = prompt
        if task == "outfit":
            used = {int(n) for n in re.findall(r"@([1-9])", body)}
            if used - set(range(1, photos + 1)):
                raise ValueError(f"The sentence names a photo that is not attached (attached: {photos})")
            if not used:
                raise ValueError("Name the photos in the sentence: @1 for the first photo, @2 for the second")
            body = re.sub(r"@([1-9])", r"<Picture \1>", body)
    if body.lower().startswith(trigger):
        body = body[len(trigger):].strip()
    if len(body) > MAX_PROMPT:
        raise ValueError(f"Keep the sentence under {MAX_PROMPT} characters")
    return f"{trigger} {body}"


def build_words_prompt(line: str, who: str, person: str, line_start: float) -> str:
    """The structured Ref2VA prompt of the lab recipe (raises ValueError with the reason)."""
    line = re.sub(r"\s+", " ", line or "").strip()
    who = re.sub(r"\s+", " ", who or "").strip().rstrip(".")
    if not line:
        raise ValueError("Write the new line they should say (in English)")
    if len(line) > MAX_LINE:
        raise ValueError(f"Keep the line under {MAX_LINE} characters: about 2-3 seconds of speech fits")
    if not who:
        raise ValueError("Describe the person in a few words (for example: a man in his thirties with dark hair and a "
                         "short beard, a black t-shirt)")
    if len(who) > MAX_WHO:
        raise ValueError(f"Keep the description under {MAX_WHO} characters")
    if person not in WORDS_PEOPLE:
        raise ValueError("Choose man, woman or person")
    their = {"man": "his", "woman": "her"}.get(person, "their")
    at = line_start + 0.2
    return WORDS_TEMPLATE.format(person=WORDS_PEOPLE[person], their=their, Their=their.capitalize(), who=who,
                                 line=line, at=f"00:{int(at):02d}.{int(round((at % 1) * 1000)) % 1000:03d}")


def plan_words(source: dict, line: str, line_start: float, who: str, person: str, strength: str,
               face_x: float | None, face_y: float | None) -> dict:
    """Change what a person says (issue #99): only what the lab ran is accepted."""
    if source["width"] * source["height"] > WORDS_MAX_PIXELS:
        raise ValueError(f"The clip is {source['width']}x{source['height']}; this was tested on clips up to 1632x928 "
                         "(or 928x1664 upright). Use a 1.5 MP clip from the app")
    if not source["audio"]:
        raise ValueError("The clip has no sound: the new line is spoken in the person's own voice from the clip")
    available = int(source["duration"] * EDIT_FPS + 1e-6)
    if available < WORDS_FRAMES - EDIT_MAX_PAD_FRAMES:
        raise ValueError(f"The clip is {source['duration']:.1f} s; it needs about 5 s (at least "
                         f"{(WORDS_FRAMES - EDIT_MAX_PAD_FRAMES) / EDIT_FPS:.1f} s)")
    try:
        line_start = round(float(line_start), 2)
    except (TypeError, ValueError):
        raise ValueError("Set when the new line starts, in seconds") from None
    low, high = WORDS_LINE_START
    if not low <= line_start <= high:
        raise ValueError(f"The new line can start between {low:g} and {high:g} s (the clip is 5.2 s)")
    if strength not in WORDS_STRENGTHS:
        raise ValueError("Choose strength 0.7 or 0.9")
    point = None
    if face_x is not None and face_y is not None:
        if not (0 <= face_x <= 1 and 0 <= face_y <= 1):
            raise ValueError("The face point is outside the frame")
        point = [round(float(face_x), 4), round(float(face_y), 4)]
    prompt = build_words_prompt(line, who, person, line_start)
    clean_line = re.sub(r"\s+", " ", line).strip()[:MAX_LINE]
    return {"operation": "edit", "method": H3_EDIT, "task": "words", "task_label": EDIT_TASKS["words"]["label"],
            "size": "source", "style": None, "user_prompt": clean_line, "face": None, "motion": None, "prompt": prompt,
            "words": {"line": clean_line, "who": who.strip()[:MAX_WHO], "person": person, "line_start": line_start,
                      "strength": strength, "face_point": point},
            "source_width": source["width"], "source_height": source["height"], "source_fps": source["fps"],
            "source_frames": source["frames"], "source_duration": round(source["duration"], 3),
            "audio": True, "width": source["width"], "height": source["height"], "fps": EDIT_FPS,
            "frames": WORDS_FRAMES, "seconds": 5, "output_duration": round(WORDS_FRAMES / EDIT_FPS, 3),
            "pad_frames": max(0, WORDS_FRAMES - available), "long_side": max(source["width"], source["height"]),
            "crop_percent": 0.0, "photos": []}


def plan_edit(source: dict, task: str, size: str | None, seconds: int | None, prompt: str, style: str, face: str,
              photos: int, character: str = "", action: str = "", place: str = "", line: str = "",
              line_start: float = 0.0, who: str = "", person: str = "", strength: str = "",
              face_x: float | None = None, face_y: float | None = None) -> dict:
    """Check the request and the source probe against the tested limits; return the stored post options."""
    if task not in EDIT_TASKS:
        raise ValueError("Choose an edit: " + ", ".join(EDIT_TASKS))
    if task == "words":
        if photos:
            raise ValueError("Change what they say takes no photos: the face photos come from the clip")
        return plan_words(source, line, line_start, who, person, strength, face_x, face_y)
    spec = EDIT_TASKS[task]
    size = size or EDIT_DEFAULT_SIZE
    seconds = int(seconds or 5)
    if size not in EDIT_SIZES:
        raise ValueError("Choose a size: 480 or 704")
    if size not in spec["sizes"]:
        raise ValueError(f"{spec['label']} was tested at 480x864 only: at 576 and 704 the photo clothes did not appear")
    if seconds not in EDIT_FRAMES or seconds not in spec["seconds"]:
        if task == "motion":
            raise ValueError("Motion transfer was tested on 5 second clips only")
        raise ValueError("Choose 5 or 10 seconds")
    if seconds == 10 and size != "480":
        raise ValueError("10 seconds runs at 480x864 only: at 704x1280 it ran out of graphics memory on this card")
    low, high = spec["photos"]
    if not low <= photos <= high:
        raise ValueError(f"{spec['label']} takes {low if low == high else f'{low}-{high}'} photo(s); {photos} attached")
    frames = EDIT_FRAMES[seconds]
    available = int(source["duration"] * EDIT_FPS + 1e-6)
    if available < frames - EDIT_MAX_PAD_FRAMES:
        need = (frames - EDIT_MAX_PAD_FRAMES) / EDIT_FPS
        raise ValueError(f"The clip is {source['duration']:.1f} s; {seconds} s needs at least {need:.1f} s")
    width, height = edit_size(size, source["width"], source["height"])
    if task == "motion":
        final = build_motion_prompt(character, action, place)
    else:
        final = build_edit_prompt(task, prompt, style, face, photos)
    return {"operation": "edit", "method": H3_EDIT, "task": task, "task_label": spec["label"], "size": size,
            "style": style if task == "style" else None, "user_prompt": (prompt or "").strip()[:MAX_PROMPT],
            "face": (face or "").strip()[:MAX_FACE] if task == "head" else None, "prompt": final,
            "motion": {"character": character.strip(), "action": action.strip(), "place": place.strip()}
            if task == "motion" else None,
            "source_width": source["width"], "source_height": source["height"], "source_fps": source["fps"],
            "source_frames": source["frames"], "source_duration": round(source["duration"], 3),
            "audio": bool(source["audio"]), "width": width, "height": height, "fps": EDIT_FPS, "frames": frames,
            "seconds": seconds, "output_duration": round(frames / EDIT_FPS, 3), "pad_frames": max(0, frames - available), "long_side": max(width, height),
            "crop_percent": _crop_percent(source["width"], source["height"], width, height), "photos": []}


def _crop_percent(width: int, height: int, target_width: int, target_height: int) -> float:
    ratio = (width / height) / (target_width / target_height)
    return round((1 - min(ratio, 1 / ratio)) * 100, 1)


def edit_input_command(options: dict, source: Path, out: Path) -> list[str]:
    """Scale and centre-crop the source to the edit size at 24 fps, first `frames` frames (the last one held when the
    clip is a little short), with its sound cut to the same length (silence when it has none). Change what they say
    keeps the source size (the face is cut out and redrawn on its own canvas)."""
    width, height, frames = options["width"], options["height"], options["frames"]
    seconds = f"{frames / EDIT_FPS:.6f}"
    size = (f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,crop={width}:{height},"
            if options.get("task") != "words" else "")
    video = f"fps={EDIT_FPS},{size}setsar=1,tpad=stop_mode=clone:stop={EDIT_MAX_PAD_FRAMES + 12}"
    command = ["ffmpeg", "-v", "error", "-y", "-i", str(source)]
    if options.get("audio"):
        command += ["-filter_complex", f"[0:v]{video}[v];[0:a]apad[a]", "-map", "[v]", "-map", "[a]"]
    else:
        command += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
                    "-filter_complex", f"[0:v]{video}[v]", "-map", "[v]", "-map", "1:a"]
    return [*command, "-frames:v", str(frames), "-t", seconds, "-c:v", "libx264", "-crf", "10", "-preset", "medium",
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", str(out)]


def motion_workflow(options: dict, video_name: str, prefix: str, seed: int) -> dict:
    """Pixaroma workflow 06 as the lab ran it: pose stick figure from the moves clip -> Fun ControlNet pose patch on
    Ref2VA + DMAD 0.7 -> the character sheet as <Picture 1> -> 8 steps; the moves clip's sound on the result."""
    g = {"1": {"class_type": "LoadVideo", "inputs": {"file": video_name}},
         "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
         "4": {"class_type": "VAELoader", "inputs": {"vae_name": FUSED_VIDEO_VAE}},
         "5": {"class_type": "VAELoader", "inputs": {"vae_name": AUDIO_VAE}},
         "10": {"class_type": "CLIPLoader", "inputs": {"clip_name": TEXT_ENCODER, "type": "minimax", "device": "default"}},
         "20": {"class_type": "UNETLoader", "inputs": {"unet_name": REF2VA_MODEL, "weight_dtype": "default"}},
         "21": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["20", 0], "lora_name": edit_lora_name(DMAD_LORA),
                                                                "strength_model": MOTION_DMAD_STRENGTH}},
         "23": {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["21", 0], "shift_video": 12.0, "shift_audio": 3.0}},
         "60": {"class_type": "ModelPatchLoader", "inputs": {"name": MOTION_CONTROLNET}},
         "61": {"class_type": "UNETLoader", "inputs": {"unet_name": MOTION_RTDETR, "weight_dtype": "default"}},
         "62": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": MOTION_SDPOSE}},
         "63": {"class_type": "RTDETR_detect", "inputs": {"model": ["61", 0], "image": ["2", 0], "threshold": 0.5,
                                                          "class_name": "person", "max_detections": 2}},
         "64": {"class_type": "SDPoseKeypointExtractor", "inputs": {"model": ["62", 0], "vae": ["62", 2], "image": ["2", 0],
                                                                    "batch_size": 16, "bboxes": ["63", 0]}},
         "65": {"class_type": "SDPoseDrawKeypoints", "inputs": {"keypoints": ["64", 0], "draw_body": True,
                                                                "draw_hands": True, "draw_face": True, "draw_feet": True,
                                                                "stick_width": 4, "face_point_size": 2,
                                                                "score_threshold": 0.5, "draw_head": True}},
         "66": {"class_type": "MiniMaxH3FunControlNetApply", "inputs": {"model": ["23", 0], "model_patch": ["60", 0],
                                                                        "vae": ["4", 0], "strength": 1.0,
                                                                        "start_percent": 0.0, "end_percent": 1.0,
                                                                        "control_video": ["65", 0]}},
         "24": {"class_type": "ModelAttentionBackend", "inputs": {"model": ["66", 0], "attention": "comfy kitchen attention"}},
         "50": {"class_type": "LoadImage", "inputs": {"image": options["photos"][0]}},
         "13": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": {
             "clip": ["10", 0], "vae": ["4", 0], "audio_vae": ["5", 0], "prompt": options["prompt"],
             "width": options["width"], "height": options["height"], "length": options["frames"],
             "ref_image_size": "match", "ref_images.ref_image_0": ["50", 0]}},
         "15": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["13", 0]}},
         "30": {"class_type": "KSampler", "inputs": {"model": ["24", 0], "seed": int(seed) % EDIT_SEED_MOD,
                                                     "steps": MOTION_STEPS, "cfg": 1.0, "sampler_name": "euler",
                                                     "scheduler": "simple", "positive": ["13", 0], "negative": ["15", 0],
                                                     "latent_image": ["13", 1], "denoise": 1.0}},
         "41": {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["4", 0]}},
         "43": {"class_type": "CreateVideo", "inputs": {"images": ["41", 0], "fps": float(EDIT_FPS)}},
         "44": {"class_type": "SaveVideo", "inputs": {"filename_prefix": prefix, "video": ["43", 0], "format": "mp4",
                                                      "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                      "format.codec.encoding.crf": 12.0}}}
    # saved without sound; the bridge copies the source's sound back (issue #119, post_process.source_sound_commands)
    return g


def words_workflow(options: dict, video_name: str, prefix: str, seed: int) -> dict:
    """Change what a person says: the lab graph (run_vex_multi.py / run_newwords_keeper_multi.py) for the app."""
    words = options["words"]
    start, total = float(words["line_start"]), WORDS_FRAMES / EDIT_FPS
    rest = round(total - start, 4)
    early = round(start - WORDS_VOICE_OVERLAP, 4)   # where the new voice comes in (line starts are >= 0.3 s)
    point = words.get("face_point")
    track = {"detector": FACE_DETECTOR, "confidence": 0.35, "canvas_mode": "manual", "smooth_window": 21,
             "size_smooth_window": 51, "smooth_method": "gaussian", "size_mode": "per_frame", "identity_track": True,
             "identity_threshold": 0.28, "fallback_detector": "none", "fallback_head_frac": 0.5, "select_index": 0,
             "identity_model": "insightface", "cut_detection": "none", "cut_threshold": 3.0, "absent_shots": "off",
             "select": "closest_to_xy" if point else "largest_face",
             "X": round(point[0] * options["width"]) if point else 0,
             "Y": round(point[1] * options["height"]) if point else 0, "frame_index": 0}
    face_text = WORDS_PEOPLE[words["person"]] + "'s face"
    g = {
        "260": {"class_type": "VHS_LoadVideo", "inputs": {
            "video": video_name, "force_rate": 0, "custom_width": 0, "custom_height": 0, "frame_load_cap": 0,
            "skip_first_frames": 0, "select_every_nth": 1, "format": "AnimateDiff"}},
        "30": {"class_type": "UNETLoader", "inputs": {"unet_name": SINGULARITY_MODEL, "weight_dtype": "default"}},
        "31": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["30", 0], "lora_name": SKIN_PEOPLE_LORA,
                                                               "strength_model": 1.0}},
        "32": {"class_type": "MiniMaxH3TurboLoRA", "inputs": {"model": ["31", 0], "lora_name": TURBO_LORAS["v4"],
                                                              "strength": 1.0, "low_vram": True}},
        "AT": {"class_type": "ModelAttentionBackend", "inputs": {"model": ["32", 0],
                                                                 "attention": "comfy kitchen attention"}},
        "15": {"class_type": "CLIPLoader", "inputs": {"clip_name": TEXT_ENCODER, "type": "minimax", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": FUSED_VIDEO_VAE}},
        "4": {"class_type": "VAELoader", "inputs": {"vae_name": AUDIO_VAE}},
        # the redraw canvas, and a tight canvas the three face photos come from (same person, same selection)
        "163": {"class_type": "H3FaceTrackCrop", "inputs": {"images": ["260", 0], "crop_factor": 2.5,
                                                            "canvas_width": WORDS_CROP, "canvas_height": WORDS_CROP,
                                                            **track}},
        "FT": {"class_type": "H3FaceTrackCrop", "inputs": {"images": ["260", 0], "crop_factor": 1.5,
                                                           "canvas_width": WORDS_FACE_CROP,
                                                           "canvas_height": WORDS_FACE_CROP, **track}},
        "233": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": SAM31_MODEL}},
        "234": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["233", 1], "text": face_text}},
        "235": {"class_type": "SAM3_VideoTrack", "inputs": {"images": ["163", 0], "model": ["233", 0],
                                                            "conditioning": ["234", 0], "detection_threshold": 0.5,
                                                            "max_objects": 1, "detect_interval": 1}},
        "236": {"class_type": "SAM3_TrackToMask", "inputs": {"track_data": ["235", 0], "object_indices": "0"}},
        "240": {"class_type": "MVEx_MaskCleanup", "inputs": {"masks": ["236", 0], "threshold": 0.3,
                                                             "method": "shrink_grow", "method.shrink": 12,
                                                             "method.min_frames": 4, "edge_grow": 16}},
        "241": {"class_type": "MVEx_MaskToLatentSpace", "inputs": {"masks": ["240", 0], "vae": ["3", 0],
                                                                   "compression": "auto", "spatial_method": "max",
                                                                   "temporal_method": "max", "grow_spatial": 36,
                                                                   "grow_temporal": 1, "grow_temp_mode": "both"}},
        "244": {"class_type": "VAEEncode", "inputs": {"pixels": ["163", 0], "vae": ["3", 0]}},
        "242": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["244", 0], "mask": ["241", 0]}},
        # the audio stream starts from silence (the clip's sound turned down 100 dB) and is free
        "RS": {"class_type": "AudioAdjustVolume", "inputs": {"audio": ["260", 2], "volume": -100}},
        "250": {"class_type": "VAEEncodeAudio", "inputs": {"audio": ["RS", 0], "vae": ["4", 0]}},
        "251": {"class_type": "SolidMask", "inputs": {"value": 1.0, "width": 32, "height": 32}},
        "252": {"class_type": "SetLatentNoiseMask", "inputs": {"samples": ["250", 0], "mask": ["251", 0]}},
        "247": {"class_type": "LTXVConcatAVLatent", "inputs": {"video_latent": ["242", 0], "audio_latent": ["252", 0]}},
        # the person's own voice: vocals of the part being replaced
        "VM": {"class_type": "MelBandRoFormerModelLoader", "inputs": {"model_name": MELBAND_MODEL}},
        "VT": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["260", 2], "start_index": start,
                                                             "duration": rest}},
        "VS": {"class_type": "MelBandRoFormerSampler", "inputs": {"model": ["VM", 0], "audio": ["VT", 0]}},
    }
    rtv = {"clip": ["15", 0], "vae": ["3", 0], "audio_vae": ["4", 0], "prompt": options["prompt"],
           "width": ["163", 4], "height": ["163", 5], "length": ["163", 6], "ref_image_size": "match",
           "ref_audios.ref_audio_0": ["VS", 0]}
    for index, frame in enumerate(WORDS_FACE_FRAMES):
        g[f"P{index}a"] = {"class_type": "ImageFromBatch", "inputs": {"image": ["FT", 0], "batch_index": frame,
                                                                      "length": 1}}
        g[f"P{index}c"] = {"class_type": "ResizeImageMaskNode", "inputs": {
            "input": [f"P{index}a", 0], "resize_type": "scale to multiple", "resize_type.multiple": 32,
            "scale_method": "area"}}
        rtv[f"ref_images.ref_image_{index}"] = [f"P{index}c", 0]   # flat keys: ComfyUI drops nested ref inputs
    g.update({
        "164": {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": rtv},
        "DC": {"class_type": "MiniMaxH3DualClockSamplerT8", "inputs": {
            "model": ["AT", 0], "av_latent": ["247", 0], "steps": 8, "shift_video": 12.0, "shift_audio": 3.0,
            "sampler_name": "dual_clock_euler", "scheduler": "beta"}},
        "SD": {"class_type": "SplitSigmasDenoise", "inputs": {"sigmas": ["DC", 2], "denoise": float(words["strength"])}},
        "254": {"class_type": "DifferentialDiffusion", "inputs": {"model": ["DC", 0], "strength": 1.0}},
        "171": {"class_type": "BasicGuider", "inputs": {"model": ["254", 0], "conditioning": ["164", 0]}},
        "165": {"class_type": "RandomNoise", "inputs": {"noise_seed": int(seed) % EDIT_SEED_MOD}},
        "174": {"class_type": "SamplerCustomAdvanced", "inputs": {"noise": ["165", 0], "guider": ["171", 0],
                                                                  "sampler": ["DC", 1], "sigmas": ["SD", 1],
                                                                  "latent_image": ["247", 0]}},
        "183": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["174", 0], "vae": ["3", 0], "tile_size": 512,
                                                           "overlap": 64, "temporal_size": 64, "temporal_overlap": 16}},
        "DA": {"class_type": "VAEDecodeAudio", "inputs": {"samples": ["174", 0], "vae": ["4", 0]}},
        "191": {"class_type": "H3FaceStitch", "inputs": {
            "base_images": ["260", 0], "refined_crops": ["183", 0], "transform": ["163", 1], "masks": ["236", 0],
            "paste_region": "face_only", "mask_dilation": 24, "feather": 24, "colour_match": 1.0, "blend": 1.0,
            "undetected_frames": "fade_out", "feather_scales_with_crop": False}},
        # sound: the original background throughout + the original voices until the new line + the new voice, which
        # already plays WORDS_VOICE_OVERLAP before the switch: H3 sometimes starts the first word a little early and a
        # hard cut at the switch lost it (issue #103); both voices are near silent there in a quiet moment
        "so": {"class_type": "MelBandRoFormerSampler", "inputs": {"model": ["VM", 0], "audio": ["260", 2]}},
        "sn": {"class_type": "MelBandRoFormerSampler", "inputs": {"model": ["VM", 0], "audio": ["DA", 0]}},
        "v0": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["so", 0], "start_index": 0.0, "duration": start}},
        "om": {"class_type": "AudioAdjustVolume", "inputs": {"audio": ["so", 0], "volume": -100}},
        "o1": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["om", 0], "start_index": start, "duration": rest}},
        "vo": {"class_type": "AudioConcat", "inputs": {"audio1": ["v0", 0], "audio2": ["o1", 0], "direction": "after"}},
        "nm": {"class_type": "AudioAdjustVolume", "inputs": {"audio": ["sn", 0], "volume": -100}},
        "n0": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["nm", 0], "start_index": 0.0, "duration": early}},
        "v1": {"class_type": "TrimAudioDuration", "inputs": {"audio": ["sn", 0], "start_index": early,
                                                             "duration": round(total - early, 4)}},
        "vn": {"class_type": "AudioConcat", "inputs": {"audio1": ["n0", 0], "audio2": ["v1", 0], "direction": "after"}},
        "vc": {"class_type": "AudioMerge", "inputs": {"audio1": ["vo", 0], "audio2": ["vn", 0], "merge_method": "add"}},
        "mx": {"class_type": "AudioMerge", "inputs": {"audio1": ["so", 1], "audio2": ["vc", 0], "merge_method": "add"}},
        "193": {"class_type": "CreateVideo", "inputs": {"images": ["191", 0], "audio": ["mx", 0],
                                                        "fps": float(EDIT_FPS)}},
        "194": {"class_type": "SaveVideo", "inputs": {"video": ["193", 0], "filename_prefix": prefix, "format": "mp4",
                                                      "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                      "format.codec.encoding.crf": 12.0}},
    })
    return g


def edit_workflow(options: dict, video_name: str, prefix: str, seed: int) -> dict:
    if options["task"] == "motion":
        return motion_workflow(options, video_name, prefix, seed)
    if options["task"] == "words":
        return words_workflow(options, video_name, prefix, seed)
    task = EDIT_TASKS[options["task"]]
    g = {"1": {"class_type": "LoadVideo", "inputs": {"file": video_name}},
         "2": {"class_type": "GetVideoComponents", "inputs": {"video": ["1", 0]}},
         "4": {"class_type": "VAELoader", "inputs": {"vae_name": FUSED_VIDEO_VAE}},
         "5": {"class_type": "VAELoader", "inputs": {"vae_name": AUDIO_VAE}},
         "10": {"class_type": "CLIPLoader", "inputs": {"clip_name": TEXT_ENCODER, "type": "minimax", "device": "default"}},
         "20": {"class_type": "UNETLoader", "inputs": {"unet_name": REF2VA_MODEL, "weight_dtype": "default"}},
         "21": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["20", 0], "lora_name": edit_lora_name(DMAD_LORA),
                                                                "strength_model": 1.0}},
         "22": {"class_type": "LoraLoaderModelOnly", "inputs": {"model": ["21", 0],
                                                                "lora_name": edit_lora_name(task["lora"]),
                                                                "strength_model": 1.0}},
         "23": {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["22", 0], "shift_video": 12.0, "shift_audio": 3.0}},
         "24": {"class_type": "ModelAttentionBackend", "inputs": {"model": ["23", 0], "attention": "comfy kitchen attention"}}}
    rtv = {"clip": ["10", 0], "vae": ["4", 0], "audio_vae": ["5", 0], "prompt": options["prompt"],
           "width": options["width"], "height": options["height"], "length": options["frames"], "ref_image_size": "match"}
    for index, photo in enumerate(options.get("photos") or []):
        g[str(50 + index)] = {"class_type": "LoadImage", "inputs": {"image": photo}}
        rtv[f"ref_images.ref_image_{index}"] = [str(50 + index), 0]   # flat key: ComfyUI drops nested ref inputs
    g["13"] = {"class_type": "MiniMaxH3ReferenceToVideo", "inputs": rtv}
    g["14"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["13", 0], "latent": ["13", 1], "frame_idx": 0,
                                                             "vae": ["4", 0], "audio_vae": ["5", 0], "image": ["2", 0],
                                                             "audio": ["2", 1]}}
    g["15"] = {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["14", 0]}}
    g["30"] = {"class_type": "KSampler", "inputs": {"model": ["24", 0], "seed": int(seed) % EDIT_SEED_MOD, "steps": 4,
                                                    "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                                                    "positive": ["14", 0], "negative": ["15", 0],
                                                    "latent_image": ["13", 1], "denoise": 1.0}}
    g["41"] = {"class_type": "VAEDecode", "inputs": {"samples": ["30", 0], "vae": ["4", 0]}}
    # saved without sound; the bridge copies the source's sound back (issue #119, post_process.source_sound_commands)
    g["43"] = {"class_type": "CreateVideo", "inputs": {"images": ["41", 0], "fps": float(EDIT_FPS)}}
    g["44"] = {"class_type": "SaveVideo", "inputs": {"video": ["43", 0], "filename_prefix": prefix, "format": "mp4",
                                                     "format.codec": "h264", "format.codec.encoding": "re-encode",
                                                     "format.codec.encoding.crf": 12.0}}
    return g


def edit_node_classes(options: dict) -> set[str]:
    if options["task"] == "motion":
        return MOTION_NODE_CLASSES
    if options["task"] == "words":
        return WORDS_NODE_CLASSES
    return NODE_CLASSES_WITH_PHOTOS if options.get("photos") else NODE_CLASSES


def edit_required_files(options: dict) -> list[Path]:
    loras = MODELS / "loras" / EDIT_LORA_DIR
    if options["task"] == "words":
        return [SKIN_MODELS / "diffusion_models" / SINGULARITY_MODEL, SKIN_MODELS / "loras" / SKIN_PEOPLE_LORA,
                MODELS / "loras" / TURBO_LORAS["v4"], MODELS / "text_encoders" / TEXT_ENCODER,
                MODELS / "vae" / FUSED_VIDEO_VAE, MODELS / "vae" / AUDIO_VAE, MODELS / "checkpoints" / SAM31_MODEL,
                MODELS / "diffusion_models" / MELBAND_MODEL, MODELS / "ultralytics" / "bbox" / "face_yolov8m.pt"]
    if options["task"] == "motion":
        return [MODELS / "diffusion_models" / REF2VA_MODEL, loras / DMAD_LORA,
                MODELS / "model_patches" / MOTION_CONTROLNET, MODELS / "checkpoints" / MOTION_SDPOSE,
                MODELS / "diffusion_models" / MOTION_RTDETR, MODELS / "text_encoders" / TEXT_ENCODER,
                MODELS / "vae" / FUSED_VIDEO_VAE, MODELS / "vae" / AUDIO_VAE]
    return [MODELS / "diffusion_models" / REF2VA_MODEL, loras / DMAD_LORA, loras / EDIT_TASKS[options["task"]]["lora"],
            MODELS / "text_encoders" / TEXT_ENCODER, MODELS / "vae" / FUSED_VIDEO_VAE, MODELS / "vae" / AUDIO_VAE]


def edit_title(options: dict, source_prompt: str) -> str:
    motion = options.get("motion") or {}
    if options.get("task") == "words":
        words = options["words"]
        return (f"Change what they say · strength {words['strength']} · {options['width']}x{options['height']} · 5 s"
                f" · \"{words['line'][:140]}\"")
    what = (f"{motion['action']} in {motion['place']}" if motion else
            options.get("user_prompt") or options.get("face") or EDIT_STYLES.get(options.get("style") or "", ""))
    head = f"H3 edit · {options['task_label']} · {options['width']}x{options['height']} · {options['seconds']} s"
    return f"{head} · {(what or source_prompt).strip()[:160]}"
