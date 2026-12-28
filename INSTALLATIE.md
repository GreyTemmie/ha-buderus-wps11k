# WPS11K 1.2.0 installeren

Deze uitgave is bedoeld voor de reeds aangesloten WPS11K met programma 1.10.0 en één verwarmingscircuit. Controleer of de regelaar overeenkomt. Laat de HRC2 als ruimtevoeler aangesloten. Sluit een KNX-bus nooit aan op de CAN-aansluiting.

## Eerst controleren

1. Maak een volledige Home Assistant-back-up. Bewaar bij een upgrade de oude map `buderus_wps` buiten `custom_components`.
2. Geef de USBtin aan de VM door. Op een Synology kun je de [optionele DSM-taak](extras/synology/README.md) gebruiken. Een werkende taak hoef je niet te vervangen.
3. Open **Instellingen → Systeem → Hardware → Alle hardware**. Zoek de USBtin en noteer de seriële poort. Sluit andere programma’s die de poort gebruiken.

## Kies één installatiemethode

**HACS** • Open het menu van HACS en kies Aangepaste repositories. Voeg `https://github.com/GreyTemmie/ha-buderus-wps11k` na publicatie toe als Integratie. Download de integratie en herstart Home Assistant Core. Laat HACS slechts één bron voor het domein `buderus_wps` beheren.

**Handmatig** • Pak de GitHub-ZIP uit op je computer. Kopieer de map `custom_components/buderus_wps` volledig naar `/config/custom_components/buderus_wps`. Controleer of `manifest.json`, `wps11k.bin` en de binnenste map `buderus_wps` naast elkaar staan. Herstart Core via de gebruikersinterface of voer `ha core restart` uit in Terminal & SSH.

**Bestaande lokale versie 1.2** • Je kunt die blijven gebruiken. Voor overstappen op de GitHub-versie is handmatige vervanging na een back-up het eenvoudigst. Het versienummer in manifest.json wordt 1.2.0. Het oude beheerscript herkent dit nummer niet. Laat de reeds ingestelde koppeling in Home Assistant staan.

## Eerste configuratie

Ga naar Instellingen → Apparaten en diensten → Integratie toevoegen. Zoek **Buderus WPS11K-warmtepomp** en vul het gecontroleerde apparaatpad in, bijvoorbeeld `/dev/ttyACM0`. Bij een bestaande configuratie voeg je geen tweede exemplaar toe.

Vergelijk GT2, GT3 en GT5 met de gemeten waarden op de pomp. Wacht minstens één uitleesinterval, standaard een minuut. Zie je geen waarden, controleer de VM-koppeling en laad de integratie opnieuw. Bij Errno 11 gebruikt mogelijk een tweede proces de poort.

## Temperatuur testen

Zet de HRC2 op 0. Noteer de basisinstelling en de effectieve doeltemperatuur C1. Als beide gelijk zijn, kun je onder Bediening de waarde **Kamertemperatuur instellen C1** bijvoorbeeld van 20,0 naar 20,1 °C wijzigen. Controleer beide waarden na een minuut en herstel daarna de oorspronkelijke instelling. Bij een afwijkende tabel of ontbrekende bevestiging controleer je eerst de pomp. Schrijven naar andere parameters is niet beschikbaar.

## Herstel

Herstel zo nodig de gewenste temperatuur eerst op de regelaar. Zet vervolgens de oude integratiemap terug en herstart Core, of herstel de volledige Home Assistant-back-up. De DSM-taak staat apart op de NAS.
