"""Branded motion graphics, built as small HyperFrames (HTML + GSAP) compositions.

Each graphic is rendered on its own as a transparent clip, so a 10-minute video only pays for
the seconds that have a graphic on screen. compose.py lays the clips over the footage.

Usage: python motion.py plan_items.json brand_dir long|short en|es out_dir
Graphic types (text may be a string or {"en": ..., "es": ...}):
  title    {title, sub, size}                 opening hook ("size": px, optional)
  lower    {title, sub}                       name / role strap
  place    {title, sub}                       location with a pin
  callout  {title, icon}                      one key phrase
  stat     {value:"5,112", prefix, suffix, title, sub}   rolling number
  list     {title, items:[...], item_at:[secs from start]}  ticks on as each point is said
  bars     {title, bars:[{label, value, show}], item_at:[secs, optional]}   simple comparison (a negative value gets a grey bar)
  figures  {title, sub, rows:[{label, value, suffix}], item_at:[secs]}  a place and its numbers, each rolling in as it is said
  chapter  {number, title}                    full-screen section break (long form)
  cta      {title, sub, icon}                 subscribe / contact prompt
  wipe     {}                                  brand colours sweep across to hide a cut between two recordings (centre it on the cut)
  endcard  {lines:[...], url}                 full-screen sign-off with logo
stat, list, bars and figures also take "layout": "split" in long form (face on the left, graphic on the right).
bars also takes "layout": "stack" in shorts made from horizontal footage (graphic on top, a wider shot of him below);
start it about 0.4s before a caption so the move is over when the words appear, and use "stay": true to hold it into the end card.
Any card takes "y": px from the top, to move it clear of a face; long-form cards take "side": left|right.
"""
import hashlib, html, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from PIL import ImageFont

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, "..")
FONT_FILES = {"Montserrat": "Montserrat%5Bwght%5D.ttf", "Oswald": "Oswald%5Bwght%5D.ttf",
              "Outfit": "Outfit%5Bwght%5D.ttf", "Limelight": "Limelight-Regular.ttf"}
SHARED = "/mnt/project-files/brands"      # private brand files that must not go in the public repo
DUR = {"title": 3.5, "lower": 4.5, "place": 3.5, "callout": 2.8, "stat": 4, "list": 6, "bars": 5, "figures": 8, "chapter": 2.4, "cta": 4, "endcard": 3, "wipe": 1.4}
FULL = {"chapter", "endcard", "wipe"}
SPLIT_W = 1075        # long form only: "layout": "split" gives the graphic this much of the right-hand side
SPLIT_TYPES = {"stat", "list", "bars", "figures"}

S = 'fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"'
ICONS = {
    "pin": '<path d="M12 22s7-7.2 7-12.5A7 7 0 0 0 5 9.500C5 14.800 12 22 12 22z"/><circle cx="12" cy="9.500" r="2.500"/>',
    "check": '<path d="M4.500 12.500l5 5 10-11"/>',
    "euro": '<path d="M18 6.500A7 7 0 1 0 18 17.500M4 10.500h9M4 13.500h9"/>',
    "key": '<circle cx="7.500" cy="15.500" r="4.200"/><path d="M10.700 12.300L20 3M16.500 6.500l3 3"/>',
    "home": '<path d="M3.500 11.500L12 4l8.500 7.500M6 10v10h12V10M10 20v-5.500h4V20"/>',
    "clock": '<circle cx="12" cy="12" r="8.500"/><path d="M12 7v5l3.500 2"/>',
    "food": '<path d="M6 3v7M3.500 3v4.500a2.500 2.500 0 0 0 5 0V3M6 10v11M17.500 3c-2.500 1-3.500 4-3.500 7h3.500zM17.500 3v18"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.500v2.500M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300L7 7M17 17l1.700 1.700M18.700 5.300L17 7M7 17l-1.700 1.700"/>',
    "phone": '<path d="M6 3h3.500l1.500 5-2.500 1.500a12 12 0 0 0 6 6L16 13l5 1.500V18a3 3 0 0 1-3 3A15 15 0 0 1 3 6a3 3 0 0 1 3-3z"/>',
    "play": '<path d="M7.500 4.500v15l12-7.500z" fill="currentColor"/>',
    "up": '<path d="M4 17l6-6 4 4 6.500-8M15 7h5.500v5.500"/>',
    "down": '<path d="M4 7l6 6 4-4 6.500 8M15 17h5.500v-5.500"/>',
    "doc": '<path d="M6 3h8l4 4v14H6zM9 12h6M9 16h6M9 8h2"/>',
}


