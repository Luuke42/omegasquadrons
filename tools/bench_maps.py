#!/usr/bin/env python3
"""Run tools/bench_maps.gd for every battle map (one Godot process per map) and compare two versions.

    python tools/bench_maps.py run --godot <godot console binary> --out <folder> \\
        --side before=<checkout of the old version> --side after=<checkout of the new version>
    python tools/bench_maps.py compare --out <folder> before after
    python tools/bench_maps.py flight --godot ... --out <folder> --side before=... --side after=...

With two sides every map is measured in both versions right after each other, so a graphics card that
gets warmer affects both alike. --godot falls back to the GODOT environment variable. The benchmark
script itself always comes from this checkout. Close other programs that use the graphics card first.
"flight" looks at the game in motion: a video with all versions side by side, picture rows, and numbers for
flicker and sudden jumps. It needs numpy and ffmpeg.
"""
import argparse
import csv
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tools" / "bench_maps.gd"
MAPS = [
    "star_forge", "naboo", "geonosis", "geonosis_rings", "kamino", "lucrehulk_dock", "umbara",
    "coruscant", "cato_neimoidia", "mustafar", "narkina_5", "atollon", "scarif", "tatooine", "death_star", "fondor",
    "hoth", "hoth_asteroids", "bespin_day", "bespin_sunset", "endor_executor", "mandalore", "jakku",
    "mon_cala", "vong_coruscant", "starkiller_base", "supremacy_dqar", "sinta_glacier", "exegol",
    "eadu", "lothal", "dathomir", "scarif_ground",
]
# Lines without any folder names, safe to share
KEEP = ("DEVICE|", "LOADED|", "SUN|", "BENCH|", "TRIS|", "PHOTO|")


def start(a, godot, out, tag, project, m, engine=(), options=()):
    """One Godot process for one map. Returns the lines of its log."""
    logs = out / ("logs_" + tag)
    logs.mkdir(parents=True, exist_ok=True)
    cmd = [godot, "--path", str(Path(project).resolve()), "--audio-driver", "Dummy", "--windowed",
           "--resolution", a.size, "--position", a.position, "--disable-vsync", *engine, "--script", str(SCRIPT), "--",
           "--maps=" + m, "--quality=" + a.quality, "--out=" + str(out), "--tag=" + tag, *options]
    if a.renderer:
        cmd[1:1] = ["--rendering-method", a.renderer]
    log = logs / (m + ".log")
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT)
        try:
            code = p.wait(a.timeout)
        except subprocess.TimeoutExpired:
            code = "timeout"
            if os.name == "nt":  # the console binary only starts the real one, so end both
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            p.kill()
    lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    errors = [ln for ln in lines if "SCRIPT ERROR" in ln or "SHADER ERROR" in ln]
    if code != 0:
        errors.insert(0, "Godot ended with " + str(code))
    return lines, errors


def run_one(a, godot, out, tag, project, m):
    t0 = time.time()
    lines, errors = start(a, godot, out, tag, project, m, options=[
        "--views=" + a.views, "--frames=" + str(a.frames), "--tris=" + str(int(a.tris)), "--steps=" + a.steps])
    rows = [ln for ln in lines if ln.startswith("BENCH|")]
    with open(out / ("results_%s.txt" % tag), "a", encoding="utf-8") as f:
        f.writelines(ln + "\n" for ln in lines if ln.startswith(KEEP))
    ok = bool(rows) and not errors
    print("%-16s %-8s %s %4.0fs errors=%d" % (m, tag, "ok  " if ok else "FAIL", time.time() - t0, len(errors)), flush=True)
    for ln in rows:
        c = ln[6:].split(",")
        print("    %-14s gpu %7s ms   frame %7s ms   draws %6s   triangles %9s" % (c[2], c[3], c[6], c[7], c[8]), flush=True)
    for ln in errors[:4]:
        print("    " + ln[:200], flush=True)
    return ok


def leftover(one, two, reach=6):
    """Difference of two pictures, block by block, after every block was moved to where it fits best."""
    import numpy as np
    best = np.full((9, 16), 255.0, np.float32)
    for dy in range(-reach, reach + 1):
        for dx in range(-reach, reach + 1):
            moved = np.abs(two - np.roll(one, (dy, dx), (0, 1)))
            best = np.minimum(best, moved.reshape(9, 20, 16, 20).mean(axis=(1, 3)))
    return best


