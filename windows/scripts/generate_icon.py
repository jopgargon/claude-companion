"""Generate multi-size Windows .ico of the smiling Anthropic mascot head."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def draw_mascot_head(size: int = 512) -> Image.Image:
    """Draw a high-resolution anti-aliased mascot head (rendered at 2x and downsampled)."""
    s = size
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # Dark rounded badge backdrop for crisp visibility on both light & dark taskbars
    d.rounded_rectangle((20, 20, s - 20, s - 20), radius=118, fill="#1A1916", outline="#34312B", width=10)

    # Top cute tuft
    d.ellipse((s * 0.43, s * 0.14, s * 0.57, s * 0.28), fill="#D97757")

    # Main mascot head (warm Anthropic terracotta)
    d.rounded_rectangle(
        (s * 0.16, s * 0.20, s * 0.84, s * 0.82),
        radius=int(s * 0.19),
        fill="#D97757",
    )

    # Subtle top highlight
    d.rounded_rectangle(
        (s * 0.31, s * 0.24, s * 0.69, s * 0.265),
        radius=8,
        fill="#F0A58C",
    )

    # Rosy cheeks
    d.ellipse((s * 0.22, s * 0.54, s * 0.34, s * 0.61), fill="#F29B7E")
    d.ellipse((s * 0.66, s * 0.54, s * 0.78, s * 0.61), fill="#F29B7E")

    # Expressive bright eyes
    # Left eye
    d.ellipse((s * 0.31, s * 0.41, s * 0.43, s * 0.55), fill="#1A1916")
    d.ellipse((s * 0.36, s * 0.435, s * 0.405, s * 0.48), fill="#F3EFE6")
    # Right eye
    d.ellipse((s * 0.57, s * 0.41, s * 0.69, s * 0.55), fill="#1A1916")
    d.ellipse((s * 0.62, s * 0.435, s * 0.665, s * 0.48), fill="#F3EFE6")

    # Warm happy smile
    d.arc(
        (s * 0.38, s * 0.52, s * 0.62, s * 0.72),
        start=18,
        end=162,
        fill="#1A1916",
        width=int(s * 0.036),
    )

    return img


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    base = draw_mascot_head(512)
    ico_path = assets / "icon.ico"
    base.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Saved icon: {ico_path}")


if __name__ == "__main__":
    main()
