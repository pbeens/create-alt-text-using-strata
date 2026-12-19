"""
Cut the pictures in captures/ into the WebP files that the website uses.
"""

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parent.parent
CAPTURES = ROOT / "captures"
OUTPUT = ROOT / "website" / "assets" / "images"
# Name: (capture, (left, top, right, bottom) in page pixels, or None for all of it)
PICTURES = {
    "running": ("running-light", (0, 0, 1200, 1340)),
    "descriptions": ("running-light", (44, 450, 1156, 1328)),
    "setup-arrows": ("setup-arrows", None),
    "options-arrows": ("options-arrows", None),
    "progress-arrows": ("progress-arrows", None),
}


def main() -> None:
    """
    Make every picture, and the card shown when a link is shared.
    """
    OUTPUT.mkdir(parents=True, exist_ok=True)
    for name, (source, box) in PICTURES.items():
        with Image.open(CAPTURES / f"{source}.png") as image:
            if box:
                image = image.crop([2 * edge for edge in box])
            image.convert("RGB").save(OUTPUT / f"{name}.webp", quality=82, method=6)
    with Image.open(CAPTURES / "running-light.png") as image:
        card = image.convert("RGB").crop((0, 0, 2400, 1260)).resize((1200, 630), Image.Resampling.LANCZOS)
        card.save(OUTPUT / "social-card.png", optimize=True)


if __name__ == "__main__":
    main()
