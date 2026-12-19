# Rebel Voice Filter (Godot Squadrons v0.9.0)

`tools/rebel_voice_filter.py` verwandelt trockene Sprachaufnahmen (`.wav`) in
klassische Star-Wars-Rebellen-Stimmen fuer **Godot Squadrons v0.9.0**.

Das Skript arbeitet komplett lokal mit **Python Standard Library + NumPy**
(keine zusaetzlichen `pip`-Pakete noetig). Es nutzt direkt den Python-Interpreter
aus deiner Blender-Installation.

---

## Schnellstart (PowerShell)

### 1. Demo-Testlauf (alle 3 Presets ohne eigene Aufnahme)

Erzeugt ein synthetisches, sprachliches Testsignal inklusive Pausen und laesst
alle 3 Presets durch die DSP-Kette laufen (inklusive RMS/Peak/Clip-Statistiken):

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --demo `
  --out-dir "$env:TEMP\rebel_voice_demo"
```

Ohne `--out-dir` wird automatisch ein temporaeres Verzeichnis erstellt, damit
das Repository sauber bleibt.

### 2. Eigene Aufnahme filtern

**Admiral Ackbar:**

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Pfad\zur\aufnahme_trocken.wav" `
  --output "C:\Pfad\zur\ausgabe_ackbar.wav" `
  --preset ackbar
```

**Mon Mothma:**

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Pfad\zur\aufnahme_trocken.wav" `
  --output "C:\Pfad\zur\ausgabe_mon_mothma.wav" `
  --preset mon_mothma
```

**Rebel Pilot (Red Squadron):**

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Pfad\zur\aufnahme_trocken.wav" `
  --output "C:\Pfad\zur\ausgabe_pilot.wav" `
  --preset rebel_pilot
```

---

## Aufnehmen & `.wav` vorbereiten

### Unterstuetzte Eingabeformate

- **PCM WAV:** 8-Bit, 16-Bit, 24-Bit, 32-Bit (mono oder stereo)
- **IEEE Float WAV:** 32-Bit, 64-Bit (auch `WAVE_FORMAT_EXTENSIBLE`)
- Stereo- oder Mehrkanaldateien werden intern automatisch zu `float32` mono
  heruntergemischt.
- Die Ausgabe ist immer eine sauber normalisierte, clipping-freie **16-Bit Mono
  PCM WAV** mit der urspruenglichen Sample-Rate.

### Tipps fuer gute Rohaufnahmen

- Moeglichst trocken aufnehmen (kein Raumhall, kein Hintergrundmusik-Bett).
- `44100 Hz` oder `48000 Hz`, 16-Bit oder 24-Bit PCM, mono.
- Vor und nach dem Satz ca. 0.3 Sekunden Stille lassen, damit Mic-Key/Chime
  und Reverb-Fahne sauber sitzen.
- Nicht ins Mikrofon uebersteuern (Spitzenideal ca. `-12 dBFS` bis `-6 dBFS`).

### Umwandlung von `.m4a` / `.mp3` / `.ogg` nach `.wav`

**Option A: ffmpeg (falls installiert)**

```powershell
ffmpeg -i "C:\Pfad\sprachmemo.m4a" -ac 1 -ar 44100 -c:a pcm_s16le "C:\Pfad\aufnahme_trocken.wav"
```

Bei `.mp3` oder `.ogg` analog einfach den Dateinamen hinter `-i` ersetzen.

**Option B: Audacity**

1. Aufnahme (`.m4a`, `.mp3`, `.ogg` oder direkt aufgenommen) in Audacity oeffnen.
2. Falls stereo: `Spuren -> Mix -> Stereo in Mono konvertieren`.
3. `Datei -> Exportieren -> Audio exportieren...`
4. Format: `WAV (Microsoft)`, Kodierung: `Signed 16-bit PCM` (oder `24-bit PCM`),
   Sample-Rate: `44100 Hz` oder `48000 Hz`.

---

## Die 3 Presets im Detail

### 1. `ackbar` - Admiral Ackbar (Mon Calamari Flagship Bridge)

- **Pitch-Shift `-3.0` Halbtoene** bei gleichem Sprechtempo (STFT-Phase-Vocoder
  mit Laroche-Dolson Identity Phase Locking + Catmull-Rom-Resampling).
- **Subtiles Formant-Warping abwaerts (`0.92`)** per cepstralem
  Spektralhuellkurven-Shift fuer einen tieferen Mon-Calamari-Stimmtrakt.
- **Sprach-gegatete Kehl-Modulation (`35 Hz` + feine `70 Hz` Rauheit):**
  greift staerker auf stimmhaften Vokalen, schont Zischlaute und ist in Pausen
  komplett stumm (kein Brummen in der Stille).
- **Aquatische Brustresonanz:** Anhebung bei `240 Hz` und `680 Hz`.
- **Home-One-Bruecken-Commlink:** Bandpass `280-3400 Hz`, dezente
  Roehren-Saettigung (`tanh`), Broadcast-Kompression, kurzer Bruecken-Raumhall
  und subtiler Mic-Key-Click/Squelch am Anfang und Ende.

### 2. `mon_mothma` - Mon Mothma (Dignified Holo-Briefing)

- **Klarer Studio-EQ:** `140 Hz` Highpass, sanfte Waerme bei `280 Hz`,
  Praesenz/Artikulation bei `2.6 kHz` und `4.2 kHz`.
- **Sanfte Kompression:** leichtes Leveling ohne raue Verzerrung oder Grit.
- **Subtiler Home-One-Briefing-Hall** fuer wuerdevolle Raumtiefe.
- **Ultra-dezentes Holo-Shimmer & Bandlimit (`220-5600 Hz`)** sowie ein weicher
  kristalliner Chime beim Ein- und Ausschalten der Projektion.

### 3. `rebel_pilot` - Red Squadron Helmet Commlink

- **Enger Cockpit-Headset-Bandpass (`400-2900 Hz`)** mit leichtem
  Mitten-Fokus fuer Durchsetzungsfaehigkeit.
- **Knackiger Funk-Drive & Kompression:** kraeftigere `tanh`-Saettigung plus
  straffe Radio-Kompression (danach wieder sauber bandbegrenzt).
- **Leichtes Cockpit-Rauschen:** streng mit dem Sprachsignal gegatet.
- **Typischer Abschluss:** kurzer Mic-Squelch am Anfang und dezenter
  Rebel-Roger-Beep-Chirp am Ende.

---

## Alle CLI-Optionen

| Option | Beschreibung |
| --- | --- |
| `--input PATH` | Pfad zur Eingabe-WAV (8/16/24/32-Bit PCM oder 32/64-Bit Float). |
| `--output PATH` | Pfad zur Ausgabe-WAV (16-Bit Mono PCM). |
| `--preset NAME` | `ackbar`, `mon_mothma` oder `rebel_pilot`. |
| `--demo` | Synthetisiert ein Testsignal und rendert alle 3 Presets. |
| `--out-dir PATH` | Zielordner fuer `--demo` (sonst temporaerer Ordner). |
| `--sample-rate HZ` | Sample-Rate fuer `--demo` (Standard: `44100`). |
