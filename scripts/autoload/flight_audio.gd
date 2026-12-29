extends Node

# 100% Authentic FotG, Open-Galaxy & Classical Symphonic Audio Engine (v0.19.0).
# Features 14 Public Domain / CC0 orchestral classical recordings (matching Order 42),
# per-theater curated mappings across all 25 battles, randomized main menu shuffle with
# Now Playing metadata signal, smooth launch fade-out, and post-loading level music start.
# Strictly 7-bit ASCII.

signal track_changed(title: String, composer: String, track_id: String)

var _music: AudioStreamPlayer
var _music_fade: AudioStreamPlayer
var _music_tween: Tween = null
var _music_should_loop: bool = true
var _menu_shuffle_active: bool = false
var _last_menu_track_id: String = ""
var _cur_track_id: String = ""
var _cur_track_title: String = ""
var _cur_track_composer: String = ""
var _stinger: AudioStreamPlayer
var _ambience: AudioStreamPlayer
var _engine: AudioStreamPlayer
var _atmo_player: AudioStreamPlayer
var _atmo_cloud_player: AudioStreamPlayer
var _sandstorm_player: AudioStreamPlayer
var _sandstorm_wav: AudioStreamWAV = null
var _reentry_wav: AudioStreamWAV = null
var _cloud_rush_wav: AudioStreamWAV = null
var _pool: Array[AudioStreamPlayer] = []
var _pool_i: int = 0
var _audio_3d_root: Node3D = null
var _pool_3d: Array[AudioStreamPlayer3D] = []
var _pool_3d_i: int = 0
var _exp_pool_3d: Array[AudioStreamPlayer3D] = []
var _exp_pool_3d_i: int = 0
var _recent_exp_times_ms: Array[int] = []
var _last_exp_pos: Vector3 = Vector3(1.0e9, 1.0e9, 1.0e9)
var _last_exp_ms: int = 0
var _cache: Dictionary = {}
var _stream_paths: Dictionary = {}
var _cur_track: String = ""
var _cur_music_gain_db: float = 0.0
var _cur_engine_ship: String = ""
var _cur_engine_gain_db: float = 0.0
var _rng := RandomNumberGenerator.new()

const MUSIC_BASE_DB: float = -9.0
const CUSTOM_MUSIC_DIR: String = "user://music"
const EXP_POOL_3D_SIZE: int = 16
const EXP_UNIT_SIZE_FIGHTER: float = 95.0
const EXP_UNIT_SIZE_CAPITAL: float = 240.0
const EXP_MAX_DISTANCE: float = 2200.0
const EXP_PANNING_STRENGTH: float = 1.35
const EXP_FILTER_CUTOFF_HZ: float = 2600.0
const EXP_FILTER_DB: float = -18.0
const EXP_BASE_DB_FIGHTER: float = -13.0
const EXP_BASE_DB_CAPITAL: float = -10.5

# Forensic per-asset loudness calibration (v0.27.2) measured across all 127 audio files.
# Normalizes each category to a consistent active RMS target with safe peak headroom:
#   Engines:    -15.5 dBFS   | Blasters/Lasers: -14.5 dBFS
#   Explosions: -11.5 dBFS   | Impacts/Specials: -13.5 dBFS
#   UI/Alerts:  -15.0 dBFS   | Music/OST:       -17.0 dBFS
const STREAM_GAIN_DB: Dictionary = {
	# --- Engines (target -15.5 dBFS active RMS) ---
	"res://assets/fotg/sfx/eng_xwing.mp3": -2.7,
	"res://assets/fotg/sfx/engine_awing.wav": -2.8,
	"res://assets/fotg/sfx/engine_largeship.wav": -7.2,
	"res://assets/fotg/sfx/eng_n1.mp3": -1.7,
	"res://assets/fotg/sfx/eng_falcon.mp3": 0.5,
	"res://assets/fotg/sfx/engine04_snowspeeder.wav": 0.6,
	"res://assets/fotg/sfx/eng_tie.mp3": -0.3,
	"res://assets/fotg/sfx/eng_tie_steady.wav": 1.7,
	"res://assets/fotg/sfx/eng_lambda.mp3": 2.2,
	"res://assets/fotg/sfx/eng_vulture.mp3": 10.5,
	# --- Lasers, Blasters & Heavy Cannons (target -14.5 dBFS) ---
	"res://assets/fotg/sfx/xwing_laser.mp3": 0.4,
	"res://assets/og/audio/weapon02_xwinglaser.wav": -1.2,
	"res://assets/fotg/sfx/awing_laser.mp3": 1.3,
	"res://assets/fotg/sfx/tie_laser.mp3": 0.3,
	"res://assets/fotg/sfx/tie_laser2.mp3": 2.2,
	"res://assets/og/audio/weapon01_tiefighterlaser.wav": -3.2,
	"res://assets/fotg/sfx/falcon_laser.mp3": 0.5,
	"res://assets/fotg/sfx/yt1300_laser.mp3": 0.9,
	"res://assets/fotg/sfx/heavy_laser.mp3": 0.3,
	"res://assets/fotg/sfx/blaster1.mp3": 0.3,
	"res://assets/fotg/sfx/blaster2.mp3": 2.8,
	"res://assets/og/audio/weapon04_n1laser.wav": -1.5,
	"res://assets/og/audio/weapon05_snowspeederlaser.wav": 0.5,
	"res://assets/fotg/sfx/atat_laser.mp3": 2.0,
	"res://assets/fotg/sfx/turbolaser.mp3": 2.2,
	"res://assets/og/audio/Turbolaser.wav": 0.8,
	"res://assets/og/audio/turbolaser_ac.wav": -6.8,
	"res://assets/og/audio/turbolaser_af.wav": -4.5,
	"res://assets/fotg/sfx/weapon_ioncannon.wav": -7.2,
	"res://assets/fotg/sfx/weapon_plasma.wav": -2.8,
	"res://assets/fotg/sfx/stormtrooper_blaster.mp3": -5.5,
	# --- Explosions & Impacts (target -11.5 dBFS / hits -13.5 dBFS) ---
	"res://assets/fotg/sfx/exp_fighter1.mp3": -3.2,
	"res://assets/fotg/sfx/exp_fighter2.mp3": -7.2,
	"res://assets/fotg/sfx/exp_medium.mp3": -2.0,
	"res://assets/fotg/sfx/mid_explosion_01.wav": -1.2,
	"res://assets/fotg/sfx/mid_explosion_02.wav": -1.5,
	"res://assets/fotg/sfx/mid_explosion_03.wav": 0.2,
	"res://assets/fotg/sfx/mid_explosion_04.wav": -0.3,
	"res://assets/fotg/sfx/proton_explosion1.wav": -2.5,
	"res://assets/fotg/sfx/proton_explosion2.wav": -2.5,
	"res://assets/fotg/sfx/exp_heavy.mp3": -4.0,
	"res://assets/fotg/sfx/exp_capital.mp3": 0.4,
	"res://assets/fotg/sfx/exp_shockwave.mp3": 0.8,
	"res://assets/fotg/sfx/exp_underwater.mp3": -1.0,
	"res://assets/fotg/sfx/impact02_unshieldedhit.wav": -7.8,
	"res://assets/fotg/sfx/impact03_crash.wav": -3.8,
	"res://assets/fotg/sfx/shield_hit.mp3": 3.2,
	# --- Specials, Hyperspace, Flyby, Walkers & Ambience ---
	"res://assets/fotg/sfx/afterburner.mp3": -4.8,
	"res://assets/fotg/sfx/torpedo.mp3": -1.0,
	"res://assets/og/audio/weapon03_protontorpedo.wav": 0.8,
	"res://assets/fotg/sfx/weapon_counter_measure.wav": -4.2,
	"res://assets/fotg/sfx/hyperdrive_jump.mp3": -2.0,
	"res://assets/fotg/sfx/hyperspace_tunnel.mp3": -6.2,
	"res://assets/fotg/sfx/hyperspace_exit.mp3": 1.5,
	"res://assets/fotg/sfx/tie_flyby.mp3": -0.4,
	"res://assets/fotg/sfx/vulture_flyby.mp3": 1.4,
	"res://assets/fotg/sfx/atat_step.mp3": 0.2,
	"res://assets/fotg/sfx/atst_step.mp3": 0.0,
	"res://assets/fotg/sfx/seismic_drop.mp3": -0.5,
	"res://assets/fotg/sfx/seismic_blast.mp3": -1.2,
	"res://assets/fotg/sfx/sfoils.mp3": 0.2,
	"res://assets/fotg/sfx/wings_open.wav": 2.2,
	"res://assets/fotg/sfx/wings_close.wav": 2.0,
	"res://assets/fotg/sfx/r2d2.wav": 1.4,
	"res://assets/fotg/sfx/r5.wav": -2.2,
	"res://assets/fotg/sfx/hangar.mp3": -1.5,
	"res://assets/fotg/sfx/thunder_strike.mp3": 2.8,
	"res://assets/fotg/sfx/rain_heavy.mp3": 6.0,
	# --- UI & Warnings (target -15.0 dBFS) ---
	"res://assets/fotg/sfx/beep01_toggle.wav": 4.0,
	"res://assets/og/audio/shortbeep.wav": -6.5,
	"res://assets/fotg/sfx/beep06_positive.wav": -4.8,
	"res://assets/fotg/sfx/beep03_weaponchange.wav": 5.2,
	"res://assets/fotg/sfx/beep_alert.mp3": -5.2,
	"res://assets/fotg/sfx/beep_warning.mp3": 4.8,
	"res://assets/fotg/sfx/target_lock.mp3": -0.5,
	# --- Classical & Bundled Music Tracks (target -17.0 dBFS active RMS) ---
	"res://assets/music/bach_adagio.mp3": 2.8,
	"res://assets/music/dvorak_newworld4.mp3": 1.8,
	"res://assets/music/dvorak_scherzo.mp3": 2.0,
	"res://assets/music/vivaldi_summer_storm.mp3": 2.0,
	"res://assets/music/beethoven_7_allegretto.mp3": 1.6,
	"res://assets/music/mercury.mp3": 1.2,
	"res://assets/music/jupiter.mp3": 0.8,
	"res://assets/music/saturn.mp3": 0.2,
	"res://assets/music/neptune.mp3": 0.2,
	"res://assets/music/bach_toccata_fugue.mp3": -0.2,
	"res://assets/music/mars.mp3": -0.8,
	"res://assets/music/bald_mountain.mp3": -1.8,
	"res://assets/music/rachmaninoff_paganini.mp3": -2.4,
	"res://assets/music/mountain_king.mp3": -3.0,
	"res://assets/music/rogue_ost/rs_01_main_fanfare_theme.ogg": -3.8,
	"res://assets/music/rogue_ost/rs_02_hangar_briefing.ogg": -2.4,
	"res://assets/music/rogue_ost/rs_03_rogue_assault_theme.ogg": -2.6,
	"res://assets/music/rogue_ost/rs_04_orbital_fleet_clash.ogg": -2.2,
	"res://assets/music/rogue_ost/rs_05_hoth_snowspeeder_march.ogg": -2.2,
	"res://assets/music/rogue_ost/rs_06_trench_reactor_chase.ogg": -2.2,
	"res://assets/music/rogue_ost/rs_07_endor_scarif_strike.ogg": -1.9,
	"res://assets/music/rogue_ost/rs_08_dark_armada_sith.ogg": -1.9,
	"res://assets/music/rogue_ost/rs_09_victory_fanfare.ogg": -3.6,
	"res://assets/music/rogue_ost/rs_10_defeat_elegy.ogg": -3.9,
	"res://assets/music/rogue_ost/rs_11_hyperspace_arrival_stinger.ogg": -5.2,
	"res://assets/music/rogue_ost/rs_12_thrawn_toccata_star_cluster.ogg": -2.4,
	"res://assets/og/audio/adventure.mp3": -5.0,
	"res://assets/og/audio/battle.mp3": -0.4,
	"res://assets/og/audio/chase.mp3": -4.2,
	"res://assets/og/audio/deathstar.ogg": -0.2,
	"res://assets/og/audio/endor.ogg": -7.9,
	"res://assets/og/audio/hoth.ogg": -4.4,
	"res://assets/voices/ackbar_nonnah_brief.mp3": -1.5,
	"res://assets/voices/ackbar_sullust_brief.mp3": -1.5,
	"res://assets/voices/ackbar_sullust_intro.mp3": -1.5,
	"res://assets/voices/ackbar_sullust_outro.mp3": -1.5,
	"res://assets/voices/ackbar_sullust_shield_down.mp3": -1.5,
}

var _music_muted: bool = false
var _custom_music_files: Dictionary = {}

