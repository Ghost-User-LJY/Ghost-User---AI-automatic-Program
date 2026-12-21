"""Redact recognizable personal data before screens and logs are retained."""
import io
import re
import struct
import zlib


PATTERNS = (
    re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}"),
    re.compile(r"(?<!\d)(?:\+82[- ]?)?01[016789][- ]?\d{3,4}[- ]?\d{4}(?!\d)"),
    re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)"),
    re.compile(r"(?i)(?:api[_ -]?key|password|passwd|authorization|access[_ -]?token|otp|인증번호|비밀번호)\s*[:=]\s*[^\s,;]+"),
    re.compile(r"\b(?:AIza[\w-]{20,}|AQ\.[\w.-]{20,})\b"),
)


def redact_text(value):
    for pattern in PATTERNS:
        value = pattern.sub("[가림]", value)
    return value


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