def unrest(folder):
    """How restless the middle of the picture is, for every part of the flight.

    flicker: what changes from picture to picture although movement is taken out (0 to 255)
    pop:     strongest change of one block that happens in a single picture only
    detail:  how much structure there is, because a flat picture cannot flicker
    """
    import numpy as np
    parts = (folder / "parts.txt").read_text().split(",")
    raw = np.fromfile(str(folder / "center.raw"), np.uint8).reshape(len(parts), -1, 360, 640).astype(np.float32)
    rows = []
    for part, pics in zip(parts, raw):
        pics = pics[8:]  # after a cut the picture needs a moment
        half = pics.reshape(len(pics), 180, 2, 320, 2).mean(axis=(2, 4))
        rest = np.array([leftover(half[i], half[i + 1]) for i in range(len(half) - 1)])
        pop = (rest[1:-1] - np.maximum(rest[:-2], rest[2:])).max()
        flicker = np.median(rest.mean(axis=(1, 2)))
        if part == "slow":  # hardly any movement, so single pixels can be compared directly
            flicker = np.median(np.abs(pics[:-2] - 2.0 * pics[1:-1] + pics[2:]).mean(axis=(1, 2)))
        rows.append([part, float(flicker), float(pop), float(np.abs(np.diff(pics, axis=2)).mean())])
    return rows


def film(ffmpeg, folder, out, name):
    """Overview with three pictures per part, and six pictures in a row at full size."""
    n = 60
    jobs = {"overview": "select='eq(mod(n,20),10)',scale=480:-2,tile=3x6", "row_ship": "select='between(n,30,35)',crop=640:360,tile=3x2",
            "row_low": "select='between(n,%d,%d)',crop=640:360,tile=3x2" % (3 * n + 30, 3 * n + 35)}
    if not (folder / ("f%03d.jpg" % (4 * n))).exists():  # only the parts without the ship
        jobs = {"overview": "select='eq(mod(n,20),10)',scale=480:-2,tile=3x3", "row_low": jobs["row_ship"]}
    for what, chain in jobs.items():
        subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(folder / "f%03d.jpg"), "-vf", chain, "-frames:v", "1", "-q:v", "5",
                        str(out / ("%s_%s.jpg" % (name, what)))])


def flight(a):
    """Fly the same moves in every version: videos, picture rows and numbers for flicker and pops."""
    godot, out, sides = a.godot or os.environ.get("GODOT", ""), Path(a.out).resolve(), [s.split("=", 1) for s in a.side]
    ffmpeg = a.ffmpeg or os.environ.get("FFMPEG", "") or "ffmpeg"
    table, failed = out / "flight.csv", []
    out.mkdir(parents=True, exist_ok=True)
    for m in (MAPS if a.maps == "all" else a.maps.split(",")):
        folders = []
        for tag, project in sides:
            t0 = time.time()
            lines, errors = start(a, godot, out, tag, project, m, ["--fixed-fps", "30"], ["--flight=1"])
            folder = out / ("%s_%s" % (m, tag))
            ok = any(ln.startswith("FLOWN|") for ln in lines)
            print("%-16s %-8s %s %4.0fs errors=%d" % (m, tag, "ok  " if ok and not errors else "FAIL", time.time() - t0, len(errors)), flush=True)
            for ln in errors[:4]:
                print("    " + ln[:200], flush=True)
            if not ok or errors:
                failed.append("%s (%s)" % (m, tag))
            if not ok:
                continue
            folders.append(folder)
            fresh = not table.exists()
            with open(table, "a", encoding="utf-8") as f:
                if fresh:
                    f.write("map,version,part,flicker,pop,detail\n")
                for r in unrest(folder):
                    f.write("%s,%s,%s,%.3f,%.2f,%.3f\n" % (m, tag, *r))
                    print("    %-8s flicker %6.3f   strongest pop %6.2f   detail %6.3f" % tuple(r), flush=True)
            film(ffmpeg, folder, out, "%s_%s" % (m, tag))
        if folders:
            inputs = [x for f in folders for x in ("-framerate", "30", "-i", str(f / "f%03d.jpg"))]
            chain = "".join("[%d]scale=1280:-2[v%d];" % (i, i) for i in range(len(folders))) + "".join("[v%d]" % i for i in range(len(folders)))
            chain += "hstack=%d" % len(folders) if len(folders) > 1 else "null"
            subprocess.run([ffmpeg, "-v", "error", "-y", *inputs, "-filter_complex", chain, "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
                            str(out / (m + ".mp4"))])
        for f in folders:  # about 90 MB each
            shutil.rmtree(f)
    print("FAILED: " + (", ".join(failed) if failed else "none"))
    return 1 if failed else 0


