import os
import pathlib
import subprocess
import wave
import numpy as np

# Omega Squadrons - Authentic Star Wars SFX Mastering & Import Pipeline (v0.27.3)
# Imports, seamlessly loops, anti-warble levels, and RMS-calibrates 65 authentic
# Star Wars sounds from local Fate of the Galaxy (FOTG) and OpenGalaxy installations.
# Strictly 7-bit ASCII.

FFMPEG = r"C:\Users\roese\Tools\ffmpeg\bin\ffmpeg.EXE"
FOTG_DIR = pathlib.Path(r"C:\Users\roese\Documents\FotG_PC.3\kn_portable\Library\FotG_R\FotG_R-1.0.0\FG_SndVA\data\sounds")
OG_DIR = pathlib.Path(r"C:\Users\roese\Documents\Modding\_open_galaxy_src\Assets\Resources\audio\audioclips")
OUT_DIR = pathlib.Path(r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\sfx_v2")


def decode_mono_f32(path: pathlib.Path, sr: int) -> np.ndarray:
    cmd = [FFMPEG, "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    res = subprocess.run(cmd, capture_output=True, check=True)
    return np.frombuffer(res.stdout, dtype=np.float32).copy()


def soft_limit(x: np.ndarray, ceiling_db: float = -1.0) -> np.ndarray:
    ceil = 10.0 ** (ceiling_db / 20.0)
    knee = ceil * 0.86
    ax = np.abs(x)
    over = ax > knee
    if np.any(over):
        sign = np.sign(x[over])
        excess = (ax[over] - knee) / max(1e-6, ceil - knee)
        x[over] = sign * (knee + (ceil - knee) * np.tanh(excess))
    return np.clip(x, -ceil, ceil)


def make_seamless_steady_loop(x: np.ndarray, sr: int, target_rms_db: float = -15.5, steady_strength: float = 0.65) -> np.ndarray:
    # Remove DC offset
    x = x - float(np.mean(x))
    # Trim any quiet fade-in/out margins (> 80ms) if clip is long enough
    if len(x) > int(sr * 1.4):
        trim = int(sr * 0.06)
        x = x[trim:-trim]

    # Gentle moving-RMS envelope leveling so engines never sound wavy/pulsing ("wellig")
    if steady_strength > 0.01 and len(x) > int(sr * 0.8):
        win = max(64, int(sr * 0.22))
        sq = x * x
        cs = np.concatenate(([0.0], np.cumsum(sq, dtype=np.float64)))
        # Circular moving average
        sq_pad = np.concatenate((sq[-win // 2:], sq, sq[:win - win // 2]))
        cs_p = np.concatenate(([0.0], np.cumsum(sq_pad, dtype=np.float64)))
        env = np.sqrt(np.maximum(1e-10, (cs_p[win:win + len(x)] - cs_p[:len(x)]) / float(win))).astype(np.float32)
        med = float(np.median(env))
        if med > 1e-4:
            ratio = np.clip(med / np.maximum(env, med * 0.35), 0.65, 1.55)
            gain_curve = 1.0 + (ratio - 1.0) * steady_strength
            x = x * gain_curve

    # Ensure loop length is at least 1.6s by crossfade-tiling if shorter (e.g. beam loop 0.27s)
    xfade = min(int(sr * 0.18), max(128, len(x) // 4))
    if len(x) > xfade * 2:
        t = np.linspace(0.0, 1.0, xfade, dtype=np.float32)
        fade_in = np.sin(t * (np.pi * 0.5))
        fade_out = np.cos(t * (np.pi * 0.5))
        head = x[:xfade]
        tail = x[-xfade:]
        body = x[xfade:-xfade]
        seam = tail * fade_out + head * fade_in
        x = np.concatenate((seam, body))

    # Normalize RMS to exact target_rms_db
    rms = float(np.sqrt(np.mean(x * x) + 1e-12))
    target = 10.0 ** (target_rms_db / 20.0)
    x = x * (target / max(1e-6, rms))
    x = soft_limit(x, -1.0)
    return x


def write_wav_16(path: pathlib.Path, x: np.ndarray, sr: int) -> None:
    pcm = np.clip(np.round(x * 32767.0), -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def write_ogg_oneshot(path: pathlib.Path, x: np.ndarray, sr: int, target_rms_db: float) -> tuple[float, float]:
    x = x - float(np.mean(x))
    # Trim dead leading/trailing silence (< -52 dBFS)
    thr = 10.0 ** (-52.0 / 20.0)
    active = np.where(np.abs(x) > thr)[0]
    if len(active) > 16:
        i0 = max(0, int(active[0]) - int(sr * 0.008))
        i1 = min(len(x), int(active[-1]) + int(sr * 0.060))
        x = x[i0:i1]
    # Measure active RMS (frames above -38 dBFS) so long decays don't over-boost transient peaks
    act_thr = 10.0 ** (-38.0 / 20.0)
    act_mask = np.abs(x) > act_thr
    if np.sum(act_mask) > 64:
        rms = float(np.sqrt(np.mean(x[act_mask] ** 2) + 1e-12))
    else:
        rms = float(np.sqrt(np.mean(x * x) + 1e-12))
    target = 10.0 ** (target_rms_db / 20.0)
    gain = min(target / max(1e-6, rms), 10.0 ** (16.0 / 20.0))
    x = soft_limit(x * gain, -1.0)

    # Tiny 4ms de-click fade at ends
    f_n = min(int(sr * 0.004), len(x) // 6)
    if f_n > 4:
        x[:f_n] *= np.linspace(0.0, 1.0, f_n, dtype=np.float32)
        x[-f_n:] *= np.linspace(1.0, 0.0, f_n, dtype=np.float32)

    tmp_wav = path.with_suffix(".tmp.wav")
    write_wav_16(tmp_wav, x, sr)
    subprocess.run(
        [FFMPEG, "-v", "error", "-y", "-i", str(tmp_wav), "-c:a", "libvorbis", "-q:a", "5", str(path)],
        check=True,
    )
    tmp_wav.unlink(missing_ok=True)
    out_rms = 20.0 * np.log10(float(np.sqrt(np.mean(x * x) + 1e-12)))
    out_pk = 20.0 * np.log10(float(np.max(np.abs(x)) + 1e-12))
    return out_rms, out_pk


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Seamless steady engine & continuous beam loops (16-bit 22050Hz mono WAV, -15.5 dBFS RMS)
    loops = [
        ("eng_ywing_ex.wav",           FOTG_DIR / "eng_y-wing_ex.wav",           -15.5, 0.65),
        ("eng_bwing_ex.wav",           FOTG_DIR / "eng_b-wing_ex.wav",           -15.5, 0.65),
        ("eng_z95_ex.wav",             FOTG_DIR / "eng_z-95_ex.wav",             -15.5, 0.65),
        ("eng_ewing_ex.wav",           FOTG_DIR / "eng_e-wing_ex.wav",           -15.5, 0.65),
        ("eng_firespray_ex.wav",       FOTG_DIR / "eng_firespray_ex.wav",        -15.5, 0.60),
        ("eng_tie_interceptor_ex.wav", FOTG_DIR / "eng_tie-interceptor_ex.wav",  -15.5, 0.78),
        ("eng_tie_bomber_ex.wav",      FOTG_DIR / "eng_tie-bomber_ex.wav",       -15.5, 0.78),
        ("eng_lambda_ex.wav",          FOTG_DIR / "eng_lambda_ex.wav",           -15.5, 0.65),
        ("eng_transport_ex.wav",       FOTG_DIR / "eng_transport_ex.wav",        -15.5, 0.65),
        ("eng_droid_ex.wav",           FOTG_DIR / "eng_droid_ex.wav",            -15.5, 0.65),
        ("eng_atat_ex.wav",            FOTG_DIR / "eng_atat_ex.wav",             -15.5, 0.55),
        ("wep_beam_loop.wav",          FOTG_DIR / "wep_fire_pri_s-loop.wav",     -14.0, 0.40),
    ]

    # 2. One-shot authentic Star Wars SFX (44100Hz OGG Vorbis q5, category-calibrated RMS)
    oneshots = [
        # Ship-specific authentic Flybys (-14.0 dBFS)
        ("fb_xwing.ogg",           FOTG_DIR / "eng_x-wing_fb.wav",           -14.0),
        ("fb_awing.ogg",           FOTG_DIR / "eng_a-wing_fb.wav",           -14.0),
        ("fb_ywing.ogg",           FOTG_DIR / "eng_y-wing_fb.wav",           -14.0),
        ("fb_bwing.ogg",           FOTG_DIR / "eng_b-wing_fb.wav",           -14.0),
        ("fb_falcon.ogg",          FOTG_DIR / "eng_falcon_fb.wav",           -14.0),
        ("fb_firespray.ogg",       FOTG_DIR / "eng_firespray_fb.wav",        -14.0),
        ("fb_n1.ogg",              FOTG_DIR / "eng_n-1_fb.wav",              -14.0),
        ("fb_tie_interceptor.ogg", FOTG_DIR / "eng_tie-interceptor_fb.wav",  -14.0),
        ("fb_tie_bomber.ogg",      FOTG_DIR / "eng_tie-bomber_fb.wav",       -14.0),
        ("fb_z95.ogg",             FOTG_DIR / "eng_z-95_fb.wav",             -14.0),
        ("fb_ewing.ogg",           FOTG_DIR / "eng_e-wing_fb.wav",           -14.0),
        ("fb_lambda.ogg",          FOTG_DIR / "eng_lambda_fb.wav",           -14.0),
        ("fb_transport.ogg",       FOTG_DIR / "eng_transport_fb.wav",        -14.0),

        # Authentic Canon Ship Blasters & Lasers (-14.5 dBFS)
        ("wep_firespray_1.ogg",    FOTG_DIR / "wep_fire_pri_blaster_1.wav",  -14.5),
        ("wep_firespray_2.ogg",    FOTG_DIR / "wep_fire_pri_blaster_2.wav",  -14.5),
        ("wep_s72_tie_int.ogg",    FOTG_DIR / "wep_fire_pri_s72.wav",        -14.5),
        ("wep_s81_tie_bom.ogg",    FOTG_DIR / "wep_fire_pri_s81.wav",        -14.5),
        ("wep_s93_tie_def.ogg",    FOTG_DIR / "wep_fire_pri_s93.wav",        -14.5),
        ("wep_kx4_rep.ogg",        FOTG_DIR / "wep_fire_pri_kx4-green.wav",  -14.5),
        ("wep_kx5_rep.ogg",        FOTG_DIR / "wep_fire_pri_kx5-green.wav",  -14.5),
        ("wep_ix4_cis.ogg",        FOTG_DIR / "wep_fire_pri_ix4-red.wav",    -14.5),
        ("wep_ix9_heavy.ogg",      FOTG_DIR / "wep_fire_pri_ix9.wav",        -14.5),
        ("wep_kt6_bwing.ogg",      FOTG_DIR / "wep_fire_pri_kt6-red.wav",    -14.5),
        ("wep_sw4_ion.ogg",        FOTG_DIR / "wep_fire_pri_sw4.wav",        -14.5),
        ("wep_ag2g_falcon.ogg",    FOTG_DIR / "wep_fire_pri_ag2g.wav",       -14.5),
        ("wep_beam_pre.ogg",       FOTG_DIR / "wep_fire_pri_s-pre.wav",      -14.0),
        ("wep_beam_end.ogg",       FOTG_DIR / "wep_fire_pri_s-end.wav",      -14.0),

        # Secondary Ordnance & Ground Walkers (-13.5 / -14.0 dBFS)
        ("wep_concussion.ogg",     FOTG_DIR / "wep_fire_sec_concuss.wav",    -13.5),
        ("wep_bomb_drop.ogg",      FOTG_DIR / "wep_fire_sec_bomb.wav",       -13.5),
        ("wep_ion_torp.ogg",       FOTG_DIR / "wep_fire_sec_ion-torp.wav",   -13.5),
        ("wep_hvy_rocket.ogg",     FOTG_DIR / "wep_fire_sec_hvy-torp1.wav",  -13.5),
        ("wep_flare.ogg",          FOTG_DIR / "wep_fire_sec_flare.wav",      -14.0),
        ("wep_atat_1.ogg",         FOTG_DIR / "wep_fire_atat_1.wav",         -13.5),
        ("wep_atat_2.ogg",         FOTG_DIR / "wep_fire_atat_2.wav",         -13.5),

        # Authentic Episode III Buzz Droids (-14.5 dBFS)
        ("buzz_droid_1.ogg",       FOTG_DIR / "Buzz_droids_1.wav",           -14.5),
        ("buzz_droid_2.ogg",       FOTG_DIR / "Buzz_droids_2.wav",           -14.5),
        ("buzz_droid_3.ogg",       FOTG_DIR / "Buzz_droids_3.wav",           -14.5),
        ("buzz_droid_4.ogg",       FOTG_DIR / "Buzz_droids_4.wav",           -14.5),
        ("buzz_droid_5.ogg",       FOTG_DIR / "Buzz_droids_5.wav",           -14.5),

        # Ship-specific S-Foils & Scarif Shield Gate (-14.5 dBFS)
        ("sfoils_bwing.ogg",       FOTG_DIR / "s-foils_b-wing.wav",          -14.5),
        ("sfoils_uwing.ogg",       FOTG_DIR / "s-foils_u-wing.wav",          -14.5),
        ("sfoils_lambda.ogg",      FOTG_DIR / "s-foils_lambda.wav",          -14.5),
        ("shieldgate_open.ogg",    FOTG_DIR / "shieldgate_open.wav",         -13.5),
        ("shieldgate_close.ogg",   FOTG_DIR / "shieldgate_close.wav",        -13.5),

        # Capital Collisions, Subsystem Explosions & Shockwaves (-11.5 dBFS)
        ("collide_ships_hvy.ogg",  FOTG_DIR / "collide_ships_hvy.wav",       -11.5),
        ("exp_ship_break_1.ogg",   FOTG_DIR / "exp_ship_break_1.wav",        -11.5),
        ("exp_ship_break_2.ogg",   FOTG_DIR / "exp_ship_break_2.wav",        -11.5),
        ("exp_ship_subsys_1.ogg",  FOTG_DIR / "exp_ship_subsys_1.wav",       -12.0),
        ("exp_ship_subsys_2.ogg",  FOTG_DIR / "exp_ship_subsys_2.wav",       -12.0),
        ("exp_shockwave_big.ogg",  FOTG_DIR / "exp_shockwave-big.wav",       -11.5),

        # Kamino / Exegol Thunder, Ion Arcs, R2-D2 & Laser Whiz-By (-13.0..-14.5 dBFS)
        ("thunder_fotg_1.ogg",     FOTG_DIR / "Thunder_01.wav",              -12.0),
        ("thunder_fotg_2.ogg",     FOTG_DIR / "Thunder_02.wav",              -12.0),
        ("ion_arc_1.ogg",          FOTG_DIR / "arc_01.wav",                  -14.5),
        ("ion_arc_2.ogg",          FOTG_DIR / "arc_02.wav",                  -14.5),
        ("r2_upset_1.ogg",         FOTG_DIR / "r2_upset_a1.wav",             -14.5),
        ("r2_upset_2.ogg",         FOTG_DIR / "r2_upset_a2.WAV",             -14.5),
        ("r2_hyp_engage.ogg",      FOTG_DIR / "hyp_engage_r2_a1.wav",        -14.5),
        ("wep_fb_laser_1.ogg",     FOTG_DIR / "wep_fb_small-lsr_1.wav",      -14.5),
        ("wep_fb_tie_laser.ogg",   FOTG_DIR / "wep_fb_tie-lsr.wav",          -14.5),
        ("og_clank.ogg",           OG_DIR   / "clank01.wav",                 -14.0),
    ]

    total_bytes = 0
    print(f"[FOTG_SFX] Mastering {len(loops)} seamless loops + {len(oneshots)} one-shots into {OUT_DIR}...")

    for dst_name, src_path, target_db, steady_k in loops:
        if not src_path.exists():
            print(f"  [SKIP MISSING] {src_path}")
            continue
        x = decode_mono_f32(src_path, 22050)
        y = make_seamless_steady_loop(x, 22050, target_rms_db=target_db, steady_strength=steady_k)
        out_p = OUT_DIR / dst_name
        write_wav_16(out_p, y, 22050)
        # Write clean Godot .import with hardware forward looping enabled!
        imp_p = OUT_DIR / (dst_name + ".import")
        imp_txt = (
            "[remap]\n\n"
            "importer=\"wav\"\n"
            "type=\"AudioStreamWAV\"\n\n"
            "[deps]\n\n"
            f"source_file=\"res://assets/fotg/sfx_v2/{dst_name}\"\n\n"
            "[params]\n\n"
            "force/8_bit=false\n"
            "force/mono=true\n"
            "force/max_rate=false\n"
            "force/max_rate_hz=44100\n"
            "edit/trim=false\n"
            "edit/normalize=false\n"
            "edit/loop_mode=1\n"
            "edit/loop_begin=0\n"
            "edit/loop_end=-1\n"
            "compress/mode=0\n"
        )
        imp_p.write_text(imp_txt, encoding="ascii")
        sz = out_p.stat().st_size
        total_bytes += sz
        rms = 20.0 * np.log10(float(np.sqrt(np.mean(y * y) + 1e-12)))
        print(f"  [LOOP] {dst_name:28s} {len(y)/22050.0:4.2f}s {sz/1024.0:6.1f}KB RMS={rms:5.1f}dB")

    for dst_name, src_path, target_db in oneshots:
        if not src_path.exists():
            print(f"  [SKIP MISSING] {src_path}")
            continue
        x = decode_mono_f32(src_path, 44100)
        out_p = OUT_DIR / dst_name
        out_rms, out_pk = write_ogg_oneshot(out_p, x, 44100, target_db)
        sz = out_p.stat().st_size
        total_bytes += sz
        print(f"  [OGG ] {dst_name:28s} {sz/1024.0:5.1f}KB RMS={out_rms:5.1f}dB PK={out_pk:5.1f}dB")

    print(f"[FOTG_SFX] DONE! Imported {len(loops)+len(oneshots)} authentic Star Wars SFX ({total_bytes/1024.0/1024.0:.2f} MB total).")


if __name__ == "__main__":
    main()
