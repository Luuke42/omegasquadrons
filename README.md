<p align="center">
  <img src="https://raw.githubusercontent.com/Luuke42/omegasquadrons/main/assets/icon.png" alt="Omega Squadrons" width="120" style="border-radius:20px" />
</p>

<h1 align="center">Omega Squadrons</h1>

<p align="center">
  <em>Open-source 3D Star Wars-inspired starfighter combat simulator built on <strong>Godot 4.8</strong> for Windows PC, Android (Mobile Vulkan), Splitscreen, Online 6v6 Multiplayer, and OpenXR VR.</em>
</p>

<p align="center">
  <a href="https://github.com/Luuke42/omegasquadrons/releases/latest"><img src="https://img.shields.io/github/v/release/Luuke42/omegasquadrons?style=for-the-badge&logo=github&label=Latest%20Release&color=38d4ff" alt="Latest Release" /></a>
  <a href="https://github.com/Luuke42/omegasquadrons/actions/workflows/godot-squadrons-apk.yml"><img src="https://img.shields.io/github/actions/workflow/status/Luuke42/omegasquadrons/godot-squadrons-apk.yml?branch=main&style=for-the-badge&logo=godotengine&logoColor=white&label=Build%20Status" alt="Build Status" /></a>
  <a href="https://github.com/Luuke42/omegasquadrons/releases"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/Luuke42/omegasquadrons/main/assets/badges/downloads_omega.json&style=for-the-badge&logo=github&logoColor=white" alt="Downloads" /></a>
  <a href="https://github.com/Luuke42/omegasquadrons/stargazers"><img src="https://img.shields.io/github/stars/Luuke42/omegasquadrons?style=for-the-badge&logo=github&color=ffd84f" alt="GitHub Stars" /></a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Telemetry-0%25%20Data%20Collected-22a06b?style=flat-square" alt="No Data Collected" />
  <a href="https://github.com/Luuke42/order42"><img src="https://img.shields.io/badge/Sister%20Project-Escape%20Order%2042-7c8da6?style=flat-square&logo=github" alt="Escape Order 42" /></a>
</p>

---

## Downloads & Direct In-App OTA Updater

