#!/bin/bash
# Makes a computer ready for new buildings: does what `showcase.py doctor` asks for. Can be run again at any time, what is there already stays as it is.
#   bash status/pipeline/setup.sh [python] [rust] [browser]        without a name: all three        PYTHON=/path/to/python3.13 takes a certain Python, also that of a virtual environment
# python   packages of requirements.txt; where the system's Python does not take packages (Debian, Ubuntu, Homebrew) they go into buildings/.venv, which showcase.py finds by itself
#          on Debian and Ubuntu also tesseract with Hebrew and English, for texts in scans and texts drawn as curves
# rust     the light baker, status/engine/crates/rt-bake (two or three minutes, 140 MB)
# browser  playwright and its Chromium, for the test pictures; on Debian and Ubuntu also the libraries it needs, where this may be done without a password
# Not done here, because it changes the computer itself: Python, Node, Rust and a C compiler. When one of them is missing, doctor says at the end how to get it.
set -euo pipefail
cd "$(dirname "$0")/../.."; repo=$PWD; pipe=status/pipeline; want=" ${*:-python rust browser} "; venv=$repo/buildings/.venv
new() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; }

py=${PYTHON:-}
if [ -z "$py" ]; then for p in "$venv/bin/python" python3 python3.13 python3.12; do if command -v "$p" >/dev/null && new "$p"; then py=$(command -v "$p"); break; fi; done; fi
if [ -z "$py" ] || ! new "$py"; then echo "Python 3.12 or newer is needed:"; python3 $pipe/showcase.py doctor || true; exit 1; fi
lacks() { "$py" - "$1" <<'PY'
import sys; sys.path.insert(0, "status/pipeline/lib"); import doctor
sys.exit(0 if any(l.state in ("missing", "later") for l in {"python": doctor.python, "rust": doctor.rust, "browser": doctor.browser}[sys.argv[1]]() if l.what != "Python") else 1)
PY
}

if [[ $want == *" python "* ]] && lacks python; then
  if ! "$py" -c 'import os, sys, sysconfig; sys.exit(sys.prefix == sys.base_prefix and os.path.exists(os.path.join(sysconfig.get_path("stdlib"), "EXTERNALLY-MANAGED")))' || ! "$py" -m pip --version >/dev/null 2>&1; then
    echo "== packages go into buildings/.venv: this Python belongs to the system"; "$py" -m venv "$venv"; py=$venv/bin/python
  fi
  echo "== Python packages"; "$py" -m pip install --disable-pip-version-check -r $pipe/requirements.txt
fi
if [[ $want == *" python "* ]] && ! tesseract --list-langs 2>/dev/null | grep -qx heb && command -v apt-get >/dev/null; then # not needed for CAD drawings whose texts are texts
  echo "== reader for texts that are pictures or curves (tesseract, Hebrew and English)"; as=; [ "$(id -u)" = 0 ] || as="sudo -n"
  if [ -z "$as" ] || sudo -n true 2>/dev/null; then ($as apt-get update -qq && $as apt-get install -y -qq tesseract-ocr tesseract-ocr-heb tesseract-ocr-eng >/dev/null) || echo "   not installed; go on without it"; else echo "   needs a password: sudo apt-get install tesseract-ocr tesseract-ocr-heb tesseract-ocr-eng"; fi
fi
if [[ $want == *" rust "* ]] && command -v cargo >/dev/null && lacks rust; then
  echo "== light baker"; at=$("$py" -c 'import sys; sys.path.insert(0, "status/pipeline/lib"); import steps; print(steps.target())'); (cd status/engine && CARGO_TARGET_DIR=$at cargo build --release -p rt-bake)
fi
if [[ $want == *" browser "* ]] && command -v node >/dev/null && lacks browser; then
  echo "== browser for the test pictures"; if ! node -e 'require("playwright")' 2>/dev/null && [ ! -d "$(npm root -g)/playwright" ]; then npm install -g playwright || npm install --prefix status/tools --no-save --no-package-lock playwright; fi
  cli=status/tools/node_modules/playwright/cli.js; [ -f $cli ] || cli=$(npm root -g)/playwright/cli.js; node "$cli" install chromium
  if lacks browser && command -v apt-get >/dev/null; then                                       # it is there and does not start: a bare system
    echo "== libraries of the browser"; if [ "$(id -u)" = 0 ]; then node "$cli" install-deps chromium || true; elif sudo -n true 2>/dev/null; then sudo -n env "PATH=$PATH" node "$cli" install-deps chromium || true; fi
  fi
fi
echo; "$py" $pipe/showcase.py doctor
