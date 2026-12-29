"""Add the brand's standard spoken ending to a long-form edit, with a wipe over the join.

Usage: python add_ending.py work_dir [folder]      (after cut.py and the caption fixes, before compose.py)
The ending lives in the private project files, not in this public repo:
  /mnt/project-files/brands/<id>/ending/ending.mp4   clean footage, no text on it, sound already at -14 LUFS (it is not processed again)
  /mnt/project-files/brands/<id>/ending/ending.json  {"duration", "words": [...], "motion": [...]}  (times from the start of the ending)
Give a folder to try an ending that is not approved yet. Run it once per edit: it changes cut.mp4, timeline.json and plan.json, and refuses to run twice.
"""
import json, os, subprocess, sys

def main(work, src=None):
    J = lambda f: json.load(open(os.path.join(work, f)))
    job, tl, plan = J("job.json"), J("timeline.json"), J("plan.json")
    if plan.get("ending_added"): sys.exit("the ending has already been added to this edit")
    if job["format"] != "long": sys.exit("the standard ending is for long form only")
    d = src or os.path.join("/mnt/project-files/brands", job["brand"], "ending")
    if not os.path.exists(os.path.join(d, "ending.json")): sys.exit(f"no standard ending saved for {job['brand']}")
    end = json.load(open(os.path.join(d, "ending.json"))); cut = os.path.join(work, "cut.mp4"); tmp = os.path.join(work, "_with_ending.mp4")
    t0 = round(tl["duration"] * 30) / 30; W, H = job["size"]
    n = "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo"
    v = f"fps=30,scale={W}:{H},format=yuv420p,setsar=1"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", cut, "-i", os.path.join(d, "ending.mp4"), "-filter_complex",
        f"[0:v]{v},trim=duration={t0},setpts=PTS-STARTPTS[v0];[0:a]{n},apad,atrim=duration={t0}[a0];[1:v]{v}[v1];[1:a]aresample=48000:async=1:first_pts=0,aformat=channel_layouts=stereo[a1];[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]",
        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", tmp], check=True)
    os.replace(tmp, cut); up = lambda o, ks: {k: round(x + t0, 3) if k in ks else x for k, x in o.items()}
    plan.setdefault("breaks", []).append(len(tl["words"]) - 1)      # never join a caption across the cut
    tl["words"] += [up(w, ("s", "e")) for w in end["words"]]; tl["duration"] = round(t0 + end["duration"], 3)
    for g in plan.get("motion", []):        # clear the last graphic before the wipe
        if g.get("until", 0) > t0 - 0.7: g["until"] = round(t0 - 0.7, 3)
    plan["motion"] = plan.get("motion", []) + [{"type": "wipe", "at": t0 - 0.7, "dur": 1.4, "lead": 0}] + [up(g, ("at", "until")) for g in end["motion"]]
    plan["ending_added"] = True
    json.dump(tl, open(os.path.join(work, "timeline.json"), "w"), indent=1); json.dump(plan, open(os.path.join(work, "plan.json"), "w"), indent=1, ensure_ascii=False)
    print(f"ending added at {t0:.1f}s, total {tl['duration']:.1f}s")

if __name__ == "__main__": main(*sys.argv[1:3])