def icon(name, px):
    if name not in ICONS: raise SystemExit(f"unknown icon {name!r}; choose from {', '.join(ICONS)}")
    return f'<div class="ico pop" style="width:{px}px;height:{px}px"><svg viewBox="0 0 24 24" {S}>{ICONS[name]}</svg></div>'


def esc(s): return html.escape(str(s))


class Kit:
    def __init__(self, brand_dir, fmt, lang):
        self.dir, self.fmt, self.lang = brand_dir, fmt, lang
        self.brand = json.load(open(os.path.join(brand_dir, "brand.json")))
        self.m = self.brand["motion"]; self.wide = fmt == "long"
        self.W, self.H = (1920, 1080) if self.wide else (1080, 1920)

    def t(self, v):
        return v.get(self.lang, v.get("en")) if isinstance(v, dict) else v

    def width(self, text, px, head):
        f = ImageFont.truetype(os.path.join(ROOT, "fonts", FONT_FILES[self.m["head_font" if head else "body_font"]]), 100)
        try: f.set_variation_by_axes([self.m["head_weight"] if head else 700])
        except Exception: pass
        return f.getlength(str(text)) * px / 100

    def fit(self, text, px, maxw, head=True):
        """Largest size up to px at which the text fits maxw on one line."""
        w = self.width(text, px, head) * 1.02
        return round(px if w <= maxw else px * maxw / w, 1)

    def wrap(self, text, px, maxw, head=True):
        lines, cur = [], ""
        for w in str(text).split():
            if cur and self.width(cur + " " + w, px, head) > maxw: lines.append(cur); cur = w
            else: cur = (cur + " " + w).strip()
        return lines + [cur] if cur else lines

    def logo(self):
        for name in ("badge", "gold", "portrait", "white"):
            f = self.brand["logo"].get(name)
            for d in (self.dir, os.path.join(SHARED, self.brand["id"])):
                if f and os.path.exists(os.path.join(d, f)): return os.path.join(d, f)
        return None


def head(k, text, px, maxw, cls="", style=""):
    return f'<div class="mask"><div class="head tx {cls}" style="font-size:{k.fit(text, px, maxw)}px;{style}">{esc(text)}</div></div>'


def sub(k, text, px, maxw, style=""):
    return f'<div class="mask"><div class="sub tx" style="font-size:{k.fit(text, px, maxw, False)}px;{style}">{esc(text)}</div></div>' if text else ""


def digits(value):
    """Odometer: the final figure is static text in the page, so formatting is always exact."""
    out = []
    for ch in str(value):
        if ch.isdigit():
            strip = "".join(f"<i>{n % 10}</i>" for n in range(10 + int(ch) + 1))
            out.append(f'<div class="dg"><span class="roll" data-n="{10 + int(ch)}">{strip}</span></div>')
        else: out.append(f'<div class="fixed">{esc(ch)}</div>')
    return "".join(out)


def card(k, inner, w, pos, pad, split=False):
    if split:
        return (f'<div class="card split" style="width:{w}px"><div class="panel"></div><div class="edge"></div>'
                f'<div class="body" style="padding:0 95px 0 105px">{inner}</div></div>')
    return (f'<div class="card" style="width:{w}px;{pos}"><div class="panel"></div>'
            '<div class="line l1"></div><div class="line l2"></div>'
            f'<div class="body" style="padding:{pad}">{inner}</div><div class="slab"></div></div>')


