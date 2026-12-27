"""Start an edit. Refuses to run until the brand and the format have been answered.

Usage: python new_job.py work_dir --brand tpg|lt|ssg --format short|long source.mov [more clips...]
Joins several clips of the same recording in the order given, sets the frame size for the format,
and writes work_dir/job.json (read by every later step), src.mp4 and audio.wav.
"""
import argparse, json, os, subprocess, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")

def probe(f):
    r = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f]))
    v = next(s for s in r["streams"] if s["codec_type"] == "video")
    rot = next((abs(int(d["rotation"])) for d in v.get("side_data_list", []) if "rotation" in d), 0)
    w, h = (v["height"], v["width"]) if rot in (90, 270) else (v["width"], v["height"])
    return w, h, float(r["format"]["duration"]), any(s["codec_type"] == "audio" for s in r["streams"])

def main():
    p = argparse.ArgumentParser(); p.add_argument("work"); p.add_argument("sources", nargs="+")
    p.add_argument("--brand", required=True, choices=sorted(d for d in os.listdir(os.path.join(ROOT, "brands")) if os.path.exists(os.path.join(ROOT, "brands", d, "brand.json"))))
    p.add_argument("--format", required=True, choices=["short", "long"])
    p.add_argument("--focus", type=float, default=0.5, help="0-1: where the speaker is across the frame, when cropping")
    a = p.parse_args(); os.makedirs(a.work, exist_ok=True)
    W, H = (1080, 1920) if a.format == "short" else (1920, 1080); parts, total, notes = [], 0, []
    for i, s in enumerate(a.sources):
        w, h, d, audio = probe(s); total += d
        if not audio: sys.exit(f"{s} has no sound: use it as b-roll, not as the main footage")
        if (w > h) != (W > H): notes.append(f"{os.path.basename(s)} is {w}x{h}, so a {a.format} crops it heavily. Check the framing with Simon.")
        out = os.path.join(a.work, f"_p{i}.mp4")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", s, "-map", "0:v:0", "-map", "0:a:0", "-vf",
                        f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-ow)*{a.focus}:(ih-oh)/2,fps=30,format=yuv420p,setsar=1",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "192k", out], check=True)
        parts.append(out)
    src = os.path.join(a.work, "src.mp4")
    if len(parts) == 1: os.replace(parts[0], src)
    else:
        lst = os.path.join(a.work, "_list.txt"); open(lst, "w").write("".join(f"file '{os.path.abspath(x)}'\n" for x in parts))
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", src], check=True)
        for x in parts + [lst]: os.remove(x)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", src, "-ac", "1", "-ar", "16000", os.path.join(a.work, "audio.wav")], check=True)
    if a.format == "short" and total > 180: notes.append(f"{total:.0f}s of footage for a short: ask which part to use.")
    json.dump({"brand": a.brand, "format": a.format, "size": [W, H], "sources": [os.path.basename(s) for s in a.sources], "source_seconds": round(total, 1)},
              open(os.path.join(a.work, "job.json"), "w"), indent=1)
    print(f"{a.brand} / {a.format}: {total:.1f}s ready in {src}"); [print("NOTE:", n) for n in notes]

if __name__ == "__main__": main()
