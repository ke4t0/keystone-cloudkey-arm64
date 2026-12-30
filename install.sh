#!/bin/bash
# Experimental UCKP native ARM64 0.1.15 port. Run from a saved file as root.
# check | install UNUSED_IP/PREFIX GATEWAY PROTECT_IP --accept-research | start | status | stop
# Optional KS_DISK=/srv or /data or /mnt/data (use the same one each time).
# For a spare appliance on a trusted, isolated lab LAN only. No boot hooks.
# Requires a spare CloudKey, root SSH, 4 GiB disk, 1.65 GB free RAM and a
# separate Protect console. Reserve a free LAN IP outside DHCP. The switch
# must allow an additional MAC. Never expose the AI Key to the internet.
# Run check first. Example with Protect on the gateway:
# bash install.sh install 192.168.1.50/24 192.168.1.1 192.168.1.1 --accept-research
# Models are for non-commercial research. Review before downloading:
# https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS
# https://github.com/deepinsight/insightface#license
# Runtime: ghcr.io/seearms/keystone-aio (linux/arm64 manifest
# sha256:a619b868122ff942f030cdc3d3ef88f1cd7d0cddef72b1244a32aa1cd61ad311).
# CloudKey Python code: https://github.com/sdona49/keystone-cloudkey
# commit 4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd (Apache-2.0).
# Downloads are pinned. No automatic updates. The saved manage.sh accepts
# start, stop, status or verify. Stop removes the volatile unit and network
# namespace, retaining data. Back up the installation before deleting it.
# Logs: journalctl -u ks64-app -n 80 --no-pager
set -Eeuo pipefail
export LC_ALL=C
umask 022
fail(){ echo "ERROR $*" >&2; exit 1; }
N=ks64lab
A=ks64-app

U=/run/systemd/system
D=${KS_DISK:-}
if [[ -z $D ]]; then
 for d in /srv /data /mnt/data; do
   if mountpoint -q "$d"; then D=$d; break; fi
 done
