#!/bin/sh
# Maakt js/folie3d.min.js: js/folie3d.js met alleen de gebruikte delen van three.js, verkleind.
# Draai dit na elke wijziging in js/folie3d.js, en daarna python3 build.py. Nodig: Node (npx).
set -e
cd "$(dirname "$0")/.."
DRIE=./js/vendor/three-0.187.0
SOM=$(python3 -c "import hashlib;print(hashlib.sha1(open('js/folie3d.js','rb').read()).hexdigest())")
npx --yes esbuild@0.25.12 js/folie3d.js --bundle --minify --format=esm --target=es2020 \
  --alias:three=$DRIE/three.module.js --alias:three/addons=$DRIE/addons \
  --banner:js="/* Gemaakt met tools/bundel3d.sh uit js/folie3d.js ($SOM) en three.js 0.187.0 (MIT). */" \
  --outfile=js/folie3d.min.js
