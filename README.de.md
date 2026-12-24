# Switchbot Plug 2 MQTT

[English](README.md)

Eine Home-Assistant-Integration für den **SwitchBot Plug Mini (EU)**, die über den
**eigenen MQTT-Server** mit dem Plug spricht, ohne SwitchBot-Cloud und ohne Bluetooth.

> Inoffizielles Projekt, nicht mit SwitchBot verbunden.

## Funktionen

- Schalter mit Bestätigung: Nach dem Schalten wird der Zustand des Plugs zurückgelesen
- Sensoren: Leistung, Spannung, Strom, Verbrauch heute (für das Energie-Dashboard) und Verbrauch gestern
- Einstellung **„Nach Stromausfall“**: Einschalten, Ausgeschaltet bleiben, Letzter Zustand
- Einstellung **„LED“**: Leuchtet, wenn eingeschaltet, Bleibt dunkel
- Einstellungen werden beim Start aus dem Plug gelesen und nach jeder Änderung zurückgelesen
- Erkennung: Plugs, die sich am MQTT-Server melden, erscheinen unter *Gerät hinzufügen*
- Mehrere Plugs, jeder als eigenes Gerät; Name und MQTT-ID lassen sich nachträglich ändern
- Abfrageintervall in den Optionen einstellbar (Vorgabe 30 s)
- An den Plug gehen nur Befehle aus einer festen Liste

## Voraussetzungen

- Home Assistant 2026.10 oder neuer mit eingerichteter **MQTT**-Integration
- SwitchBot Plug Mini (EU), Modell W7732300, **Firmware 0.8** (andere Versionen nicht erprobt)
- Der Plug muss **schon mit dem eigenen MQTT-Server verbunden** sein. Das Umstellen
  von der SwitchBot-Cloud auf den eigenen Server läuft über Bluetooth und ist **nicht
  Teil dieses Projekts**. Anleitung und Windows-Programme dafür gibt es im Projekt
  **[switchbot-plug-mini-mqtt](https://github.com/masterabc71/switchbot-plug-mini-mqtt/blob/main/README.de.md)**.

## Installation

### HACS

1. HACS → ⋮ → *Benutzerdefinierte Repositories* → `https://github.com/masterabc71/switchbot-plug-2-mqtt` mit Typ *Integration* hinzufügen
2. **Switchbot Plug 2 MQTT** installieren und Home Assistant neu starten

### Von Hand

`custom_components/switchbot_mqtt` nach `/config/custom_components/` kopieren und
Home Assistant neu starten.

## Einrichten

*Einstellungen → Geräte & Dienste → Integration hinzufügen → Switchbot Plug 2 MQTT*

- Plugs, die am MQTT-Server gesehen wurden, stehen zur Auswahl. Ein Plug meldet sich
  nur beim Einschalten, nicht beim Neuverbinden. Fehlt er, kurz aus- und wieder
  einstecken oder **von Hand eingeben** wählen.
- Von Hand: die Bluetooth-MAC des Plugs; die MQTT-ID ist ohne Angabe die MAC ohne Doppelpunkte.
- Beim Einrichten wird einmal der Zustand abgefragt, geschaltet wird nichts.

„Nach Stromausfall“ und „LED“ stehen auf der Geräteseite unter *Konfiguration*.

## Protokoll

Themen, Nachrichtenaufbau und Befehle: [docs/PROTOCOL.md](docs/PROTOCOL.md) (Englisch).

## Entwicklung

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements_test.txt
.venv/bin/python -m pytest -q -p no:sugar tests
```

Die Tests laufen gegen einen simulierten Plug hinter einem gefälschten MQTT-Zugang.

## Lizenz

[MIT](LICENSE)