def build(k, g):
    ty = g["type"]; t = k.t; wide = k.wide
    side = g.get("side", "right")
    low = "left:96px;bottom:236px" if wide else "left:70px;top:250px"
    if wide and side == "right" and ty in ("lower", "place", "callout", "title", "cta") and g.get("side"): low = "right:96px;bottom:236px"
    box = (f"{side}:96px;top:50%;transform:translateY(-54%)" if wide else "left:70px;top:230px")
    split = g.get("layout") == "split"
    if split and not (wide and ty in SPLIT_TYPES): raise SystemExit("split layout is for stat, list, bars and figures in long form only")
    bw = SPLIT_W if split else 700 if wide else 940
    big = 1.45 if split else 1; pads = 200 if split else 110
    if "y" in g: low = box = ("right" if wide and side == "right" and (ty in SPLIT_TYPES or g.get("side")) else "left") + f":{96 if wide else 70}px;top:{g['y']}px"
    if ty in ("lower", "place", "callout", "cta"):
        title, s = t(g["title"]), t(g.get("sub", ""))
        ic = {"place": "pin", "callout": g.get("icon"), "cta": g.get("icon", "play"), "lower": g.get("icon")}[ty]
        hp, sp, ip = (64, 32, 104) if wide else (76, 40, 124)
        maxt = (1000 if wide else 940) - 110 - (ip + 34 if ic else 0)
        hs, ss = k.fit(title, hp, maxt), k.fit(s, sp, maxt, False) if s else 0
        w = max(k.width(title, hs, True), k.width(s, ss, False) if s else 0) * 1.03 + 100 + (ip + 34 if ic else 0)
        inner = (f'<div class="row" style="gap:34px">{icon(ic, ip) if ic else ""}<div>'
                 + head(k, title, hp, maxt) + sub(k, s, sp, maxt, "margin-top:6px") + "</div></div>")
        return card(k, inner, round(w), low, "28px 46px 28px 50px")
    if ty == "title":
        px, maxw = (118, 1000) if wide else (130, 860); px = g.get("size", px)   # a smaller size keeps a long title on one line, clear of the face
        lines = k.wrap(t(g["title"]), px, maxw)
        inner = "".join(head(k, l, px, maxw) for l in lines) + sub(k, t(g.get("sub", "")), 40 if wide else 44, maxw, "margin-top:14px")
        w = max([k.width(l, k.fit(l, px, maxw), True) for l in lines] + [k.width(t(g.get("sub", "")), 44, False)]) * 1.03 + 120
        return card(k, inner, round(min(w, maxw + 120)), low, "40px 58px 44px 58px")
    if ty == "stat":
        val, pre, suf = t(g["value"]), t(g.get("prefix", "")), t(g.get("suffix", ""))
        maxw = bw - pads; px = (170 if wide else 190) * big; spx = 0.42
        # tabular digits are wider than proportional ones: allow for it
        need = k.width("0", px, True) * len(str(val)) * 1.08 + k.width(pre, px, True) + k.width(suf, px * spx, True) + 20
        px = round(px * min(1, maxw / need), 1)
        inner = (sub(k, t(g["title"]), (38 if wide else 44) * big, maxw)
                 + f'<div class="num nx" style="font-size:{px}px;color:var(--text)">'
                 + (f'<div class="fixed">{esc(pre)}</div>' if pre else "") + digits(val)
                 + (f'<div class="fixed" style="font-size:{spx}em;align-self:flex-end;margin:0 0 .42em .25em;line-height:1.15;color:var(--accent2)">{esc(suf)}</div>' if suf else "")
                 + "</div>" + (sub(k, t(g.get("sub", "")), (32 if wide else 38) * big, maxw, "color:var(--text);opacity:.85")))
        return card(k, inner, bw, box, "42px 55px 44px 55px", split)
    if ty == "list":
        px = (42 if wide else 46) * big; ip = round((54 if wide else 60) * big); maxw = bw - pads
        rows = ""
        for n, it in enumerate(g["items"]):
            rows += (f'<div class="row item" data-i="{n}" style="gap:24px;margin-top:{round(22 * big)}px">{icon("check", ip).replace(" pop", "")}'
                     + f'<div class="sub" style="color:var(--text);font-size:{k.fit(t(it), px, maxw - ip - 24, False)}px">{esc(t(it))}</div></div>')
        return card(k, head(k, t(g["title"]), (62 if wide else 72) * big, maxw) + rows, bw, box, "42px 55px 48px 55px", split)
    if ty == "figures":
        maxw = bw - pads; hp = (76 if wide else 84) * big; rows = ""
        for r in g["rows"]:
            val, suf = str(t(r["value"])), t(r.get("suffix", "")); px = (112 if wide else 124) * big; spx = 0.36
            need = k.width("0", px, True) * len(val) * 1.08 + k.width(suf, px * spx, True) + 30
            px = round(px * min(1, maxw / need), 1)
            rows += (f'<div style="margin-top:{round(20 * big)}px;padding-top:{round(18 * big)}px;border-top:3px solid var(--accent)">'
                     f'<div class="sub" style="font-size:{k.fit(t(r["label"]), (32 if wide else 36) * big, maxw, False)}px">{esc(t(r["label"]))}</div>'
                     f'<div class="num item" style="font-size:{px}px;color:var(--text)">{digits(val)}'
                     + (f'<div class="fixed" style="font-size:{spx}em;align-self:flex-end;margin:0 0 .5em .3em;line-height:1.15;color:var(--accent2)">{esc(suf)}</div>' if suf else "")
                     + "</div></div>")
        return card(k, head(k, t(g["title"]), hp, maxw) + sub(k, t(g.get("sub", "")), (30 if wide else 34) * big, maxw, "color:var(--text);opacity:.85") + rows,
                    bw, box, "38px 55px 34px 55px", split)
    if g.get("layout") == "stack":
        if ty != "bars" or wide: raise SystemExit("stack layout is for bars in shorts only")
        top = max(abs(b["value"]) for b in g["bars"]) or 1; rows = ""; lw, vw = [max(k.width(t(x), px, False) for x in xs) * 1.06 for px, xs in ((38, [b["label"] for b in g["bars"]]), (44, [str(t(b.get("show", b["value"]))) for b in g["bars"]]))]
        for b in g["bars"]:
            fall = ";background:#9a9a9a" if b["value"] < 0 else ""
            rows += (f'<div class="bar row" style="margin-top:26px;gap:26px;font-family:Body;font-weight:700;font-size:38px;height:52px">'
                     f'<span style="flex:none;width:{lw:.0f}px">{esc(t(b["label"]))}</span><div class="track" style="flex:1;height:40px">'
                     f'<div class="fill" style="width:{100 * abs(b["value"]) / top:.2f}%{fall}"></div></div>'
                     f'<span style="flex:none;width:{vw:.0f}px;text-align:right;font-size:44px;color:var(--accent2)">{esc(t(b.get("show", b["value"])))}</span></div>')
        return ('<div class="card stack" style="left:0;top:0;width:1080px;height:617px"><div class="panel"></div>'
                '<div class="edge"></div><div class="body" style="padding:112px 64px 0">'
                + head(k, t(g["title"]), 68, 950) + sub(k, t(g.get("sub", "")), 34, 950, "color:var(--text);opacity:.85") + rows + "</div></div>")
    if ty == "bars":
        maxw = bw - pads; top = max(abs(b["value"]) for b in g["bars"]) or 1; rows = ""
        lp, bh = [round(x * big) for x in ((32, 40) if wide else (38, 46))]
        for b in g["bars"]:
            pc = 100 * abs(b["value"]) / top; fall = ";background:#9a9a9a" if b["value"] < 0 else ""   # falls are grey, so they never read as a rise
            rows += (f'<div class="bar" style="margin-top:26px"><div class="row" style="justify-content:space-between;font-family:Body;font-weight:700;font-size:{lp}px">'
                     f'<span>{esc(t(b["label"]))}</span><span style="color:var(--accent2)">{esc(b.get("show", b["value"]))}</span></div>'
                     f'<div class="track" style="height:{bh}px;margin-top:8px"><div class="fill" style="width:{pc:.2f}%{fall}"></div></div></div>')
        return card(k, head(k, t(g["title"]), (58 if wide else 68) * big, maxw) + rows, bw, box, "42px 55px 50px 55px", split)
    wipes = "".join(f'<div class="wipe" style="background:{c}"></div>' for c in k.m["wipe"])
    if ty == "wipe": return wipes
    if ty == "chapter":
        px, maxw = (150, 1500) if wide else (150, 900)
        lines = k.wrap(t(g["title"]), px, maxw); num = g.get("number")
        inner = (sub(k, num, 54, maxw, "letter-spacing:.2em;margin-bottom:14px") if num else "") + "".join(head(k, l, px, maxw) for l in lines)
        return f'{wipes}<div class="full">{inner}<div class="line rule" style="position:relative;width:220px;height:8px;margin-top:38px"></div></div>'
    if ty == "endcard":
        px, maxw = (104, 1500) if wide else (112, 940); lg = k.logo(); size = 400 if wide else 480
        img = f'<img class="pop" src="logo.png" style="width:{size}px;height:{size}px;object-fit:contain;margin-bottom:34px">' if lg else ""
        return (f'{wipes}<div class="full">{img}' + "".join(head(k, l, px, maxw) for l in t(g["lines"]))
                + sub(k, t(g["url"]), 50 if wide else 54, maxw, "margin-top:26px") + "</div>")
    raise SystemExit(f"unknown graphic type {ty!r}")


