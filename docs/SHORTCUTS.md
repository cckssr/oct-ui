# Tastenkürzel

Die Tastenkürzel gelten in jedem Fenster der Anwendung, auch wenn gerade ein Eingabefeld (Zahlenfeld, Textfeld, Liste) den Fokus hat. Mit F1 zeigt die Anwendung dieselbe Übersicht an. Die Belegung steht in `oct_ui/config.json` (Abschnitt `shortcuts`) und kann dort geändert werden; diese Tabelle wird aus der Konfiguration erzeugt (`python -m oct_ui.ui.shortcuts`).

## Stage

| Funktion                                                      | macOS       | Windows/Linux                      |
| ------------------------------------------------------------- | ----------- | ---------------------------------- |
| Stage stoppen; Scan, Kalibrierung oder Fringe-Suche abbrechen | `⎋`         | `Esc`                              |
| Ein Schritt zurück / vor                                      | `⌥← / ⌥→`   | `Alt+Left / Alt+Right`             |
| Ein Schritt zurück / vor, Schrittweite × 10                   | `⌥⇧← / ⌥⇧→` | `Alt+Shift+Left / Alt+Shift+Right` |
| Ein Schritt zurück / vor, Schrittweite ÷ 10                   | `⌥⌘← / ⌥⌘→` | `Ctrl+Alt+Left / Ctrl+Alt+Right`   |
| Dauerlauf vor / zurück (solange die Taste gehalten wird)      | `⌥↑ / ⌥↓`   | `Alt+Up / Alt+Down`                |
| Referenzfahrt                                                 | `⌥H`        | `Alt+H`                            |
| Zielfeld fokussieren (Enter fährt dorthin)                    | `⌥G`        | `Alt+G`                            |
| Marke setzen (Namensfeld fokussieren, Enter speichert)        | `⌥M`        | `Alt+M`                            |
| Marke 1 … 9 anfahren                                          | `⌥1 … ⌥9`   | `Alt+1 … Alt+9`                    |

## Kamera

| Funktion                        | macOS       | Windows/Linux               |
| ------------------------------- | ----------- | --------------------------- |
| Belichtung × 1,1 / ÷ 1,1 (fein) | `⌥E / ⌥D`   | `Alt+E / Alt+D`             |
| Belichtung × 2 / ÷ 2 (grob)     | `⌥⇧E / ⌥⇧D` | `Alt+Shift+E / Alt+Shift+D` |
| Automatische Belichtung         | `⌥A`        | `Alt+A`                     |

## Scan

| Funktion     | macOS | Windows/Linux |
| ------------ | ----- | ------------- |
| Scan starten | `⌘↵`  | `Ctrl+Return` |

## Fenster und Dateien

| Funktion                                         | macOS       | Windows/Linux                 |
| ------------------------------------------------ | ----------- | ----------------------------- |
| Zu Reiter 1 … n wechseln                         | `⌘1 … ⌘5`   | `Ctrl+1 … Ctrl+5`             |
| Linke / rechte Seitenleiste ein- oder ausblenden | `⇧⌘[ / ⇧⌘]` | `Ctrl+Shift+[ / Ctrl+Shift+]` |
| Messung öffnen (Auswertung)                      | `⌘O`        | `Ctrl+O`                      |
| Preset speichern                                 | `⌘S`        | `Ctrl+S`                      |
| Vollbild ein- oder ausschalten                   | `F11`       | `F11`                         |
| Diese Übersicht anzeigen                         | `F1`        | `F1`                          |

## Hinweise

- **Esc** stoppt die Stage sofort und bricht einen laufenden Scan, eine Kalibrierung oder die Fringe-Suche ab. Esc wirkt immer.
- Solange ein Scan, eine Kalibrierung oder die Fringe-Suche läuft, sind alle Stage- und Belichtungstasten gesperrt (nur Esc wirkt). Die Stage-Tasten außer der Referenzfahrt wirken erst nach der Referenzfahrt.
- Dauerlauf: Die Stage fährt nur, solange die Tasten gehalten werden, und stoppt beim Loslassen sofort. Das Gleiche gilt, wenn das Fenster den Fokus verliert.
- Beim Halten einer Schritt-Taste wird nur ein Schritt ausgeführt (kein Dauerfeuer).
- Auf dem Mac entspricht „Ctrl“ in der Konfiguration der Befehlstaste (⌘), „Alt“ der Wahltaste (⌥) und „Meta“ der Control-Taste (⌃).
- Die Tastenkürzel stehen auch in den Tooltips der Bedienelemente.
