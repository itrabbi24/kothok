"""Installer wizard images (Inno Setup) from assets/kothok-mascot.png.

Writes assets/installer/wizard-{100,200}.bmp (side panel 164x314 @1x) and
small-{100,200}.bmp (55x55 @1x). Run after the mascot PNG is regenerated.
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "installer"
GREEN_TOP, GREEN_BOT = (20, 168, 99), (0, 92, 67)


def font(size, bold=True):
    # Nirmala UI has Bangla glyphs; Pillow here has no raqm, so only simple Bangla (no conjuncts)
    for name, idx in ([("Nirmala.ttc", 1), ("nirmalab.ttf", 0)] if bold else [("Nirmala.ttc", 0), ("nirmala.ttf", 0)]):
        try:
            return ImageFont.truetype(name, size, index=idx)
        except OSError:
            pass
    return ImageFont.load_default()


def gradient(w, h):
    img = Image.new("RGB", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(a + (b - a) * t) for a, b in zip(GREEN_TOP, GREEN_BOT)))
    return img


def wizard_v1(scale):
    """v1: dark green PIL panel (user found it plain; kept for reference, not used)."""
    w, h = 164 * scale, 314 * scale
    img = gradient(w, h)
    d = ImageDraw.Draw(img)
    # soft light circle behind the mascot + red sun
    d.ellipse([-30 * scale, 150 * scale, 194 * scale, 374 * scale], fill=(36, 184, 116))
    d.ellipse([118 * scale, 18 * scale, 146 * scale, 46 * scale], fill=(244, 42, 65))
    m = Image.open(ROOT / "assets" / "kothok-mascot.png").convert("RGBA")
    mw = 150 * scale
    m = m.resize((mw, int(mw * m.height / m.width)), Image.LANCZOS)
    img.paste(m, ((w - mw) // 2, h - m.height + 6 * scale), m)
    d.text((16 * scale, 22 * scale), "কথক", font=font(34 * scale), fill="white")
    d.text((17 * scale, 70 * scale), "Kothok", font=font(15 * scale), fill=(220, 245, 232))
    d.text((17 * scale, 90 * scale), "Speak or type Bangla", font=font(11 * scale, False), fill=(220, 245, 232))
    return img


def small(scale):
    s = 55 * scale
    img = Image.new("RGB", (s, s), "white")
    m = Image.open(ROOT / "assets" / "kothok-mascot.png").convert("RGBA")
    # head + badge crop reads well at tiny sizes
    m = m.crop((150, 40, 874, 1000))
    m.thumbnail((s, s), Image.LANCZOS)
    img.paste(m, ((s - m.width) // 2, (s - m.height) // 2), m)
    return img


EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"]


def render_html_panel():
    """v2 (rotexit-style light panel): tools/installer-art.html rendered by headless Edge at 3x."""
    import subprocess, tempfile, os
    edge = next(p for p in EDGE if os.path.exists(p))
    shot = Path(tempfile.gettempdir()) / "kothok-wizard-3x.png"
    subprocess.run([edge, "--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                    "--window-size=492,942", "--virtual-time-budget=8000", f"--screenshot={shot}",
                    (ROOT / "tools" / "installer-art.html").as_uri()], capture_output=True, timeout=120)
    return Image.open(shot).convert("RGB")


def wizard(scale, panel):
    return panel.resize((164 * scale, 314 * scale), Image.LANCZOS)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    panel = render_html_panel()
    for sc in (1, 2):
        wizard(sc, panel).save(OUT / f"wizard-{sc}00.bmp")
        small(sc).save(OUT / f"small-{sc}00.bmp")
    print("installer art ->", OUT)