ANIM = r"""
const G=%(g)s, D=G.dur, st=G.style, q=s=>gsap.utils.toArray(s), tl=gsap.timeline({paused:true});
const full=['chapter','endcard','wipe'].includes(G.type);
const E={luxe:'power3.inOut',coastal:'back.out(1.7)',bold:'expo.out'}[st];
let t0=0;
gsap.set('.slab',{scaleX:0});
if(full){
  gsap.set('.wipe',{xPercent:-130,skewX:st==='bold'?-12:0});
  tl.to('.wipe',{xPercent:0,duration:.6,ease:'power4.inOut',stagger:.09},0); t0=.55;
}else if(G.stack){
  tl.fromTo('.stack',{yPercent:-101},{yPercent:0,duration:.6,ease:'power3.inOut'},0); t0=.42;
}else if(G.split){
  tl.fromTo('.split',{xPercent:100},{xPercent:0,duration:.6,ease:'power4.inOut'},0); t0=.42;
}else{
  const L1=q('.l1'),L2=q('.l2');
  if(st==='luxe'){
    gsap.set(L1,{left:0,right:0,top:0,height:5});gsap.set(L2,{left:0,right:0,bottom:0,height:5});
    tl.fromTo('.line',{scaleX:0},{scaleX:1,duration:.55,ease:E},0);
    tl.fromTo('.panel',{clipPath:'inset(50%% 0%% 50%% 0%%)'},{clipPath:'inset(0%% 0%% 0%% 0%%)',duration:.5,ease:E},.25); t0=.5;
  }else if(st==='coastal'){
    gsap.set('.line',{display:'none'});
    tl.fromTo('.panel',{scale:.4,opacity:0},{scale:1,opacity:1,duration:.55,ease:E,transformOrigin:'left center'},0); t0=.25;
  }else{
    gsap.set(L1,{left:0,top:0,bottom:0,width:16});gsap.set(L2,{display:'none'});
    gsap.set(['.panel',L1],{opacity:0});
    tl.fromTo('.slab',{scaleX:0,transformOrigin:'left center'},{scaleX:1,duration:.3,ease:'power4.in'},0);
    tl.set(['.panel',L1],{opacity:1},.3);
    tl.set('.slab',{transformOrigin:'right center'},.3);
    tl.to('.slab',{scaleX:0,duration:.4,ease:'power4.out'},.31); t0=.36;
  }
}
q('.tx').forEach((e,i)=>tl.fromTo(e,{yPercent:st==='bold'?0:115,x:st==='bold'?-60:0,opacity:st==='luxe'?1:0},{yPercent:0,x:0,opacity:st==='luxe'||G.type!=='x'?1:1,duration:.55,ease:st==='luxe'?'power3.out':E},t0+i*.09));
q('.pop').forEach(e=>tl.fromTo(e,{scale:0,rotation:st==='coastal'?-25:0},{scale:1,rotation:0,duration:.55,ease:'back.out(2)'},t0));
if(q('.nx').length){tl.fromTo('.nx',{opacity:0},{opacity:1,duration:.2},t0);
  q('.roll').forEach((e,i)=>tl.fromTo(e,{y:0},{y:(-1.15*+e.dataset.n)+'em',duration:1.15+i*.12,ease:'power3.out'},t0));}
q('.item').forEach((e,i)=>{const at=Math.max(t0+.2,(G.item_at||[])[i]??t0+.35+i*.45);
  tl.fromTo(e,{opacity:0,x:-50},{opacity:1,x:0,duration:.45,ease:E},at);
  e.querySelectorAll('.roll').forEach((r,j)=>tl.fromTo(r,{y:0},{y:(-1.15*+r.dataset.n)+'em',duration:1+j*.12,ease:'power3.out'},at));
  if(e.querySelector('.ico'))tl.fromTo(e.querySelector('.ico'),{scale:0},{scale:1,duration:.45,ease:'back.out(2.4)'},at+.08);});
q('.bar').forEach((e,i)=>{const at=G.type==='bars'&&G.item_at?Math.max(t0+.2,G.item_at[i]):t0+.2+i*.18;
  tl.fromTo(e,{opacity:0},{opacity:1,duration:.25},at);
  tl.fromTo(e.querySelector('.fill'),{scaleX:0},{scaleX:1,duration:.9,ease:'power3.out'},at+.05);});
q('.rule').forEach(e=>tl.fromTo(e,{scaleX:0},{scaleX:1,duration:.6,ease:'power3.out'},t0+.25));
if(G.type==='wipe')tl.to(q('.wipe').reverse(),{xPercent:130,duration:.5,ease:'power4.in',stagger:.05},D-.62);
else if(G.type==='chapter'){tl.to('.full',{opacity:0,y:-40,duration:.25,ease:'power2.in'},D-.6);
  tl.to(q('.wipe').reverse(),{xPercent:130,duration:.5,ease:'power4.in',stagger:.05},D-.62);}
else if(G.stack){if(!G.stay)tl.to('.stack',{yPercent:-101,duration:.6,ease:'power3.inOut'},D-.6);}
else if(G.split){tl.to('.split',{xPercent:100,duration:.6,ease:'power4.inOut'},D-.6);}
else if(!full){
  if(st==='luxe')tl.to('.card',{opacity:0,duration:.35,ease:'power2.in'},D-.37);
  else if(st==='coastal')tl.to('.card',{scale:.85,opacity:0,duration:.28,ease:'back.in(1.6)',transformOrigin:'left center'},D-.3);
  else tl.to('.card',{x:-80,opacity:0,duration:.28,ease:'power3.in'},D-.3);}
tl.set({}, {}, D);
window.__timelines=window.__timelines||{};window.__timelines.root=tl;
"""


