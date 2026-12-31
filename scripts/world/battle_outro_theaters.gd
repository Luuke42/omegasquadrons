class_name BattleOutroTheaters
extends RefCounted

# Complete 33-Theater x 2-Faction (66 Bespoke Cinematic Endings) Registry Dispatcher for BattleOutroDirector.
# Delegates cleanly to 4 era/group spec modules (battle_outro_theaters_g1..g4.gd).
# Strictly 7-bit ASCII. Zero autoload globals. Zero FileAccess.file_exists calls.
#
# Archetypes (plus "geonosis_bespoke" & "scarif_rebel_surface"):
#   1. "superweapon_kill"     - Torpedo/strike dive -> colossal Praxis shockwave detonation -> hero flyby
#   2. "superlaser_execution" - Tributary beam convergence -> axial superlaser obliteration -> imperial sweep
#   3. "capital_kill"         - Flagship bridge/reactor breach -> flaming split/plunge -> fleet advance
#   4. "evacuation_escape"    - Transport/Falcon breakout -> escort screen & lightspeed jump -> rearguard flyby
#   5. "heroic_defense_break" - Planetary/orbital counter-strike -> enemy flagship broken -> defender parade
#   6. "orbital_glassing"     - Armada descent -> synchronized orbital turbolaser rain -> occupation sweep
#   7. "blockade_lockdown"    - Allied line collapse -> flagship destruction / tractor lock -> fleet dominance
#   8. "scarif_rebel_surface" - Bespoke Rogue One surface Citadel Tower transmission beam & Blue Squadron beach flyby

const GROUP_G1 := preload("res://scripts/world/battle_outro_theaters_g1.gd")
const GROUP_G2 := preload("res://scripts/world/battle_outro_theaters_g2.gd")
const GROUP_G3 := preload("res://scripts/world/battle_outro_theaters_g3.gd")
const GROUP_G4 := preload("res://scripts/world/battle_outro_theaters_g4.gd")

const ALL_THEATER_IDS: Array[String] = [
	"star_forge",
	"naboo",
	"geonosis",
	"geonosis_rings",
	"kamino",
	"lucrehulk_dock",
	"umbara",
	"coruscant",
	"cato_neimoidia",
	"mustafar",
	"the_maw",
	"narkina_5",
	"atollon",
	"lothal",
	"eadu",
	"scarif",
	"tatooine",
	"death_star",
	"fondor",
	"hoth",
	"hoth_asteroids",
	"bespin_day",
	"bespin_sunset",
	"endor_executor",
	"mandalore",
	"jakku",
	"dathomir",
	"mon_cala",
	"vong_coruscant",
	"starkiller_base",
	"supremacy_dqar",
	"sinta_glacier",
	"exegol",
]

# Faction color & UI accent presets
const THEME_REPUBLIC := {
	"kicker_col": Color(0.66, 0.88, 1.0, 0.94),
	"title_col": Color(0.95, 0.98, 1.0, 1.0),
	"shadow_col": Color(0.06, 0.24, 0.44, 0.94),
	"sub_col": Color(0.86, 0.94, 1.0, 0.95),
	"bar_core": Color(0.88, 0.98, 1.0, 1.0),
	"bar_edge": Color(0.24, 0.80, 1.0, 0.98),
	"laser_col": Color(0.24, 0.82, 1.0),
	"accent_glow": Color(0.32, 0.86, 1.0),
}

const THEME_REBEL := {
	"kicker_col": Color(0.76, 0.92, 1.0, 0.94),
	"title_col": Color(0.97, 0.99, 1.0, 1.0),
	"shadow_col": Color(0.10, 0.26, 0.44, 0.94),
	"sub_col": Color(0.92, 0.95, 1.0, 0.95),
	"bar_core": Color(0.94, 0.99, 1.0, 1.0),
	"bar_edge": Color(0.28, 0.78, 1.0, 0.98),
	"laser_col": Color(1.0, 0.24, 0.16),
	"accent_glow": Color(0.34, 0.88, 1.0),
}

const THEME_GOLD := {
	"kicker_col": Color(1.0, 0.88, 0.62, 0.94),
	"title_col": Color(1.0, 0.98, 0.92, 1.0),
	"shadow_col": Color(0.36, 0.22, 0.04, 0.94),
	"sub_col": Color(1.0, 0.92, 0.76, 0.95),
	"bar_core": Color(1.0, 0.96, 0.84, 1.0),
	"bar_edge": Color(1.0, 0.68, 0.20, 0.98),
	"laser_col": Color(0.26, 1.0, 0.42),
	"accent_glow": Color(1.0, 0.78, 0.28),
}

const THEME_IMPERIAL := {
	"kicker_col": Color(1.0, 0.62, 0.46, 0.94),
	"title_col": Color(1.0, 0.94, 0.90, 1.0),
	"shadow_col": Color(0.42, 0.08, 0.05, 0.95),
	"sub_col": Color(1.0, 0.82, 0.74, 0.95),
	"bar_core": Color(1.0, 0.90, 0.78, 1.0),
	"bar_edge": Color(1.0, 0.28, 0.16, 0.98),
	"laser_col": Color(0.22, 1.0, 0.34),
	"accent_glow": Color(1.0, 0.34, 0.18),
}

