"""Create the share card from an existing Gazebo screenshot, without generating scenery."""

from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont, ImageOps


ASSETS = Path(__file__).resolve().parents[1] / "docs" / "assets" / "demo"
FONT_DIR = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


def font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont:
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(str(FONT_DIR / name), size)


def main() -> None:
    card = Image.new("RGB", (1280, 640), "#0c1720")
    draw = ImageDraw.Draw(card)
    draw.rectangle((22, 22, 1257, 617), outline="#30454f", width=2)
    draw.line((66, 135, 127, 135), fill="#72ead9", width=5)
    draw.text((66, 157), "OPEN-SOURCE RESEARCH", fill="#72ead9", font=font(21, bold=True))
    draw.text((62, 211), "UAV Bridge", fill="#edf7fa", font=font(56, bold=True))
    draw.text((62, 277), "Crack Inspection", fill="#edf7fa", font=font(50, bold=True))
    draw.text((66, 375), "Route planning to 3D crack localization", fill="#becfd7", font=font(23))
    draw.text((66, 422), "ROS 2 / PX4 / Gazebo / CrackMamba", fill="#72ead9", font=font(19, bold=True))

    with Image.open(ASSETS / "bridge_flight_overview.jpg") as screenshot:
        width, height = screenshot.size
        # Remove the application menu, sidebar, and status bar only.
        crop = screenshot.crop((round(width * .108), round(height * .065),
                               round(width * .989), round(height * .971)))
        panel = ImageOps.contain(crop.convert("RGB"), (604, 390), Image.Resampling.LANCZOS)
    left, top = 614, (600 - panel.height) // 2
    draw.rectangle((left - 1, top - 1, left + panel.width, top + panel.height), fill="#577480")
    card.paste(panel, (left, top))
    draw.text((left, top + panel.height + 12), "GAZEBO SIMULATION  /  BRIDGE DECK", fill="#becfd7", font=font(16))
    card.save(ASSETS / "social-preview.jpg", quality=91, optimize=True)


if __name__ == "__main__":
    main()
