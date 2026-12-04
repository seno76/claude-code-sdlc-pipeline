#!/usr/bin/env bash
# Linux/macOS counterpart of disk.ps1.
#   bash disk.sh status                 — mount points: free GB / total GB / used %
#   bash disk.sh pick [MIN_FREE_GB]     — prints <mount with most free space>/agent-tmp (creates it); default 5
#   bash disk.sh clean                  — deletes contents of agent-tmp on every mount where it exists
set -euo pipefail
cmd="${1:-status}"; min="${2:-${DISK_MIN_FREE_GB:-5}}"
mounts() {  # mount free_kb total_kb, real filesystems only
  # fields counted from the end: the filesystem name may contain spaces
  df -Pk 2>/dev/null | awk 'NR>1 && $1 !~ /^(tmpfs|devtmpfs|overlay|none|udev|map)/ && $(NF-4) > 0 {print $NF, $(NF-2), $(NF-4)}'
}
case "$cmd" in
  status)
    printf '%-30s %10s %10s %6s\n' MOUNT FREE_GB TOTAL_GB USED%
    mounts | sort -k2 -nr | awk '{ printf "%-30s %10.1f %10.1f %5.0f%%\n", $1, $2 / 1048576, $3 / 1048576, 100 * ($3 - $2) / $3 }' ;;
  pick)
    read -r m free _ < <(mounts | while read -r mp f t; do [ -w "$mp" ] && echo "$mp $f $t"; done | sort -k2 -nr | head -1)
    if [ -z "${m:-}" ] || [ "$(( free / 1048576 ))" -lt "${min%.*}" ]; then
      echo "no writable mount with ${min} GB free (best: ${m:-none})" >&2; exit 2
    fi
    d="${m%/}/agent-tmp"; [ -w "$m" ] || d="${TMPDIR:-/tmp}/agent-tmp"
    mkdir -p "$d"; echo "$d" ;;
  clean)
    for mp in $(mounts | awk '{print $1}') "${TMPDIR:-/tmp}"; do
      d="${mp%/}/agent-tmp"
      [ -d "$d" ] && find "$d" -mindepth 1 -delete && echo "cleaned $d"
    done; true ;;
  *) echo "usage: disk.sh status|pick [MIN_FREE_GB]|clean" >&2; exit 64 ;;
esac
