# Tools

Run everything from the repository folder. No file here may name a folder in somebody's user directory (self-test 97
checks that): use a path relative to the script, or one of these environment variables.

| Variable | What for | Without it |
|---|---|---|
| `GODOT` | Godot 4.8 binary for `launch_desktop.bat`, `launch_vr.bat` and `bench_maps.py` | the launchers search the PATH and `Tools` in the user folder |
| `OMEGA_SCRATCH` | previews, downloads, backups and reference pictures (`refs/`) of the asset scripts | temp folder |
| `FFMPEG` | `import_fotg_authentic_sfx.py` | `ffmpeg` from the PATH |
| `FLUIDSYNTH`, `SOUNDFONT` | `compose_rogue_title_theme_v0164.py` | must be set |
| `FOTG_SOUNDS`, `OPEN_GALAXY_SOUNDS` | source folders of `import_fotg_authentic_sfx.py` | must be set |

- `verify_and_capture.gd`: `godot --path . --script res://tools/verify_and_capture.gd -- --selftest-only`
- `bench_maps.py`: pictures and GPU time of every battle map, also before/after two versions