# 14 curated Public Domain / CC0 classical orchestral works (same library as Order 42).
const CLASSICAL_TRACKS: Dictionary = {
	"mars": {
		"path": "res://assets/music/mars.mp3",
		"title": "The Planets: I. Mars, the Bringer of War",
		"composer": "Gustav Holst",
	},
	"jupiter": {
		"path": "res://assets/music/jupiter.mp3",
		"title": "The Planets: IV. Jupiter, the Bringer of Jollity",
		"composer": "Gustav Holst",
	},
	"mercury": {
		"path": "res://assets/music/mercury.mp3",
		"title": "The Planets: III. Mercury, the Winged Messenger",
		"composer": "Gustav Holst",
	},
	"saturn": {
		"path": "res://assets/music/saturn.mp3",
		"title": "The Planets: V. Saturn, the Bringer of Old Age",
		"composer": "Gustav Holst",
	},
	"neptune": {
		"path": "res://assets/music/neptune.mp3",
		"title": "The Planets: VII. Neptune, the Mystic",
		"composer": "Gustav Holst",
	},
	"dvorak_newworld4": {
		"path": "res://assets/music/dvorak_newworld4.mp3",
		"title": "Symphony No. 9 'New World', IV. Allegro con fuoco",
		"composer": "Antonin Dvorak",
	},
	"dvorak_scherzo": {
		"path": "res://assets/music/dvorak_scherzo.mp3",
		"title": "Symphony No. 9 'New World', III. Scherzo",
		"composer": "Antonin Dvorak",
	},
	"bald_mountain": {
		"path": "res://assets/music/bald_mountain.mp3",
		"title": "Night on Bald Mountain",
		"composer": "Modest Mussorgsky",
	},
	"mountain_king": {
		"path": "res://assets/music/mountain_king.mp3",
		"title": "In the Hall of the Mountain King",
		"composer": "Edvard Grieg",
	},
	"vivaldi_summer_storm": {
		"path": "res://assets/music/vivaldi_summer_storm.mp3",
		"title": "The Four Seasons: Summer, III. Presto",
		"composer": "Antonio Vivaldi",
	},
	"beethoven_7_allegretto": {
		"path": "res://assets/music/beethoven_7_allegretto.mp3",
		"title": "Symphony No. 7, II. Allegretto",
		"composer": "Ludwig van Beethoven",
	},
	"rachmaninoff_paganini": {
		"path": "res://assets/music/rachmaninoff_paganini.mp3",
		"title": "Rhapsody on a Theme of Paganini, Op. 43",
		"composer": "Sergei Rachmaninoff",
	},
	"bach_toccata_fugue": {
		"path": "res://assets/music/bach_toccata_fugue.mp3",
		"title": "Toccata & Fugue in D Minor, BWV 565",
		"composer": "J.S. Bach",
	},
	"bach_adagio": {
		"path": "res://assets/music/bach_adagio.mp3",
		"title": "Adagio in D Minor, BWV 974",
		"composer": "J.S. Bach / Marcello",
	},
}

const MENU_CLASSICAL_IDS: Array = [
	"jupiter",
	"mars",
	"mercury",
	"saturn",
	"neptune",
	"dvorak_newworld4",
	"dvorak_scherzo",
	"bald_mountain",
	"mountain_king",
	"vivaldi_summer_storm",
	"beethoven_7_allegretto",
	"rachmaninoff_paganini",
	"bach_toccata_fugue",
	"bach_adagio",
]

# Real bundled in-app OGG/MP3 soundtrack tracks shipped in both Desktop and Android builds.
# Automatically discovered whenever classical MP3 recordings are excluded (e.g. Android APK).
const BUNDLED_OST_TRACKS: Dictionary = {
	"rs_01_main_fanfare": {
		"path": "res://assets/music/rogue_ost/rs_01_main_fanfare_theme.ogg",
		"title": "Main Fanfare Theme",
		"composer": "Omega Squadrons OST",
	},
	"rs_02_hangar_briefing": {
		"path": "res://assets/music/rogue_ost/rs_02_hangar_briefing.ogg",
		"title": "Hangar Briefing",
		"composer": "Omega Squadrons OST",
	},
	"rs_03_rogue_assault": {
		"path": "res://assets/music/rogue_ost/rs_03_rogue_assault_theme.ogg",
		"title": "Rogue Assault Theme",
		"composer": "Omega Squadrons OST",
	},
	"rs_04_orbital_clash": {
		"path": "res://assets/music/rogue_ost/rs_04_orbital_fleet_clash.ogg",
		"title": "Orbital Fleet Clash",
		"composer": "Omega Squadrons OST",
	},
	"rs_05_hoth_march": {
		"path": "res://assets/music/rogue_ost/rs_05_hoth_snowspeeder_march.ogg",
		"title": "Hoth Snowspeeder March",
		"composer": "Omega Squadrons OST",
	},
	"rs_06_trench_chase": {
		"path": "res://assets/music/rogue_ost/rs_06_trench_reactor_chase.ogg",
		"title": "Trench Reactor Chase",
		"composer": "Omega Squadrons OST",
	},
	"rs_07_endor_scarif": {
		"path": "res://assets/music/rogue_ost/rs_07_endor_scarif_strike.ogg",
		"title": "Endor & Scarif Strike",
		"composer": "Omega Squadrons OST",
	},
	"rs_08_dark_armada": {
		"path": "res://assets/music/rogue_ost/rs_08_dark_armada_sith.ogg",
		"title": "Dark Armada",
		"composer": "Omega Squadrons OST",
	},
	"rs_12_thrawn_toccata": {
		"path": "res://assets/music/rogue_ost/rs_12_thrawn_toccata_star_cluster.ogg",
		"title": "Thrawn Toccata",
		"composer": "Omega Squadrons OST",
	},
	"og_adventure": {
		"path": "res://assets/og/audio/adventure.mp3",
		"title": "Galactic Adventure",
		"composer": "OpenGalaxy OST",
	},
	"og_battle": {
		"path": "res://assets/og/audio/battle.mp3",
		"title": "Starfighter Battle",
		"composer": "OpenGalaxy OST",
	},
	"og_chase": {
		"path": "res://assets/og/audio/chase.mp3",
		"title": "Trench Chase",
		"composer": "OpenGalaxy OST",
	},
	"og_deathstar": {
		"path": "res://assets/og/audio/deathstar.ogg",
		"title": "Death Star Assault",
		"composer": "OpenGalaxy OST",
	},
	"og_endor": {
		"path": "res://assets/og/audio/endor.ogg",
		"title": "Battle of Endor",
		"composer": "OpenGalaxy OST",
	},
	"og_hoth": {
		"path": "res://assets/og/audio/hoth.ogg",
		"title": "Battle of Hoth",
		"composer": "OpenGalaxy OST",
	},
}

const BUNDLED_SPECIAL_TRACKS: Dictionary = {
	"victory": {
		"path": "res://assets/music/rogue_ost/rs_09_victory_fanfare.ogg",
		"title": "Victory Fanfare",
		"composer": "Omega Squadrons OST",
	},
	"defeat": {
		"path": "res://assets/music/rogue_ost/rs_10_defeat_elegy.ogg",
		"title": "Defeat Elegy",
		"composer": "Omega Squadrons OST",
	},
}

const CLASSICAL_TO_BUNDLED_FALLBACK: Dictionary = {
	"mars": "rs_05_hoth_march",
	"jupiter": "rs_01_main_fanfare",
	"mercury": "rs_06_trench_chase",
	"saturn": "rs_08_dark_armada",
	"neptune": "rs_02_hangar_briefing",
	"dvorak_newworld4": "rs_04_orbital_clash",
	"dvorak_scherzo": "rs_03_rogue_assault",
	"bald_mountain": "rs_08_dark_armada",
	"mountain_king": "og_deathstar",
	"vivaldi_summer_storm": "og_chase",
	"beethoven_7_allegretto": "og_endor",
	"rachmaninoff_paganini": "og_adventure",
	"bach_toccata_fugue": "rs_12_thrawn_toccata",
	"bach_adagio": "rs_02_hangar_briefing",
}

# Curated classical soundtrack assignment for every one of the 32 theaters.
const THEATER_MUSIC_MAP: Dictionary = {
	"star_forge": "bald_mountain",
	"naboo": "jupiter",
	"geonosis": "dvorak_scherzo",
	"geonosis_rings": "mercury",
	"kamino": "vivaldi_summer_storm",
	"lucrehulk_dock": "mountain_king",
	"umbara": "neptune",
	"coruscant": "dvorak_newworld4",
	"cato_neimoidia": "beethoven_7_allegretto",
	"mustafar": "bald_mountain",
	"narkina_5": "beethoven_7_allegretto",
	"atollon": "bach_toccata_fugue",
	"lothal": "jupiter",
	"eadu": "vivaldi_summer_storm",
	"scarif": "jupiter",
	"tatooine": "dvorak_scherzo",
	"death_star": "mars",
	"fondor": "mercury",
	"hoth": "mars",
	"hoth_asteroids": "vivaldi_summer_storm",
	"bespin_day": "jupiter",
	"bespin_sunset": "rachmaninoff_paganini",
	"endor_executor": "dvorak_newworld4",
	"mandalore": "beethoven_7_allegretto",
	"jakku": "saturn",
	"dathomir": "bach_toccata_fugue",
	"mon_cala": "dvorak_newworld4",
	"vong_coruscant": "saturn",
	"starkiller_base": "mountain_king",
	"supremacy_dqar": "mars",
	"sinta_glacier": "mercury",
	"exegol": "bald_mountain",
}

const MUSIC_MAP: Dictionary = {
	"menu": ["res://assets/music/jupiter.mp3"],
	"hangar": ["res://assets/music/bach_adagio.mp3"],
	"explorer": ["res://assets/music/bach_adagio.mp3"],
	"rogue": ["res://assets/music/dvorak_newworld4.mp3"],
	"battle": ["res://assets/music/dvorak_scherzo.mp3"],
	"space": ["res://assets/music/dvorak_newworld4.mp3"],
	"hoth": ["res://assets/music/mars.mp3"],
	"death_star": ["res://assets/music/mars.mp3"],
	"chase": ["res://assets/music/vivaldi_summer_storm.mp3"],
	"endor": ["res://assets/music/dvorak_newworld4.mp3"],
	"scarif": ["res://assets/music/jupiter.mp3"],
	"dark_armada": ["res://assets/music/bald_mountain.mp3"],
	"thrawn": ["res://assets/music/bach_toccata_fugue.mp3"],
	"victory": ["res://assets/music/jupiter.mp3"],
	"defeat": ["res://assets/music/beethoven_7_allegretto.mp3"],
}

const STINGER_MAP: Dictionary = {}

const ENGINE_MAP: Dictionary = {
	"xwing": "res://assets/fotg/sfx/eng_xwing.mp3",
	"xwing_t70": "res://assets/fotg/sfx_v2/eng_ewing_ex.wav",
	"poe_xwing": "res://assets/fotg/sfx_v2/eng_ewing_ex.wav",
	"ywing": "res://assets/fotg/sfx_v2/eng_ywing_ex.wav",
	"btlb_ywing": "res://assets/fotg/sfx_v2/eng_ywing_ex.wav",
	"ywing_bta": "res://assets/fotg/sfx_v2/eng_ywing_ex.wav",
	"awing": "res://assets/fotg/sfx/engine_awing.wav",
	"bwing": "res://assets/fotg/sfx_v2/eng_bwing_ex.wav",
	"uwing": "res://assets/fotg/sfx_v2/eng_transport_ex.wav",
	"falcon": "res://assets/fotg/sfx/eng_falcon.mp3",
	"firespray": "res://assets/fotg/sfx_v2/eng_firespray_ex.wav",
	"slave1": "res://assets/fotg/sfx_v2/eng_firespray_ex.wav",
	"arc170": "res://assets/fotg/sfx_v2/eng_z95_ex.wav",
	"z95": "res://assets/fotg/sfx_v2/eng_z95_ex.wav",
	"n1": "res://assets/fotg/sfx/eng_n1.mp3",
	"laat": "res://assets/fotg/sfx_v2/eng_transport_ex.wav",
	"snowspeeder": "res://assets/fotg/sfx/engine04_snowspeeder.wav",
	"cloud_car": "res://assets/fotg/sfx_v2/eng_lambda_ex.wav",
	"eta2_anakin": "res://assets/fotg/sfx/eng_n1.mp3",
	"eta2_obiwan": "res://assets/fotg/sfx/eng_n1.mp3",
	"v19": "res://assets/fotg/sfx_v2/eng_z95_ex.wav",
	"vwing": "res://assets/fotg/sfx/eng_tie_steady.wav",
	"vwing_airspeeder": "res://assets/fotg/sfx/engine04_snowspeeder.wav",
	"tie_fighter": "res://assets/fotg/sfx/eng_tie_steady.wav",
	"tie_interceptor": "res://assets/fotg/sfx_v2/eng_tie_interceptor_ex.wav",
	"tie_bomber": "res://assets/fotg/sfx_v2/eng_tie_bomber_ex.wav",
	"tie_defender": "res://assets/fotg/sfx_v2/eng_tie_interceptor_ex.wav",
	"tie_droid": "res://assets/fotg/sfx/eng_tie_steady.wav",
	"vulture": "res://assets/fotg/sfx/eng_vulture.mp3",
	"tridroid": "res://assets/fotg/sfx_v2/eng_droid_ex.wav",
	"hyena": "res://assets/fotg/sfx_v2/eng_droid_ex.wav",
	"rz2_awing": "res://assets/fotg/sfx/engine_awing.wav",
	"razor_crest": "res://assets/fotg/sfx_v2/eng_transport_ex.wav",
	"ghost": "res://assets/fotg/sfx_v2/eng_transport_ex.wav",
	"fang_fighter": "res://assets/fotg/sfx/engine_awing.wav",
	"gauntlet": "res://assets/fotg/sfx_v2/eng_lambda_ex.wav",
	"twilight": "res://assets/fotg/sfx_v2/eng_transport_ex.wav",
}

