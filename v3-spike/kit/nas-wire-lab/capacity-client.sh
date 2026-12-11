#!/bin/sh
set -eu
[ "$#" -eq 1 ]
case "$1" in baseline|fault|still-full|recovered) true ;; *) exit 2 ;; esac
client() {
  timeout 12s smbclient //smb-capacity/LABCAP -p 1445 -N --option='client min protocol=SMB2_02' -c "$1"
}
file="$(mktemp /tmp/capacity-write.XXXXXX)"
readback="$(mktemp /tmp/capacity-read.XXXXXX)"
trap 'rm -f -- "$file" "$readback"' EXIT
# Small fixed payload, never derived from external or user data.
dd if=/dev/zero of="$file" bs=4096 count=16 2>/dev/null
name="$1.bin"
case "$1" in
  baseline|recovered)
    client "put $file $name"
    client "get $name $readback"
    cmp -s "$file" "$readback"
    sha256sum "$readback" | cut -d ' ' -f1
    ;;
  fault|still-full)
    client "get baseline.bin $readback"
    cmp -s "$file" "$readback"
    printf "%s\n" "LAB_CONTROL_READ_OK"
    code=0
    client "put $file $name" || code=$?
    printf "LAB_WRITE_CLIENT_EXIT=%d\n" "$code"
    [ "$code" -ne 0 ] && [ "$code" -ne 124 ]
    ;;
esac
