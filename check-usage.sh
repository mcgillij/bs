#!/bin/sh
# Sample an existing instance from the desktop's PID namespace.
set -eu
pid=${1:-$(pgrep -u "$(id -u)" -n -x bs || true)}
case "$pid" in ''|*[!0-9]*) echo "Start blood_storm, then run ./check-usage.sh [PID]" >&2; exit 1;; esac
cd "/proc/$pid"
ticks=$(getconf CLK_TCK)
sample() {
    awk '{print $14+$15, $22}' stat
}
report() {
    awk '/^(Rss|Pss|Swap):/ {printf "%s %.1f MiB  ", $1, $2/1024}
         /^Private_(Clean|Dirty):/ {private+=$2}
         END {printf "Private: %.1f MiB\n",private/1024}' smaps_rollup
    awk '/^Threads:/ {print "Threads:",$2}' status
}
gpu() {
    awk '
      function emit() {
        if (dev == "" || id == "" || seen[dev,id]++) return
        printf "%s %s %s %s %s\n", dev,id,vram,gtt,engines
      }
      function mib() {return $2 / ($3=="MiB" ? 1 : ($3=="KiB" ? 1024 : 1048576))}
      FNR==1 {emit(); dev=id=engines=""; vram=gtt="-"}
      /^drm-pdev:/ {dev=$2}
      /^drm-client-id:/ {id=$2}
      /^drm-resident-vram:/ {vram=mib()}
      /^drm-resident-gtt:/ {gtt=mib()}
      /^drm-engine-/ && $3=="ns" {engines=engines " " substr($1,12,length($1)-12) "=" $2}
      END {emit()}' fdinfo/* || true
}
first=$(gpu)
echo "PID $pid — measuring for 15 seconds"
report
set -- $(sample)
start=$1
identity=$2
read -r before _ < /proc/uptime
sleep 15
read -r after _ < /proc/uptime
set -- $(sample)
[ "$identity" = "$2" ] || exit 1
awk -v elapsed="$after" -v before="$before" -v delta="$(($1-start))" -v hz="$ticks" 'BEGIN {printf "CPU: %.2f%% of one core\n",100*delta/(hz*(elapsed-before))}'
report
second=$(gpu)
printf '%s\n---\n%s\n' "$first" "$second" | awk -v a="$before" -v b="$after" '
  /^---$/ {final=1;next}
  NF>=4 {
    client=$1 "/" $2
    if (final) printf "GPU %s client %s   VRAM %s MiB (was %s)   GTT %s MiB", $1,$2,$3,(client in ram ? ram[client] : "new"),$4
    ram[client]=$3
    found=0
    for(i=5;i<=NF;i++) {
      split($i,e,"=")
      key=client "/" e[1]
      if(final && key in prev && e[2]+0 >= prev[key]+0) {
        found=1
        if(e[2]-prev[key]>0 || e[1]=="gfx") printf "   %s %.3f%%",e[1],(e[2]-prev[key])/((b-a)*10000000)
      }
      prev[key]=e[2]
    }
    if(final) print (found ? "" : "   engine time unavailable")
  }'
