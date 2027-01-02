#!/bin/bash
# Local checks only. No network, root privileges, systemd changes or downloads.
set -euo pipefail
cd "$(dirname "$0")/.."
for file in *.sh tests/*.sh; do bash -n "$file"; done
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
sed '$d' install.sh > "$tmp/base"
sed '$d' keystone-aiport.sh > "$tmp/addon"
sed -n '/^ cat > .*config.yaml.*CFG/,/^CFG$/p' install.sh | sed '1d;$d' > "$tmp/config"
(
 source "$tmp/base"
 IP=$tmp/ip
 IF=eth0
 printf '%s\n' '#!/bin/sh' 'echo "2: eth0 inet 192.0.2.10/24"' > "$IP"
 chmod +x "$IP"
 validate 192.0.2.20/24 192.0.2.1 192.0.2.1
 validate 192.0.2.20/24 192.0.2.1 192.0.2.5
 for a in 192.0.2.10/24 192.0.2.1/24 192.0.2.255/24 192.0.2.20/23; do
  if validate "$a" 192.0.2.1 192.0.2.5 2>/dev/null; then exit 1; fi
 done
)
(
 source "$tmp/addon"
 patch "$tmp/config" "$tmp/after"
 grep -q 'detector_variant: yolox_tiny' "$tmp/after"
 if patch "$tmp/after" "$tmp/bad" 2>/dev/null; then exit 1; fi
)
echo 'Syntax, address validation and AI Port config checks passed.'
python3 tools/build-launcher.py --check
bash -s -- --help < run.sh | grep -q 'Usage: run.sh'
sed 's/^# Experimental UCKP/# Changed UCKP/' run.sh > "$tmp/corrupt"
if bash "$tmp/corrupt" --help >/dev/null; then echo 'Corruption test failed'; exit 1; fi
echo 'Launcher checks passed.'
(
 sed 's|</dev/tty||g' tools/menu.sh > "$tmp/menu"
 source "$tmp/menu"
 for answer in y Y yes Yes YES; do confirm 'Test' <<< "$answer"; done
 if confirm 'Test' <<< no >/dev/null; then exit 1; fi
 confirm 'Test' <<< $'invalid\ny' >/dev/null
)
echo 'Confirmation tests passed.'
python3 tests/low-power.py
python3 -B tests/transcription.py "$tmp/after"
python3 -B tests/adaptive-check.py
python3 -B tests/plate-check.py
python3 -B tests/vision-check.py
python3 -B tests/backport-check.py
python3 -B tests/quality-check.py
python3 -B tests/probe-check.py
python3 -B tests/reid-check.py