const SFX_MAP: Dictionary = {
	"afterburner": ["res://assets/fotg/sfx/afterburner.mp3"],
	"torpedo": ["res://assets/fotg/sfx/torpedo.mp3", "res://assets/og/audio/weapon03_protontorpedo.wav"],
	"concussion_missile": ["res://assets/fotg/sfx_v2/wep_concussion.ogg", "res://assets/fotg/sfx/torpedo.mp3"],
	"proton_bomb": ["res://assets/fotg/sfx_v2/wep_bomb_drop.ogg"],
	"ion_torpedo": ["res://assets/fotg/sfx_v2/wep_ion_torp.ogg"],
	"heavy_rocket": ["res://assets/fotg/sfx_v2/wep_hvy_rocket.ogg", "res://assets/fotg/sfx_v2/wep_concussion.ogg"],
	"ion_cannon": ["res://assets/fotg/sfx_v2/wep_sw4_ion.ogg", "res://assets/fotg/sfx/weapon_ioncannon.wav"],
	"countermeasure": ["res://assets/fotg/sfx_v2/wep_flare.ogg", "res://assets/fotg/sfx/weapon_counter_measure.wav"],
	"plasma_beam": ["res://assets/fotg/sfx_v2/wep_beam_pre.ogg", "res://assets/fotg/sfx/weapon_plasma.wav", "res://assets/fotg/sfx_v2/wep_beam_end.ogg"],
	"buzz_droid": [
		"res://assets/fotg/sfx_v2/buzz_droid_1.ogg",
		"res://assets/fotg/sfx_v2/buzz_droid_2.ogg",
		"res://assets/fotg/sfx_v2/buzz_droid_3.ogg",
		"res://assets/fotg/sfx_v2/buzz_droid_4.ogg",
		"res://assets/fotg/sfx_v2/buzz_droid_5.ogg",
	],
	"lock": ["res://assets/fotg/sfx/target_lock.mp3"],
	"repair": ["res://assets/fotg/sfx/r2d2.wav", "res://assets/fotg/sfx/r5.wav"],
	"r2_upset": ["res://assets/fotg/sfx_v2/r2_upset_1.ogg", "res://assets/fotg/sfx_v2/r2_upset_2.ogg"],
	"r2_hyperspace": ["res://assets/fotg/sfx_v2/r2_hyp_engage.ogg"],
	"sfoils": ["res://assets/fotg/sfx/sfoils.mp3", "res://assets/fotg/sfx/wings_open.wav"],
	"sfoils_close": ["res://assets/fotg/sfx/wings_close.wav", "res://assets/fotg/sfx/sfoils.mp3"],
	"sfoils_bwing": ["res://assets/fotg/sfx_v2/sfoils_bwing.ogg"],
	"sfoils_uwing": ["res://assets/fotg/sfx_v2/sfoils_uwing.ogg"],
	"sfoils_lambda": ["res://assets/fotg/sfx_v2/sfoils_lambda.ogg"],
	"shieldgate_open": ["res://assets/fotg/sfx_v2/shieldgate_open.ogg"],
	"shieldgate_close": ["res://assets/fotg/sfx_v2/shieldgate_close.ogg"],
	"shield_hit": ["res://assets/fotg/sfx/shield_hit.mp3"],
	"hull_hit": ["res://assets/fotg/sfx/impact02_unshieldedhit.wav"],
	"crash_impact": ["res://assets/fotg/sfx/impact03_crash.wav", "res://assets/fotg/sfx_v2/og_clank.ogg"],
	"capital_collide": ["res://assets/fotg/sfx_v2/collide_ships_hvy.ogg", "res://assets/fotg/sfx_v2/exp_ship_break_1.ogg"],
	"exp_subsys": ["res://assets/fotg/sfx_v2/exp_ship_subsys_1.ogg", "res://assets/fotg/sfx_v2/exp_ship_subsys_2.ogg"],
	"exp_medium": ["res://assets/fotg/sfx/exp_medium.mp3", "res://assets/fotg/sfx/mid_explosion_02.wav", "res://assets/fotg/sfx/mid_explosion_03.wav"],
	"exp_fighter": ["res://assets/fotg/sfx/exp_fighter1.mp3", "res://assets/fotg/sfx/exp_fighter2.mp3", "res://assets/fotg/sfx/mid_explosion_01.wav", "res://assets/fotg/sfx/mid_explosion_02.wav", "res://assets/fotg/sfx/mid_explosion_03.wav", "res://assets/fotg/sfx/mid_explosion_04.wav"],
	"exp_capital": [
		"res://assets/fotg/sfx/exp_capital.mp3",
		"res://assets/fotg/sfx/exp_heavy.mp3",
		"res://assets/fotg/sfx/proton_explosion1.wav",
		"res://assets/fotg/sfx/proton_explosion2.wav",
		"res://assets/fotg/sfx/exp_shockwave.mp3",
		"res://assets/fotg/sfx_v2/exp_ship_break_1.ogg",
		"res://assets/fotg/sfx_v2/exp_ship_break_2.ogg",
		"res://assets/fotg/sfx_v2/exp_shockwave_big.ogg",
	],
	"exp_underwater": ["res://assets/fotg/sfx/exp_underwater.mp3"],
	"hyperspace": ["res://assets/fotg/sfx/hyperdrive_jump.mp3"],
	"hyperspace_exit": ["res://assets/fotg/sfx/hyperspace_exit.mp3"],
	"ui_click": ["res://assets/fotg/sfx/beep01_toggle.wav", "res://assets/og/audio/shortbeep.wav"],
	"ui_confirm": ["res://assets/fotg/sfx/beep06_positive.wav"],
	"ui_switch": ["res://assets/fotg/sfx/beep03_weaponchange.wav"],
	"warn": ["res://assets/fotg/sfx/beep_warning.mp3", "res://assets/fotg/sfx/beep_alert.mp3"],
	"flyby_tie": ["res://assets/fotg/sfx/tie_flyby.mp3"],
	"flyby_tie_int": ["res://assets/fotg/sfx_v2/fb_tie_interceptor.ogg"],
	"flyby_tie_bomber": ["res://assets/fotg/sfx_v2/fb_tie_bomber.ogg"],
	"flyby_vulture": ["res://assets/fotg/sfx/vulture_flyby.mp3"],
	"flyby_xwing": ["res://assets/fotg/sfx_v2/fb_xwing.ogg"],
	"flyby_awing": ["res://assets/fotg/sfx_v2/fb_awing.ogg"],
	"flyby_ywing": ["res://assets/fotg/sfx_v2/fb_ywing.ogg"],
	"flyby_bwing": ["res://assets/fotg/sfx_v2/fb_bwing.ogg"],
	"flyby_falcon": ["res://assets/fotg/sfx_v2/fb_falcon.ogg"],
	"flyby_firespray": ["res://assets/fotg/sfx_v2/fb_firespray.ogg"],
	"flyby_n1": ["res://assets/fotg/sfx_v2/fb_n1.ogg"],
	"flyby_z95": ["res://assets/fotg/sfx_v2/fb_z95.ogg"],
	"flyby_ewing": ["res://assets/fotg/sfx_v2/fb_ewing.ogg"],
	"flyby_lambda": ["res://assets/fotg/sfx_v2/fb_lambda.ogg"],
	"flyby_transport": ["res://assets/fotg/sfx_v2/fb_transport.ogg"],
	"laser_whiz": ["res://assets/fotg/sfx_v2/wep_fb_laser_1.ogg"],
	"laser_whiz_tie": ["res://assets/fotg/sfx_v2/wep_fb_tie_laser.ogg"],
	"ion_arc": ["res://assets/fotg/sfx_v2/ion_arc_1.ogg", "res://assets/fotg/sfx_v2/ion_arc_2.ogg"],
	"clank": ["res://assets/fotg/sfx_v2/og_clank.ogg"],
	"turbolaser": ["res://assets/fotg/sfx/turbolaser.mp3", "res://assets/og/audio/Turbolaser.wav", "res://assets/og/audio/turbolaser_ac.wav", "res://assets/og/audio/turbolaser_af.wav"],
	"atat": ["res://assets/fotg/sfx_v2/wep_atat_1.ogg", "res://assets/fotg/sfx_v2/wep_atat_2.ogg", "res://assets/fotg/sfx/atat_laser.mp3"],
	"atat_step": ["res://assets/fotg/sfx/atat_step.mp3"],
	"atst_step": ["res://assets/fotg/sfx/atst_step.mp3"],
	"shield_break": ["res://assets/fotg/sfx_v2/exp_shockwave_big.ogg", "res://assets/fotg/sfx/exp_shockwave.mp3"],
	"thunder": ["res://assets/fotg/sfx_v2/thunder_fotg_1.ogg", "res://assets/fotg/sfx_v2/thunder_fotg_2.ogg", "res://assets/fotg/sfx/thunder_strike.mp3"],
	"seismic_drop": ["res://assets/fotg/sfx/seismic_drop.mp3"],
	"seismic_blast": ["res://assets/fotg/sfx/seismic_blast.mp3"],
}

const LASER_MAP: Dictionary = {
	"xwing": ["res://assets/fotg/sfx/xwing_laser.mp3", "res://assets/og/audio/weapon02_xwinglaser.wav"],
	"ywing": ["res://assets/fotg/sfx/heavy_laser.mp3", "res://assets/fotg/sfx_v2/wep_ix9_heavy.ogg"],
	"btlb_ywing": ["res://assets/fotg/sfx_v2/wep_kx4_rep.ogg", "res://assets/fotg/sfx/heavy_laser.mp3"],
	"awing": ["res://assets/fotg/sfx/awing_laser.mp3"],
	"bwing": ["res://assets/fotg/sfx_v2/wep_kt6_bwing.ogg", "res://assets/fotg/sfx_v2/wep_ix9_heavy.ogg"],
	"falcon": ["res://assets/fotg/sfx_v2/wep_ag2g_falcon.ogg", "res://assets/fotg/sfx/falcon_laser.mp3", "res://assets/fotg/sfx/yt1300_laser.mp3"],
	"firespray": ["res://assets/fotg/sfx_v2/wep_firespray_1.ogg", "res://assets/fotg/sfx_v2/wep_firespray_2.ogg"],
	"slave1": ["res://assets/fotg/sfx_v2/wep_firespray_1.ogg", "res://assets/fotg/sfx_v2/wep_firespray_2.ogg"],
	"n1": ["res://assets/og/audio/weapon04_n1laser.wav", "res://assets/fotg/sfx_v2/wep_kx5_rep.ogg"],
	"eta2_anakin": ["res://assets/fotg/sfx_v2/wep_kx5_rep.ogg", "res://assets/fotg/sfx_v2/wep_kx4_rep.ogg"],
	"eta2_obiwan": ["res://assets/fotg/sfx_v2/wep_kx5_rep.ogg", "res://assets/fotg/sfx_v2/wep_kx4_rep.ogg"],
	"snowspeeder": ["res://assets/og/audio/weapon05_snowspeederlaser.wav", "res://assets/fotg/sfx/blaster1.mp3"],
	"vwing": ["res://assets/fotg/sfx_v2/wep_kx5_rep.ogg", "res://assets/fotg/sfx/tie_laser.mp3"],
	"vwing_airspeeder": ["res://assets/fotg/sfx/awing_laser.mp3", "res://assets/og/audio/weapon05_snowspeederlaser.wav"],
	"tie_fighter": ["res://assets/fotg/sfx/tie_laser.mp3", "res://assets/fotg/sfx/tie_laser2.mp3", "res://assets/og/audio/weapon01_tiefighterlaser.wav"],
	"tie_interceptor": ["res://assets/fotg/sfx_v2/wep_s72_tie_int.ogg", "res://assets/fotg/sfx/tie_laser2.mp3"],
	"tie_bomber": ["res://assets/fotg/sfx_v2/wep_s81_tie_bom.ogg", "res://assets/fotg/sfx/tie_laser.mp3"],
	"tie_defender": ["res://assets/fotg/sfx_v2/wep_s93_tie_def.ogg", "res://assets/fotg/sfx_v2/wep_s72_tie_int.ogg"],
	"tie_droid": ["res://assets/fotg/sfx_v2/wep_s72_tie_int.ogg", "res://assets/fotg/sfx/tie_laser2.mp3"],
	"vulture": ["res://assets/fotg/sfx_v2/wep_ix4_cis.ogg", "res://assets/fotg/sfx/blaster2.mp3"],
	"tridroid": ["res://assets/fotg/sfx_v2/wep_ix4_cis.ogg", "res://assets/fotg/sfx/blaster2.mp3"],
	"hyena": ["res://assets/fotg/sfx_v2/wep_ix4_cis.ogg", "res://assets/fotg/sfx/blaster1.mp3"],
	"arc170": ["res://assets/fotg/sfx_v2/wep_kx4_rep.ogg", "res://assets/fotg/sfx_v2/wep_kx5_rep.ogg"],
	"z95": ["res://assets/fotg/sfx_v2/wep_kx4_rep.ogg", "res://assets/fotg/sfx/xwing_laser.mp3"],
	"laat": ["res://assets/fotg/sfx_v2/wep_kx4_rep.ogg", "res://assets/fotg/sfx/heavy_laser.mp3"],
	"turbolaser": ["res://assets/fotg/sfx/turbolaser.mp3", "res://assets/og/audio/Turbolaser.wav"],
	"atat": ["res://assets/fotg/sfx_v2/wep_atat_1.ogg", "res://assets/fotg/sfx_v2/wep_atat_2.ogg", "res://assets/fotg/sfx/atat_laser.mp3"],
	"shield_break": ["res://assets/fotg/sfx_v2/exp_shockwave_big.ogg", "res://assets/fotg/sfx/exp_shockwave.mp3"],
	"thunder": ["res://assets/fotg/sfx_v2/thunder_fotg_1.ogg", "res://assets/fotg/sfx_v2/thunder_fotg_2.ogg", "res://assets/fotg/sfx/thunder_strike.mp3"],
	"seismic_drop": ["res://assets/fotg/sfx/seismic_drop.mp3"],
	"seismic_blast": ["res://assets/fotg/sfx/seismic_blast.mp3"],
}

