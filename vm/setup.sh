#!/usr/bin/env bash
# Runs ON THE VM, called by .github/workflows/deploy_vm.yml with the code archive already
# copied to /tmp/blobbyworld-code.tar.gz. Idempotent: safe to run on every deploy.
#   code  -> $ROOT/blobbyworld        (replaced each deploy; logs/ is a link into data)
#   data  -> $ROOT/blobbyworld-data   (venv, media library, token.json, state, reports, logs)
# Registers the project with the VM's job control (/etc/vijay/projects.conf, owner vm) and
# installs vm/50-blobbyworld.cron, then rebuilds the crontab with `vijayctl apply`.
set -euo pipefail
set -a; . /etc/vijay/trading.env 2>/dev/null || true; set +a
ROOT=${VIJAY_PROJECTS_ROOT:-/home/opc}
APP=$ROOT/blobbyworld
DATA=$ROOT/blobbyworld-data
SHA=${1:-unknown}
[ "$(id -un)" != root ] || { echo "run as opc, not root" >&2; exit 1; }

mkdir -p "$DATA/media" "$DATA/logs" "$DATA/reports"
chmod 700 "$DATA"

# 1. code
NEW=$(mktemp -d "$ROOT/.blobbyworld.new.XXXXXX")
tar xzf /tmp/blobbyworld-code.tar.gz -C "$NEW"
rm -f /tmp/blobbyworld-code.tar.gz
ln -sfn "$DATA/logs" "$NEW/logs"
echo "$SHA" > "$NEW/.deployed_commit"
rm -rf "$ROOT/.blobbyworld.old"
[ -d "$APP" ] && mv "$APP" "$ROOT/.blobbyworld.old"
mv "$NEW" "$APP"
rm -rf "$ROOT/.blobbyworld.old"
echo "code at $APP ($SHA)"

# 2. python venv with only what weekly_run.py needs
if [ ! -x "$DATA/venv/bin/python" ]; then
  PY=$(command -v python3.12 || command -v python3.11 || command -v python3)
  "$PY" -m venv "$DATA/venv"
fi
"$DATA/venv/bin/pip" install -q --upgrade pip
"$DATA/venv/bin/pip" install -q google-api-python-client google-auth google-auth-oauthlib
command -v ffmpeg >/dev/null || "$DATA/venv/bin/pip" install -q imageio-ffmpeg
# sing-along words heard from each song (pipeline/make_lyrics.py); the weekly run
# still works without it, just with no automatic sing-along versions
if "$DATA/venv/bin/pip" install -q faster-whisper; then
  HF_HOME="$DATA/models" "$DATA/venv/bin/python" -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8'); print('lyrics model ready')" \
    || echo "WARNING: lyrics model not downloaded yet; the weekly run will try again"
else
  echo "WARNING: faster-whisper did not install; no automatic sing-along words"
fi
"$DATA/venv/bin/python" -c "import sys; sys.path.insert(0, '$APP/pipeline'); import weekly_run; weekly_run.ffmpeg_exe(); print('weekly_run ready, ffmpeg ok')"

# 3. job control: project owner vm, cron file, crontab
CONF=/etc/vijay/projects.conf
if [ -f "$CONF" ] && ! awk '!/^#/ {print $1}' "$CONF" | grep -qx blobbyworld; then
  printf '%-31s %-8s %s\n' blobbyworld vm - | sudo -n tee -a "$CONF" >/dev/null
  echo "registered blobbyworld in $CONF (owner vm)"
fi
sudo -n install -m 644 "$APP/vm/50-blobbyworld.cron" /opt/vijay/cron/50-blobbyworld.cron
/opt/vijay/bin/vijayctl apply
crontab -l | grep -F 'pipeline/weekly_run.py' || { echo "weekly job is not in the crontab" >&2; exit 1; }
[ -s "$DATA/token.json" ] && echo "YouTube sign-in: present" || echo "YouTube sign-in: MISSING (see docs/VM_WEEKLY_RUN.md)"
echo "media library: $(ls "$DATA/media" | wc -l) file(s)"
