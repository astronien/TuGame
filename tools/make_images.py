"""Rebuild og.jpg and the PNG icons after assets/logo.svg changes.
Needs: pip install playwright pillow, playwright install chromium. Run: python tools/make_images.py"""
import io, pathlib
from PIL import Image
from playwright.sync_api import sync_playwright
root = pathlib.Path(__file__).resolve().parent.parent
with sync_playwright() as p:
    b = p.chromium.launch(args=["--allow-file-access-from-files"])
    g = b.new_page(viewport={"width": 1200, "height": 630})
    g.goto((root / "tools/og.html").as_uri()); g.wait_for_timeout(500)
    Image.open(io.BytesIO(g.screenshot())).convert("RGB").save(root / "assets/og.jpg", quality=86, optimize=True, progressive=True)
    g.set_viewport_size({"width": 512, "height": 512})
    g.goto("about:blank")
    svg = (root / "assets/logo.svg").read_text(encoding="utf-8")
    g.set_content("<style>*{margin:0;background:none}svg{width:512px;height:512px;display:block}</style>" + svg)
    im = Image.open(io.BytesIO(g.screenshot(omit_background=True)))
    im = im.crop((36, 36, 476, 476))  # the mark itself, without its empty margin
    for n in (48, 512):
        im.resize((n, n), Image.LANCZOS).save(root / f"assets/icon-{n}.png", optimize=True)
    t = Image.new("RGB", im.size, "#28100d"); t.paste(im, mask=im.getchannel("A"))
    t.resize((180, 180), Image.LANCZOS).save(root / "assets/icon-180.png", optimize=True)
    b.close()
