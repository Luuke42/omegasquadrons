# Voice-Aufnahme-Texte (Godot Squadrons v0.10.0)

## Ablage-Ordner & Format

- **Rohaufnahmen hier ablegen:** `C:\Users\roese\Documents\godot-squadrons\assets\voices\raw\`
- **Empfohlenes Format:** `.wav` (16-Bit Mono PCM, `44100 Hz` oder `48000 Hz`). Falls du mit dem Handy oder dem Windows-Audiorekorder aufnimmst, gehen auch `.m4a`, `.mp3` oder `.ogg` — ich konvertiere und filtere sie dann direkt.

## Aufnahme-Tipps (für bestes Filter-Ergebnis)

- **Trocken sprechen:** kein Musikbett, möglichst wenig Raumhall, ca. 15–20 cm Abstand zum Mikrofon.
- **Pausen lassen:** vor und nach jedem Satz ca. `0,3 s` Stille, damit Mic-Key/Squelch und Brücken-Hall sauber greifen.
- **Dateiaufteilung:** am besten pro Satz eine eigene Datei (oder 1 lange Datei mit ca. `1 s` Pause zwischen den Sätzen).
- **Pegel:** nicht übersteuern (Spitzen ideal ca. `-12 dBFS` bis `-6 dBFS`).

---

## Texte zum Aufnehmen

### 1. Admiral Ackbar (`--preset ackbar`)
*Tiefe, ruhige Kommandostimme, leicht gemessen und eindringlich sprechen:*

- **`ackbar_01_trap.wav`**  
  „Alle Jäger, Angriffsposition einnehmen! Der Schildgenerator ist noch aktiv – es ist eine Falle!“  
  *(EN: „All craft, prepare to retreat! Our cruisers can't repel firepower of that magnitude – it's a trap!“)*
- **`ackbar_02_scarif.wav`**  
  „Rot- und Blau-Staffel, konzentriert das gesamte Feuer auf die Schilde des Sternenzerstörers. Die Hammerhead-Korvette geht in Position.“
- **`ackbar_03_victory.wav`**  
  „Der Planetenschild ist gefallen! Alle Geschwader, durchbrecht die Wolkendecke und unterstützt unsere Truppen am Boden.“

### 2. Mon Mothma (`--preset mon_mothma`)
*Würdevoll, klar, ruhig und getragen – wie beim Holo-Briefing auf der Home One:*

- **`mothma_01_briefing.wav`**  
  „Die imperialen Streitkräfte haben das System abgeriegelt. Viele Piloten gaben ihr Leben, um uns diese Koordinaten zu bringen. Möge die Macht mit euch sein.“
- **`mothma_02_scarif.wav`**  
  „Dies ist unsere einzige Chance, die Pläne zu sichern. Haltet den Schildtor-Sektor offen, koste es, was es wolle.“

### 3. Rebel Pilot / Red Squadron (`--preset rebel_pilot`)
*Dynamisch, leicht angespannt, wie mitten im Dogfight im Cockpit:*

- **`pilot_01_checkin.wav`**  
  „Rot Fünf, bereit! S-Flügel in Angriffsposition – ich sehe eine ganze Staffel TIE-Abfangjäger auf zwölf Uhr!“
- **`pilot_02_torpedo.wav`**  
  „Ziel erfasst, Protonentorpedos sind raus! Bleibt an mir dran, ich ziehe die Jäger vom Schildgenerator weg!“
- **`pilot_03_umbara.wav`**  
  „Hier unten ist alles voller Nebel – schaltet die Scheinwerfer ein und haltet euch von den Bodengeschützen fern!“

---

## Filter-Befehle (`tools/rebel_voice_filter.py`)

```powershell
# Admiral Ackbar
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Users\roese\Documents\godot-squadrons\assets\voices\raw\ackbar_01_trap.wav" `
  --output "C:\Users\roese\Documents\godot-squadrons\assets\voices\ackbar_01_trap_fx.wav" `
  --preset ackbar

# Mon Mothma
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Users\roese\Documents\godot-squadrons\assets\voices\raw\mothma_01_briefing.wav" `
  --output "C:\Users\roese\Documents\godot-squadrons\assets\voices\mothma_01_briefing_fx.wav" `
  --preset mon_mothma

# Rebel Pilot
& "C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" `
  "C:\Users\roese\Documents\godot-squadrons\tools\rebel_voice_filter.py" `
  --input "C:\Users\roese\Documents\godot-squadrons\assets\voices\raw\pilot_01_checkin.wav" `
  --output "C:\Users\roese\Documents\godot-squadrons\assets\voices\pilot_01_checkin_fx.wav" `
  --preset rebel_pilot
```

Siehe auch: `C:\Users\roese\Documents\godot-squadrons\tools\README_VOICE_FILTER.md`