def write(k, g, d):
    os.makedirs(os.path.join(d, "fonts"), exist_ok=True)
    m, gc = k.m, k.brand["graphics"]; sc = k.brand["captions"]["highlight_color"] if m["style"] == "bold" else gc["accent_color"]
    shutil.copy(os.path.join(ROOT, "fonts", FONT_FILES[m["head_font"]]), os.path.join(d, "fonts", "head.ttf"))
    shutil.copy(os.path.join(ROOT, "fonts", FONT_FILES[m["body_font"]]), os.path.join(d, "fonts", "body.ttf"))
    shutil.copy(os.path.join(ROOT, "node_modules", "gsap", "dist", "gsap.min.js"), os.path.join(d, "gsap.min.js"))
    shutil.copy(os.path.join(ROOT, "motion", "style.css"), os.path.join(d, "style.css"))
    if g["type"] == "endcard" and k.logo(): shutil.copy(k.logo(), os.path.join(d, "logo.png"))
    data = {"type": g["type"], "dur": g["dur"], "style": m["style"], "item_at": g.get("item_at"), "split": g.get("layout") == "split", "stack": g.get("layout") == "stack", "stay": g.get("stay", False)}
    page = f"""<!doctype html><html><head><meta charset="utf-8"><title>{g['type']}</title><link rel="stylesheet" href="style.css"><style>
@font-face{{font-family:Head;src:url(fonts/head.ttf);font-weight:100 900}}@font-face{{font-family:Body;src:url(fonts/body.ttf);font-weight:100 900}}
:root{{--panel:{gc['panel_color'] if m['style'] != 'luxe' else m['bg']};--accent:{gc['accent_color']};--accent2:{sc};--text:{gc['text_color']};--hw:{m['head_weight']};--r:38px;--r2:{'99px' if m['style'] == 'coastal' else '0'}}}
#root{{width:{k.W}px;height:{k.H}px}}</style></head><body>
<div id="root" class="{m['style']}" data-composition-id="root" data-start="0" data-duration="{g['dur']}" data-width="{k.W}" data-height="{k.H}" data-fps="30">
<div class="scene clip" id="scene" data-start="0" data-duration="{g['dur']}" data-track-index="0">{build(k, g)}</div></div>
<script src="gsap.min.js"></script><script>{ANIM % {"g": json.dumps(data)}}</script></body></html>"""
    open(os.path.join(d, "index.html"), "w").write(page)