var _battle_bus_name: String = "BattleMix"
var _seismic_bus_name: String = "SeismicDry"
var _battle_bus_idx: int = -1
var _battle_lp_fx: AudioEffectLowPassFilter = null
var _battle_rev_fx: AudioEffectReverb = null
var _battle_rev_amt: float = 0.0
var _seismic_player: AudioStreamPlayer = null
var _seismic_player_3d: AudioStreamPlayer3D = null
var _seismic_vac_state: String = "idle" # "idle", "suck", "hold", "recover"
var _seismic_vac_t: float = 0.0
var _seismic_vac_dur: float = 0.78

func _setup_seismic_audio_buses() -> void:
	_battle_bus_idx = AudioServer.get_bus_index(_battle_bus_name)
	if _battle_bus_idx < 0:
		AudioServer.add_bus()
		_battle_bus_idx = AudioServer.bus_count - 1
		AudioServer.set_bus_name(_battle_bus_idx, _battle_bus_name)
		AudioServer.set_bus_send(_battle_bus_idx, "Master")
	var has_lp: bool = false
	var has_rev: bool = false
	for ei in range(AudioServer.get_bus_effect_count(_battle_bus_idx)):
		var fx: AudioEffect = AudioServer.get_bus_effect(_battle_bus_idx, ei)
		if fx is AudioEffectLowPassFilter:
			_battle_lp_fx = fx as AudioEffectLowPassFilter
			has_lp = true
		elif fx is AudioEffectReverb:
			_battle_rev_fx = fx as AudioEffectReverb
			has_rev = true
	if not has_lp:
		_battle_lp_fx = AudioEffectLowPassFilter.new()
		_battle_lp_fx.cutoff_hz = 20500.0
		_battle_lp_fx.resonance = 0.65
		AudioServer.add_bus_effect(_battle_bus_idx, _battle_lp_fx)
		AudioServer.set_bus_effect_enabled(_battle_bus_idx, AudioServer.get_bus_effect_count(_battle_bus_idx) - 1, false)
	if not has_rev:
		_battle_rev_fx = AudioEffectReverb.new()
		_battle_rev_fx.room_size = 0.74
		_battle_rev_fx.damping = 0.36
		_battle_rev_fx.spread = 0.85
		_battle_rev_fx.dry = 1.0
		_battle_rev_fx.wet = 0.0
		AudioServer.add_bus_effect(_battle_bus_idx, _battle_rev_fx)
		AudioServer.set_bus_effect_enabled(_battle_bus_idx, AudioServer.get_bus_effect_count(_battle_bus_idx) - 1, false)
	if AudioServer.get_bus_index(_seismic_bus_name) < 0:
		AudioServer.add_bus()
		var s_idx: int = AudioServer.bus_count - 1
		AudioServer.set_bus_name(s_idx, _seismic_bus_name)
		AudioServer.set_bus_send(s_idx, "Master")
	# Master safety limiter prevents digital clipping during dense battle peaks
	var m_idx: int = AudioServer.get_bus_index("Master")
	if m_idx >= 0:
		var has_lim: bool = false
		for mi in range(AudioServer.get_bus_effect_count(m_idx)):
			if AudioServer.get_bus_effect(m_idx, mi) is AudioEffectLimiter:
				has_lim = true
				break
		if not has_lim:
			var lim := AudioEffectLimiter.new()
			lim.ceiling_db = -0.8
			lim.threshold_db = -2.0
			lim.soft_clip_db = 1.5
			lim.soft_clip_ratio = 8.0
			AudioServer.add_bus_effect(m_idx, lim)

func get_battle_bus_name() -> String:
	if _battle_bus_idx < 0:
		_setup_seismic_audio_buses()
	return _battle_bus_name

func get_path_gain_db(path: String) -> float:
	if path.is_empty():
		return 0.0
	return float(STREAM_GAIN_DB.get(path, 0.0))

func get_stream_gain_db(stream: AudioStream) -> float:
	if stream == null:
		return 0.0
	var sp: String = stream.resource_path
	if sp.is_empty():
		sp = str(_stream_paths.get(stream.get_instance_id(), ""))
	return get_path_gain_db(sp)

func get_engine_gain_db(ship_id: String) -> float:
	return get_path_gain_db(_resolve_engine_path(ship_id))

func set_cavern_reverb(amount: float) -> void:
	var target_a: float = clampf(amount, 0.0, 1.0)
	if absf(target_a - _battle_rev_amt) < 0.008 and target_a > 0.01:
		return
	_battle_rev_amt = target_a
	if _battle_bus_idx < 0:
		_setup_seismic_audio_buses()
	if _battle_bus_idx < 0 or _battle_rev_fx == null:
		return
	var en: bool = target_a > 0.02
	_battle_rev_fx.wet = target_a * 0.28
	_battle_rev_fx.room_size = lerpf(0.55, 0.78, target_a)
	for ei in range(AudioServer.get_bus_effect_count(_battle_bus_idx)):
		if AudioServer.get_bus_effect(_battle_bus_idx, ei) == _battle_rev_fx:
			AudioServer.set_bus_effect_enabled(_battle_bus_idx, ei, en)
			break

func _set_battle_lp_enabled(enabled: bool, cutoff_hz: float = 20500.0) -> void:
	if _battle_bus_idx < 0 or _battle_lp_fx == null:
		return
	_battle_lp_fx.cutoff_hz = clampf(cutoff_hz, 120.0, 20500.0)
	for ei in range(AudioServer.get_bus_effect_count(_battle_bus_idx)):
		if AudioServer.get_bus_effect(_battle_bus_idx, ei) == _battle_lp_fx:
			AudioServer.set_bus_effect_enabled(_battle_bus_idx, ei, enabled)
			break

func trigger_seismic_vacuum(implosion_dur: float = 0.82) -> void:
	# Authentic Episode II Jango Fett acoustic vacuum: sucks ALL surrounding music, engines & SFX into
	# muffled dead silence right before the Seismic Charge BWOOOOM!
	if _battle_bus_idx < 0:
		_setup_seismic_audio_buses()
	_seismic_vac_state = "suck"
	_seismic_vac_t = 0.0
	_seismic_vac_dur = maxf(0.35, implosion_dur)
	if _seismic_player != null:
		var s_drop: AudioStream = _pick_stream(SFX_MAP.get("seismic_drop", []))
		if s_drop != null:
			_seismic_player.stream = s_drop
			_seismic_player.volume_db = -7.5 + get_stream_gain_db(s_drop)
			_seismic_player.pitch_scale = 1.0
			_seismic_player.play()

func trigger_seismic_detonation(world_pos: Vector3, use_3d: bool = false) -> void:
	if _battle_bus_idx < 0:
		_setup_seismic_audio_buses()
	# Keep surrounding battle audio suppressed briefly so the pure BWOOOOM rips out of dead vacuum silence!
	_seismic_vac_state = "hold"
	_seismic_vac_t = 0.0
	AudioServer.set_bus_volume_db(_battle_bus_idx, -48.0)
	_set_battle_lp_enabled(true, 160.0)
	var s_blast: AudioStream = _pick_stream(SFX_MAP.get("seismic_blast", []))
	if s_blast == null:
		s_blast = _pick_stream(SFX_MAP.get("seismic_drop", []))
	if s_blast == null:
		return
	if use_3d and _seismic_player_3d != null and is_instance_valid(_seismic_player_3d) and _seismic_player_3d.is_inside_tree():
		_seismic_player_3d.global_position = world_pos
		_seismic_player_3d.stream = s_blast
		_seismic_player_3d.volume_db = -1.5 + get_stream_gain_db(s_blast)
		_seismic_player_3d.pitch_scale = 1.0
		_seismic_player_3d.play()
	elif _seismic_player != null:
		_seismic_player.stream = s_blast
		_seismic_player.volume_db = -2.0 + get_stream_gain_db(s_blast)
		_seismic_player.pitch_scale = 1.0
		_seismic_player.play()

func get_seismic_vacuum_state() -> String:
	return _seismic_vac_state

func _process(delta: float) -> void:
	if _seismic_vac_state == "idle" or _battle_bus_idx < 0:
		return
	_seismic_vac_t += delta
	if _seismic_vac_state == "suck":
		# Pull all surrounding battle audio into muffled dead vacuum over first 52% of implosion, then hold pure silence!
		var pull_dur: float = maxf(0.18, _seismic_vac_dur * 0.52)
		var u: float = clampf(_seismic_vac_t / pull_dur, 0.0, 1.0)
		var ease_u: float = u * u * (3.0 - 2.0 * u)
		AudioServer.set_bus_volume_db(_battle_bus_idx, lerpf(0.0, -48.0, ease_u))
		var lp_hz: float = exp(lerpf(log(18000.0), log(160.0), ease_u))
		_set_battle_lp_enabled(true, lp_hz)
		if _seismic_vac_t >= _seismic_vac_dur + 0.35:
			_seismic_vac_state = "recover"
			_seismic_vac_t = 0.0
	elif _seismic_vac_state == "hold":
		# Brief 0.28s pure silence hold under the initial BWOOOOM transient, then surge back!
		if _seismic_vac_t >= 0.28:
			_seismic_vac_state = "recover"
			_seismic_vac_t = 0.0
	elif _seismic_vac_state == "recover":
		var r_u: float = clampf(_seismic_vac_t / 0.65, 0.0, 1.0)
		var ease_r: float = 1.0 - pow(1.0 - r_u, 2.2)
		AudioServer.set_bus_volume_db(_battle_bus_idx, lerpf(-48.0, 0.0, ease_r))
		var lp_r: float = exp(lerpf(log(160.0), log(20500.0), ease_r))
		_set_battle_lp_enabled(r_u < 0.99, lp_r)
		if r_u >= 1.0:
			AudioServer.set_bus_volume_db(_battle_bus_idx, 0.0)
			_set_battle_lp_enabled(false, 20500.0)
			_seismic_vac_state = "idle"

func _ready() -> void:
	_rng.randomize()
	_setup_seismic_audio_buses()
	reload_custom_music()
	_music = AudioStreamPlayer.new()
	_music.bus = _battle_bus_name
	_music.volume_db = MUSIC_BASE_DB
	add_child(_music)
	_music.finished.connect(func():
		if _music_muted:
			return
		if _menu_shuffle_active:
			play_random_ost(true, 0.75)
		elif _music_should_loop and _music.stream != null:
			_music.play()
	)
	var st_init := get_node_or_null("/root/SquadronState")
	if st_init != null:
		_music_muted = bool(st_init.get("music_muted"))
		if st_init.has_signal("music_muted_changed") and not st_init.is_connected("music_muted_changed", set_music_muted):
			st_init.connect("music_muted_changed", set_music_muted)
		if st_init.has_signal("audio_settings_changed") and not st_init.is_connected("audio_settings_changed", apply_volume_settings):
			st_init.connect("audio_settings_changed", apply_volume_settings)
	if _music_muted:
		_music.volume_db = -80.0
		_music.stream_paused = true

	_music_fade = AudioStreamPlayer.new()
	_music_fade.bus = _battle_bus_name
	_music_fade.volume_db = -60.0
	add_child(_music_fade)

	_stinger = AudioStreamPlayer.new()
	_stinger.bus = _battle_bus_name
	_stinger.volume_db = -5.5
	add_child(_stinger)

	_ambience = AudioStreamPlayer.new()
	_ambience.bus = _battle_bus_name
	_ambience.volume_db = -16.5
	add_child(_ambience)
	_ambience.finished.connect(func():
		if _ambience.stream != null and _ambience.get_meta("active", false):
			_ambience.play()
	)

	_engine = AudioStreamPlayer.new()
	_engine.bus = _battle_bus_name
	_engine.volume_db = -18.0
	add_child(_engine)
	_engine.finished.connect(func():
		if _engine.stream != null and _engine.get_meta("active", false):
			_engine.play()
	)

	_atmo_player = AudioStreamPlayer.new()
	_atmo_player.bus = _battle_bus_name
	_atmo_player.volume_db = -60.0
	add_child(_atmo_player)
	_atmo_player.finished.connect(func():
		if _atmo_player.stream != null and _atmo_player.get_meta("active", false):
			_atmo_player.play()
	)

	_atmo_cloud_player = AudioStreamPlayer.new()
	_atmo_cloud_player.bus = _battle_bus_name
	_atmo_cloud_player.volume_db = -60.0
	add_child(_atmo_cloud_player)
	_atmo_cloud_player.finished.connect(func():
		if _atmo_cloud_player.stream != null and _atmo_cloud_player.get_meta("active", false):
			_atmo_cloud_player.play()
	)

	_sandstorm_player = AudioStreamPlayer.new()
	_sandstorm_player.bus = _battle_bus_name
	_sandstorm_player.volume_db = -60.0
	add_child(_sandstorm_player)
	_sandstorm_player.finished.connect(func():
		if _sandstorm_player.stream != null and _sandstorm_player.get_meta("active", false):
			_sandstorm_player.play()
	)

	_seismic_player = AudioStreamPlayer.new()
	_seismic_player.bus = _seismic_bus_name
	_seismic_player.volume_db = -2.0
	add_child(_seismic_player)

	for _i in range(16):
		var p := AudioStreamPlayer.new()
		p.bus = _battle_bus_name
		add_child(p)
		_pool.append(p)

	# Pre-warm core impact/explosion SFX so the first hit never hitches on disk/audio decode
	for warm_kind in ["shield_hit", "hull_hit", "crash_impact", "exp_fighter", "exp_medium", "ion_cannon", "countermeasure", "shield_break", "warn", "seismic_drop", "seismic_blast"]:
		var warm_paths: Array = SFX_MAP.get(warm_kind, [])
		for wp in warm_paths:
			_load_stream(str(wp))
	apply_volume_settings()

