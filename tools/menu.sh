# The embedded scripts have already been verified and staged in $stage.
launch(){
 local base=/data/keystone-arm64 choice=${1:-menu} addr gw host answer
 export KS_DISK=/data
 if [[ $choice == --help ]]; then
  echo 'Usage: run.sh [menu|check|install|status|verify|start|boot|aiport-status|aiport-enable|aiport-disable]'
  return
 fi
 [[ $EUID == 0 ]] || { echo 'Run as root on your CloudKey.' >&2; return 1; }
 if [[ $choice == menu ]]; then
  echo 'Keystone ARM64 | CloudKey Gen2 Plus'
  if [[ -f $base/ready ]]; then
   echo 'Existing install detected. No reinstall.'
   echo '1) AI Key status    2) Start AI Key    3) Enable startup at boot'
   echo '4) AI Port status   5) Enable AI Port  6) Disable AI Port'
  else
   echo '7) Check requirements    8) Fresh installation or resume downloads'
  fi
  read -r -p 'Selection (Enter to quit): ' choice </dev/tty
 fi
 case $choice in
  ''|q) return 0;;
  7|check) bash "$stage/install.sh" check;;
  8|install)
   [[ ! -e $base/ready ]] || { echo 'Keystone is already installed.' >&2; return 1; }
   bash "$stage/install.sh" check
   read -r -p 'Unused AI Key IPv4 address with prefix (e.g. 192.168.1.50/24): ' addr </dev/tty
   read -r -p 'Gateway IPv4: ' gw </dev/tty
   read -r -p 'Protect IPv4 (Enter for gateway): ' host </dev/tty
   echo 'Non-commercial research only. Review model licences before accepting.'
   echo 'https://github.com/apple/ml-mobileclip/blob/main/LICENSE_MODELS'
   echo 'https://github.com/deepinsight/insightface#license'
   read -r -p 'Type ACCEPT to install and start: ' answer </dev/tty
   [[ $answer == ACCEPT ]] || { echo 'Cancelled.'; return 0; }
   bash "$stage/install.sh" install "$addr" "$gw" "${host:-$gw}" --accept-research
   read -r -p 'Enable delayed startup at boot? [y/N] ' answer </dev/tty
   if [[ $answer == [yY] ]]; then bash "$stage/enable-boot.sh"; fi
   ;;
  1|status) bash "$stage/install.sh" status;;
  2|start) bash "$stage/install.sh" start;;
  verify) bash "$stage/install.sh" verify;;
  3|boot) bash "$stage/enable-boot.sh";;
  4|aiport-status) bash "$stage/keystone-aiport.sh" status;;
  5|aiport-enable)
   echo 'Experimental. This grants privileged port binding to the isolated Python interpreter and restarts Keystone.'
   read -r -p 'Enable AI Port? [y/N] ' answer </dev/tty
   if [[ $answer == [yY] ]]; then bash "$stage/keystone-aiport.sh" enable; fi;;
  6|aiport-disable)
   read -r -p 'Restore pre-AI Port settings and restart Keystone? [y/N] ' answer </dev/tty
   if [[ $answer == [yY] ]]; then bash "$stage/keystone-aiport.sh" disable; fi;;
  *) echo 'Unknown selection. Use --help.' >&2; return 2;;
 esac
}