def render(items, brand_dir, fmt, lang, out):
    """Render every graphic (cached by content) and return [{**item, "file": path}]."""
    k = Kit(brand_dir, fmt, lang); os.makedirs(out, exist_ok=True)
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_RENDER_LOCK": "off"}
    def one(iv):
        i, g = iv; g = {**g, "dur": round(g.get("dur") or DUR[g["type"]], 3)}
        work = os.path.join(out, f"_build_{lang}{i}_{os.getpid()}"); shutil.rmtree(work, ignore_errors=True); write(k, g, work)
        h = hashlib.sha1((open(os.path.join(work, "index.html")).read() + open(os.path.join(work, "style.css")).read()).encode()).hexdigest()[:10]
        f = os.path.join(out, f"{g['type']}_{h}.mov")
        if not os.path.exists(f):
            tmp = os.path.join(work, "out.mov")
            r = subprocess.run([os.path.join(ROOT, "node_modules", ".bin", "hyperframes"), "render", work, "--format", "mov", "--fps", "30",
                                "-w", "2", "--quiet", "-o", tmp], env=env, capture_output=True, text=True)
            if r.returncode or not os.path.exists(tmp): raise SystemExit(f"{g['type']} failed:\n{r.stdout[-1500:]}{r.stderr[-1500:]}")
            os.replace(tmp, f)
        shutil.rmtree(work, ignore_errors=True); print("graphic", g["type"], os.path.basename(f), flush=True)
        return {**g, "file": f}
    with ThreadPoolExecutor(2) as ex: return list(ex.map(one, enumerate(items)))


if __name__ == "__main__":
    a = sys.argv; render(json.load(open(a[1])), a[2], a[3], a[4], a[5])
