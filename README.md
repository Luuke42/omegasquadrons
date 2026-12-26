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
>   - **`Omega-Squadrons.apk`** — Signed Android (`arm64-v8a`) Mobile Vulkan APK
>   - **`Omega-Squadrons-Windows-x64.zip`** — Standalone Windows x64 PC App (`Omega-Squadrons.exe` + `Omega-Squadrons.pck`)
>   - **`Omega-Squadrons-Patch-Code.pck`** (~1.4 MB) & **`Omega-Squadrons-{Android,Windows}-OTA.pck`** — Direct In-App OTA update packs
> - **In-App Direct OTA Updater:** Use the **UPDATE** button in the main menu to download lightweight code patches or platform `.pck` updates directly inside the app — zero manual browser re-downloads once installed from `Luuke42/omegasquadrons`.

> [!NOTE]
> **Looking for Escape Order 42?** Escape Order 42 (our paused/feature-frozen browser + Tauri prototype) remains hosted in its own repository at [github.com/Luuke42/order42](https://github.com/Luuke42/order42).

---

## Key Features (v0.23.4)

| Area | Highlights |
|---|---|
| **Battlefront-Style Main Menu & Navigation** | 6-tile Home screen (Battle, Explorer, Multiplayer + Options, Credits & Licenses, Quit) with bespoke artwork, chronological **Level Select + Timeline Projection** (`3956 BBY -> 35 ABY`), **2-Card Faction Select**, unobstructed **3D Hangar** with Right-Stick ship turntable rotation, 2-column **Graphics + Splitscreen Options**, and **alphabetical Starfield Credits** with Right-Stick fast-forward & rewind. |
| **Zero-Hitch Pre-Loaded Hyperspace** | All battle world instantiation, collision baking, and GPU shader/mesh warmup complete cleanly before the extended blue hyperspace tunnel, ensuring a butter-smooth exit straight into combat. |
| **20 km Real-World DEM Photogrammetry Maps** | 7-ring GPU clipmap 20 km terrain with seamless 2K PBR surfaces for **Geonosis**, **Hoth**, **Tatooine**, **Jakku**, **Mustafar** (Klegger Mining Complex, Lava Crane & Fortress Vader), **Starkiller Base** (Thermal Trench, First Order Oscillator Bastion & Alpine Snow Pines), **Mandalore: Night of a Thousand Tears** (Vitrified Obsidian Caldera & Shattered Sundari Dome), **Umbara** (Bioluminescent Jellyfish Shadow Forest & Circular Airbase), and **Exegol** (Cracked Obsidian Plain, Xyston Drydocks & Floating Sith Citadel), plus rebuilt **Scarif Surface** (Rogue One Fluted Data Vault Citadel & 3D Serrated Palm Groves), **Mon Calamari** (3 Floating Pearl-Coral Bio-Cities & World Devastators), **Bespin Day** (Tibanna Refineries & Cloud City Skybox), and 2K PBR **Cratered Space Asteroids**! |
| **82 Starfighters, Per-Class AI & Dynamic Dogfights** | **Old Republic**, **Clone Wars**, **Galactic Civil War** (including separate film-accurate **Jango Fett** & **Boba Fett** Firespray-31 *Slave I* liveries and an **All-Era Citizens' Fleet** on Exegol), and **Sequel / Yuuzhan Vong** rosters with **ship-class AI agility profiles** (razor-nimble corkscrewing Interceptors vs wide-turning Lambda Shuttles), progressive battle-damage smoke/sparks, unmistakable instant kill detonations & geometric crosshair kill-confirm flashes, and **hull-accurate 3D capital ship raycast hitboxes**. |
| **Procedural Walkers, Falls & Battlefront Wreck Smoke** | Slope-conforming & foot-grounded **AT-AT**, **AT-ACT**, **AT-ST**, **AT-TE**, **Homing Spider**, and **Dwarf Spider** walkers with hit stagger, zero-hop knee-buckling topples, ground-slam shockwaves & flying armor chunks, secondary reactor fireballs, charred hulls, and persistent rising dark smoke columns. |
| **3D Volumetric VFX & Hull Shields** | True 3D vertex-displaced multi-shell volcanic fireballs & debris shards, optimized high-FPS 3D volumetric cloudscapes, and thin skin-hugging Fresnel hexagonal hull shields (with always-destructible shield generators). |
| **15-Track Classical Symphonic Soundtrack** | Curated Public Domain / CC0 orchestral recordings mapped per theater, randomized main menu shuffle with top-right `NOW PLAYING` + mute dock, smooth launch fade-out, and alphabetical scrolling **Credits & Licenses**. |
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

## License, Credits & Legal Notice

- **Source Code & Original Assets:** GNU AGPL-3.0-or-later ([gnu.org/licenses/agpl-3.0](https://www.gnu.org/licenses/agpl-3.0.en.html))
- **Third-Party 3D Models, Audio & Terrain Data:** Third-party assets retain their respective original licenses (**CC BY 4.0**, **CC BY-NC-SA 4.0**, **CC0 / Public Domain**, or non-commercial community fan-mod terms) and are **not** relicensed under AGPL-3.0. See **[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)** (and the in-game **CREDITS** screen) for every creator, direct source URL, license link, and modification log.
- **Classical Music:** 15 curated Public Domain / CC0 orchestral recordings (Holst, Dvorak, Mussorgsky, Rimsky-Korsakov, Grieg, Vivaldi, Beethoven, Bach, Rachmaninoff — full attribution in [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) and in-game **CREDITS**).

> **Non-Commercial Fan Project Disclaimer:** Omega Squadrons is an independent, non-commercial, open-source fan project with zero monetization (no sales, ads, or donations). It is **not** affiliated with, endorsed, sponsored, or approved by **The Walt Disney Company**, **Lucasfilm Ltd. LLC**, or **Electronic Arts Inc.** *Star Wars*, *Rogue Squadron*, *Battlefront*, and all related trademarks belong to their respective owners. Rights holders may request immediate removal or attribution updates via [GitHub Issues](https://github.com/Luuke42/omegasquadrons/issues).
