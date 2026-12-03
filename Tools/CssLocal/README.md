# CSS-SAV-Verarbeitung auf ASTRICSAI

Bei einem Verbindungsabbruch während der Kodierungsanfrage wird ausschließlich
das gespeicherte Gateway-Ergebnis abgefragt (13 Versuche mit 10 Sekunden Pause;
jeder HTTP-Aufruf hat zusätzlich sein eigenes Timeout). Eine möglicherweise
noch laufende Kodierung wird dabei nicht erneut gestartet. Ist kein gültiges
Ergebnis abrufbar, stoppt der Lauf. Gateway und LM Studio prüfen und nach
Abschluss laufender Anfragen `Start-Gesamtlauf.cmd` erneut starten.
Die Laufdatenbank `Runs/CSS-20261201/css.sqlite3` und den Laufordner behalten:
Bereits gespeicherte Ergebnisse werden beim Wiederanlauf übersprungen.

## Freigegebener Gesamtlauf ab 1. Dezember 2026

Auf dem KI-PC die Original-SAVs unter `D:/AI/Data/CSS/Inbox` oder
`D:/AI/Data/CSS/_done` bereitstellen. Die Dateien
`manual-rules-20261201.json` und `october-results-20261201.json`
direkt nach `D:/AI/Data/CSS` kopieren. Der aktuelle Ordner
`Tools/CssLocal` enthält `Start-Gesamtlauf.cmd` und `run_all.py`.
Bei laufendem Gateway-Profil `Gemma4_20Pilot` und geladenem Gemma
`Start-Gesamtlauf.cmd` doppelklicken.

Der Lauf nutzt ein eigenes Verzeichnis
`D:/AI/Data/CSS/Runs/CSS-20261201`. Er kopiert die Originale aus Inbox
und _done in seinen Eingang und prüft die Dateihashes. Dort entstehen:

- `Inputs` mit dem fixierten Regelstand und den freigegebenen Oktober-Ergebnissen.
- `css.sqlite3` mit Import und Ergebnissen sowie `manifest.json` mit den Eingabeprüfsummen.
- `Logs` mit einem Protokoll je Start.
- `Outbox` mit einer geprüften Ergebnis-SAV je Original.
- `_done` mit den Kopien der vollständig exportierten Originale.
- `summary.json` mit Abschlusszahlen und Dateiprüfsummen.

Bei Unterbrechung denselben Starter erneut ausführen. Die Eingaben und
der Gateway-Prompt werden beim Fortsetzen mit dem festgehaltenen Stand
verglichen. Der Lauf verwendet den geprüften Prompt aus dem Oktober-v2-Test.
Die alte Gesamtlauf-Datenbank und die Oktober-Testdatenbanken werden nur
über ihre bereitgestellten Oktober-Ergebnisse genutzt.

Die aktuelle Lieferung enthält 9’859 eindeutige auswertbare Aussagen.
443 Oktober-Ergebnisse werden aus v2 übernommen und anhand der freigegebenen
Textregeln aktualisiert. Die drei Nennungen `Rien à déclarer`, `ràs`
und `Nix spezielles` erhalten 34/Neutral. Es verbleiben 1’398
Regeltreffer und 8’018 Modellanfragen. Der Regelstand enthält 491 Regeln.

Für einen vorbereitenden Import ohne Kodierung:

```powershell
py -3.12 Tools/CssLocal/run_all.py --prepare-only
```

Das Kommandozeilentool verarbeitet SAV-Dateien auf dem KI-Server. Es speichert
Import und Kodierungen in `D:/AI/Data/CSS/css.sqlite3` und verwendet den
CSS-Gateway auf demselben Rechner. Die API-Modellkennung im Profil und Runner
lautet `gemma-4-12b-it-qat`. Das Profil `Gemma4_20Pilot` lauscht nach
dem Neustart zusätzlich auf `127.0.0.1:5000`. LM Studio verwendet weiter
Gemma 4, Kontext 16384 und eine gleichzeitige Generierung.

## Einrichten und importieren

1. Gateway-Quellstand mit `Tools/CssLocal` übertragen und `Gemma4_20Pilot`
   neu starten.
2. `kont WT.sav` und optional die separate Oktober-SAV nach
   `D:/AI/Data/CSS/Inbox` kopieren. `october-results.json` und
   `manual-rules-20261106.json` nach `D:/AI/Data/CSS` kopieren. Der
   Ergebnisbestand enthält die 443 bereits übernommenen Oktober-Kodierungen,
   die Regeldatei 474 aktive Kundenregeln aus dem Stand vom 6. November.
3. PowerShell im Gateway-Quellordner öffnen und ausführen.

