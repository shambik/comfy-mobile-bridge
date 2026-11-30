"""Small reference pictures for Singularity (issue #86).

Lab 2026-11-25: small pictures fit more references on 10 GB and make every step faster. The one-job cut-back
with 4 small pictures (face crops of the sheets at 0.24-0.31 MP, a layout still and a master frame at 768x436,
ref size match) ran 88-90 s per step in 27 min with no spill; the same pictures at full size spilled. The
3 x 10 s and 4 x 7 s recipe takes used the same face crops and layout still.

Roles: "full" is sent as uploaded (as before), "face" is the marked face view of a sheet (or a portrait) at
about 0.3 MP, "layout" is one picture of the place, the seats and the light at about 0.33 MP. A crop applies
to any role; only face and layout are scaled down, and never up.
"""
from __future__ import annotations

import math
import uuid
from pathlib import Path

from PIL import Image, ImageOps

REFERENCE_ROLES = ("full", "face", "layout")
ROLE_AREA = {"face": 300_000, "layout": 335_000}  # px: 0.3 MP face crops, 768x436 layout still
# Issue #95: 15 s parts used a bigger location picture (944x536, ~0.5 MP) in the run that held the place.
LAYOUT_AREA_15S = 506_000
MIN_CROP_PX = 32


def crop_box(width: int, height: int, crop: list[float] | None) -> tuple[int, int, int, int]:
    """Pixel box for a normalized [x, y, w, h] crop (the whole picture without one)."""
    if not crop:
        return 0, 0, width, height
    x, y, w, h = crop
    left, top = round(x * width), round(y * height)
    right, bottom = min(width, round((x + w) * width)), min(height, round((y + h) * height))
    if right - left < MIN_CROP_PX or bottom - top < MIN_CROP_PX:
        raise ValueError(f"A marked area must be at least {MIN_CROP_PX} pixels on each side")
    return left, top, right, bottom


def scaled_size(width: int, height: int, area: int | None) -> tuple[int, int]:
    """Scale down to at most `area` pixels, keeping the aspect ratio and even sides; never up."""
    if not area or width * height <= area:
        return width, height
    factor = math.sqrt(area / (width * height))
    return max(2, int(width * factor) // 2 * 2), max(2, int(height * factor) // 2 * 2)


def prepare_reference(source: Path, role: str, crop: list[float] | None, destination: Path,
                      area: int | None = None) -> tuple[Path, tuple[int, int]]:
    """Write the picture the model gets for this role (at most `area` pixels when given); returns its path and size."""
    if role not in REFERENCE_ROLES:
        raise ValueError(f"Unknown reference role: {role}")
    with Image.open(source) as opened:
        image = ImageOps.exif_transpose(opened)
        image = image.convert("RGB")
    image = image.crop(crop_box(image.width, image.height, crop))
    size = scaled_size(image.width, image.height, area or ROLE_AREA.get(role))
    if size != image.size:
        image = image.resize(size, Image.Resampling.LANCZOS)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / f"ref_{role}_{uuid.uuid4().hex}.png"
    image.save(target, format="PNG")
    return target, image.size


def layout_sentence(number: int, closeup: bool = False) -> str:
    if closeup:
        # Issue #91: the first close-up test came out wide because the line locked the framing to the layout still.
        return (f"<Picture {number}> shows the place: the background, the setting and the light stay as in "
                f"<Picture {number}>, but this part has its own closer framing.")
    return (f"<Picture {number}> is the setting and blocking reference: the place and exactly where everyone is. "
            f"The setting, the light and everyone's places stay exactly as in <Picture {number}> for the whole video.")


def faces_only_sentence(face_numbers: list[int], layout_number: int) -> str:
    """Issue #95: the line of the 15 s run that held the place (lab r15x2_08mp_v2). Without it, part 2 of the first
    try cut away for 4.7 s to a reference portrait on its grey studio background."""
    pictures = " and ".join(f"<Picture {n}>" for n in face_numbers)
    if len(face_numbers) == 1:
        return (f"{pictures} is only for the face: that person is always in the place from <Picture {layout_number}>, "
                f"never against a plain or studio background.")
    return (f"{pictures} are only for their faces: they are always in the place from <Picture {layout_number}>, never "
            f"against a plain or studio background.")


def master_sentence(number: int) -> str:
    """Issue #91: the automatic master frame (the last frame of the latest wide part), as in the lab's fix 2c."""
    return (f"<Picture {number}> is the exact wide shot this moment cuts back to: the same framing, the same seats, the "
            f"same light and everyone exactly as in <Picture {number}>.")


def add_layout_sentence(prompt: str, number: int, closeup: bool = False) -> str:
    """Tell the prompt the layout picture holds the place, unless it already names that picture. With a
    structured H3 prompt the line closes its subject_definitions block, as in the lab prompts."""
    if f"<Picture {number}>" in prompt:
        return prompt
    return add_sentence(prompt, layout_sentence(number, closeup))


def add_sentence(prompt: str, sentence: str) -> str:
    """Put a line at the end of a structured prompt's subject_definitions block, or before a plain prompt."""
    marker = "subject_definitions:"
    start = prompt.find(marker)
    if start < 0:
        return f"{sentence}\n\n{prompt}" if prompt.strip() else sentence
    end = prompt.find("\n\n", start)
    if end < 0:
        return f"{prompt.rstrip()}\n{sentence}"
    return f"{prompt[:end]}\n{sentence}{prompt[end:]}"
