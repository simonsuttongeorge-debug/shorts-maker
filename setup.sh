#!/usr/bin/env bash
# One-time setup per session: Python deps + segmentation model.
set -e
cd "$(dirname "$0")"
pip install --break-system-packages -q faster-whisper mediapipe opencv-python-headless pillow numpy fonttools
npm install --silent --no-audit --no-fund   # motion graphics engine (HyperFrames + GSAP); needs Node 22+
# libass can't pick a weight from a variable font, so make a fixed Montserrat Black for long-form captions
mkdir -p fonts/static
[ -f fonts/static/Montserrat-Black.ttf ] || python3 -m fontTools.varLib.instancer 'fonts/Montserrat%5Bwght%5D.ttf' wght=900 --update-name-table -o fonts/static/Montserrat-Black.ttf
# MediaPipe (title behind the head) needs libEGL, which some machines don't have
ldconfig -p | grep -q libEGL.so.1 || (apt-get install -y -q libegl1 libgles2 || (apt-get update -q && apt-get install -y -q libegl1 libgles2)) >/dev/null
mkdir -p models
[ -f models/selfie_multiclass.tflite ] || curl -sSfLo models/selfie_multiclass.tflite \
  https://storage.googleapis.com/mediapipe-models/image_segmenter/selfie_multiclass_256x256/float32/latest/selfie_multiclass_256x256.tflite
echo "shorts-maker ready"
