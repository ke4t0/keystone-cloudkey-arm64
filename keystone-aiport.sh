#!/bin/bash
# Add AI Port to an existing /data Keystone ARM64 v0.1.15 installation.
# Usage: bash keystone-aiport.sh enable | status | diagnose | disable
set -Eeuo pipefail
umask 077
B=/data/keystone-arm64
R=$B/root
C=$R/data/config.yaml
S=$B/aiport-change
P=/usr/local/bin/python3.12
U=ks64-app.service
H=427cc366d34e27ff7a03e2899b5e3671425c262ea2291f88bb942bc1cc70b0f7
fail(){ echo "$*" >&2; exit 1; }
api(){ ip netns exec ks64lab curl -fsS --max-time 5 http://127.0.0.1:8088/api/status; }
report(){
 api | python3 -c '
import sys,json
s=json.load(sys.stdin)
a=s["aiport"]
print("AI Key control:",s["control"]["connected"],"Search:",s["search"]["connected"])
for k in ("enabled","model","mac","detectorProvider","adopted","connected","authenticated","totalSmartEvents","lastError"):
 if k in a: print("AI Port",k,a[k])
'
}
healthy(){
 api | python3 -c '
import sys,json
s=json.load(sys.stdin)
a=s["aiport"]
sys.exit(0 if s["control"]["connected"] and s["search"]["connected"] and a["enabled"] and a.get("detectorProvider") not in (None,"unknown","unloaded") else 1)'
}
patch(){
 python3 - "$1" "$2" <<'PY'
import sys,re,pathlib
src,dst=map(pathlib.Path,sys.argv[1:])
s=src.read_text()
block="""aiport:
  enabled: true
  hostname: keystone-aiport
  mgmt_port: 443
  detector_variant: yolox_tiny
  detector_model_dir: /opt/ks64-aiport
  detector_auto_download: false
  detector_threads: 2
  detect_fps: 1.0
  analyze_keyframes_only: true
  analyze_max_width: 640
  snapshot_max_width: 0
  audio_vad_enabled: false
  audio_alarms_enabled: false
  package_enabled: false
"""
if len(re.findall(r"^aiport:",s,re.M))!=1: sys.exit("Expected one aiport section")
s,n=re.subn(r"(?m)^aiport:[ \t]*\n  enabled: false[ \t]*\n(?=\S|\Z)",block,s)
if n!=1: sys.exit("Expected original disabled AI Port section. No changes made.")
dst.write_text(s)
PY
}
caps(){ chroot "$R" /usr/sbin/getcap "$P"; }
restore(){
 [[ -f $S/before && -f $S/after ]] || fail "Missing backup."
 if ! cmp -s "$C" "$S/after" && ! cmp -s "$C" "$S/before"; then
  fail "Configuration changed since activation. Original saved in $S/before. Refusing to overwrite edits."
 fi
 install -o 0 -g 10001 -m 640 "$S/before" "$C.ks64tmp"
 mv -f "$C.ks64tmp" "$C"
 if [[ -f $S/added-cap ]] && [[ $(caps) == *cap_net_bind_service=ep ]]; then
  chroot "$R" /usr/sbin/setcap -r "$P"
 fi
 systemctl restart "$U"
 mv "$S" "$B/aiport-backup-$(date +%s)"
 echo "Original configuration restored. Allow 30 seconds for AI Key startup."
}
rollback(){
 local rc=$?
 trap - EXIT
 echo "Activation failed. Review service logs locally." >&2
 restore
 exit "$rc"
}
enable(){
 [[ ! -e $S ]] || fail "Existing change found. Use status or disable."
 systemctl is-active --quiet "$U" || fail "Start Keystone first."
 api | python3 -c '
import json,sys
s=json.load(sys.stdin)
if s["version"]!="0.1.15" or s["aiport"]["enabled"] or not s["control"]["connected"] or not s["search"]["connected"]:
 sys.exit("Requires connected Keystone 0.1.15 with AI Port off.")'
 ip netns exec ks64lab python3 -c 'import socket;s=socket.socket();s.bind(("0.0.0.0",443));s.close()' || fail "TCP 443 unavailable in ks64lab."
 [[ -f $R$P && ! -L $R$P && $(stat -c %u "$R$P") == 0 ]] || fail "Unexpected interpreter."
 local current work
 current=$(caps)
 [[ -z $current || $current == "$P cap_net_bind_service=ep" ]] || fail "Unexpected file capabilities: $current"
 work=$(mktemp -d "$B/aiport-stage.XXXXXX")
 trap "rm -rf -- '$work'" EXIT
 cp "$C" "$work/before"
 patch "$C" "$work/after"
 echo "Downloading YOLOX Tiny from the upstream YOLOX release."
 curl --proto '=https' --retry 3 -fsSL --max-time 240 -o "$work/model" https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.onnx
 echo "$H  $work/model" | sha256sum -c -
 install -d -m 755 "$R/opt/ks64-aiport"
 install -m 644 "$work/model" "$R/opt/ks64-aiport/yolox_tiny.onnx"
 rm "$work/model"
 cmp -s "$C" "$work/before" || fail "Config changed during staging."
 mv "$work" "$S"
 trap rollback EXIT
 if [[ -z $current ]]; then
  touch "$S/added-cap"
  chroot "$R" /usr/sbin/setcap cap_net_bind_service=ep "$P"
  [[ $(caps) == *cap_net_bind_service=ep ]] || fail "Capability check failed."
 fi
 install -o 0 -g 10001 -m 640 "$S/after" "$C.ks64tmp"
 mv -f "$C.ks64tmp" "$C"
 systemctl restart "$U"
 echo "Waiting for the AI Key and AI Port. Allow up to three minutes."
 for n in {1..36}; do
  sleep 5
  systemctl is-active --quiet "$U" || break
  if healthy 2>/dev/null && ip netns exec ks64lab python3 -c 'import socket;socket.create_connection(("127.0.0.1",443),2).close()' 2>/dev/null; then
   trap - EXIT
   report
   echo "AI Port is listening. Adoption in Protect is separate."
   return
  fi
 done
 fail "Startup checks failed."
}
diagnose(){
 echo 'Keystone AI Port diagnostics (read only)'
 systemctl is-active "$U" || :
 if [[ -d $S ]]; then
  echo 'Previous AI Port change found. Do not reinstall.'
  if cmp -s "$S/after" "$C"; then echo 'Configuration matches AI Port change.'; fi
  if cmp -s "$S/before" "$C"; then echo 'Configuration matches backup.'; fi
 else
  echo 'No AI Port change marker.'
 fi
 if [[ -f $C ]]; then
  awk '/^aiport:/{a=1;next} /^[^[:space:]]/{a=0} a && /^  (enabled|mgmt_port|detector_variant):/{print}' "$C"
 fi
 echo 'Keystone Python capabilities (empty before activation is normal):'
 caps || echo 'getcap failed'
 df -h "$B" | tail -1
 if [[ -f $R/opt/ks64-aiport/yolox_tiny.onnx ]]; then
  echo "$H  $R/opt/ks64-aiport/yolox_tiny.onnx" | sha256sum -c - || :
 else
  echo 'YOLOX Tiny has not been staged.'
 fi
 if [[ -e /run/netns/ks64lab ]]; then
  ip netns exec ks64lab python3 -c '
import socket
s=socket.socket()
s.settimeout(2)
print("Namespace TCP 443:", "listening" if s.connect_ex(("127.0.0.1",443))==0 else "no local listener")' || :
  report || echo 'Could not read Keystone status.'
 else
  echo 'Keystone namespace missing. Check the AI Key service.'
 fi
 echo 'Recent startup messages from this boot:'
 journalctl -b -u "$U" --no-pager -o cat | grep -Ei 'AI Port management|AI Port failed|PermissionError|Permission denied|cannot open shared object|FileNotFoundError|ModuleNotFoundError|MemoryError|oom-kill|failed with result|address already in use|YOLOX.*(error|failed)|^ValueError:' | tail -12 || :
}
main(){
 [[ $EUID == 0 && -f $B/ready && $(stat -c %u:%a "$B") == 0:700 ]] || fail "Run as root on the installed CloudKey."
 case ${1:-status} in
 diagnose) diagnose; return;;
 status) report; return;;
 enable|disable) ;;
 *) fail "Use enable, status, diagnose or disable";;
 esac
 exec 9>/run/ks64lab.lock
 flock -n 9 || fail "Keystone management is busy."
 [[ ! -e $B/stt-before.yaml ]] || fail "Use stt-off before changing AI Port."
 [[ ! -d $B/low-power-backup ]] || fail "Use low-power-off to restore Tiny before changing AI Port."
 if [[ $1 == enable ]]; then enable; else restore; fi
}
main "$@"