def run(a):
    godot = a.godot or os.environ.get("GODOT", "")
    if not godot:
        sys.exit("Give the Godot binary with --godot or the GODOT environment variable.")
    out = Path(a.out).resolve()
    sides = [s.split("=", 1) for s in (a.side or ["run=" + str(ROOT)])]
    failed = []
    for m in (MAPS if a.maps == "all" else a.maps.split(",")):
        for tag, project in sides:
            if not run_one(a, godot, out, tag, project, m):
                failed.append("%s (%s)" % (m, tag))
    print("FAILED: " + (", ".join(failed) if failed else "none"))
    return 1 if failed else 0


def load(path):
    last = {}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            last[(r["map"], r["quality"], r["view"])] = r  # the last run of a view counts
    return last


def loading(path):
    last = {}
    if path.exists():
        for ln in path.read_text(encoding="utf-8").splitlines():
            if ln.startswith("LOADED|"):
                last[ln.split("|")[1]] = int(ln.split("ms=")[1])
    return last


def compare(a):
    out = Path(a.out)
    one, two = (load(out / ("bench_%s.csv" % t)) for t in (a.first, a.second))
    print("%s -> %s\n" % (a.first, a.second))
    print("| Map | View | GPU ms | Change | Frame ms | Change | Draw calls | Triangles |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    slower = []
    for key in one:
        if key not in two:
            print("| %s | %s | %s -> missing | | | | | |" % (key[0], key[2], one[key]["gpu_med_ms"]))
            continue
        cells = []
        for col in ("gpu_med_ms", "frame_med_ms"):
            x, y = float(one[key][col]), float(two[key][col])
            pct = (y - x) / x * 100.0 if x > 0 else 0.0
            if pct > a.tolerance:
                slower.append("%s/%s %s %+.0f %%" % (key[0], key[2], col.split("_")[0], pct))
            cells += ["%.1f -> %.1f" % (x, y), "%+.0f %%" % pct]
        cells += ["%s -> %s" % (one[key][c], two[key][c]) for c in ("draws", "prims")]
        print("| %s | %s | %s |" % (key[0], key[2], " | ".join(cells)))
    print("\nSlower by more than %.0f %%: %s" % (a.tolerance, ", ".join(slower) if slower else "none"))
    before, after = (loading(out / ("results_%s.txt" % t)) for t in (a.first, a.second))
    both = [m for m in before if m in after]
    if both:
        print("Building the map took %.1f s -> %.1f s on average, longest %.1f s -> %.1f s" % tuple(
            v / 1000.0 for v in (sum(before[m] for m in both) / len(both), sum(after[m] for m in both) / len(both),
                                 max(before[m] for m in both), max(after[m] for m in both))))
    return 1 if slower else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    f = sub.add_parser("flight")
    for x in (r, f):
        x.add_argument("--godot", default="")
        x.add_argument("--side", action="append", metavar="TAG=CHECKOUT", required=x is f)
        x.add_argument("--out", required=True)
        x.add_argument("--maps", default="all")
        x.add_argument("--quality", default="ultra")
        x.add_argument("--renderer", default="", help="mobile = the game as it looks on a phone")
        x.add_argument("--size", default="1600x900")
        x.add_argument("--position", default="3000,2000", help="window position; the default is off-screen")
        x.add_argument("--timeout", type=int, default=420)
    r.add_argument("--views", default="chase,sun,away")
    r.add_argument("--frames", type=int, default=90)
    r.add_argument("--steps", default="")
    r.add_argument("--tris", action="store_true")
    r.set_defaults(func=run)
    f.add_argument("--ffmpeg", default="", help="falls back to the FFMPEG environment variable and the PATH")
    f.set_defaults(func=flight)
    c = sub.add_parser("compare")
    c.add_argument("--out", required=True)
    c.add_argument("--tolerance", type=float, default=4.0)
    c.add_argument("first")
    c.add_argument("second")
    c.set_defaults(func=compare)
    a = p.parse_args()
    sys.exit(a.func(a))


if __name__ == "__main__":
    main()