func _vol_to_offset_db(lin: float) -> float:
	if lin <= 0.005:
		return -80.0
	return clampf(linear_to_db(clampf(lin, 0.005, 1.0)), -48.0, 0.0)

func _get_music_vol_offset_db() -> float:
	var st := get_node_or_null("/root/SquadronState")
	var v: float = float(st.get("music_volume")) if (st != null and st.get("music_volume") != null) else 1.0
	return _vol_to_offset_db(v)

func _get_sfx_vol_offset_db() -> float:
	var st := get_node_or_null("/root/SquadronState")
	var v: float = float(st.get("sfx_volume")) if (st != null and st.get("sfx_volume") != null) else 1.0
	return _vol_to_offset_db(v)

func _get_engine_vol_offset_db() -> float:
	var st := get_node_or_null("/root/SquadronState")
	var v: float = float(st.get("engine_volume")) if (st != null and st.get("engine_volume") != null) else 1.0
	return _vol_to_offset_db(v)

func apply_volume_settings() -> void:
	var st := get_node_or_null("/root/SquadronState")
	var master_v: float = float(st.get("master_volume")) if (st != null and st.get("master_volume") != null) else 1.0
	var m_idx: int = AudioServer.get_bus_index("Master")
	if m_idx >= 0:
		AudioServer.set_bus_mute(m_idx, master_v <= 0.005)
		AudioServer.set_bus_volume_db(m_idx, _vol_to_offset_db(master_v))
	if _music != null and is_instance_valid(_music) and not _music_muted:
		var mv_off: float = _get_music_vol_offset_db()
		_music.volume_db = -80.0 if mv_off <= -75.0 else (MUSIC_BASE_DB + _cur_music_gain_db + mv_off)
	if _ambience != null and is_instance_valid(_ambience) and _ambience.get_meta("active", false):
		var ev_off: float = _get_engine_vol_offset_db()
		var ag: float = get_stream_gain_db(_ambience.stream) if _ambience.stream != null else 0.0
		_ambience.volume_db = -80.0 if ev_off <= -75.0 else clampf(-16.5 + ag + ev_off, -60.0, -4.0)
	if _engine != null and is_instance_valid(_engine) and _engine.get_meta("active", false):
		var ev_off2: float = _get_engine_vol_offset_db()
		if ev_off2 <= -75.0:
			_engine.volume_db = -80.0

func _load_stream(path: String) -> AudioStream:
	if path.is_empty():
		return null
	if _cache.has(path):
		return _cache[path]
	if not ResourceLoader.exists(path):
		return null
	var res = ResourceLoader.load(path)
	if res is AudioStream:
		_cache[path] = res
		_stream_paths[(res as AudioStream).get_instance_id()] = path
		return res
	return null

func _pick_stream(paths: Array) -> AudioStream:
	if paths.is_empty():
		return null
	var idx := _rng.randi_range(0, paths.size() - 1)
	for off in range(paths.size()):
		var s := _load_stream(str(paths[(idx + off) % paths.size()]))
		if s != null:
			return s
	return null

func _play_stream(stream: AudioStream, vol_db: float, pitch: float = 1.0) -> void:
	if stream == null or _pool.is_empty():
		return
	var sfx_off: float = _get_sfx_vol_offset_db()
	if sfx_off <= -75.0:
		return
	var p: AudioStreamPlayer = _pool[_pool_i]
	_pool_i = (_pool_i + 1) % _pool.size()
	p.stream = stream
	p.volume_db = clampf(vol_db + get_stream_gain_db(stream) + sfx_off, -60.0, 2.0)
	p.pitch_scale = pitch
	p.play()

func _build_pool_3d() -> void:
	for p_old in _pool_3d:
		if p_old != null and is_instance_valid(p_old):
			p_old.queue_free()
	_pool_3d.clear()
	_pool_3d_i = 0
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root):
		return
	for i in range(12):
		var p3d: AudioStreamPlayer3D = AudioStreamPlayer3D.new()
		p3d.name = "Sfx3D_%d" % i
		p3d.bus = _battle_bus_name
		p3d.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
		p3d.unit_size = 38.0
		p3d.max_distance = 480.0
		p3d.panning_strength = 1.25
		p3d.attenuation_filter_cutoff_hz = 3200.0
		p3d.attenuation_filter_db = -14.0
		p3d.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_IDLE_STEP
		_audio_3d_root.add_child(p3d)
		_pool_3d.append(p3d)

func _build_exp_pool_3d() -> void:
	for p_old in _exp_pool_3d:
		if p_old != null and is_instance_valid(p_old):
			p_old.queue_free()
	_exp_pool_3d.clear()
	_exp_pool_3d_i = 0
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root):
		return
	for i in range(EXP_POOL_3D_SIZE):
		var p3d: AudioStreamPlayer3D = AudioStreamPlayer3D.new()
		p3d.name = "Exp3D_%d" % i
		p3d.bus = _battle_bus_name
		p3d.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
		p3d.unit_size = EXP_UNIT_SIZE_FIGHTER
		p3d.max_distance = EXP_MAX_DISTANCE
		p3d.panning_strength = EXP_PANNING_STRENGTH
		p3d.attenuation_filter_cutoff_hz = EXP_FILTER_CUTOFF_HZ
		p3d.attenuation_filter_db = EXP_FILTER_DB
		p3d.max_db = -8.5
		p3d.doppler_tracking = AudioStreamPlayer3D.DOPPLER_TRACKING_DISABLED
		_audio_3d_root.add_child(p3d)
		_exp_pool_3d.append(p3d)
	if _seismic_player_3d != null and is_instance_valid(_seismic_player_3d):
		_seismic_player_3d.queue_free()
	_seismic_player_3d = AudioStreamPlayer3D.new()
	_seismic_player_3d.name = "SeismicDry3D"
	_seismic_player_3d.bus = _seismic_bus_name
	_seismic_player_3d.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
	_seismic_player_3d.unit_size = 180.0
	_seismic_player_3d.max_distance = 2800.0
	_seismic_player_3d.max_db = 0.0
	_audio_3d_root.add_child(_seismic_player_3d)

func _ensure_audio_3d_root() -> void:
	if _audio_3d_root != null and is_instance_valid(_audio_3d_root) and _audio_3d_root.is_inside_tree():
		if _exp_pool_3d.size() != EXP_POOL_3D_SIZE:
			_build_exp_pool_3d()
		if _pool_3d.size() != 12:
			_build_pool_3d()
		return
	var cs: Node = get_tree().current_scene if get_tree() != null else null
	if cs is Node3D and is_instance_valid(cs) and cs.is_inside_tree():
		set_audio_3d_parent(cs as Node3D)
		return
	if _audio_3d_root != null and is_instance_valid(_audio_3d_root):
		_audio_3d_root.queue_free()
	_audio_3d_root = Node3D.new()
	_audio_3d_root.name = "FlightAudio3DPool"
	add_child(_audio_3d_root)
	_build_pool_3d()
	_build_exp_pool_3d()

func set_audio_3d_parent(parent_node: Node3D) -> void:
	if _audio_3d_root != null and not is_instance_valid(_audio_3d_root):
		_audio_3d_root = null
		_pool_3d.clear()
		_pool_3d_i = 0
		_exp_pool_3d.clear()
		_exp_pool_3d_i = 0
	if parent_node == null or not is_instance_valid(parent_node):
		if _audio_3d_root != null and is_instance_valid(_audio_3d_root):
			for p3d in _pool_3d:
				if p3d != null and is_instance_valid(p3d) and p3d.playing:
					p3d.stop()
			for pe3d in _exp_pool_3d:
				if pe3d != null and is_instance_valid(pe3d) and pe3d.playing:
					pe3d.stop()
			if _audio_3d_root.get_parent() != null:
				_audio_3d_root.get_parent().remove_child(_audio_3d_root)
			_audio_3d_root.queue_free()
		_audio_3d_root = null
		_pool_3d.clear()
		_pool_3d_i = 0
		_exp_pool_3d.clear()
		_exp_pool_3d_i = 0
		return
	if _audio_3d_root == null:
		_audio_3d_root = Node3D.new()
		_audio_3d_root.name = "FlightAudio3DPool"
		parent_node.add_child(_audio_3d_root)
		_build_pool_3d()
		_build_exp_pool_3d()
		return
	if _audio_3d_root.get_parent() != parent_node:
		for p3d in _pool_3d:
			if p3d != null and is_instance_valid(p3d) and p3d.playing:
				p3d.stop()
		for pe3d in _exp_pool_3d:
			if pe3d != null and is_instance_valid(pe3d) and pe3d.playing:
				pe3d.stop()
		if _audio_3d_root.get_parent() != null:
			_audio_3d_root.get_parent().remove_child(_audio_3d_root)
		parent_node.add_child(_audio_3d_root)
	var need_rebuild: bool = _pool_3d.size() != 12
	if not need_rebuild:
		for p3d in _pool_3d:
			if p3d == null or not is_instance_valid(p3d):
				need_rebuild = true
				break
	if need_rebuild:
		_build_pool_3d()
	var need_exp_rebuild: bool = _exp_pool_3d.size() != EXP_POOL_3D_SIZE
	if not need_exp_rebuild:
		for pe3d in _exp_pool_3d:
			if pe3d == null or not is_instance_valid(pe3d):
				need_exp_rebuild = true
				break
	if need_exp_rebuild:
		_build_exp_pool_3d()

func _play_stream_3d(world_pos: Vector3, stream: AudioStream, vol_db: float, pitch: float = 1.0, unit_sz: float = 38.0, max_dist: float = 480.0) -> void:
	if stream == null:
		return
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	if _pool_3d.is_empty():
		return
	var p3d: AudioStreamPlayer3D = _pool_3d[_pool_3d_i]
	_pool_3d_i = (_pool_3d_i + 1) % _pool_3d.size()
	if p3d == null or not is_instance_valid(p3d) or not p3d.is_inside_tree():
		return
	var sfx_off3d: float = _get_sfx_vol_offset_db()
	if sfx_off3d <= -75.0:
		return
	p3d.global_position = world_pos
	p3d.stream = stream
	p3d.volume_db = clampf(vol_db + get_stream_gain_db(stream) + sfx_off3d, -60.0, 4.0)
	p3d.pitch_scale = clampf(pitch, 0.25, 3.0)
	p3d.unit_size = unit_sz
	p3d.max_distance = max_dist
	p3d.play()

func get_music_catalog() -> Dictionary:
	return {
		"classical": CLASSICAL_TRACKS,
		"theaters": THEATER_MUSIC_MAP,
		"music": MUSIC_MAP,
		"stingers": STINGER_MAP,
	}

func get_theater_music_id(theater_id: String) -> String:
	var tid: String = theater_id.strip_edges().to_lower()
	if THEATER_MUSIC_MAP.has(tid):
		return str(THEATER_MUSIC_MAP[tid])
	return "dvorak_newworld4"

func get_current_track_info() -> Dictionary:
	return {
		"id": _cur_track_id,
		"title": _cur_track_title,
		"composer": _cur_track_composer,
		"label": get_current_track_display_name(),
	}

func get_current_track_display_name() -> String:
	if _cur_track_title.is_empty():
		return ""
	if _cur_track_composer.is_empty():
		return _cur_track_title
	return "%s - %s" % [_cur_track_title, _cur_track_composer]

func get_current_track_label() -> String:
	return get_current_track_display_name()

func _get_track_meta(track_id: String) -> Dictionary:
	if CLASSICAL_TRACKS.has(track_id):
		return CLASSICAL_TRACKS[track_id] as Dictionary
	if BUNDLED_OST_TRACKS.has(track_id):
		return BUNDLED_OST_TRACKS[track_id] as Dictionary
	if BUNDLED_SPECIAL_TRACKS.has(track_id):
		return BUNDLED_SPECIAL_TRACKS[track_id] as Dictionary
	return {}

func _is_track_resource_available(track_id: String) -> bool:
	var meta: Dictionary = _get_track_meta(track_id)
	if meta.is_empty():
		return false
	var p: String = str(meta.get("path", ""))
	if not p.is_empty() and ResourceLoader.exists(p):
		return true
	return _load_custom_stream(track_id, [p] if not p.is_empty() else []) != null

func get_playable_ost_ids() -> Array[String]:
	var classical_avail: Array[String] = []
	for cid_any in MENU_CLASSICAL_IDS:
		var cid: String = str(cid_any)
		if _is_track_resource_available(cid):
			classical_avail.append(cid)
	if not classical_avail.is_empty():
		return classical_avail
	var bundled_avail: Array[String] = []
	for bid_any in BUNDLED_OST_TRACKS.keys():
		var bid: String = str(bid_any)
		if _is_track_resource_available(bid):
			bundled_avail.append(bid)
	return bundled_avail

