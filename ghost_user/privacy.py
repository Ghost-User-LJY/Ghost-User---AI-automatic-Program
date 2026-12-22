"""Redact recognizable personal data before screens and logs are retained."""
import io
import re
import struct
import zlib
import math
import json
import shutil
import subprocess
import sys
from pathlib import Path


PATTERNS = (
    re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"),
    re.compile(r"(?<!\d)(?:\+82[- ]?)?01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)"),
    re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"),
    re.compile(r"(?i)(?:api[_ -]?key|password|passwd|authorization|access[_ -]?token|otp|인증번호|비밀번호)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"(?i)(?:이름|성명|주소|배송지|계좌번호|주민등록번호|인증코드|verification code|full name|address|account number)\s*[:=]\s*[^\n]+"),
    re.compile(r"(?i)\b(?:bearer)\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"(?<!\d)\d{2,3}[- .]\d{3,4}[- .]\d{4}(?!\d)"),
    re.compile(r"\b(?:AIza[\w-]{20,}|AQ\.[\w.-]{20,})\b"),
)


def redact_text(value):
    for pattern in PATTERNS:
        value = pattern.sub("[가림]", value)
    return value


PRIVATE_FIELD = re.compile(
    r"password|passwd|otp|verification.?code|auth.?code|email|phone|"
    r"address|full.?name|nickname|account.?number|card.?number|"
    r"비밀번호|인증번호|인증코드|이메일|전화번호|휴대전화|주소|배송지|닉네임|성명|계좌번호",
    re.IGNORECASE,
)


def text_regions(png, width, height):
    """Use local OCR for text absent from accessibility nodes; fail closed."""
    if sys.platform != "darwin":
        return None
    root = Path(__file__).resolve().parent.parent
    if getattr(sys, "frozen", False):
        command = [str(root / "privacy-ocr")]
    else:
        swift = shutil.which("swift")
        if not swift:
            return None
        command = [swift, str(root / "packaging/macos/privacy_ocr.swift")]
    try:
        result = subprocess.run(command, input=png, capture_output=True, timeout=30, check=True)
        observations = json.loads(result.stdout)
        return [(item["text"], (math.floor(item["x"] * width), math.floor(item["y"] * height),
                               math.ceil((item["x"] + item["width"]) * width),
                               math.ceil((item["y"] + item["height"]) * height)))
                for item in observations]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        return None


def normalized_regions(value):
    """Validate bounded 0–1000 rectangles before any capture."""
    if not isinstance(value, (list, tuple)) or len(value) > 32:
        raise ValueError("가리기 영역은 최대 32개입니다.")
    result = []
    for rectangle in value:
        if (not isinstance(rectangle, (list, tuple)) or len(rectangle) != 4
                or any(type(point) is not int or not 0 <= point <= 1000 for point in rectangle)
                or rectangle[0] >= rectangle[2] or rectangle[1] >= rectangle[3]):
            raise ValueError("가리기 영역 좌표가 올바르지 않습니다.")
        result.append(tuple(rectangle))
    return tuple(result)


def pixel_regions(regions, width, height):
    return [(math.floor(left * width / 1000), math.floor(top * height / 1000),
             math.ceil(right * width / 1000), math.ceil(bottom * height / 1000))
            for left, top, right, bottom in regions]


def overlaps_region(bounds, regions):
    if not regions:
        return False
    if bounds is None:
        return True
    left, top, right, bottom = bounds
    return any(left < r + 2 and right > l - 2 and top < b + 2 and bottom > t - 2 for l, t, r, b in regions)


def blank_png(width, height):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    pixels = (b"\x00" + b"\x35\x38\x3e" * width) * height
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


def mask_image(png, width, height, regions):
    if not regions:
        return png
    if None in regions:
        return blank_png(width, height)
    try:
        from PIL import Image, ImageDraw

        image = Image.open(io.BytesIO(png)).convert("RGB")
        draw = ImageDraw.Draw(image)
        for left, top, right, bottom in regions:
            draw.rectangle((max(0, left-2), max(0, top-2), min(width-1, right+2),
                            min(height-1, bottom+2)), fill="#35383e")
        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()
    except (ImportError, OSError, ValueError):
        return blank_png(width, height)