```powershell
py -3.12 -m pip install pandas pyreadstat==1.3.8
$cssData = 'D:/AI/Data/CSS'
$cssRunner = './Tools/CssLocal/css_local.py'
py -3.12 $cssRunner --root $cssData import --seed "$cssData/october-results.json"
py -3.12 $cssRunner --root $cssData status
```

Der Schlüssel besteht aus `INTNR`, `Monat` als `JJJJMM` und der
Quellvariablen `F06_2025`. Beide SAV-Dateien liefern die Erhebungsperiode
auf Monatsebene. Der Import vergleicht zusätzlich den normalisierten Text
und den Wert aus `F05_2025`. Ein Konflikt bricht den gesamten Import ab.
Identische Antworten aus mehreren Dateien und wiederholte Importe behalten
die gespeicherte Kodierung. Leere Texte und die CSS-Platzhalter `-`, `k.a.`
und `keine Angabe` werden ausgespart. Bei den zwei vorliegenden Dateien
führt der erste Import mit Oktober-Ergebnissen zu 9’859 eindeutigen
Aussagen, davon 443 mit bereits gespeichertem Ergebnis.
Von den 9’416 offenen Aussagen treffen 1’393 exakt auf eine Kundenregel.
Damit bleiben 8’023 Modellanfragen. Bei rund 13 Sekunden pro Anfrage
entspricht das etwa 29 Stunden reiner Modelllaufzeit.

## Kodieren

Jeder neue Kodierlauf zeigt die LM-Studio-Vorgaben und führt eine Vorprüfung
über den Gateway aus. Soweit von LM Studio bereitgestellt, werden aktive
Kontextlänge und Parallelität kontrolliert. Fehlende Ladeparameter werden
zur manuellen Prüfung angezeigt. Eine kurze synthetische JSON-Anfrage prüft
zusätzlich, ob Thinking aktiv ist oder eine unbrauchbare Antwort entsteht.
Bei Fehlern beginnt die Kodierung nicht. Nach einem zweimal fehlgeschlagenen
Einzelfall wird die Vorprüfung wiederholt, um geänderte Modelleinstellungen
während eines Laufs zu erkennen.

### Oktober-Test nach Kundenrückmeldung vom 24. November

Den aktualisierten Gateway mit `Gemma4_20Pilot` neu bauen und starten.
Die Dateien `Start-CSS.cmd`, `Test-Oktober.cmd`, `test_october.py`
und `css_local.py` gemeinsam nach `Tools/CssLocal` übertragen.
`manual-rules-20261124-v2.json` und `october-results.json` liegen unter
`D:/AI/Data/CSS`. Den Oktober-Test mit Doppelklick auf `Test-Oktober.cmd`
starten. Das Original wird in `Inbox` oder `_done` gesucht.

Der Test verwendet `D:/AI/Data/CSS/Tests/October-20261124-v2` mit einer eigenen
SQLite-Datenbank. Er importiert ausschließlich die 443 Oktober-Aussagen
und verwendet die alten Ergebnisse als Vergleich. Die aktiven Kundenregeln
werden vor dem Modell angewendet. Die übrigen Aussagen werden neu kodiert.
Der neue Regelbestand basiert auf dem Snapshot vom 6. November plus den
15 bestätigten Beispieltexten. Eventuelle neuere Web-Regeländerungen
vor dem Test mit diesem Stand zusammenführen.

Nach Abschluss liegen dort `Oktober 2026 - CSS Test.sav` und
`comparison.json`. Der Bericht enthält die Prüfung der 15 bestätigten
Beispiele, alle geänderten Codes/Sentiments und die Aussagen ohne Code.
Der Gesamtlauf folgt nach der fachlichen Prüfung dieses Oktober-Ergebnisses.

Nach einer Regeländerung im Web unter **Einstellungen → CSS-Textregeln**
die aktiven Regeln herunterladen und als `D:/AI/Data/CSS/manual-rules.json`
ablegen. `Start-CSS.cmd` bevorzugt diese Datei und verwendet sonst den
Snapshot vom 6. November. Im Konsolenfenster stehen Dateiname, Anzahl
und SHA-256 des verwendeten Regelstands. Pro Aufruf wird die Datei einmal
gelesen. Der nächste Start übernimmt Änderungen für noch offene Aussagen.
Bereits gespeicherte Ergebnisse behalten ihre Kodierung.

```powershell
$env:CSS_GATEWAY_API_KEY = Read-Host 'API-Key des CSS-Gateways' -MaskInput
py -3.12 $cssRunner --root $cssData classify --rules "$cssData/manual-rules-20261106.json" --limit 10
py -3.12 $cssRunner --root $cssData classify --rules "$cssData/manual-rules-20261106.json"
Remove-Item Env:CSS_GATEWAY_API_KEY
```