> [!TIP]
> - **Latest Release (Windows x64 + Android APK):** [github.com/Luuke42/omegasquadrons/releases/latest](https://github.com/Luuke42/omegasquadrons/releases/latest)
> - **Automated Build Pipeline:** [godot-squadrons-apk.yml](https://github.com/Luuke42/omegasquadrons/actions/workflows/godot-squadrons-apk.yml)
> - **Release Assets:**
>   - **`Godot-Squadrons.apk`** — Signed Android (`arm64-v8a`) Mobile Vulkan APK
>   - **`Godot-Squadrons-Windows-x64.zip`** — Standalone Windows x64 PC App (`Godot-Squadrons.exe` + `Godot-Squadrons.pck`)
>   - **`Godot-Squadrons-Patch-Code.pck`** (~1.4 MB) & **`Godot-Squadrons-{Android,Windows}-OTA.pck`** — Direct In-App OTA update packs
> - **In-App Direct OTA Updater:** Use the **UPDATE** button in the main menu to download lightweight code patches or platform `.pck` updates directly inside the app — zero manual browser re-downloads once installed from `Luuke42/omegasquadrons`.

> [!NOTE]
> **Looking for Escape Order 42?** Escape Order 42 (our paused/feature-frozen browser + Tauri prototype) remains hosted in its own repository at [github.com/Luuke42/order42](https://github.com/Luuke42/order42).

---

## Key Features (v0.20.0)

| Area | Highlights |
|---|---|
| **79 Starfighters Across 4 Eras** | **Old Republic**, **Clone Wars**, **Galactic Civil War** (including **Rogue Squadron V-Wing Airspeeder** & **TIE/D Droid**), and **Sequel / Yuuzhan Vong** rosters featuring rotating astromech domes, per-ship unique abilities (`LAAT Rocket Salvo`, `V-Wing Cluster x8`, `Ion Cannon`, `Turret Overdrive`, `Cloak`, `Force Reflex`, `Shield Overcharge`, `Evade Jammer`), working 360-degree auto-turrets (Y-Wing, ARC-170, Lambda Shuttle, Falcon, Ghost, LAAT), foldable S-foils, playable **Vulture Droid / Hyena Bomber / TIE/D Droid** 4-legged walker mode, and working headlights. |
| **25 Chronological Battle Theaters** | **Naboo**, flyable **Lucrehulk Interior**, **Geonosis** (animated marching AT-TEs, scuttling Spider Droids & rolling Hailfire Droids), **Kamino**, **Umbara**, **Mustafar**, **Death Star Trench**, **Scarif** (Planetary Shield Gate, Hammerhead ram, AT-ACT & AT-ST walkers), **Hoth** (Echo Base, Snowspeeder Tow-Cable takedown, Blizzard Force AT-AT & AT-ST walkers), **Bespin: Tibanna Gas Mines** (5 playable gas refineries + skybox Cloud City + optimized 3D volumetric clouds), **Endor** (Death Star II & Executor), **Mandalore** (*Night of a Thousand Tears*), **Mon Calamari: World Devastators** (3-stage takedown: Shield Gen -> 2 Feet -> realistic 2-intact-feet hinge-axis ocean plunge), **Jakku**, **Starkiller Base**, **Exegol**, and more. |
| **Procedural Directional Ragdoll Walkers** | Multi-joint articulated **AT-AT**, **AT-ACT**, **AT-ST** (10-bone reverse-knee rig), **AT-TE**, **Homing Spider**, and **Dwarf Spider** walkers with fire-direction-driven rigid-body + ragdoll-joint collapse physics. |
| **3D Volumetric VFX & Hull Shields** | True 3D vertex-displaced multi-shell volcanic fireballs & debris shards, optimized high-FPS 3D volumetric cloudscapes, and thin skin-hugging Fresnel hexagonal hull shields (with always-destructible shield generators). |
| **15-Track Classical Symphonic Soundtrack** | Curated Public Domain / CC0 orchestral recordings mapped per theater, randomized main menu shuffle with bottom `NOW PLAYING` display, smooth launch fade-out, silent starfield-to-lightspeed loading, and an in-game scrolling **Credits** screen. |
| **Cameras, Splitscreen, Multiplayer & VR** | **Far / Close / 3D Cockpit** views with integrated cockpit MFDs everywhere, **`R3` Free-Orbit**, **2-Player Local Splitscreen**, **6v6 Online Multiplayer** with AI backfill, full **Controller-Friendly UI**, auto-detect **Mobile Touch Controls**, and **OpenXR 6DOF VR**. |

---

## Controls

| Action | Keyboard + Mouse | Xbox / PlayStation Gamepad | Mobile Touch (Auto-Detect) |
|---|---|---|---|
| **Pitch & Yaw** | Mouse virtual stick (or `Arrow Keys`) | `Right Stick` | Right floating virtual stick |
| **Throttle & Roll** | `W` / `S` throttle · `A` / `D` roll | `Left Stick` (up/down throttle, left/right roll) | Left virtual stick (throttle + roll) |
| **Primary Lasers & Zoom** | `LMB` / `Space` fire · `RMB` zoom | `RT` (`R2`) fire · `LT` (`L2`) zoom | Left `FIRE` button · `ZOOM` pill |
| **3 Ship Abilities** | `Q` / `1` Slot 1 · `Shift` / `2` Slot 2 · `E` / `3` Slot 3 | `LB` (`L1`) Slot 1 · `LB + RB` Slot 2 · `RB` (`R1`) Slot 3 | 3 ability pictogram buttons |
| **Camera / Lights / Wings / Fire Mode** | `C` camera · `L` lights · `F` S-foils/walker · `U` fire link | `D-Pad ↓` camera · `D-Pad ↑` lights · `D-Pad ←` S-foils/walker · `D-Pad →` fire link | Right `CAM` · `WINGS` · `LINK` · `LIGHT` pills |
| **Toggle HUD & Free-Orbit** | `H` / `F10` HUD · `O` Free-Orbit · `B` Rear · `N` Top | `L3` (Left Stick Click) toggle HUD · `R3` Free-Orbit | Top-right HUD icons & `ORBIT` pill |
| **Menus, Galaxy Map & VR** | `M` Galaxy Map · `Esc` Pause · `F8` / `F9` VR | Full D-Pad / Bumper menu & Galaxy Map nav | Touch-scrollable menus & top-right buttons |

---

## Licence & Credits

- **Code:** GNU AGPL-3.0-or-later ([LICENSE](https://github.com/Luuke42/omegasquadrons/blob/main/LICENSE))
- **Starfighter, Capital Ship & Walker Assets:** [Fate of the Galaxy](https://www.fateofthegalaxy.net/) community PBR models, CC BY 4.0 Sketchfab creators (full attribution in the in-game **CREDITS** screen), and custom Blender AAA assets.
- **Classical Music:** Public Domain / CC0 orchestral recordings (Holst, Dvorak, Mussorgsky, Rimsky-Korsakov, Grieg, Vivaldi, Beethoven, Bach, Rachmaninoff, Wagner, Stravinsky — full attribution in the in-game **CREDITS** screen).

*Star Wars, Rogue Squadron, and Battlefront are trademarks of their respective owners. This open-source project is not affiliated with or endorsed by them.*