func _shuffled_ids(ids: Array[String]) -> Array[String]:
	var out: Array[String] = ids.duplicate()
	for i in range(out.size() - 1, 0, -1):
		var j: int = _rng.randi_range(0, i)
		var tmp: String = out[i]
		out[i] = out[j]
		out[j] = tmp
	return out

func _resolve_classical_id(track: String) -> String:
	var tk: String = track.strip_edges()
	if CLASSICAL_TRACKS.has(tk):
		return tk
	if BUNDLED_OST_TRACKS.has(tk) or BUNDLED_SPECIAL_TRACKS.has(tk):
		return tk
	if THEATER_MUSIC_MAP.has(tk):
		return str(THEATER_MUSIC_MAP[tk])
	if MUSIC_MAP.has(tk):
		var arr: Array = MUSIC_MAP[tk]
		if not arr.is_empty():
			var stem: String = str(arr[0]).get_file().get_basename()
			if CLASSICAL_TRACKS.has(stem):
				return stem
	return "dvorak_newworld4"

func get_custom_music_dir() -> String:
	return ProjectSettings.globalize_path(CUSTOM_MUSIC_DIR)

func reload_custom_music() -> void:
	_custom_music_files.clear()
	var da := DirAccess.open(CUSTOM_MUSIC_DIR)
	if da == null:
		return
	da.list_dir_begin()
	var fname := da.get_next()
	while not fname.is_empty():
		if not fname.begins_with(".") and not da.current_is_dir():
			var low := fname.to_lower()
			if low.ends_with(".ogg") or low.ends_with(".mp3") or low.ends_with(".wav"):
				_custom_music_files[low] = CUSTOM_MUSIC_DIR.path_join(fname)
		fname = da.get_next()
	da.list_dir_end()

func _load_custom_stream(track: String, fallback_paths: Array) -> AudioStream:
	if _custom_music_files.is_empty():
		return null
	var candidates: Array[String] = []
	var tk := track.to_lower()
	for ext in [".ogg", ".mp3", ".wav"]:
		candidates.append(tk + ext)
	for p_any in fallback_paths:
		var fn := str(p_any).get_file().to_lower()
		if not fn.is_empty():
			candidates.append(fn)
			var stem := fn.get_basename()
			for ext in [".ogg", ".mp3", ".wav"]:
				candidates.append(stem + ext)
	var chosen_key: String = ""
	for c in candidates:
		if _custom_music_files.has(c):
			chosen_key = c
			break
	if chosen_key.is_empty():
		return null
	var full: String = str(_custom_music_files[chosen_key])
	if _cache.has(full):
		return _cache[full] as AudioStream
	var strm: AudioStream = null
	if chosen_key.ends_with(".ogg"):
		strm = AudioStreamOggVorbis.load_from_file(full)
	elif chosen_key.ends_with(".mp3"):
		strm = AudioStreamMP3.load_from_file(full)
	elif chosen_key.ends_with(".wav"):
		strm = AudioStreamWAV.load_from_file(full)
	if strm != null:
		_cache[full] = strm
	return strm

func is_music_muted() -> bool:
	return _music_muted

func set_music_muted(muted: bool) -> void:
	_music_muted = muted
	if _music_tween != null and _music_tween.is_running():
		_music_tween.kill()
	if _music_muted:
		_music_fade.stop()
		_music_fade.volume_db = -80.0
		_stinger.stop()
		_stinger.volume_db = -80.0
		_music.volume_db = -80.0
		_music.stream_paused = true
	else:
		var mv_off: float = _get_music_vol_offset_db()
		_music.volume_db = -80.0 if mv_off <= -75.0 else (MUSIC_BASE_DB + _cur_music_gain_db + mv_off)
		_music.stream_paused = false
		if not _cur_track.is_empty() and _music.stream != null and not _music.playing:
			_music.play()
		elif _menu_shuffle_active and _music.stream == null:
			play_random_ost(false, 0.45)

