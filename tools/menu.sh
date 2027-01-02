# The embedded scripts have already been verified and staged in $stage.
confirm(){
 local answer
 while true; do
  read -r -p "$1 [y/N] " answer </dev/tty || return 1
  case ${answer,,} in
   y|yes) return 0;;
   ''|n|no) echo 'Cancelled.'; return 1;;
   *) echo 'Please enter y or n.';;
  esac
 done
}
launch(){
 local base=/data/keystone-arm64 choice=${1:-menu} addr gw host answer
 export KS_DISK=/data
 if [[ $choice == --help ]]; then
  echo 'Usage: run.sh [menu|check|install|status|verify|start|boot|aiport-status|aiport-enable|aiport-disable|aiport-diagnose|low-power|low-power-status|low-power-off|stt-enable|stt-status|stt-off|adaptive-enable|adaptive-status|adaptive-off|benchmark [seconds]|lpr-enable|lpr-status|lpr-off|lpr-au|lpr-monitor|dashboard|vision-status|vision-test|memory-on|memory-off|backport-status|backport-on|backport-off|quality-status|quality-on|quality-filter|quality-off|reid-observe|reid-status|reid-off|reid-test [reference same different]]'
  return
 fi
 [[ $EUID == 0 ]] || { echo 'Run as root on your CloudKey.' >&2; return 1; }
 if [[ $choice == menu ]]; then
  echo 'Keystone ARM64 | CloudKey Gen2 Plus'
  if [[ -f $base/ready ]]; then
   echo 'Existing install detected. No reinstall.'
   echo '1) AI Key status    2) Start AI Key    3) Enable startup at boot'
   echo '9) AI Port diagnostics   10) Low power   11) Stream status   12) Restore Tiny'
   echo '4) AI Port status   5) Enable AI Port  6) Disable AI Port'
   echo "16) Adaptive on     17) Scheduler status  18) Adaptive off   19) Benchmark"
   echo "13) Enable Whisper  14) Speech status  15) Disable Whisper"
   echo "20) Enhanced LPR    21) LPR diagnostics   22) Restore LPR"
   echo "23) Australian plate hints   24) Baseline LPR counters"
   echo "25) Live dashboard"
   echo "26) Vision status    27) Compare FP32 and INT8 (test only)"
   echo "28) Memory mode on   29) Memory mode off"
   echo "30) Backport status  31) Apply backport  32) Restore pre-backport sources"
   echo "33) Quality status   34) Quality on (observe speech)   35) Filter non-speech"
   echo "36) Quality off      37) Isolated OSNet test"
   echo '38) Observe ReID     39) ReID status   40) ReID off'
  else
   echo '7) Check requirements    8) Fresh installation or resume downloads'
  fi
  read -r -p 'Selection (Enter to quit): ' choice </dev/tty
 fi
 if [[ -e $base/backport-original.json ]]; then
  case $choice in
   10|12|16|18|20|22|23|24|low-power|low-power-off|adaptive-enable|adaptive-off|lpr-enable|lpr-off|lpr-au|lpr-monitor)
    echo 'Use backport-off before changing low-power, scheduler or plate patches. Reapply afterwards.' >&2
    return 1;;
  esac
 fi
 if [[ -e $base/lpr-original.json ]]; then
  case $choice in
   10|12|16|18|low-power|low-power-off|adaptive-enable|adaptive-off)
    echo 'Restore LPR with option 22 before changing the scheduler or low-power mode.' >&2
    return 1;;
  esac
 fi
 case $choice in
  33|quality-status) python3 -B "$stage/quality.py" status;;
  34|quality-on)
   if confirm 'Enable face enhancement, frame ranking, OCR retries and observe speech? Downloads 2.2 MB and restarts.'; then python3 -B "$stage/quality.py" observe; fi;;
  35|quality-filter)
   if confirm 'Allow VAD to skip audio? Quiet speech may be missed. Restarts Keystone.'; then python3 -B "$stage/quality.py" filter; fi;;
  36|quality-off)
   if confirm 'Restore original runtime and restart Keystone?'; then python3 -B "$stage/quality.py" off; fi;;
  38|reid-observe)
   if confirm 'Observe person similarity locally in RAM? Restarts Keystone on this unit.'; then python3 -B "$stage/quality.py" reid-observe; fi;;
  39|reid-status) python3 -B "$stage/quality.py" reid-status;;
  40|reid-off)
   if confirm 'Remove observer and restart Keystone?'; then python3 -B "$stage/quality.py" reid-off; fi;;
  37|reid-test)
   if confirm 'Run isolated OSNet test? Downloads 0.91 MB. No restart.'; then python3 -B "$stage/quality.py" reid "${@:2}"; fi;;
  30|backport-status) python3 -B "$stage/backport.py" status;;
  31|backport-on)
   if confirm 'Apply experimental camera, LPR and privacy updates and restart Keystone?'; then python3 -B "$stage/backport.py" on; fi;;
  32|backport-off)
   if confirm 'Restore pre-backport sources and restart Keystone?'; then python3 -B "$stage/backport.py" off; fi;;
  26|vision-status) python3 -B "$stage/vision.py" vision-status;;
  27|vision-test)
   if confirm 'Run synthetic CPU comparison? Downloads 11.9 MB. No restart.'; then python3 -B "$stage/vision.py" vision-test; fi;;
  28|memory-on)
   if confirm 'Enable idle text unloading and smaller batches? Restarts Keystone.'; then python3 -B "$stage/vision.py" memory-on; fi;;
  29|memory-off)
   if confirm 'Restore original embedder and restart Keystone?'; then python3 -B "$stage/vision.py" memory-off; fi;;
  25|dashboard) python3 -B "$stage/dashboard.py";;
  20|lpr-enable)
   if confirm 'Enable CCT S V2 and counters? Downloads 5.3 MB and restarts Keystone.'; then python3 -B "$stage/plates.py" enable; fi;;
  21|lpr-status) python3 -B "$stage/plates.py" status;;
  22|lpr-off)
   if confirm 'Restore all original LPR sources and restart Keystone?'; then python3 -B "$stage/plates.py" off; fi;;
  23|lpr-au)
   if confirm 'Use Australian plate hints and counters? Restarts Keystone.'; then python3 -B "$stage/plates.py" au; fi;;
  24|lpr-monitor)
   if confirm 'Enable counters only and restart Keystone?'; then python3 -B "$stage/plates.py" monitor; fi;;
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
   if confirm 'Enable delayed startup at boot?'; then bash "$stage/enable-boot.sh"; fi
   ;;
  1|status) bash "$stage/install.sh" status;;
  2|start) bash "$stage/install.sh" start;;
  verify) bash "$stage/install.sh" verify;;
  3|boot) bash "$stage/enable-boot.sh";;
  16|adaptive-enable)
   echo 'Experimental scheduler. Restarts Keystone and briefly interrupts AI Port. Counters will reset.'
   if confirm 'Enable adaptive scheduling?'; then python3 "$stage/adaptive.py" enable; fi;;
  17|adaptive-status) python3 "$stage/adaptive.py" status;;
  18|adaptive-off)
   if confirm 'Restore original worker and restart Keystone?'; then python3 "$stage/adaptive.py" disable; fi;;
  19|benchmark) python3 "$stage/adaptive.py" benchmark "${2:-300}";;
  13|stt-enable)
   echo "Local English Whisper Tiny INT8. Up to 30 seconds per Protect request on all eligible cameras. Restarts Keystone and briefly interrupts AI Port."
   if confirm "Enable speech transcription?"; then python3 "$stage/transcription.py" enable; fi;;
  14|stt-status) python3 "$stage/transcription.py" status;;
  15|stt-off)
   if confirm "Restore pre-transcription settings and restart?"; then python3 "$stage/transcription.py" disable; fi;;
  10|low-power)
   echo 'Experimental. Restarts Keystone and uses YOLOX Nano. ONVIF analysis pauses if no substream is found. Main recording needs H.264.'
   if confirm 'Enable low-power mode?'; then python3 "$stage/low-power.py" enable; fi;;
  11|low-power-status) python3 "$stage/low-power.py" status;;
  12|low-power-off)
   if confirm 'Restore previous AI Port settings and restart?'; then python3 "$stage/low-power.py" disable; fi;;
  9|aiport-diagnose) bash "$stage/keystone-aiport.sh" diagnose;;
  4|aiport-status) bash "$stage/keystone-aiport.sh" status;;
  5|aiport-enable)
   echo 'Experimental. This grants privileged port binding to the isolated Python interpreter and restarts Keystone.'
   if confirm 'Enable AI Port?'; then bash "$stage/keystone-aiport.sh" enable; fi;;
  6|aiport-disable)
   if confirm 'Restore pre-AI Port settings and restart Keystone?'; then bash "$stage/keystone-aiport.sh" disable; fi;;
  *) echo 'Unknown selection. Use --help.' >&2; return 2;;
 esac
}
