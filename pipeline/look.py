"""Fast stills of motion graphics (about 1 s each) before paying for a full render.

Usage: python look.py items.json brand_dir long|short en|es sheet.jpg [--bg frame.jpg] [--at 0.8]
--at is the moment to show, as a fraction of each graphic's length.
"""
import json, os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion

def main(items, brand_dir, fmt, lang, out, bg=None, at=0.8):
    k = motion.Kit(brand_dir, fmt, lang); tmp = tempfile.mkdtemp()
    chrome = next(c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c))
    def one(iv):
        i, g = iv; g = {**g, "dur": g.get("dur") or motion.DUR[g["type"]]}; d = os.path.join(tmp, str(i)); motion.write(k, g, d)
        p = os.path.join(d, "index.html"); s = open(p).read()
        full = g["type"] in motion.FULL
        s = s.replace("</body>", f"<script>tl.time({min(g['dur'] * at, g['dur'] - .7 if g['type'] == 'chapter' else g['dur'] - .4):.3f})</script></body>")
        open(p, "w").write(s); png = os.path.join(d, "o.png")
        subprocess.run([chrome, "--headless", "--no-sandbox", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--default-background-color=00000000", f"--user-data-dir={d}/prof", f"--window-size={k.W},{k.H}",
                        "--virtual-time-budget=1500", f"--screenshot={png}", "file://" + p], capture_output=True, timeout=60)
        im = Image.open(png).convert("RGBA").crop((0, 0, k.W, k.H))
        base = Image.open(bg).convert("RGBA").resize((k.W, k.H)) if bg else Image.new("RGBA", (k.W, k.H), (120, 130, 135, 255))
        base.alpha_composite(im); return base.convert("RGB").resize((k.W // 3, k.H // 3), Image.LANCZOS)
    with ThreadPoolExecutor(4) as ex: ims = list(ex.map(one, enumerate(items)))
    cols = min(len(ims), 3 if fmt == "long" else 5); rows = -(-len(ims) // cols); w, h = ims[0].size
    S = Image.new("RGB", (cols * w + (cols - 1) * 6, rows * h + (rows - 1) * 6), "white")
    for i, im in enumerate(ims): S.paste(im, ((i % cols) * (w + 6), (i // cols) * (h + 6)))
    S.save(out, quality=88); shutil.rmtree(tmp, ignore_errors=True); print(out)

if __name__ == "__main__":
    a = sys.argv[1:]; opt = lambda n, d: a[a.index(n) + 1] if n in a else d
    main(json.load(open(a[0])), a[1], a[2], a[3], a[4], opt("--bg", None), float(opt("--at", 0.8)))
