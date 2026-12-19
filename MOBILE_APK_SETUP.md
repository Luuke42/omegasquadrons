# Godot Squadrons v0.10.0 - Android APK Build & Controls Guide

## GitHub Actions APK Build
The workflow `.github/workflows/android-apk.yml` builds a signed `arm64-v8a` Android Release APK (`Godot-Squadrons.apk`) using official Godot `4.8-stable` Linux headless binary + export templates, Java 17, Android SDK `apksigner`, and ETC2/ASTC texture compression.

### One-Time GitHub Setup
1. Create an empty repository on GitHub at `https://github.com/luuke42/godot-squadrons`.
2. From `C:\Users\roese\Documents\godot-squadrons`, push `main`:
   ```powershell
   git remote add origin https://github.com/luuke42/godot-squadrons.git
   git push -u origin main
   ```
3. Optional signing secrets (otherwise a persistent cached fallback release keystore is used automatically):
   - `ANDROID_KEYSTORE_BASE64`
   - `ANDROID_KEY_ALIAS`
   - `ANDROID_KEYSTORE_PASSWORD`
4. Every push to `main`, `v*` tag, or manual `workflow_dispatch` uploads:
   - Workflow Artifact: `Godot-Squadrons-Android-APK`
   - GitHub Release assets: `Godot-Squadrons.apk`, `Godot-Squadrons-v0.10.0.apk`, `version.json`

## Mobile Controls (Auto-Detect Touch <-> Gamepad)
- Default mode is **AUTO**:
  - No controller connected -> Holographic **Multi-Touch Flight Controls** are shown automatically.
  - Connect a Bluetooth/USB controller (or press a controller button/stick) -> Touch overlay hides automatically and HUD switches to gamepad glyphs (`L1`, `L+R`, `R1`, `SEL`, `R3`).
  - Disconnect controller (or tap screen after 2s without gamepad input) -> Touch controls reappear smoothly.
- Manual override (`AUTO / TOUCH ONLY / GAMEPAD ONLY`) is available directly in the **Hangar Menu** and the **Pause Menu**.

### Touch Layout
- **Left Area (Floating Stick):** Pitch & Yaw steering (respects `INVERT Y-AXIS`).
- **Outer Left Bar:** Vertical Throttle (`20%..100%`) with agility sweet-spot tick (`52%`).
- **Bottom Left:** `< ROLL` / `ROLL >` buttons.
- **Right Bottom:** Large `FIRE` button + 3 ship ability buttons in an ergonomic thumb arc (`REPAIR`, `BOOST`, `TORP` / ship-specific skills with live cooldown rings).
- **Right Upper Pills:** `ZOOM`, `LINK`, `LIGHT`, `ORBIT` (drag open screen to inspect ship), `WINGS` (when ship has foldable S-foils; also shakes off Buzz Droids).
- **Top Right HUD Bar:** `CAM`, `MENU`, `MAP`, `HANGAR`.

## Mobile Vulkan Performance Tier
- Uses Godot 4.8 **Mobile Vulkan** renderer (`rendering/renderer/rendering_method.mobile="mobile"`) with **ETC2/ASTC** texture compression while keeping Desktop **Forward+** and **PCVR** 100% intact.
- Disables heavy PC screen-space passes on mobile (`SSAO`, `SSIL`, `SSR`, `Volumetric Fog`), keeps crisp atmospheric fog & compact glow, caps directional shadows (`512..1024px`, 1-2 splits), reduces ocean/terrain/weather/bot budgets, and uses lightweight non-ping-ponging dynamic resolution scaling (`0.58..0.90`).
- Presets in Hangar & Pause menu: `PERFORMANCE`, `BALANCED` (default), `HIGH`.