func fade_out_music(fade_sec: float = 1.25) -> void:
	_menu_shuffle_active = false
	_music_should_loop = false
	_cur_track = ""
	_cur_track_id = ""
	_cur_track_title = ""
	_cur_track_composer = ""
	_cur_music_gain_db = 0.0
	if _music_tween != null and _music_tween.is_running():
		_music_tween.kill()
	if _music_muted or fade_sec <= 0.05 or (not _music.playing and not _music_fade.playing):
		_music.stop()
		_music.stream_paused = false
		_music_fade.stop()
		_music.volume_db = -80.0 if _music_muted else MUSIC_BASE_DB
		_music_fade.volume_db = -60.0
		return
	_music_tween = create_tween().set_parallel(true)
	if _music.playing:
		_music_tween.tween_property(_music, "volume_db", -60.0, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
	if _music_fade.playing:
		_music_tween.tween_property(_music_fade, "volume_db", -60.0, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
	_music_tween.chain().tween_callback(func():
		_music.stop()
		_music_fade.stop()
		_music.volume_db = -80.0 if _music_muted else MUSIC_BASE_DB
		_music_fade.volume_db = -60.0
	)

func play_random_ost(exclude_current: bool = true, fade_sec: float = 0.65) -> String:
	var candidates: Array[String] = get_playable_ost_ids()
	var fallback_ids: Array[String] = []
	for bid_any in BUNDLED_OST_TRACKS.keys():
		var bid: String = str(bid_any)
		if not (bid in candidates) and _is_track_resource_available(bid):
			fallback_ids.append(bid)
	var primary_shuf: Array[String] = _shuffled_ids(candidates)
	var fallback_shuf: Array[String] = _shuffled_ids(fallback_ids)
	var ordered: Array[String] = []
	var skip_id: String = _last_menu_track_id if not _last_menu_track_id.is_empty() else _cur_track_id
	var deferred_cur: String = ""
	for tid in primary_shuf:
		if exclude_current and primary_shuf.size() > 1 and tid == skip_id:
			deferred_cur = tid
			continue
		ordered.append(tid)
	if not deferred_cur.is_empty():
		ordered.append(deferred_cur)
	for fid in fallback_shuf:
		ordered.append(fid)
	for chosen_id in ordered:
		if _play_track_internal(chosen_id, false, fade_sec, true):
			_last_menu_track_id = _cur_track_id
			return get_current_track_display_name()
	return get_current_track_display_name()

func play_random_menu_music(fade_sec: float = 0.75) -> Dictionary:
	play_random_ost(true, fade_sec)
	return get_current_track_info()

func play_theater_music(theater_id: String, explorer_peaceful: bool = false, fade_sec: float = 1.0) -> Dictionary:
	var cid: String = "bach_adagio" if explorer_peaceful else get_theater_music_id(theater_id)
	_play_track_internal(cid, true, fade_sec, false)
	return get_current_track_info()

func play_music(track: String, loop_track: bool = true, fade_sec: float = 0.85) -> void:
	_play_track_internal(track, loop_track, fade_sec, false)

func _try_load_track_stream(track_id: String, orig_track: String) -> AudioStream:
	var meta: Dictionary = _get_track_meta(track_id)
	var list: Array = []
	var meta_path: String = str(meta.get("path", ""))
	if not meta_path.is_empty():
		list.append(meta_path)
	if MUSIC_MAP.has(orig_track) and CLASSICAL_TRACKS.has(track_id):
		list = MUSIC_MAP[orig_track]
	var s: AudioStream = _load_custom_stream(orig_track, list)
	if s == null and track_id != orig_track:
		s = _load_custom_stream(track_id, list)
	if s == null:
		for p in list:
			s = _load_stream(str(p))
			if s != null:
				break
	if s != null and s.get_length() <= 0.5:
		return null
	return s

func _play_track_internal(track: String, loop_track: bool, fade_sec: float, is_menu_shuffle: bool) -> bool:
	var cid: String = _resolve_classical_id(track)
	var effective_id: String = cid
	var s: AudioStream = _try_load_track_stream(effective_id, track)
	if s == null:
		# Graceful bundled OGG/MP3 fallback (e.g. Android builds where assets/music/*.mp3 is excluded)
		var fallback_key: String = ""
		if BUNDLED_SPECIAL_TRACKS.has(track):
			fallback_key = track
		elif CLASSICAL_TO_BUNDLED_FALLBACK.has(cid):
			fallback_key = str(CLASSICAL_TO_BUNDLED_FALLBACK[cid])
		if not fallback_key.is_empty():
			s = _try_load_track_stream(fallback_key, fallback_key)
			if s != null:
				effective_id = fallback_key
	if s == null:
		for bid_any in BUNDLED_OST_TRACKS.keys():
			var bid: String = str(bid_any)
			s = _try_load_track_stream(bid, bid)
			if s != null:
				effective_id = bid
				break
	if s == null:
		return false

	if _cur_track == effective_id and _music_should_loop == loop_track and _menu_shuffle_active == is_menu_shuffle and not _cur_track_title.is_empty() and (_music.playing or (_music_muted and _music.stream != null)):
		if not _music_muted and _music.stream_paused:
			_music.stream_paused = false
		return true

	var meta: Dictionary = _get_track_meta(effective_id)
	if s is AudioStreamOggVorbis:
		(s as AudioStreamOggVorbis).loop = loop_track
	elif s is AudioStreamMP3:
		(s as AudioStreamMP3).loop = loop_track
	elif s is AudioStreamWAV:
		(s as AudioStreamWAV).loop_mode = AudioStreamWAV.LOOP_FORWARD if loop_track else AudioStreamWAV.LOOP_DISABLED
	if _music_tween != null and _music_tween.is_running():
		_music_tween.kill()
	_cur_track = effective_id
	_cur_track_id = effective_id
	_cur_track_title = str(meta.get("title", effective_id))
	_cur_track_composer = str(meta.get("composer", ""))
	_cur_music_gain_db = get_stream_gain_db(s)
	var mv_off_t: float = _get_music_vol_offset_db()
	var target_music_db: float = -80.0 if mv_off_t <= -75.0 else clampf(MUSIC_BASE_DB + _cur_music_gain_db + mv_off_t, -56.0, -3.0)
	_music_should_loop = loop_track
	_menu_shuffle_active = is_menu_shuffle
	track_changed.emit(_cur_track_title, _cur_track_composer, _cur_track_id)
	if _music_muted:
		_music_fade.stop()
		_music.stream = s
		_music.volume_db = -80.0
		_music.play()
		_music.stream_paused = true
		return true

	_music.stream_paused = false
	var do_crossfade: bool = fade_sec > 0.05 and _music.playing and _music.stream != null
	if do_crossfade:
		var old_stream := _music.stream
		var old_pos := _music.get_playback_position()
		var old_vol := _music.volume_db
		_music_fade.stream = old_stream
		_music_fade.volume_db = old_vol
		_music_fade.play(old_pos)
		_music.stream = s
		_music.volume_db = -32.0
		_music.play()
		_music_tween = create_tween().set_parallel(true)
		_music_tween.tween_property(_music, "volume_db", target_music_db, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
		_music_tween.tween_property(_music_fade, "volume_db", -56.0, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
		_music_tween.chain().tween_callback(func():
			_music_fade.stop()
		)
	elif fade_sec > 0.05:
		_music_fade.stop()
		_music.stream = s
		_music.volume_db = -24.0
		_music.play()
		_music_tween = create_tween()
		_music_tween.tween_property(_music, "volume_db", target_music_db, fade_sec).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	else:
		_music_fade.stop()
		_music.stream = s
		_music.volume_db = target_music_db
		_music.play()
	return true

func play_stinger(kind: String, vol_db: float = -5.5) -> void:
	if _music_muted:
		return
	var p: String = str(STINGER_MAP.get(kind, ""))
	if p.is_empty():
		return
	var s := _load_stream(p)
	if s == null:
		return
	if s is AudioStreamOggVorbis:
		(s as AudioStreamOggVorbis).loop = false
	_stinger.stream = s
	_stinger.volume_db = clampf(vol_db + get_stream_gain_db(s), -60.0, 0.0)
	_stinger.play()

func set_hangar_ambience(on: bool) -> void:
	_ambience.set_meta("active", on)
	if on:
		var s := _load_stream("res://assets/fotg/sfx/hangar.mp3")
		if s != null and (not _ambience.playing or _ambience.stream != s):
			_ambience.stream = s
			var ev_amb: float = _get_engine_vol_offset_db()
			_ambience.volume_db = -80.0 if ev_amb <= -75.0 else clampf(-16.5 + get_stream_gain_db(s) + ev_amb, -60.0, -4.0)
			_ambience.play()
	else:
		_ambience.stop()

func _resolve_engine_path(ship_id: String) -> String:
	var p: String = str(ENGINE_MAP.get(ship_id, ""))
	if not p.is_empty():
		return p
	var sl: String = ship_id.to_lower()
	if "firespray" in sl or "slave1" in sl:
		return "res://assets/fotg/sfx_v2/eng_firespray_ex.wav"
	if "ywing" in sl or "btl" in sl:
		return "res://assets/fotg/sfx_v2/eng_ywing_ex.wav"
	if "bwing" in sl:
		return "res://assets/fotg/sfx_v2/eng_bwing_ex.wav"
	if "tie_interceptor" in sl or "tie_defender" in sl or "silencer" in sl or "whisper" in sl or "clawcraft" in sl:
		return "res://assets/fotg/sfx_v2/eng_tie_interceptor_ex.wav"
	if "tie_bomber" in sl or "reaper" in sl or "phantom" in sl or "punisher" in sl or "scimitar" in sl:
		return "res://assets/fotg/sfx_v2/eng_tie_bomber_ex.wav"
	if "tie" in sl or "fo_tie" in sl or "sith_fighter" in sl or "sith_interceptor" in sl:
		return "res://assets/fotg/sfx/eng_tie_steady.wav"
	if "eta2" in sl or "delta7" in sl or "naboo" in sl or "aurek" in sl:
		return "res://assets/fotg/sfx/eng_n1.mp3"
	if "tridroid" in sl or "hyena" in sl:
		return "res://assets/fotg/sfx_v2/eng_droid_ex.wav"
	if "vulture" in sl or "nantex" in sl or "belbullab" in sl or "vong" in sl:
		return "res://assets/fotg/sfx/eng_vulture.mp3"
	if "lambda" in sl or "shuttle" in sl or "gunboat" in sl or "skipray" in sl or "gauntlet" in sl:
		return "res://assets/fotg/sfx_v2/eng_lambda_ex.wav"
	if "uwing" in sl or "laat" in sl or "razor_crest" in sl or "ghost" in sl or "twilight" in sl or "transport" in sl or "vt49" in sl or "moldycrow" in sl or "ravenclaw" in sl:
		return "res://assets/fotg/sfx_v2/eng_transport_ex.wav"
	if "falcon" in sl or "yt2400" in sl or "ebon_hawk" in sl or "punishing" in sl or "mist_hunter" in sl:
		return "res://assets/fotg/sfx/eng_falcon.mp3"
	if "z95" in sl or "arc170" in sl or "v19" in sl:
		return "res://assets/fotg/sfx_v2/eng_z95_ex.wav"
	if "ewing" in sl or "xj_wing" in sl or "t70" in sl or "poe" in sl:
		return "res://assets/fotg/sfx_v2/eng_ewing_ex.wav"
	if "awing" in sl or "fang" in sl:
		return "res://assets/fotg/sfx/engine_awing.wav"
	return "res://assets/fotg/sfx/eng_xwing.mp3"

func _ensure_engine_stream_loop(s: AudioStream) -> void:
	if s == null:
		return
	if s is AudioStreamMP3:
		(s as AudioStreamMP3).loop = true
	elif s is AudioStreamOggVorbis:
		(s as AudioStreamOggVorbis).loop = true
	elif s is AudioStreamWAV:
		var w := s as AudioStreamWAV
		if w.loop_mode == AudioStreamWAV.LOOP_DISABLED:
			if w.loop_end <= 0 and (w.format == AudioStreamWAV.FORMAT_16_BITS or w.format == AudioStreamWAV.FORMAT_8_BITS):
				var bytes_per_frame: int = (2 if w.format == AudioStreamWAV.FORMAT_16_BITS else 1) * (2 if w.stereo else 1)
				if bytes_per_frame > 0 and w.data.size() > 0:
					w.loop_begin = 0
					w.loop_end = int(w.data.size() / bytes_per_frame)
					w.loop_mode = AudioStreamWAV.LOOP_FORWARD
			elif w.loop_end > 0:
				w.loop_mode = AudioStreamWAV.LOOP_FORWARD

func get_engine_stream(ship_id: String) -> AudioStream:
	var p: String = _resolve_engine_path(ship_id)
	var s: AudioStream = _load_stream(p)
	if s == null and p == "res://assets/fotg/sfx/eng_tie_steady.wav":
		s = _load_stream("res://assets/fotg/sfx/eng_tie.mp3")
	if s == null:
		s = _load_stream("res://assets/fotg/sfx/eng_xwing.mp3")
	_ensure_engine_stream_loop(s)
	return s

func start_engine(ship_id: String) -> void:
	var s: AudioStream = get_engine_stream(ship_id)
	_engine.set_meta("active", true)
	if s != null and (_cur_engine_ship != ship_id or not _engine.playing):
		_cur_engine_ship = ship_id
		_cur_engine_gain_db = get_stream_gain_db(s)
		_engine.stream = s
		_engine.pitch_scale = 0.92
		var ev_off: float = _get_engine_vol_offset_db()
		_engine.volume_db = -80.0 if ev_off <= -75.0 else clampf(-17.0 + _cur_engine_gain_db + ev_off, -56.0, -4.0)
		_engine.play()

func update_engine(speed_frac: float, boosting: bool) -> void:
	if not _engine.get_meta("active", false):
		return
	var f := clampf(speed_frac, 0.0, 1.4)
	var tgt_pitch := lerpf(0.78, 1.24, clampf(f, 0.0, 1.0)) + (0.14 if boosting else 0.0)
	var ev_off: float = _get_engine_vol_offset_db()
	var tgt_vol := -80.0 if ev_off <= -75.0 else clampf(lerpf(-21.0, -13.0, clampf(f, 0.0, 1.0)) + (2.4 if boosting else 0.0) + _cur_engine_gain_db + ev_off, -56.0, -4.0)
	_engine.pitch_scale = lerpf(_engine.pitch_scale, tgt_pitch, 0.14)
	_engine.volume_db = lerpf(_engine.volume_db, tgt_vol, 0.14)

func stop_engine() -> void:
	_engine.set_meta("active", false)
	_cur_engine_ship = ""
	_engine.stop()

func _get_reentry_roar_stream() -> AudioStreamWAV:
	if _reentry_wav != null:
		return _reentry_wav
	# Seamless 4.0s hypersonic atmospheric re-entry bow-shock plasma roar + ionized crackle
	var sr: int = 22050
	var n: int = int(sr * 4.0)
	var raw: PackedFloat32Array = PackedFloat32Array()
	raw.resize(n)
	var rng := RandomNumberGenerator.new()
	rng.seed = 25602
	var lp1: float = 0.0
	var lp2: float = 0.0
	var bp1: float = 0.0
	var hp_prev: float = 0.0
	var inv_n: float = 1.0 / float(n)
	for i in range(n):
		var ph: float = float(i) * inv_n * TAU
		var wn: float = rng.randf_range(-1.0, 1.0)
		lp1 += (wn - lp1) * 0.055
		lp2 += (lp1 - lp2) * 0.032
		var rumble: float = lp2 * 3.8 * (0.82 + 0.18 * sin(ph * 3.0) + 0.10 * sin(ph * 7.0 + 1.1))
		bp1 += ((wn - lp1) - bp1) * 0.14
		var plasma_sizzle: float = bp1 * (0.48 + 0.32 * sin(ph * 5.0 + 0.6))
		var hi_crackle: float = (wn - hp_prev) * 0.16 * (1.0 if absf(wn) > 0.86 else 0.18)
		hp_prev = wn
		raw[i] = clampf((rumble + plasma_sizzle + hi_crackle) * 0.58, -0.96, 0.96)
	var xfade: int = int(sr * 0.25)
	for i in range(xfade):
		var t: float = float(i) / float(xfade)
		var w: float = t * t * (3.0 - 2.0 * t)
		raw[i] = lerpf(raw[n - xfade + i], raw[i], w)
	var pcm := PackedByteArray()
	pcm.resize(n * 2)
	for i in range(n):
		var iv: int = clampi(int(roundf(raw[i] * 32767.0)), -32768, 32767)
		pcm[i * 2] = iv & 0xFF
		pcm[i * 2 + 1] = (iv >> 8) & 0xFF
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = sr
	wav.stereo = false
	wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
	wav.loop_begin = 0
	wav.loop_end = n
	wav.data = pcm
	_reentry_wav = wav
	return wav

func _get_cloud_rush_stream() -> AudioStreamWAV:
	if _cloud_rush_wav != null:
		return _cloud_rush_wav
	# Seamless 4.0s high-altitude supersonic Mach vapor whoosh & volumetric cloud wind shear
	var sr: int = 22050
	var n: int = int(sr * 4.0)
	var raw: PackedFloat32Array = PackedFloat32Array()
	raw.resize(n)
	var rng := RandomNumberGenerator.new()
	rng.seed = 25603
	var lp1: float = 0.0
	var bp1: float = 0.0
	var bp2: float = 0.0
	var inv_n: float = 1.0 / float(n)
	for i in range(n):
		var ph: float = float(i) * inv_n * TAU
		var wn: float = rng.randf_range(-1.0, 1.0)
		lp1 += (wn - lp1) * 0.08
		bp1 += ((wn - lp1) - bp1) * 0.22
		bp2 += (bp1 - bp2) * 0.16
		var gust: float = 0.72 + 0.28 * sin(ph * 2.0 + 0.4)
		var whistle: float = sin(ph * 420.0 + sin(ph * 2.0) * 18.0) * 0.055 * (0.5 + 0.5 * sin(ph * 3.0))
		raw[i] = clampf((lp1 * 1.4 + bp2 * 2.1) * gust * 0.56 + whistle, -0.94, 0.94)
	var xfade: int = int(sr * 0.25)
	for i in range(xfade):
		var t: float = float(i) / float(xfade)
		var w: float = t * t * (3.0 - 2.0 * t)
		raw[i] = lerpf(raw[n - xfade + i], raw[i], w)
	var pcm := PackedByteArray()
	pcm.resize(n * 2)
	for i in range(n):
		var iv: int = clampi(int(roundf(raw[i] * 32767.0)), -32768, 32767)
		pcm[i * 2] = iv & 0xFF
		pcm[i * 2 + 1] = (iv >> 8) & 0xFF
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = sr
	wav.stereo = false
	wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
	wav.loop_begin = 0
	wav.loop_end = n
	wav.data = pcm
	_cloud_rush_wav = wav
	return wav

func update_atmosphere_fx(reentry: float, cloud_turb: float, ascent: float = 0.0, atmo_blend: float = 1.0) -> void:
	# Layer 1: Hypersonic Re-Entry Plasma Roar (Space -> Planet)
	var re_i: float = clampf(reentry, 0.0, 1.0)
	if re_i < 0.02:
		if _atmo_player != null and _atmo_player.get_meta("active", false):
			_atmo_player.volume_db = lerpf(_atmo_player.volume_db, -60.0, 0.14)
			if _atmo_player.volume_db <= -55.0:
				_atmo_player.set_meta("active", false)
				_atmo_player.stop()
	elif _atmo_player != null:
		var s_re := _get_reentry_roar_stream()
		if not _atmo_player.get_meta("active", false) or _atmo_player.stream != s_re or not _atmo_player.playing:
			_atmo_player.set_meta("active", true)
			_atmo_player.stream = s_re
			_atmo_player.volume_db = -48.0
			_atmo_player.play()
		_atmo_player.volume_db = lerpf(_atmo_player.volume_db, lerpf(-38.0, -10.0, re_i), 0.14)
		_atmo_player.pitch_scale = lerpf(_atmo_player.pitch_scale, lerpf(0.84, 1.28, re_i), 0.12)

	# Layer 2: Bidirectional Cloud Passage & Supersonic Mach Ascent Whoosh (fades cleanly to eerie vacuum silence in orbit!)
	var air_k: float = clampf(maxf(cloud_turb * 0.92, ascent * 0.88) * clampf(atmo_blend * 1.45 + 0.12, 0.0, 1.0), 0.0, 1.0)
	if air_k < 0.02:
		if _atmo_cloud_player != null and _atmo_cloud_player.get_meta("active", false):
			_atmo_cloud_player.volume_db = lerpf(_atmo_cloud_player.volume_db, -60.0, 0.14)
			if _atmo_cloud_player.volume_db <= -55.0:
				_atmo_cloud_player.set_meta("active", false)
				_atmo_cloud_player.stop()
	elif _atmo_cloud_player != null:
		var s_cl := _get_cloud_rush_stream()
		if not _atmo_cloud_player.get_meta("active", false) or _atmo_cloud_player.stream != s_cl or not _atmo_cloud_player.playing:
			_atmo_cloud_player.set_meta("active", true)
			_atmo_cloud_player.stream = s_cl
			_atmo_cloud_player.volume_db = -48.0
			_atmo_cloud_player.play()
		_atmo_cloud_player.volume_db = lerpf(_atmo_cloud_player.volume_db, lerpf(-40.0, -12.5, air_k), 0.14)
		var air_pitch: float = lerpf(0.82, 1.38, clampf(ascent * 0.85 + cloud_turb * 0.35, 0.0, 1.0))
		_atmo_cloud_player.pitch_scale = lerpf(_atmo_cloud_player.pitch_scale, air_pitch, 0.12)

func stop_atmosphere_fx() -> void:
	if _atmo_player != null:
		_atmo_player.set_meta("active", false)
		_atmo_player.stop()
	if _atmo_cloud_player != null:
		_atmo_cloud_player.set_meta("active", false)
		_atmo_cloud_player.stop()
	stop_sandstorm_ambience()

func _get_sandstorm_stream() -> AudioStreamWAV:
	if _sandstorm_wav != null:
		return _sandstorm_wav
	# Seamless 6.4s 22050Hz looping desert sandstorm roar + organic canyon howl + blowing grit hiss
	var sr: int = 22050
	var n: int = int(sr * 6.4)
	var raw: PackedFloat32Array = PackedFloat32Array()
	raw.resize(n)
	var rng := RandomNumberGenerator.new()
	rng.seed = 42023
	var lp1: float = 0.0
	var lp2: float = 0.0
	var hp_prev: float = 0.0
	var bp1: float = 0.0
	var bp2: float = 0.0
	var inv_n: float = 1.0 / float(n)
	for i in range(n):
		var ph: float = float(i) * inv_n * TAU
		var wn: float = rng.randf_range(-1.0, 1.0)
		# Deep rumbling desert gale bed (2-pole lowpass brown/pink noise)
		lp1 += (wn - lp1) * 0.045
		lp2 += (lp1 - lp2) * 0.032
		# Slow organic howling canyon wind band modulated seamlessly across 6.4s loop
		var gust_env: float = 0.58 + 0.28 * sin(ph * 1.0 + 0.5) + 0.14 * cos(ph * 3.0 - 0.8)
		var f_howl: float = 0.072 + 0.028 * sin(ph * 1.0) + 0.014 * cos(ph * 2.0 + 1.1)
		bp1 += f_howl * (wn * 0.45 - bp2 - 0.20 * bp1)
		bp2 += f_howl * bp1
		# Fine wind-whipped sand grit hiss
		var hp: float = wn - hp_prev * 0.86
		hp_prev = wn
		var s: float = lp2 * 2.35 + bp2 * (0.36 * gust_env) + hp * (0.048 * gust_env)
		raw[i] = clampf(s, -0.90, 0.90)
	# Smooth loop seam crossfade across last 0.45s so looping is 100% click-free
	var xf: int = mini(int(sr * 0.45), n / 4)
	for k in range(xf):
		var u: float = float(k) / float(xf)
		var a: float = 0.5 - 0.5 * cos(u * PI)
		raw[n - xf + k] = lerpf(raw[n - xf + k], raw[k], a)
	var bytes := PackedByteArray()
	bytes.resize(n * 2)
	for i in range(n):
		var iv: int = clampi(int(roundf(raw[i] * 26000.0)), -32767, 32767)
		bytes[i * 2] = iv & 0xFF
		bytes[i * 2 + 1] = (iv >> 8) & 0xFF
	var wav := AudioStreamWAV.new()
	wav.format = AudioStreamWAV.FORMAT_16_BITS
	wav.mix_rate = sr
	wav.stereo = false
	wav.loop_mode = AudioStreamWAV.LOOP_FORWARD
	wav.loop_begin = 0
	wav.loop_end = n
	wav.data = bytes
	_sandstorm_wav = wav
	return _sandstorm_wav

func update_sandstorm_ambience(intensity: float, in_cockpit: bool = false) -> void:
	if _sandstorm_player == null:
		return
	var k: float = clampf(intensity, 0.0, 1.0)
	if k < 0.02:
		if _sandstorm_player.get_meta("active", false):
			_sandstorm_player.volume_db = lerpf(_sandstorm_player.volume_db, -60.0, 0.14)
			if _sandstorm_player.volume_db <= -55.0:
				stop_sandstorm_ambience()
		return
	var s := _get_sandstorm_stream()
	if s == null:
		return
	if not _sandstorm_player.get_meta("active", false) or _sandstorm_player.stream != s or not _sandstorm_player.playing:
		_sandstorm_player.set_meta("active", true)
		_sandstorm_player.stream = s
		_sandstorm_player.volume_db = -44.0
		_sandstorm_player.play()
	var ck_duck: float = -3.0 if in_cockpit else 0.0
	var tgt_vol: float = lerpf(-38.0, -18.5, k) + ck_duck
	var tgt_pitch: float = lerpf(0.84, 1.14, k)
	_sandstorm_player.volume_db = lerpf(_sandstorm_player.volume_db, tgt_vol, 0.10)
	_sandstorm_player.pitch_scale = lerpf(_sandstorm_player.pitch_scale, tgt_pitch, 0.10)

func stop_sandstorm_ambience() -> void:
	if _sandstorm_player == null:
		return
	_sandstorm_player.set_meta("active", false)
	_sandstorm_player.stop()

func _compute_explosion_overlap_duck_db() -> float:
	var now_ms: int = Time.get_ticks_msec()
	var kept: Array[int] = []
	for ts in _recent_exp_times_ms:
		if now_ms - ts <= 260:
			kept.append(ts)
	_recent_exp_times_ms = kept
	var active_3d: int = 0
	for p3d in _exp_pool_3d:
		if p3d != null and is_instance_valid(p3d) and p3d.playing:
			active_3d += 1
	var overlap_n: int = maxi(active_3d, _recent_exp_times_ms.size())
	return clampf(-float(overlap_n) * 1.65, -9.5, 0.0)

func play_explosion(big: bool = false, world_pos: Variant = null, vol_offset_db: float = 0.0) -> void:
	var now_ms: int = Time.get_ticks_msec()
	if world_pos is Vector3:
		var wp_chk: Vector3 = world_pos as Vector3
		if now_ms - _last_exp_ms < 42 and wp_chk.distance_squared_to(_last_exp_pos) < 144.0:
			return
		var vp: Viewport = get_viewport()
		var cam: Camera3D = vp.get_camera_3d() if vp != null else null
		if cam != null and is_instance_valid(cam):
			if cam.global_position.distance_to(wp_chk) > EXP_MAX_DISTANCE + 80.0:
				return
		_last_exp_pos = wp_chk
		_last_exp_ms = now_ms

	var kind: String = "exp_capital" if big else "exp_fighter"
	var paths: Array = SFX_MAP.get(kind, [])
	var s: AudioStream = _pick_stream(paths)
	if s == null:
		return

	var sfx_off: float = _get_sfx_vol_offset_db()
	if sfx_off <= -75.0:
		return
	var duck_db: float = _compute_explosion_overlap_duck_db()
	_recent_exp_times_ms.append(now_ms)
	var base_db: float = EXP_BASE_DB_CAPITAL if big else EXP_BASE_DB_FIGHTER
	var max_allowed_db: float = -7.5 if big else -10.5
	var stream_trim_db: float = get_stream_gain_db(s)
	var final_db: float = clampf(base_db + vol_offset_db + duck_db, -36.0, max_allowed_db)
	var pitch: float = _rng.randf_range(0.86, 1.02) if big else _rng.randf_range(0.92, 1.09)

	if world_pos is Vector3:
		_ensure_audio_3d_root()
		if not _exp_pool_3d.is_empty():
			var chosen: AudioStreamPlayer3D = null
			for off in range(_exp_pool_3d.size()):
				var idx: int = (_exp_pool_3d_i + off) % _exp_pool_3d.size()
				var cand: AudioStreamPlayer3D = _exp_pool_3d[idx]
				if cand != null and is_instance_valid(cand) and cand.is_inside_tree() and not cand.playing:
					chosen = cand
					_exp_pool_3d_i = (idx + 1) % _exp_pool_3d.size()
					break
			if chosen == null:
				chosen = _exp_pool_3d[_exp_pool_3d_i]
				_exp_pool_3d_i = (_exp_pool_3d_i + 1) % _exp_pool_3d.size()
			if chosen != null and is_instance_valid(chosen) and chosen.is_inside_tree():
				chosen.global_position = world_pos as Vector3
				chosen.stream = s
				chosen.volume_db = clampf(final_db + stream_trim_db + sfx_off, -60.0, -3.5)
				chosen.pitch_scale = pitch
				chosen.attenuation_model = AudioStreamPlayer3D.ATTENUATION_INVERSE_DISTANCE
				chosen.unit_size = EXP_UNIT_SIZE_CAPITAL if big else EXP_UNIT_SIZE_FIGHTER
				chosen.max_distance = EXP_MAX_DISTANCE
				chosen.panning_strength = EXP_PANNING_STRENGTH
				chosen.attenuation_filter_cutoff_hz = EXP_FILTER_CUTOFF_HZ
				chosen.attenuation_filter_db = EXP_FILTER_DB
				chosen.max_db = -4.5 if big else -7.5
				chosen.play()
				return

	_play_stream(s, clampf(final_db - 2.5, -38.0, -11.5), pitch)

func play_sfx(kind: String, vol_db: float = -8.5) -> void:
	if kind == "exp_capital" or kind == "exp_fighter":
		play_explosion(kind == "exp_capital", null, clampf((vol_db + 6.0) * 0.35, -4.0, 2.0))
		return
	var paths: Array = SFX_MAP.get(kind, [])
	var s := _pick_stream(paths)
	if s != null:
		_play_stream(s, vol_db, _rng.randf_range(0.95, 1.05))

func _resolve_laser_paths(ship_or_color) -> Array:
	if ship_or_color is String:
		var sid: String = str(ship_or_color)
		if LASER_MAP.has(sid):
			return LASER_MAP[sid]
		var sl: String = sid.to_lower()
		if "firespray" in sl or "slave1" in sl:
			return LASER_MAP["firespray"]
		if "bwing" in sl:
			return LASER_MAP["bwing"]
		if "ywing" in sl or "btl" in sl:
			return LASER_MAP["ywing"]
		if "tie_interceptor" in sl or "silencer" in sl or "whisper" in sl or "clawcraft" in sl:
			return LASER_MAP["tie_interceptor"]
		if "tie_bomber" in sl or "reaper" in sl or "punisher" in sl:
			return LASER_MAP["tie_bomber"]
		if "tie_defender" in sl or "fo_tie" in sl:
			return LASER_MAP["tie_defender"]
		if "tie" in sl or "lambda" in sl or "sentinel" in sl or "gunboat" in sl or "skipray" in sl:
			return LASER_MAP["tie_fighter"]
		if "vulture" in sl or "hyena" in sl or "tridroid" in sl or "nantex" in sl or "belbullab" in sl or "cis_" in sl or "sith_" in sl or "vong" in sl:
			return LASER_MAP["vulture"]
		if "falcon" in sl or "yt2400" in sl or "ebon_hawk" in sl or "moldycrow" in sl or "ravenclaw" in sl or "punishing" in sl or "mist_hunter" in sl:
			return LASER_MAP["falcon"]
		if "eta2" in sl or "delta7" in sl or "arc170" in sl or "z95" in sl or "v19" in sl or "aurek" in sl:
			return LASER_MAP["arc170"]
		if "naboo" in sl:
			return LASER_MAP["n1"]
		if "awing" in sl or "fang" in sl:
			return LASER_MAP["awing"]
		return LASER_MAP["xwing"]
	if ship_or_color is Color:
		var c: Color = ship_or_color
		if c.g > c.r and c.g > c.b:
			return LASER_MAP["tie_fighter"]
		return LASER_MAP["xwing"]
	return LASER_MAP["xwing"]

func play_laser(ship_or_color, vol_db: float = -10.0) -> void:
	var paths: Array = _resolve_laser_paths(ship_or_color)
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream(s, vol_db, _rng.randf_range(0.94, 1.06))

func play_laser_3d(world_pos: Vector3, ship_or_color, vol_db: float = -4.0) -> void:
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var paths: Array = _resolve_laser_paths(ship_or_color)
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, _rng.randf_range(0.93, 1.07), 38.0, 480.0)

func play_flyby_3d(world_pos: Vector3, ship_id: String, vol_db: float = -2.0, pitch: float = 1.0) -> void:
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var sl: String = ship_id.to_lower()
	var kind: String = "flyby_xwing"
	var use_pitch: float = pitch
	if "firespray" in sl or "slave1" in sl:
		kind = "flyby_firespray"
	elif "falcon" in sl or "yt2400" in sl or "ebon_hawk" in sl:
		kind = "flyby_falcon"
	elif "tie_interceptor" in sl or "tie_defender" in sl or "silencer" in sl or "whisper" in sl or "clawcraft" in sl:
		kind = "flyby_tie_int"
	elif "tie_bomber" in sl or "reaper" in sl or "phantom" in sl or "scimitar" in sl:
		kind = "flyby_tie_bomber"
	elif "tie" in sl or "fo_tie" in sl or "imperial" in sl or "sith" in sl or "gunboat" in sl or "skipray" in sl or sl == "vwing":
		kind = "flyby_tie"
	elif "lambda" in sl or "sentinel" in sl or "shuttle" in sl or "gauntlet" in sl:
		kind = "flyby_lambda"
	elif "uwing" in sl or "laat" in sl or "razor_crest" in sl or "ghost" in sl or "twilight" in sl or "transport" in sl:
		kind = "flyby_transport"
	elif "vulture" in sl or "hyena" in sl or "nantex" in sl or "belbullab" in sl or "cis" in sl or "vong" in sl or "tridroid" in sl:
		kind = "flyby_vulture"
	elif "awing" in sl or "fang" in sl:
		kind = "flyby_awing"
	elif "ywing" in sl or "btl" in sl:
		kind = "flyby_ywing"
	elif "bwing" in sl:
		kind = "flyby_bwing"
	elif "n1" in sl or "naboo" in sl or "eta2" in sl or "delta7" in sl or "aurek" in sl:
		kind = "flyby_n1"
	elif "z95" in sl or "arc170" in sl or "v19" in sl:
		kind = "flyby_z95"
	elif "ewing" in sl or "t70" in sl or "poe" in sl or "xj_wing" in sl:
		kind = "flyby_ewing"
	var paths: Array = SFX_MAP.get(kind, [])
	var s: AudioStream = _pick_stream(paths)
	if s == null:
		s = _pick_stream(SFX_MAP.get("afterburner", []))
		use_pitch = pitch * 1.15
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, use_pitch, 45.0, 420.0)

func play_sfx_3d(world_pos: Vector3, kind: String, vol_db: float = -4.0, max_dist: float = 560.0) -> void:
	if kind == "exp_capital" or kind == "exp_fighter":
		play_explosion(kind == "exp_capital", world_pos, clampf((vol_db + 5.0) * 0.35, -4.0, 2.0))
		return
	if _audio_3d_root == null or not is_instance_valid(_audio_3d_root) or not _audio_3d_root.is_inside_tree():
		return
	var paths: Array = SFX_MAP.get(kind, [])
	var s: AudioStream = _pick_stream(paths)
	if s != null:
		_play_stream_3d(world_pos, s, vol_db, _rng.randf_range(0.95, 1.05), 38.0, max_dist)
