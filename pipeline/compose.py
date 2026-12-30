"""Final assembly for both formats: footage + captions + b-roll + branded motion graphics + end card.

Usage: python compose.py work_dir en|es out.mp4 [--preview]
work_dir holds job.json (new_job.py), cut.mp4 + timeline.json (cut.py) and plan.json.

plan.json "motion": list of graphics (see motion.py). Timing for each one:
  start: "at" (seconds) or "at_word" (index in timeline.json); end: "until", "until_word" or "dur"; "lead" starts it early.
  list items: "item_at_word": [indexes] ticks each point on as it is said.
Long form also reads: "captions" (default true), "broll" [{file, at|at_word, until|until_word, offset}],
  "face_x" (0-1, where the speaker sits, for split screens). It also writes captions .srt and chapters .txt for YouTube.
Shorts from horizontal footage: run cut.py on the original horizontal clip and set plan.json "focus" (0-1, where he sits).
  render.py then crops to vertical itself, and bars can use "layout": "stack" (graphic on top, wider shot below).
Shorts keep render.py's captions, behind-the-head title and b-roll.
"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, ".."); sys.path.insert(0, HERE)
import motion

def when(o, words, dur, default):
    t0 = (words[o["at_word"]]["s"] if "at_word" in o else o["at"]) - o.get("lead", 0.1)
    t1 = words[o["until_word"]]["e"] + o.get("hold", 0.5) if "until_word" in o else o["until"] if "until" in o else t0 + (o.get("dur") or default)
    t0 = max(0, t0); return round(t0 * 30) / 30, round(min(t1, dur) * 30) / 30

def stamp(t, c=","): ms = round(t * 1000); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{c}{ms % 1000:03d}"

def captions(words, brand, splits, work, lang, ends):
    """Word-highlight captions as an .ass file, plus a plain .srt."""
    import render
    ch = render.chunk_words([{**w, "brk": i in ends} for i, w in enumerate(words)], 4, 24)
    bgr = lambda h: "&H" + h[5:7] + h[3:5] + h[1:3] + "&"
    c = brand["captions"]; hi, base = bgr(c["highlight_color"]), bgr(c["base_color"])
    ts = lambda t: stamp(t, ".")[1:-1]; ev, srt = [], []
    for i, g in enumerate(ch):
        nxt = ch[i + 1][0]["s"] if i + 1 < len(ch) else 1e9; end = min(nxt, g[-1]["e"] + 0.5)
        srt.append(f"{i + 1}\n{stamp(g[0]['s'])} --> {stamp(end)}\n{' '.join(w['w'] for w in g)}\n")
        inside = any(a - .1 <= g[0]["s"] < b - .3 for a, b in splits)
        pos = "{\\pos(422,985)\\fs46}" if inside else ""
        for j, w in enumerate(g):
            s = w["s"]; e = g[j + 1]["s"] if j + 1 < len(g) else end
            if e - s < 0.02: continue
            txt = " ".join((f"{{\\c{hi}}}{x['w'].upper()}{{\\c{base}}}" if q == j else x["w"].upper()) for q, x in enumerate(g))
            ev.append(f"Dialogue: 0,{ts(s)},{ts(e)},Cap,,0,0,0,,{pos}{txt}")
    p = os.path.join(work, f"caps_{lang}.ass")
    open(p, "w").write("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\n\n[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
        "Style: Cap,Montserrat Black,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,5,2,2,80,80,80,1\n\n"
        "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ev) + "\n")
    return p, "\n".join(srt)

def main(work, lang, out, preview=False):
    jp = os.path.join(work, "job.json")
    if not os.path.exists(jp): sys.exit("No job.json: ask Simon for the brand (and short or long form), then run new_job.py")
    J = lambda f: json.load(open(os.path.join(work, f)))
    job, plan, tl = J("job.json"), J("plan.json"), J("timeline.json"); fmt = job["format"]; long = fmt == "long"
    bdir = os.path.join(ROOT, "brands", job["brand"]); brand = json.load(open(os.path.join(bdir, "brand.json")))
    words, dur = tl["words"], tl["duration"]; W, H = job["size"]
    ec = {**brand["endcard"], **(plan.get("endcard") or {})}; total = dur + ec["dur"]
    items = []
    for g in plan.get("motion", []):
        t0, t1 = when(g, words, dur, motion.DUR[g["type"]])
        if t1 - t0 < 1.2 and g["type"] != "wipe": sys.exit(f"{g['type']} at {t0:.1f}s is on screen for only {t1 - t0:.1f}s: give it at least 1.2s")
        g = {k: v for k, v in g.items() if k not in ("at", "at_word", "until", "until_word", "lead", "hold")} | {"t": t0, "dur": t1 - t0}
        if "item_at_word" in g: g["item_at"] = [round(words[i]["s"] - t0, 2) for i in g.pop("item_at_word")]
        items.append(g)
    items.sort(key=lambda g: g["t"])
    for a, b in zip(items, items[1:]):
        if a["t"] + a["dur"] > b["t"] + 0.01: sys.exit(f"graphics overlap: {a['type']} at {a['t']:.1f}s runs into {b['type']} at {b['t']:.1f}s")
    items.append({"type": "endcard", "lines": {"en": ec["en"], "es": ec["es"]}, "url": ec["url"], "t": round(dur * 30) / 30, "dur": ec["dur"]})
    gfx = motion.render(items, bdir, fmt, lang, os.path.join(work, "gfx"))
    if long: base = os.path.join(work, "cut.mp4")
    else:
        import render
        base = os.path.join(work, f"base_{lang}.mp4")
        stacks = [(g["t"], g["t"] + g["dur"] + (9 if g.get("stay") else 0)) for g in gfx if g.get("layout") == "stack"]
        if stacks and plan.get("focus") is None: sys.exit("stack layout needs horizontal footage in cut.mp4 and plan.json focus")
        render.main(work, bdir, lang, base, preview, hold_end=True, stacks=stacks)
    args = ["ffmpeg", "-y", "-v", "error", "-i", base]; fc = []; n = 1
    if long:
        fc.append(f"[0:v]tpad=stop_mode=clone:stop_duration={ec['dur']},setsar=1[v0]"); last = "v0"
        for b in plan.get("broll", []):
            a, z = when(b, words, dur, 4); args += ["-ss", str(b.get("offset", 0)), "-t", f"{z - a:.3f}", "-i", os.path.join(work, b["file"])]
            fc += [f"[{n}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30,setsar=1,setpts=PTS-STARTPTS+{a}/TB[b{n}]",
                   f"[{last}][b{n}]overlay=eof_action=pass:enable='between(t,{a},{z - .001})'[v{n}]"]; last = f"v{n}"; n += 1
        splits = [(g["t"], g["t"] + g["dur"]) for g in gfx if g.get("layout") == "split"]
        shift = max(0, min(motion.SPLIT_W - 5, plan.get("face_x", 0.5) * W - (W - motion.SPLIT_W) / 2))
        for i, (a, z) in enumerate(splits):        # same easing as the panel, so the footage and the graphic move together
            e = lambda u: f"if(lt({u},0.5),16*pow({u},5),1-pow(2-2*{u},5)/2)"
            x = f"-{shift:.0f}*min({e(f'clip((t-{a})/0.6,0,1)')},{e(f'clip(({z}-t)/0.6,0,1)')})"
            fc += [f"[{last}]split[sa{i}][sb{i}]", f"[sa{i}][sb{i}]overlay=x='{x}':y=0:enable='between(t,{a},{z})'[s{i}]"]; last = f"s{i}"
        if plan.get("captions", True):
            if lang != "en" and not plan.get("es_words"): sys.exit("Spanish long-form captions need plan.json es_words: [{w,s,e}]")
            cw = words if lang == "en" else plan["es_words"]
            ass, srt = captions(cw, brand, splits, work, lang, set(plan.get("breaks", [])))
            open(os.path.splitext(out)[0] + ".srt", "w").write(srt)
            q = lambda p: os.path.abspath(p).replace(":", "\\:")
            fc.append(f"[{last}]ass={q(ass)}:fontsdir={q(os.path.join(ROOT, 'fonts', 'static'))}[cap]"); last = "cap"
    else:
        fc.append(f"[0:v]scale={W}:{H},setsar=1[v0]"); last = "v0"
    for g in gfx:
        args += ["-i", g["file"]]
        fc += [f"[{n}:v]setpts=PTS-STARTPTS+{g['t']}/TB[g{n}]", f"[{last}][g{n}]overlay=eof_action={'repeat' if g['type'] == 'endcard' or g.get('stay') else 'pass'}[o{n}]"]; last = f"o{n}"; n += 1
    if preview: fc.append(f"[{last}]scale={W // 2}:{H // 2}[pv]"); last = "pv"
    fc.append(f"[0:a]aresample=48000:async=1:first_pts=0,apad,afade=t=out:st={total - .3:.3f}:d=0.3[a]")
    subprocess.run(args + ["-filter_complex", ";".join(fc), "-map", f"[{last}]", "-map", "[a]", "-t", f"{total:.3f}", "-r", "30", "-c:v", "libx264",
        "-preset", "veryfast", "-crf", "25" if preview else "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", out], check=True)
    import check_sync; check_sync.main(out)        # a gap in the sound puts phones out of lip sync
    ch = [g for g in items if g["type"] == "chapter"]
    if long and ch:
        k = motion.Kit(bdir, fmt, lang); rows = [(0, k.t(plan.get("intro_chapter", "Intro")))] if ch[0]["t"] > 0 else []
        rows += [(g["t"], k.t(g["title"])) for g in ch]
        open(os.path.splitext(out)[0] + "_chapters.txt", "w").write("".join(f"{int(t) // 60}:{int(t) % 60:02d} {x}\n" for t, x in rows))
    print("done", out, f"{total:.1f}s, {len(items)} graphics")

if __name__ == "__main__":
    a = sys.argv[1:]; main(a[0], a[1], a[2], "--preview" in a)
