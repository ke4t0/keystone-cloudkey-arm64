#!/bin/bash
# Persist a copy so the boot registration can be restored after firmware updates.
set -euo pipefail
base=/data/keystone-arm64
[[ $EUID == 0 && -f $base/ready && -x $base/manage.sh && $(stat -c %u:%a "$base") == 0:700 ]] || {
 echo "Requires an existing root-owned /data/keystone-arm64 installation" >&2
 exit 1
}
if [[ ! "$0" -ef "$base/enable-boot.sh" ]]; then
 install -m 700 "$0" "$base/enable-boot.sh"
fi
cat > "$base/keystone-boot.service" <<'UNIT'
[Unit]
Description=Keystone ARM64 Automatic Startup
After=network-online.target
Wants=network-online.target
RequiresMountsFor=/data/keystone-arm64
StartLimitIntervalSec=900
StartLimitBurst=5

[Service]
Type=oneshot
Environment=KS_DISK=/data
ExecCondition=/bin/bash -c '! systemctl is-active --quiet ks64-app.service'
ExecStartPre=/bin/sleep 60
ExecStart=/bin/bash /data/keystone-arm64/manage.sh start
TimeoutStartSec=600
Restart=on-failure
RestartSec=30
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
UNIT
install -m 644 "$base/keystone-boot.service" /etc/systemd/system/keystone-boot.service
systemctl daemon-reload
systemctl enable keystone-boot.service
systemctl is-enabled keystone-boot.service
