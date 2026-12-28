#!/bin/sh
set -eu
tmp=$(mktemp -d)
script=$PWD/extras/synology/usbtin-ha-v2.sh
trap 'rm -rf "$tmp"' EXIT
cd "$tmp"
if dash "$script" >out 2>&1; then exit 1; fi
grep -q VM-UUID out
sed -e "s|^vm=.*|vm=12345678-1234-1234-1234-123456789abc|" -e "s|^v=.*|v=$tmp/fake|" -e "s|^sys=.*|sys=$tmp/sys|" -e "s|lock=/run/|lock=$tmp/|" -e 's/$(id -u)/0/' "$script" > test.sh
mkdir -p sys/1-2
for pair in product:USBtin serial:ANDERE idVendor:04d8 idProduct:000a authorized:1 busnum:1 devnum:11; do echo "${pair#*:}" > "sys/1-2/${pair%:*}"; done
cat > fake <<'END'
#!/bin/sh
set -eu
dir=$(dirname "$0")
[ "$2" = qemu:///system ] && [ "$4" = 12345678-1234-1234-1234-123456789abc ] || exit 1
case "$3" in
 domstate) echo running;;
 dumpxml) cat "$dir/live";;
 detach-device) [ "$6" = --live ]; grep -q "device='10'" "$5"; grep -q hostdev0 "$5"; echo detach >> "$dir/calls"; echo '<domain><devices/></domain>' > "$dir/live";;
 attach-device) [ "$6" = --live ]; echo attach >> "$dir/calls"; { echo '<domain><devices>'; cat "$5"; echo '</devices></domain>'; } > "$dir/live";;
esac
END
chmod +x fake
cat >live <<'XML'
<domain>
<devices>
    <hostdev mode='subsystem' type='usb' managed='yes'>
      <source>
        <vendor id='0x04d8'/>
        <product id='0x000a'/>
        <address bus='1' device='10'/>
      </source>
      <alias name='hostdev0'/>
      <address type='usb' bus='0' port='2'/>
    </hostdev>
</devices>
</domain>
XML
dash test.sh
dash test.sh
grep "device='11'" live
echo '<domain><devices/></domain>' >live
echo 3 >sys/1-2/devnum
dash test.sh
cp -r sys/1-2 sys/1-3
if dash test.sh; then exit 1; fi
mv sys other
dash test.sh
cat calls
[ "$(wc -l < calls)" = 3 ]
