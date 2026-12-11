#!/bin/sh
set -eu
[ "$#" -eq 1 ]
case "$1" in
  nfs)
    timeout 6s nfs-cat 'nfs://nfs-lab/export/fixture.txt?version=3&nfsport=2049&mountport=2049' || exit 40
    ;;
  smb)
    file=$(mktemp /tmp/smb-read.XXXXXX)
    trap 'rm -f "$file"' EXIT
    timeout 6s smbclient //smb-lab/LABREAD -p 1445 -N --option='client min protocol=SMB2_02' \
      -c "get fixture.txt $file" >/dev/null || exit 40
    cat "$file"
    ;;
  *) exit 2 ;;
esac
