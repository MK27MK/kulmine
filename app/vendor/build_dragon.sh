#!/bin/sh
# Builds `dragon.js` and `dragon.css` beside this file: Dragon (github.com/MK27MK/dragon), the tiling engine of the KB screen, in one
# module with the React it draws with. kulmine has no build step, so git holds the result. To update Dragon, change COMMIT and run
# this script. It needs git and npm.
set -eu
COMMIT=dee52c1
VENDOR=$(cd "$(dirname "$0")" && pwd)
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

git clone --quiet https://github.com/MK27MK/dragon "$WORK/dragon"
git -C "$WORK/dragon" checkout --quiet "$COMMIT"
cd "$WORK"
npm init --yes >/dev/null
npm install --silent --no-audit --no-fund react@19.2.4 react-dom@19.2.4 esbuild@0.25.12
cat >entry.js <<'ENTRY'
export {createElement} from "react";
export {createRoot} from "react-dom/client";
export {DragonReact, NO_HOST, animateLayout, startTileDrag} from "./dragon/src/index.ts";
ENTRY
npx esbuild entry.js --bundle --minify --format=esm --jsx=automatic --target=es2022 --legal-comments=inline \
  --define:process.env.NODE_ENV='"production"' --outfile="$VENDOR/dragon.js"
cp dragon/src/dragon.css "$VENDOR/dragon.css"