fi
B=$D/keystone-arm64
R=$B/root
DL=$B/dl
IP=$(command -v ip || :)
info(){
 uname -m
 grep -E '^(MemTotal|MemAvailable):' /proc/meminfo
 for d in /srv /data /mnt/data; do
  if [[ -d $d ]]; then findmnt -no TARGET,FSTYPE,OPTIONS -T "$d" | cut -c1-100; df -h "$d" | tail -1; fi
 done
 for service in unifi unifi-protect; do echo "$service $(systemctl is-active "$service" || :)"; done
 echo "Selected disk: ${D:-none}"
}
base(){
 [[ $EUID == 0 ]] || fail 'Run as root'
 [[ $(uname -m) == aarch64 ]] && grep -Eiq '^UCKP[.]|UCK-G2-PLUS' /usr/lib/version /etc/board.info 2>/dev/null || fail 'Expected UCKP / aarch64. Check board identification.'
 [[ $D =~ ^/(srv|data|mnt/data)$ ]] && mountpoint -q "$D" || fail 'Need a separate mounted disk'
 [[ $(stat -c %u "$D") == 0 && ! -L $B ]] || fail 'Unsafe storage path'
 (( (8#$(stat -c %a "$D") & 0022) == 0 )) || fail 'Storage must not be writable by group or others'
 [[ -n $IP && -d /run/systemd/system ]] || fail 'Requires iproute2 and systemd'
}
route(){
 IF=$("$IP" -4 route show default | awk '/dev/{for(i=1;i<NF;i++)if($i=="dev"){print $(i+1);exit}}')
 [[ -n $IF ]] || fail 'No default IPv4 interface'
}
testnet() (
 local t=kgtest$$
 "$IP" netns add "$t"
 trap '"$IP" netns del "$t"' EXIT
 "$IP" link add link "$IF" name "$t" netns "$t" type macvlan mode bridge
 "$IP" netns exec "$t" ip link show "$t" >/dev/null
)
check(){
 base
 for cmd in python3 unshare chroot mount umount curl tar sha256sum flock findmnt; do command -v "$cmd" >/dev/null || fail "Missing $cmd"; done
 [[ ,$(findmnt -no OPTIONS -T "$D"), != *,noexec,* ]] || fail 'Disk has noexec. Binaries would fail.'
 unshare -m --propagation private true
 echo 'AArch64 host, private mounts available'
 route
 testnet
 echo "Network namespace and macvlan passed on $IF"
 for service in unifi unifi-protect; do
  if systemctl is-active --quiet "$service"; then fail "$service running. Use a spare device."; fi
 done
 awk '/MemAvailable:/{exit ($2<1650000)}' /proc/meminfo || fail 'Insufficient available RAM'
}
validate(){
 python3 - "$1" "$2" "$("$IP" -o -4 addr show dev "$IF" | awk 'NR==1{print $4}')" "$3" <<'PY'
import ipaddress as i,sys
a=i.IPv4Interface(sys.argv[1]); g=i.IPv4Address(sys.argv[2]); h=i.IPv4Interface(sys.argv[3])
n=h.network
p=i.IPv4Address(sys.argv[4])
if a.network!=n or g not in n or p not in n or p in {h.ip,a.ip,n.network_address,n.broadcast_address} or len({h.ip,a.ip,g,n.network_address,n.broadcast_address})!=5:
 sys.exit('Use a free IP and matching prefix, with gateway and separate Protect console on the same subnet')
PY
}
fetch(){
 local hash=$1 file=$DL/$1 url=$2
 shift 2
 if [[ -f $file ]] && echo "$hash  $file" | sha256sum -c --status; then return; fi
 curl --proto '=https' --retry 3 --connect-timeout 25 -fsSL "$@" "$url" -o "$file.part"
 echo "$hash  $file.part" | sha256sum -c --status || fail "Checksum mismatch for $hash"
 mv "$file.part" "$file"
}
download(){
 local token='' h f url app=4c6d2d1d0a12bfc442b80844edbfbf0043cfdfbd
 mkdir -p "$DL"
 echo 'Fetching pinned ARM64 runtime (Keystone AIO 0.1.15)'
 while read -r h; do
  if [[ -z $token ]] && ! echo "$h  $DL/$h" | sha256sum -c --status 2>/dev/null; then
   token=$(curl -fsSL --retry 3 'https://ghcr.io/token?service=ghcr.io&scope=repository:seearms/keystone-aio:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
  fi
  fetch "$h" "https://ghcr.io/v2/seearms/keystone-aio/blobs/sha256:$h" -H "Authorization: Bearer $token"
 done < "$B/layers"
 fetch e7a8d9f0a74fd57eb2d4e22c024f8e124807b41555dc73895c8fbfa9da1a42dd "https://github.com/sdona49/keystone-cloudkey/archive/$app.tar.gz"
 echo 'Fetching models for local inference'
 while read -r h f url; do
  if [[ $url == *.zip ]]; then
   if [[ ! -s $DL/face.zip ]]; then
    curl -fsSL --retry 3 --proto '=https' "$url" -o "$DL/face.tmp"
    mv "$DL/face.tmp" "$DL/face.zip"
   fi
   python3 - "$DL/face.zip" "$DL/$h" "${f##*/}" <<'PY'
import hashlib,sys,zipfile,os
z,out,n=sys.argv[1:]
with zipfile.ZipFile(z) as a:
 t=next(i for i in a.infolist() if i.filename.split('/')[-1]==n)
 if t.file_size>64000000: sys.exit("Unexpected model size")
 b=a.read(t)
 if hashlib.sha256(b).hexdigest()!=os.path.basename(out): sys.exit("Face model checksum mismatch")
 open(out,'wb').write(b)
PY
  else
   fetch "$h" "$url"
  fi
 done < "$B/models"
}
assemble(){
 local h f url site=$R/usr/local/lib/python3.12/site-packages
 mkdir "$R"
 while read -r h; do
  tar --numeric-owner --same-permissions --no-xattrs -xzf "$DL/$h" -C "$R" --exclude='var/lib/apt/lists/*'
 done < "$B/layers"
 mkdir "$B/source"
 tar -xzf "$DL/e7a8d9f0a74fd57eb2d4e22c024f8e124807b41555dc73895c8fbfa9da1a42dd" --no-same-owner --strip-components=1 -C "$B/source"
 for f in keystone keystone_perception; do mv "$site/$f" "$B/original-$f"; done
 cp -r "$B/source/src/keystone" "$B/source/packages/keystone-perception/src/keystone_perception" "$site/"
 cp "$B/source/docker/init-protect-db.sql" "$R/app/docker/"
 chmod 755 "$R/app/docker/aio-entrypoint.sh"
 mkdir -p "$R/data/state/models" "$R/dev/shm" "$R/sys/devices/system/cpu" "$R/proc"
 while read -r h f url; do install -D -m 644 "$DL/$h" "$R/data/state/models/$f"; done < "$B/models"
 chown -R 10001:10001 "$R/data/state"
 echo '127.0.0.1 localhost' > "$R/etc/hosts"
 cp -L /etc/resolv.conf "$R/etc/resolv.conf"
 cat > "$R/data/config.yaml" <<'CFG'
state_dir: /data/state
ffmpeg_path: /usr/bin/ffmpeg
controller:
  media_max_bytes: 67108864
device:
  hostname: keystone-g2plus
  sync_postgres_password: true
  psql_path: /usr/lib/postgresql/17/bin/psql
  postgres_admin_url: "postgresql:///postgres?host=/run/postgresql"
aiport:
  enabled: false
vision:
  provider: disabled
  max_frames: 1
stt:
  enabled: false
enhance:
  enabled: false
animal_reid:
  enabled: false
acceleration:
  enabled: false
embeddings:
  model: mobileclip2-s0
  auto_download: false
  lazy_text_model: true
  reverification: false
  threads: 4
  max_objects_per_event: 4
faces:
  enabled: true
  auto_download: false
  detector: scrfd_500m
  recognizer: w600k_mbf
  det_size: 320
  max_frames: 1
  threads: 2
lpr:
  enabled: true
  auto_download: false
  ocr_model: cct_xs_v2
  max_frames: 1
  threads: 2
web:
  enabled: true
  bind_host: 127.0.0.1
  port: 8088
CFG
 chown 0:10001 "$R/data/config.yaml"
 chmod 640 "$R/data/config.yaml"
 cat > "$B/launch" <<'LAUNCH'
#!/bin/bash
set -eu
cd "$(dirname "$0")"
read -r addr gw host < address
cd root
mount -t proc -o ro,nodev,nosuid,noexec proc proc
mount -t tmpfs -o nosuid,mode=755,size=2m tmpfs dev
mkdir dev/shm
mount -t tmpfs -o nodev,nosuid,size=128m,mode=1777 tmpfs dev/shm
for n in null zero full random urandom; do touch dev/$n; mount --bind /dev/$n dev/$n; done
ln -s /proc/self/fd dev/fd
for n in 0 1 2; do s=(stdin stdout stderr); ln -s /proc/self/fd/$n dev/${s[$n]}; done
mount --bind /sys/devices/system/cpu sys/devices/system/cpu
mount -o remount,bind,ro sys/devices/system/cpu
mount -t tmpfs -o nosuid,nodev,mode=1777,size=128m tmpfs tmp
exec chroot . /usr/bin/env -i PATH=/usr/lib/postgresql/17/bin:/usr/local/bin:/usr/bin:/usr/sbin:/bin LANG=C.UTF-8 HOME=/data/state PGDATA=/data/postgres KEYSTONE_CONFIG=/data/config.yaml KEYSTONE_STATE_DIR=/data/state KEYSTONE_DEVICE_SYNC_POSTGRES_PASSWORD=true KEYSTONE_DEVICE_POSTGRES_ADMIN_URL='postgresql:///postgres?host=/run/postgresql' KEYSTONE_CONTROLLER_HOST="$host" OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2 MALLOC_ARENA_MAX=2 PYTHONDONTWRITEBYTECODE=1 /usr/bin/tini -s -- /app/docker/aio-entrypoint.sh
LAUNCH
 chmod 700 "$B/launch"
}
verify(){
 python3 - "$R" <<'PY'
import os,sys,glob
r=sys.argv[1]
for pattern in ['usr/local/bin/python3.12','usr/bin/ffmpeg','usr/lib/postgresql/17/bin/postgres','usr/lib/postgresql/17/lib/vector.so','usr/local/lib/python*/site-packages/onnxruntime/capi/onnxruntime_pybind*.so','usr/bin/tini']:
 paths=glob.glob(r+'/'+pattern)
 if not paths: sys.exit('Missing '+pattern)
 for p in paths:
  b=open(p,'rb').read(20)
  if b[:6]!=b'\x7fELF\x02\x01' or b[18:20]!=b'\xb7\x00': sys.exit('Wrong architecture '+p)
  print('ARM64 OK',p)
PY
}
install64(){
 [[ $# == 4 && $4 == --accept-research ]] || fail 'install FREE_IP/PREFIX GATEWAY PROTECT_IP --accept-research'
 check
 validate "$1" "$2" "$3"
 if [[ -e $B ]]; then
  [[ $(stat -c %u:%a "$B") == 0:700 && -f $B/downloading && ! -e $R ]] || fail "Existing installation or partial extraction at $B. Inspect before continuing."
 else
  (( $(df -Pm "$D" | awk 'END{print $4}') >= 4096 )) || fail 'Need 4 GiB free'
  mkdir -m 700 "$B"
  touch "$B/downloading"
 fi
 echo "$1 $2 $3" > "$B/address"
 cat > "$B/layers" <<'LAYERS'
48fb00926fe468d83ca04ee6775f36350d17e0f328dfcb03aadb5de0c52ae3f6
b37b16754da2430b6225ca41d206fdf4b06d72f378fa321a86dc20ee5823f6d8
cb82b968e30a0eaf3f0c3a4e1a996dacd981119f68d33d1febff34c1122fb106
226fb6b313b12ce882faf519cb42d6e89f8063b552103e61753eb9573b63fd13
3984648245569e21cc1cf799442675d835db564263cf36ebd969072e6629df04
8b5856d098707de94dd17bf680483699124d9e0e3904ba16021650075b47eed5
a86201b49ba66f639f98d4e3a0b29fc3bd473b688cabccefb8c0625b86916ef0
0f0ec727d1c934a190b3bca72cdb8450af464e220295660747d7c8ead43b6610
a887d0c3ad944c11a63858eed04290ecefea56961bb41b3d47f2454637811dfa
4bb56ee52eecd7721731074d2f3c7f47ca14037ac6fa02368716c74ac73367c5
fe343fa0a77e273904210cdb3ceb04664742255d4b07fbce90e379d3429562d7
41bd9f1b9854d65f6f7c8adfe4a40b8306fcabb8f7c99e8187e1c0fe485d8f56
LAYERS
 cat > "$B/models" <<'MODELS'
13d20ebfa8a8f63890eb2727fe4dc63009ff970f43e0f7d9d2ed999659f70c8a mobileclip2-s0/vision_model.onnx https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx/resolve/99ca0cde6c76c0c56fcfeace07eb3a340ba17fc0/vision_model.onnx
4eac03c0dde9e1ed782b91ce9e50f2819e1f062eed0f19b9d4ca72154026cfee mobileclip2-s0/text_model_quantized.onnx https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx/resolve/99ca0cde6c76c0c56fcfeace07eb3a340ba17fc0/text_model_quantized.onnx
b556ac8c99757ffb677208af34bc8c6721572114111a6e0aaf5fa69ff0b8d842 mobileclip2-s0/tokenizer.json https://huggingface.co/felixhrdyn/mobileclip2-s0-onnx/resolve/99ca0cde6c76c0c56fcfeace07eb3a340ba17fc0/tokenizer.json
e5350bb2152eb44fa129b2438d1e39bbbf3c27accfe51cd893ce6e17d028d0b9 lpr/plate_yolox_tiny_640.onnx https://huggingface.co/faisalthaheem/open-lpr-models/resolve/aed0df35ec2891c5a90437041ebeadb592cc516b/onnx/plate_yolox_tiny_640.onnx
8031afb5fdc6b4d80462c9d542f1284ebd2cfddf5dbacd62609848d7e2855f44 lpr/cct_xs_v2_global.onnx https://github.com/ankandrew/fast-plate-ocr/releases/download/arg-plates/cct_xs_v2_global.onnx
5e4447f50245bbd7966bd6c0fa52938c61474a04ec7def48753668a9d8b4ea3a face/det_500m.onnx https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_sc.zip
9cc6e4a75f0e2bf0b1aed94578f144d15175f357bdc05e815e5c4a02b319eb4f face/w600k_mbf.onnx https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_sc.zip
MODELS
 download
 assemble
 verify
 install -m 700 "$0" "$B/manage.sh"
 mv "$B/downloading" "$B/ready"
 echo "Management script: $B/manage.sh"
}
unit(){
 cat > "$U/$A.service" <<UNIT
[Unit]
Description=Keystone ARM64 lab
[Service]
ExecStart=$IP netns exec $N $(command -v unshare) -m --propagation private $B/launch
KillMode=mixed
TimeoutStopSec=120
MemoryMax=1450M
Nice=8
OOMScoreAdjust=500
Restart=no
UNIT
}
health(){
 "$IP" netns exec "$N" curl -fsS --max-time 4 http://127.0.0.1:8088/metrics | grep '^keystone_adopted'
}
stop(){
 if [[ -f $U/$A.service ]]; then
  grep -Fq "private $B/launch" "$U/$A.service" || fail 'Unexpected service definition'
  systemctl stop "$A"
  rm -f "$U/$A.service"
  systemctl daemon-reload
 fi
 if [[ -e /run/netns/$N ]]; then "$IP" netns del "$N"; fi
 rm -f "$B/running"
}
start(){
 read -r addr gw host < "$B/address"
 validate "$addr" "$gw" "$host"
 if systemctl cat "$A.service" >/dev/null 2>&1 || [[ -e /run/netns/$N || -e $U/$A.service ]]; then fail 'Already running or name conflict'; fi
 "$IP" netns add "$N"
 trap 'stop' EXIT
 touch "$B/running"
 "$IP" link add link "$IF" name ks64lan netns "$N" type macvlan mode bridge
 "$IP" -n "$N" link set lo up
 "$IP" -n "$N" addr add "$addr" dev ks64lan
 "$IP" -n "$N" link set ks64lan up
 "$IP" -n "$N" route add default via "$gw"
 unit
 systemctl daemon-reload
 systemctl start "$A"
 for i in {1..90}; do
  sleep 5
  systemctl is-active --quiet "$A" || break
  if health 2>/dev/null; then
   trap - EXIT
   echo "Ready on $addr. Adopt from Protect at $host. Manual start after reboot."
   return
  fi
 done
 fail "Startup failed. See journalctl -u $A -n 80 --no-pager"
}
main(){
 local mode=${1:-check}
 case $mode in
 check) info; check; echo 'Host checks passed.'; return;;
 install|start|stop|status|verify) base;;
 *) fail 'Use check, install FREE_IP/PREFIX GATEWAY PROTECT_IP --accept-research, verify, start, status or stop';;
 esac
 exec 9>/run/ks64lab.lock
 flock -n 9 || fail 'Operation in progress'
 if [[ $mode == install ]]; then shift; install64 "$@"; check; start; return; fi
 [[ -f $B/ready && $(stat -c %u:%a "$B") == 0:700 ]] || fail 'No trusted installation here'
 case $mode in
 start) check; verify; start;;
 stop) [[ -f $B/running ]] || fail 'Not running'; stop; echo "Stopped. Files retained at $B";;
 status) systemctl is-active "$A" || :; health;;
 verify) verify;;
 esac
}
main "$@"
