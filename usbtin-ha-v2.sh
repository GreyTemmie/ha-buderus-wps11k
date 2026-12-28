#!/bin/sh
# DSM Taakplanner, uitvoeren als root
set -eu
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
v=/var/packages/Virtualization/target/usr/local/bin/virsh
# Vul hier de UUID van de eigen Home Assistant-VM in.
vm=''
if ! printf '%s\n' "$vm" | grep -Eq '^[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}$'; then
    echo 'Vul eerst de juiste VM-UUID in bij vm=.' >&2
    exit 1
fi
sys=/sys/bus/usb/devices
virt() { "$v" -c qemu:///system "$@"; }
stop() { echo "USBtin: $*" >&2; exit 1; }
wacht() { echo "USBtin: $*"; exit 0; }
[ "$(id -u)" = 0 ] || stop "Root vereist."
[ -x "$v" ] || wacht "VMM nog niet beschikbaar."
[ "$(virt domstate "$vm")" = running ] || wacht "VM draait nog niet."
lock=/run/usbtin-ha-v2.lock
mkdir "$lock" 2>/dev/null || wacht "Controle loopt al of slot bestaat nog."
trap 'rm -f "$lock/vm" "$lock/oud" "$lock/nieuw"; rmdir "$lock"' EXIT
trap 'exit 1' HUP INT TERM
cd "$lock"
zoek() {
    gevonden=''
    for p in "$sys"/*; do
        [ -r "$p/idVendor" ] || continue
        [ "$(cat "$p/idVendor")" = 04d8 ] || continue
        [ "$(cat "$p/idProduct")" = 000a ] || continue
        [ -z "$gevonden" ] || stop "Meerdere 04d8:000a apparaten. Geen wijziging."
        gevonden=$p
    done
    [ -n "$gevonden" ] || wacht "Geen adapter aanwezig."
    grep -qi usbtin "$gevonden/product" || stop "Productnaam is geen USBtin."
    [ "$(cat "$gevonden/authorized")" = 1 ] || stop "USB niet vrijgegeven."
    b=$(cat "$gevonden/busnum")
    d=$(cat "$gevonden/devnum")
    case "$b:$d" in *[!0-9:]*|:*|*:) stop "Ongeldig adres.";; esac
    echo "$b:$d"
}
controle() {
    virt dumpxml "$vm" > vm || return 1
    awk -v nu="$nu" '
    /<hostdev / {u=($0~/type=.usb./); s=a=x=y=0; xml=""; oud=""}
    u {xml=xml $0 "\n"}
    u && /<source[ >]/ {s=1}
    /<\/source>/ {s=0}
    s && /<vendor id=.0x04d8./ {x=1}
    s && /<product id=.0x000a./ {y=1}
    s && /<address bus=.[0-9]+. device=.[0-9]+./ {
        split($0,z,/["\047]/); oud=z[2] ":" z[4]
    }
    u && /<\/hostdev>/ {
        if(x && y) {n++; print xml > "oud"; adres=oud}
        else if(oud==nu) conflict=1
        u=s=0
    }
    /<\/domain>/ {e=1}
    END {
        if(!e || u || conflict || n>1 || (n && !adres)) exit 1
        print (n ? adres : "vrij")
    }' vm
}
nu=$(zoek) || stop "USB-controle mislukt."
case "$nu" in USBtin*) echo "$nu"; exit 0;; esac
oud=$(controle) || stop "VM-koppeling niet eenduidig."
[ "$oud" != "$nu" ] || wacht "Al gekoppeld op $nu."
if [ "$oud" != vrij ]; then
    [ "$(zoek)" = "$nu" ] || stop "Adapter gewijzigd."
    echo "USBtin: verouderde koppeling $oud verwijderen."
    virt detach-device "$vm" oud --live || stop "Loskoppelen mislukt."
    for i in 1 2 3 4 5 6 7 8 9 10; do
        sleep 1
        status=$(controle) || stop "Controle mislukt."
        [ "$status" != "$oud" ] && break
    done
    [ "$status" = vrij ] || stop "Oude koppeling nog aanwezig of gewijzigd."
fi
cat > nieuw <<XML
<hostdev mode='subsystem' type='usb' managed='yes'>
  <source>
    <vendor id='0x04d8'/>
    <product id='0x000a'/>
    <address bus='${nu%:*}' device='${nu#*:}'/>
  </source>
</hostdev>
XML
[ "$(zoek)" = "$nu" ] && [ "$(controle)" = vrij ] || stop "Situatie veranderd."
virt attach-device "$vm" nieuw --live || stop "Koppelen mislukt."
[ "$(controle)" = "$nu" ] || stop "Koppeling niet bevestigd."
echo "USBtin: gekoppeld op $nu."
