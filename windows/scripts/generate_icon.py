"""Generate multi-size Windows .ico featuring the 16-Bit Pixel Clawd mascot."""

from __future__ import annotations

from pathlib import Path
from PIL import Image


def _px(img: Image.Image, x: int, y: int, w: int, h: int, color: tuple[int, int, int, int]) -> None:
    for py in range(max(0, y), min(img.height, y + h)):
        for px_x in range(max(0, x), min(img.width, x + w)):
            img.putpixel((px_x, py), color)


def _hex(c: str, a: int = 255) -> tuple[int, int, int, int]:
    h = c.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def draw_pixel_clawd_icon(grid_size: int = 32, out_size: int = 512) -> Image.Image:
    """Render a crisp 32x32 16-Bit Pixel Clawd cartridge badge upscaled with NEAREST."""
    img = Image.new("RGBA", (grid_size, grid_size), (0, 0, 0, 0))

    outline = _hex("#14100E")
    bg_dark = _hex("#171520")
    bg_floor = _hex("#231F2D")
    border_mid = _hex("#3C332C")
    border_hi = _hex("#574A40")

    # Notched 16-bit outer cartridge badge (x=1..30, y=1..30)
    _px(img, 3, 1, 26, 30, outline)
    _px(img, 1, 3, 30, 26, outline)
    _px(img, 3, 2, 26, 28, border_mid)
    _px(img, 2, 3, 28, 26, border_mid)
    _px(img, 3, 2, 26, 1, border_hi)
    _px(img, 3, 3, 26, 26, bg_dark)
    _px(img, 3, 24, 26, 5, bg_floor)
    _px(img, 3, 24, 26, 1, _hex("#332D42"))

    # Canonical 4-Legged Pixel Clawd inside badge
    bx, by = 7, 8
    c_out = _hex("#1B120E")
    c_main = _hex("#E07A58")
    c_hi = _hex("#F49E80")
    c_shine = _hex("#FFD2C2")
    c_shade = _hex("#C05B3B")

    # Body (18x12)
    _px(img, bx + 1, by, 16, 13, c_out)
    _px(img, bx, by + 1, 18, 11, c_out)
    _px(img, bx + 1, by + 1, 16, 11, c_main)
    _px(img, bx + 2, by + 1, 14, 1, c_hi)
    _px(img, bx + 1, by + 11, 16, 1, c_shade)
    # Glossy corner highlight
    _px(img, bx + 12, by + 2, 3, 1, c_shine)
    _px(img, bx + 14, by + 3, 2, 2, c_shine)

    # Stubby arms
    _px(img, bx - 3, by + 5, 3, 4, c_out)
    _px(img, bx - 2, by + 6, 3, 2, c_main)
    _px(img, bx + 18, by + 5, 3, 4, c_out)
    _px(img, bx + 17, by + 6, 3, 2, c_main)

    # 4 Iconic Legs
    for idx, lx_off in enumerate((1, 5, 10, 14)):
        lx = bx + lx_off
        _px(img, lx, by + 12, 3, 5, c_out)
        _px(img, lx + 1, by + 12, 1, 4, c_main if idx % 2 == 0 else c_shade)

    # Vertical pixel eyes + cute smile
    _px(img, bx + 4, by + 4, 2, 3, c_out)
    _px(img, bx + 12, by + 4, 2, 3, c_out)
    _px(img, bx + 7, by + 9, 4, 1, _hex("#8C3B23"))
    _px(img, bx + 6, by + 8, 1, 1, _hex("#8C3B23"))
    _px(img, bx + 11, by + 8, 1, 1, _hex("#8C3B23"))

    # Sleek blue pixel headphones
    _px(img, bx + 2, by - 2, 14, 1, _hex("#2A5699"))
    _px(img, bx + 1, by - 1, 2, 2, _hex("#2A5699"))
    _px(img, bx + 15, by - 1, 2, 2, _hex("#2A5699"))
    _px(img, bx - 1, by + 2, 2, 5, _hex("#3B78CC"))
    _px(img, bx - 1, by + 3, 1, 3, _hex("#70C8FF"))
    _px(img, bx + 17, by + 2, 2, 5, _hex("#3B78CC"))
    _px(img, bx + 18, by + 3, 1, 3, _hex("#70C8FF"))

    # Green online pixel indicator LED in bottom-right of badge
    _px(img, 24, 24, 5, 5, outline)
    _px(img, 25, 25, 3, 3, _hex("#72F5A5"))

    return img.resize((out_size, out_size), Image.Resampling.NEAREST)


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    assets = root / "assets"
    assets.mkdir(parents=True, exist_ok=True)

    base = draw_pixel_clawd_icon(32, 256)
    ico_path = assets / "icon.ico"
    base.save(
        ico_path,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"Saved 16-bit Pixel Clawd icon: {ico_path}")


if __name__ == "__main__":
    main()
