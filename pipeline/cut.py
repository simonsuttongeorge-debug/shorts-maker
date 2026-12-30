"""Cut a clip down to the kept segments and remap word timings onto the new timeline.

Usage: python cut.py src.mp4 edit.json out_dir
edit.json may set "punch" (e.g. 1.06) with "size": [w, h] for long form. It needs "segments": [[start,end],...] in source seconds and "words": [{w,s,e}] in source seconds.
A segment may be [start, end, pause]: holds its last frame for "pause" seconds over room tone, so a word cut out of
running speech ends naturally. That needs "room": the source second where at least that much room tone starts.
Writes out_dir/cut.mp4 (1080x1920, loudness-normalised) and out_dir/timeline.json (words in output seconds).
"""
import json, subprocess, sys, os

def main(src, edit_path, out):
    ed = json.load(open(edit_path))
    # snap to the 30fps grid so video and audio lengths match exactly (no caption drift)
    segs = [[round(s * 30) / 30, round(e * 30) / 30] for s, e, *_ in ed["segments"]]
    holds = [round((x[2] if len(x) > 2 else 0) * 30) / 30 for x in ed["segments"]]
    os.makedirs(out, exist_ok=True)
    # Render each segment separately, then concat. A single filter graph with many
    # trims of a 1080x1920 source runs out of memory on small machines (SIGKILL).
    tmp = os.path.join(out, "_segs"); os.makedirs(tmp, exist_ok=True)
    lst = []
    for i, (s, e) in enumerate(segs):
        d = e - s; h = holds[i]; n = round(d * 30) * 1600
        f = os.path.join(tmp, f"s{i:03d}.mp4")
        # long form: "punch": 1.06 in edit.json zooms every other piece slightly to hide the jump cuts
        z = ed.get("punch", 1) if i % 2 else 1
        vf = [f"crop=trunc(iw/{z}/2)*2:trunc(ih/{z}/2)*2:(iw-ow)/2:(ih-oh)*0.35,scale={ed['size'][0]}:{ed['size'][1]}"] if z != 1 else []
        if h: vf.append(f"fps=30,trim=end_frame={round(d * 30)},tpad=stop_mode=clone:stop_duration={h}")
        af = f"aresample=48000:async=1:first_pts=0,afade=t=in:d=0.02,afade=t=out:st={max(d-0.03,0):.3f}:d=0.03,apad,atrim=end_sample={n}"
        room = ["-ss", f"{ed['room']}", "-t", f"{h + 0.05:.3f}", "-i", src] if h else []
        snd = ["-filter_complex", f"[0:a:0]{af},asetpts=N/SR/TB[a];[1:a:0]aresample=48000,afade=t=in:d=0.01,atrim=end_sample={round(h * 30) * 1600},asetpts=N/SR/TB[b];[a][b]concat=n=2:v=0:a=1[o]", "-map", "0:v:0", "-map", "[o]"] if h else ["-af", af]
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{s:.3f}", "-t", f"{d:.3f}", "-i", src, *room, *(["-vf", ",".join(vf)] if vf else []),
                        # sound padded and trimmed to exactly the picture length: any shortfall leaves a gap in the track, and phones then play the sound early
                        *snd,
                        "-r", "30", "-frames:v", str(round((d + h) * 30)), "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                        "-c:a", "pcm_s16le", "-ar", "48000", f.replace(".mp4", ".mov")], check=True)
        lst.append(f"file '{os.path.abspath(f.replace('.mp4', '.mov'))}'")
    open(os.path.join(tmp, "list.txt"), "w").write("\n".join(lst) + "\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", os.path.join(tmp, "list.txt"),
                    "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000:async=1:first_pts=0",
                    "-c:a", "aac", "-b:a", "192k", os.path.join(out, "cut.mp4")], check=True)
    # remap words
    out_words, offset, seg_index = [], 0.0, []
    for i, (s, e) in enumerate(segs):
        for w in ed["words"]:
            mid = (w["s"] + w["e"]) / 2
            if s <= mid < e:
                out_words.append({**w, "s": round(max(w["s"], s) - s + offset, 3), "e": round(min(w["e"], e) - s + offset, 3), "seg": i})
        seg_index.append([round(offset, 3), round(offset + e - s + holds[i], 3)])
        offset += e - s + holds[i]
    json.dump({"duration": round(offset, 3), "segments": seg_index, "words": out_words}, open(os.path.join(out, "timeline.json"), "w"), indent=1)
    print("duration", round(offset, 2), "words", len(out_words))

if __name__ == "__main__":
    main(*sys.argv[1:4])
