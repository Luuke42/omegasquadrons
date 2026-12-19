# Godot Squadrons v0.13.1 - Android APK Releases (order42 Repo)

## Separate Releases in `Luuke42/order42`
Godot Squadrons lives on an isolated orphan branch **`godot-squadrons`** inside `https://github.com/Luuke42/order42.git`.

- Workflow: `.github/workflows/godot-squadrons-apk.yml` (does NOT collide with `order42`'s `android-apk.yml`).
- Release tags: `gs-v0.13.1`, `gs-v0.13.2`, ... published with `--latest=false` so `order42`'s `/releases/latest` OTA updater stays 100% untouched.
- Direct Download (after CI finishes): `https://github.com/Luuke42/order42/releases/download/gs-v0.13.1/Godot-Squadrons.apk`
- Releases Page: `https://github.com/Luuke42/order42/releases/tag/gs-v0.13.1`

## Pushing Updates
```powershell
cd C:\Users\roese\Documents\godot-squadrons
git push origin HEAD:refs/heads/godot-squadrons
```

## Included Browser-Game Parity Features (v0.11.0)
- Dynamic cockpit interior dashboard, muzzle-flash & damage-impact lighting (Desktop + VR 6DOF).
- Refracting cockpit/camera raindrops with speed-scaled radial water streaks and anamorphic lens flares.
- Archetype-specific burning 3D starship crash animations with sheared wings/nacelles and corkscrew dives.
- Upgraded volumetric explosion shockwave rings and flash cores.
- Star Wars diagonal/horizontal/iris film wipe & cinematic UI-hiding at match end (`[F10]` manual toggle).
- Holographic multi-touch controls with live Touch <-> Gamepad auto-detection & Mobile Vulkan tier.
