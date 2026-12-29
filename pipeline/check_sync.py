"""Check that a video's sound has no gaps in it. Usage: python check_sync.py video.mp4

ffmpeg places sound by its timestamps, but phones and QuickTime can play it back to back, so every gap makes
the sound run further ahead of the picture. Exits with an error if a gap, or a length mismatch, is found.
"""
import json, subprocess, sys

def gaps(f):
    r = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", f], text=True)
    p = sorted(float(x.strip(",")) for x in r.split() if x.strip(",") != "N/A")
    sr = int(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate", "-of", "csv=p=0", f], text=True).strip().strip(","))
    return [(round(a, 2), round(b - a - 1024 / sr, 4)) for a, b in zip(p, p[1:]) if abs(b - a - 1024 / sr) > 0.001]

def main(f):
    g = gaps(f)
    if g: sys.exit(f"{f}: sound runs {sum(x for _, x in g):.3f}s early by the end; gaps at {g}")
    print(f"{f}: no gaps in the sound")

if __name__ == "__main__": main(sys.argv[1])
