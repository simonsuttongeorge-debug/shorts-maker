# shorts-maker

Edits Simon's talking-head footage into branded videos: vertical shorts (1080x1920) and long form
(1920x1080), for `tpg` (Tenerife Property Group), `lt` (Local Tenerife) and `ssg` (Simon Sutton George).

## Pipeline
1. `setup.sh` - Python deps, motion graphics engine (HyperFrames + GSAP, Node 22+), segmentation model
2. `pipeline/new_job.py work --brand tpg|lt|ssg --format short|long clip.mov` - refuses to start without both answers
3. `pipeline/transcribe.py work/audio.wav small.en` - word timings -> `words.json` (uses the copy in the project files if there is one, otherwise downloads it: allow huggingface.co and us.aws.cdn.hf.co)
4. write `work/edit.json`, then `pipeline/cut.py work/src.mp4 work/edit.json work` -> `cut.mp4` + `timeline.json`
5. write `work/plan.json`: see the docstrings in `pipeline/compose.py` (timing) and `pipeline/motion.py` (graphic types)
6. `pipeline/look.py items.json brands/<id> long|short en sheet.jpg --bg frame.jpg` - fast stills of the graphics
7. `pipeline/compose.py work en out.mp4 [--preview]` - captions, b-roll, motion graphics, end card
   It ends with `pipeline/check_sync.py`, which fails if the soundtrack has gaps: phones play across them, so lip sync drifts
8. `pipeline/sheet.py` - contact sheet for checking shorts

`pipeline/render.py` still works alone for the older plans with `graphics` (pin, chip); compose.py calls it for
shorts to draw the captions and the title behind the head.

## Brands
`brands/<id>/brand.json` holds colours, fonts, logo files, end card text, motion style and Blotato account IDs.
Motion styles: `luxe` (TPG: black, thin gold rules), `coastal` (LT: rounded, bouncy, blue and white text; yellow only in the logo), `bold` (SSG: red slab reveals).
Private brand files, such as the SSG portrait, are not kept here: they are read from `/mnt/project-files/brands/<id>/`.

Fonts are from Google Fonts (SIL Open Font License). HyperFrames is Apache 2.0. GSAP uses its own free licence.
