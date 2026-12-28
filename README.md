# Optionele DSM-taak voor USBtin

De taak is bedoeld voor één USBtin (04d8:000a, productnaam USBtin) en één Home Assistant-VM. Controleer het script voordat je het als root uitvoert. Het gebruikt de lokale virsh van Synology Virtual Machine Manager. De VM moet automatisch starten en een virtuele USB-controller hebben.

1. Controleer via SSH op de NAS de VM-naam en de UUID. Vervang HA-VM door de juiste Name.

   ```sh
   V=/var/packages/Virtualization/target/usr/local/bin/virsh
   sudo "$V" -c qemu:///system list --all
   sudo "$V" -c qemu:///system domuuid 'HA-VM'
   ```

2. Kopieer [usbtin-ha-v2.sh](usbtin-ha-v2.sh) naar **DSM → Control Panel → Task Scheduler → Create → Scheduled Task → User-defined script**. Bewerk bij een bestaande taak alleen die taak. Geef uitsluitend in de DSM-kopie de waarde op tussen de aanhalingstekens van `vm=''`. Laat de repositoryversie leeg.
3. Kies root en dagelijks herhalen, bijvoorbeeld elk uur vanaf 00:00 tot 23:00. De herstelvertraging kan dan een uur zijn. Gebruik een korter interval als dat gewenst is.
4. Kies Settings → Save output results en selecteer een map. Klik op Run en daarna op Action → View Result. Voer de taak nogmaals uit. De tweede uitvoering hoort de bestaande koppeling te herkennen.
5. Het script gebruikt live USB-koppeling en kan een verouderd adres vervangen. Het stopt bij meerdere apparaten met hetzelfde product-ID. Bij een late koppeling kan het nodig zijn de Buderus-integratie opnieuw te laden.

De taak uitschakelen stopt toekomstige controles. Een actieve koppeling blijft mogelijk behouden tot de VM stopt. Het script wijzigt geen pompinstellingen.
