#!/usr/bin/env python3
"""The music of the battles is not in git (see .gitignore), but the self-test plays it. This copies the missing files
from another checkout of the game into this one:

    python tools/copy_music.py [folder of the other checkout]

Without a folder it looks for Documents/godot-squadrons in the home folder. Files that are here already stay as they are.
"""
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
OTHER = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "Documents" / "godot-squadrons"

found = sorted((OTHER / "assets" / "music").glob("*.mp3"))
missing = [f for f in found if not (HERE / "assets" / "music" / f.name).exists()]
for f in missing:
    shutil.copy2(str(f), str(HERE / "assets" / "music" / f.name))
print("music: %d files found, %d copied" % (len(found), len(missing)))
mark = HERE / ".godot" / "pruefstand.txt"
if missing and mark.exists():
    mark.write_text("new music")  # the test bench lets Godot import the project again
sys.exit(0 if found else 1)