const THEME_SITH := {
	"kicker_col": Color(1.0, 0.52, 0.48, 0.94),
	"title_col": Color(1.0, 0.93, 0.92, 1.0),
	"shadow_col": Color(0.46, 0.04, 0.06, 0.96),
	"sub_col": Color(1.0, 0.78, 0.76, 0.95),
	"bar_core": Color(1.0, 0.86, 0.84, 1.0),
	"bar_edge": Color(1.0, 0.14, 0.18, 0.98),
	"laser_col": Color(1.0, 0.18, 0.14),
	"accent_glow": Color(1.0, 0.20, 0.18),
}

const THEME_UMBARA := {
	"kicker_col": Color(0.56, 0.96, 1.0, 0.94),
	"title_col": Color(0.92, 0.98, 1.0, 1.0),
	"shadow_col": Color(0.06, 0.26, 0.36, 0.95),
	"sub_col": Color(0.76, 0.96, 1.0, 0.95),
	"bar_core": Color(0.86, 1.0, 1.0, 1.0),
	"bar_edge": Color(0.22, 0.90, 1.0, 0.98),
	"laser_col": Color(0.32, 0.96, 1.0),
	"accent_glow": Color(0.28, 0.94, 1.0),
}

const THEME_VONG := {
	"kicker_col": Color(1.0, 0.68, 0.38, 0.94),
	"title_col": Color(1.0, 0.94, 0.86, 1.0),
	"shadow_col": Color(0.42, 0.14, 0.04, 0.95),
	"sub_col": Color(1.0, 0.82, 0.66, 0.95),
	"bar_core": Color(1.0, 0.90, 0.72, 1.0),
	"bar_edge": Color(1.0, 0.42, 0.12, 0.98),
	"laser_col": Color(1.0, 0.44, 0.16),
	"accent_glow": Color(1.0, 0.46, 0.14),
}


static func get_themes() -> Dictionary:
	return {
		"republic": THEME_REPUBLIC,
		"rebel": THEME_REBEL,
		"gold": THEME_GOLD,
		"imperial": THEME_IMPERIAL,
		"sith": THEME_SITH,
		"umbara": THEME_UMBARA,
		"vong": THEME_VONG,
	}


static func is_supported(theater_id: String) -> bool:
	return theater_id.strip_edges().to_lower() in ALL_THEATER_IDS


static func get_all_ids() -> Array[String]:
	return ALL_THEATER_IDS.duplicate()


static func get_spec(theater_id: String, winner_faction: String) -> Dictionary:
	var tid: String = theater_id.strip_edges().to_lower()
	var is_ally: bool = (winner_faction.strip_edges().to_lower() != "empire")
	var base: Dictionary = _build_theater_entry(tid)
	if base.is_empty():
		return {}
	var side_key: String = "ally" if is_ally else "enemy"
	var side: Dictionary = base.get(side_key, {}) as Dictionary
	var out: Dictionary = {
		"theater_id": tid,
		"winner": "alliance" if is_ally else "empire",
		"is_surface": bool(base.get("is_surface", false)),
		"stage_pos": base.get("stage_pos", Vector3(0.0, 220.0, -320.0)),
		"alt_above_ground": float(base.get("alt_above_ground", 220.0)),
		"stage_yaw_deg": float(base.get("stage_yaw_deg", 0.0)),
		"kicker_map": str(base.get("kicker_map", tid.to_upper())),
		"ally_faction": str(base.get("ally_faction", "ALLIANCE")),
		"enemy_faction": str(base.get("enemy_faction", "EMPIRE")),
		"winner_faction_name": str(base.get("ally_faction", "ALLIANCE")) if is_ally else str(base.get("enemy_faction", "EMPIRE")),
		"ally_cap": str(base.get("ally_cap", "res://assets/fotg/cr90.glb")),
		"ally_cap_ext": float(base.get("ally_cap_ext", 420.0)),
		"enemy_cap": str(base.get("enemy_cap", "res://assets/fotg/isd.glb")),
		"enemy_cap_ext": float(base.get("enemy_cap_ext", 620.0)),
		"ally_ships": base.get("ally_ships", ["xwing", "awing", "ywing"]),
		"enemy_ships": base.get("enemy_ships", ["tie_fighter", "tie_interceptor", "tie_bomber"]),
		"ally_laser": base.get("ally_laser", Color(1.0, 0.24, 0.16)),
		"enemy_laser": base.get("enemy_laser", Color(0.24, 1.0, 0.34)),
		"water_y": float(base.get("water_y", -9999.0)),
		"has_asteroids": bool(base.get("has_asteroids", false)),
		"has_ice_shards": bool(base.get("has_ice_shards", false)),
		"fog_tint": base.get("fog_tint", Color(0.14, 0.12, 0.11)),
	}
	for k in side.keys():
		out[k] = side[k]
	return out


static func _build_theater_entry(tid: String) -> Dictionary:
	var th := get_themes()
	var d: Dictionary = GROUP_G1.get_theater_entry(tid, th)
	if not d.is_empty():
		return d
	d = GROUP_G2.get_theater_entry(tid, th)
	if not d.is_empty():
		return d
	d = GROUP_G3.get_theater_entry(tid, th)
	if not d.is_empty():
		return d
	return GROUP_G4.get_theater_entry(tid, th)
