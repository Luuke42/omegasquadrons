# Omega Squadrons - Android APK & Windows x64 Releases (`Luuke42/omegasquadrons`)

## Dedicated Repository Releases
Omega Squadrons is hosted in its own dedicated repository on the **`main`** branch at `https://github.com/Luuke42/omegasquadrons.git` (separated from `Luuke42/order42`).

- Workflow: `.github/workflows/godot-squadrons-apk.yml` (runs automatically on every push to `main` or `gs-v*` tag).
- Release tags: `gs-v0.20.0`, `gs-v0.21.0`, ... published as `--latest`.
- Direct Download (after CI finishes): `https://github.com/Luuke42/omegasquadrons/releases/latest/download/Omega-Squadrons.apk`
- Releases Page: `https://github.com/Luuke42/omegasquadrons/releases/latest`

## Pushing Updates
```powershell
cd C:\Users\roese\Documents\godot-squadrons
git push origin main
```

## Repo Migration Note (Android APK)
Installations installed previously from `Luuke42/order42` must be uninstalled once and freshly installed from `https://github.com/Luuke42/omegasquadrons/releases/latest` so the in-app OTA updater and Android signing key track `Luuke42/omegasquadrons` permanently.
