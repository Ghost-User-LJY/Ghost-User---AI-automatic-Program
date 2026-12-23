"""Finder layout for the drag-to-install disk image."""

from pathlib import Path

from PIL import Image, ImageDraw


app = Path(defines["app"])
format = "UDZO"
filesystem = "APFS"
files = [str(app)]
symlinks = {"Applications": "/Applications"}
window_rect = ((120, 120), (600, 320))
icon_size = 112
text_size = 13
icon_locations = {app.name: (155, 155), "Applications": (445, 155)}

# Keep the background image outside the signed app bundle.
background = defines["background"]
image = Image.new("RGB", (600, 320), "#f4f5f7")
draw = ImageDraw.Draw(image)
draw.line((272, 155, 328, 155), fill="#8b929c", width=4)
draw.line([(313, 140), (328, 155), (313, 170)], fill="#8b929c", width=4, joint="curve")
image.save(background)
