"""Generate macOS icon.icns (1024x1024 squircle with Anthropic mascot) using Pillow."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw


def build_icon(out_path: Path) -> None:
    s = 1024
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # macOS-style dark warm squircle card with subtle padding
    pad = int(s * 0.08)
    d.rounded_rectangle(
        (pad, pad, s - pad, s - pad),
        radius=int(s * 0.21),
        fill="#1E1C19",
        outline="#35312B",
        width=12,
    )

    # Mascot tuft + rounded body
    body = "#D97757"
    d.ellipse((int(s * 0.43), int(s * 0.17), int(s * 0.57), int(s * 0.31)), fill=body)
    d.rounded_rectangle(
        (int(s * 0.24), int(s * 0.25), int(s * 0.76), int(s * 0.77)),
        radius=int(s * 0.14),
        fill=body,
    )

    # Friendly awake eyes + highlights + smile
    d.ellipse((int(s * 0.35), int(s * 0.42), int(s * 0.45), int(s * 0.54)), fill="#1A1916")
    d.ellipse((int(s * 0.39), int(s * 0.44), int(s * 0.43), int(s * 0.48)), fill="#F5F0E6")

    d.ellipse((int(s * 0.55), int(s * 0.42), int(s * 0.65), int(s * 0.54)), fill="#1A1916")
    d.ellipse((int(s * 0.59), int(s * 0.44), int(s * 0.63), int(s * 0.48)), fill="#F5F0E6")

    d.arc((int(s * 0.42), int(s * 0.53), int(s * 0.58), int(s * 0.67)), start=18, end=162, fill="#1A1916", width=26)

    # Green shield status dot
    d.ellipse(
        (int(s * 0.66), int(s * 0.66), int(s * 0.82), int(s * 0.82)),
        fill="#65B883",
        outline="#1E1C19",
        width=18,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="ICNS")
    print(f"Generated {out_path}")


if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    build_icon(root / "assets" / "icon.icns")