Der erste Aufruf kodiert bis zu zehn noch offene Aussagen zur Kontrolle.
Der zweite verarbeitet den Rest. Exakte Kundenregeln greifen vor dem
Modellaufruf. Jeder abgeschlossene Fall wird sofort gespeichert. Bei
Unterbrechung denselben Befehl mit derselben Datenbank, demselben Gateway-
Profil wiederholen. Für denselben Regelstand dieselbe JSON-Datei verwenden.
Während eines Laufs den Gateway mit
seinem Ergebnisverzeichnis und die lokale SQLite-Datei beibehalten.

## SPSS-Datei erzeugen

Für die Produktionsablage ist `process-inbox` der vollständige Ablauf.
Lege fertig kopierte Original-SAVs unter `Inbox` ab und starte auf ASTRICSAI:

**Per Doppelklick:** `Tools\CssLocal\Start-CSS.cmd` starten. Der Launcher
verwendet `D:\AI\Data\CSS`, zeigt den Fortschritt im Konsolenfenster
und fragt bei Bedarf verdeckt nach dem Gateway-Key. Python 3.12, die oben
genannten Python-Pakete und das laufende Gateway-Profil sind dafür erforderlich.
Der Launcher funktioniert auch ohne `py`, wenn Python 3.12 im Standardordner,
über `python` im Suchpfad oder als `D:\AI\Data\CSS\.venv\Scripts\python.exe`
verfügbar ist. Für einen abweichenden Installationspfad kann die
Umgebungsvariable `CSS_PYTHON` auf die vollständige `python.exe` zeigen.
`Start-CSS.cmd --check` prüft Python und die Pakete ohne einen Import zu starten.

**Per PowerShell:**

```powershell
$env:CSS_GATEWAY_API_KEY = Read-Host 'API-Key des CSS-Gateways' -MaskInput
py -3.12 $cssRunner --root $cssData process-inbox --seed "$cssData/october-results.json" --rules "$cssData/manual-rules-20261106.json"
Remove-Item Env:CSS_GATEWAY_API_KEY
```

Der Befehl importiert alle SAV-Dateien aus `Inbox`. Überschneidungen werden
je Aussage anhand des Importschlüssels geprüft. Nach der Kodierung
entsteht pro Original eine geprüfte Datei `<Name> - CSS kodiert.sav` in
`Outbox`. Danach wird das Original mit seinem Namen nach `_done`
verschoben. Die SQLite-Datenbank hält die Prüfsummen beider Dateien fest.
Nach einer Unterbrechung denselben Befehl erneut ausführen. Bereits
archivierte, identisch erneut abgelegte Dateien werden gemeldet und bleiben
zur manuellen Klärung in `Inbox`. Namenskonflikte mit abweichendem Inhalt
halten den Lauf an.

Mit `--export` schreibt der vollständige Kodierlauf die angereicherte SAV
direkt nach Abschluss aller offenen Aussagen. Bei mehreren gewünschten
Ausgaben kann `--export QUELLE ZIEL` wiederholt werden.

```powershell
py -3.12 $cssRunner --root $cssData classify --rules "$cssData/manual-rules-20261106.json" --export "$cssData/Inbox/kont WT.sav" "$cssData/kont WT - CSS kodiert.sav"
```

Für einen späteren Einzel-Export aus gespeicherten Ergebnissen:

```powershell
py -3.12 $cssRunner --root $cssData export "$cssData/Inbox/kont WT.sav" "$cssData/kont WT - CSS kodiert.sav"
```

Die neue Datei behält Zeilenfolge, Originalwerte und die geprüften
Variablenattribute. Der Export verweigert die Ausgabe, wenn für eine
auswertbare Antwort ein Ergebnis fehlt oder Text oder Score abweichen.

| Variable | Belegung |
| --- | --- |
| `CSS_C01` bis `CSS_C38` | 0 = nicht vergeben, 1 = vergeben |
| `CSS_S01` bis `CSS_S38` | -1 = negativ, 0 = neutral, 1 = positiv, System-Missing bei unvergebenem Code |
| `CSS_STATUS` | 0 = keine auswertbare Antwort, 1 = kodiert mit Code, 2 = zur Prüfung markiert, 3 = verarbeitet ohne Code |

Bei nicht auswertbaren Antworten bleiben alle Code- und Sentimentfelder
System-Missing. Die Werte werden nach dem Schreiben vollständig
zurückgelesen und verglichen. Dieser Ablauf schreibt in die lokale SQLite-
Datenbank und erzeugt SAV-Ausgaben für die Übergabe.
