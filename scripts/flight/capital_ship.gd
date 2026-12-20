class_name SquadronCapital
extends Node3D

# Capital Ship with real 3D destructible subsystems (split GLB meshes & flush-mounted
# hull-matched Star Wars hardware), ZERO floating marker spheres, physical mesh removal
# on destruction, tight charred breach wreckage + smoke, broadsides & sinking death sequence.
# Strictly 7-bit ASCII.

signal subsystem_destroyed(cap_name: String, sub_name: String, faction: String, by_player: bool)
signal capital_destroyed(cap_name: String, faction: String, by_player: bool)

const CAPITAL_HARDPOINTS: Dictionary = {
	"isd.glb": [
		{"name": "PORT SHIELD DOME", "mesh_node": "Sub_ShieldGen_L", "part_kind": "geodesic_dome", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.045, 0.105, -0.352), "part_ext": 0.046, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "mesh_node": "Sub_ShieldGen_R", "part_kind": "geodesic_dome", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.045, 0.105, -0.352), "part_ext": 0.046, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "mesh_node": "Sub_Bridge", "hp": 340.0, "shield_gen": false},
		{"name": "HEAVY TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, -0.018, 0.04), "part_ext": 0.052, "y_embed": 0.14, "hp": 240.0, "shield_gen": false},
	],
	"interdictor.glb": [
		{"name": "GRAV WELL 1", "mesh_node": "Sub_GravWell_1", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.087, 0.028, -0.195), "part_ext": 0.054, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 2", "mesh_node": "Sub_GravWell_2", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.087, 0.028, -0.195), "part_ext": 0.054, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 3", "mesh_node": "Sub_GravWell_3", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(-0.082, 0.022, -0.115), "part_ext": 0.052, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "GRAV WELL 4", "mesh_node": "Sub_GravWell_4", "part_kind": "blister_gen", "tint": Color(0.68, 0.72, 0.78), "pos": Vector3(0.082, 0.022, -0.115), "part_ext": 0.052, "y_embed": 0.25, "hp": 200.0, "shield_gen": true},
		{"name": "COMMAND BRIDGE", "mesh_node": "Sub_Bridge", "hp": 300.0, "shield_gen": false},
	],
	"executor.glb": [
		{"name": "PORT SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.42, 0.46, 0.52), "pos": Vector3(-0.011, 0.034, -0.239), "part_ext": 0.022, "y_embed": 0.35, "hp": 320.0, "shield_gen": true},
		{"name": "STBD SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.42, 0.46, 0.52), "pos": Vector3(0.011, 0.034, -0.239), "part_ext": 0.022, "y_embed": 0.35, "hp": 320.0, "shield_gen": true},
		{"name": "PORT TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.44, 0.48, 0.54), "pos": Vector3(-0.045, 0.010, 0.02), "part_ext": 0.022, "y_embed": 0.14, "hp": 280.0, "shield_gen": false},
		{"name": "STBD TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.44, 0.48, 0.54), "pos": Vector3(0.045, 0.010, 0.02), "part_ext": 0.022, "y_embed": 0.14, "hp": 280.0, "shield_gen": false},
	],
	"venator.glb": [
		{"name": "PORT BRIDGE", "mesh_node": "Sub_Bridge_L", "hp": 260.0, "shield_gen": true},
		{"name": "STBD BRIDGE", "mesh_node": "Sub_Bridge_R", "hp": 260.0, "shield_gen": true},
		{"name": "PORT DBY-827", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.055, 0.005, 0.02), "part_ext": 0.044, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
		{"name": "STBD DBY-827", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.055, 0.005, 0.02), "part_ext": 0.044, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"shield-gate.glb": [
		{"name": "NORTH SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.64, 0.68, 0.72), "pos": Vector3(0.0, 0.066, -0.352), "part_ext": 0.054, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "SOUTH SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.64, 0.68, 0.72), "pos": Vector3(0.0, 0.066, 0.352), "part_ext": 0.054, "y_embed": 0.30, "hp": 240.0, "shield_gen": true},
		{"name": "EAST GUN TOWER", "part_glb": "res://assets/og/imp_gun_turret.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.334, 0.042, 0.0), "part_ext": 0.058, "y_embed": 0.16, "rot_y": 90.0, "hp": 240.0, "shield_gen": false},
		{"name": "WEST GUN TOWER", "part_glb": "res://assets/og/imp_gun_turret.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.334, 0.042, 0.0), "part_ext": 0.058, "y_embed": 0.16, "rot_y": -90.0, "hp": 240.0, "shield_gen": false},
	],
	"lucrehulk.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.373, 0.032, 0.002), "part_ext": 0.056, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.373, 0.032, 0.002), "part_ext": 0.056, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "CORE TURRET", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.110, 0.008), "part_ext": 0.054, "y_embed": 0.16, "hp": 300.0, "shield_gen": false},
	],
	"core_ship.glb": [
		{"name": "UPPER REACTOR DOME", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.448, 0.10), "part_ext": 0.10, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "PORT TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(-0.28, 0.194, 0.0), "part_ext": 0.062, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
		{"name": "STBD TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.28, 0.194, 0.0), "part_ext": 0.062, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"providence.glb": [
		{"name": "SENSOR SPIRE", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.140, -0.355), "part_ext": 0.050, "y_embed": 0.28, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.052, -0.18), "part_ext": 0.052, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "BROADSIDE BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.040, 0.06), "part_ext": 0.050, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"munificent.glb": [
		{"name": "COMMS TOWER", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.130, -0.20), "part_ext": 0.052, "y_embed": 0.28, "hp": 230.0, "shield_gen": true},
		{"name": "PROW TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.142, 0.34), "part_ext": 0.054, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"victory1.glb": [
		{"name": "COMMAND BRIDGE", "mesh_node": "BRIDGE_LOD0", "hp": 300.0, "shield_gen": true},
		{"name": "DORSAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, -0.024, 0.02), "part_ext": 0.054, "y_embed": 0.14, "hp": 240.0, "shield_gen": false},
	],
	"homeone.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.068, -0.25), "part_ext": 0.044, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.059, 0.25), "part_ext": 0.042, "y_embed": 0.18, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.055, 0.0), "part_ext": 0.040, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"mc40.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.078, -0.25), "part_ext": 0.050, "y_embed": 0.18, "hp": 220.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.076, 0.0), "part_ext": 0.048, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"cr90.glb": [
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.036, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 180.0, "shield_gen": false},
		{"name": "COMMS ARRAY", "part_kind": "blister_gen", "tint": Color(0.58, 0.62, 0.66), "pos": Vector3(0.0, 0.044, 0.22), "part_ext": 0.048, "y_embed": 0.22, "hp": 180.0, "shield_gen": true},
	],
	"nebulon-b.glb": [
		{"name": "FWD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.175, 0.25), "part_ext": 0.048, "y_embed": 0.18, "hp": 200.0, "shield_gen": true},
		{"name": "AFT TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.140, -0.25), "part_ext": 0.044, "y_embed": 0.18, "hp": 200.0, "shield_gen": false},
	],
	"arquitens.glb": [
		{"name": "AFT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.035, -0.25), "part_ext": 0.046, "y_embed": 0.26, "hp": 210.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.044, 0.0), "part_ext": 0.056, "y_embed": 0.16, "hp": 200.0, "shield_gen": false},
		{"name": "FWD TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.041, 0.25), "part_ext": 0.054, "y_embed": 0.16, "hp": 200.0, "shield_gen": false},
	],
	"gozanti.glb": [
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.111, 0.0), "part_ext": 0.062, "y_embed": 0.18, "hp": 180.0, "shield_gen": false},
		{"name": "SHIELD NODE", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.111, -0.25), "part_ext": 0.048, "y_embed": 0.28, "hp": 180.0, "shield_gen": true},
	],
	"hammerhead.glb": [
		{"name": "SHIELD NODE", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(-0.12, 0.154, 0.0), "part_ext": 0.048, "y_embed": 0.18, "hp": 190.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.12, 0.104, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 190.0, "shield_gen": false},
	],
	"gr75.glb": [
		{"name": "SHIELD NODE", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.105, -0.25), "part_ext": 0.046, "y_embed": 0.18, "hp": 160.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.073, 0.0), "part_ext": 0.052, "y_embed": 0.18, "hp": 160.0, "shield_gen": false},
	],
	"acclamator.glb": [
		{"name": "COMMAND BRIDGE", "part_kind": "geodesic_dome", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.110, -0.22), "part_ext": 0.044, "y_embed": 0.28, "hp": 240.0, "shield_gen": true},
		{"name": "DORSAL BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.62, 0.65, 0.70), "pos": Vector3(0.0, 0.048, 0.0), "part_ext": 0.046, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"pelta_phoenix.glb": [
		{"name": "SHIELD DOME", "part_kind": "blister_gen", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.130, -0.25), "part_ext": 0.050, "y_embed": 0.18, "hp": 200.0, "shield_gen": true},
		{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.56, 0.60, 0.66), "pos": Vector3(0.0, 0.018, 0.0), "part_ext": 0.052, "y_embed": 0.16, "hp": 190.0, "shield_gen": false},
	],
	"naboo_cruiser.glb": [
		{"name": "SHIELD CORE", "part_kind": "blister_gen", "tint": Color(0.76, 0.80, 0.86), "pos": Vector3(0.0, 0.042, 0.0), "part_ext": 0.044, "y_embed": 0.18, "hp": 180.0, "shield_gen": true},
		{"name": "AFT TURRET", "part_glb": "res://assets/og/turret_2.glb", "tint": Color(0.72, 0.76, 0.82), "pos": Vector3(0.0, 0.027, -0.25), "part_ext": 0.042, "y_embed": 0.18, "hp": 170.0, "shield_gen": false},
	],
	"sith_battlecruiser.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.46, 0.48, 0.52), "pos": Vector3(-0.08, 0.095, -0.18), "part_ext": 0.046, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.46, 0.48, 0.52), "pos": Vector3(0.08, 0.095, -0.18), "part_ext": 0.046, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "DORSAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.42, 0.44, 0.48), "pos": Vector3(0.0, 0.042, 0.12), "part_ext": 0.050, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"sith_destroyer.glb": [
		{"name": "COMMAND BRIDGE", "part_kind": "geodesic_dome", "tint": Color(0.44, 0.46, 0.50), "pos": Vector3(0.0, 0.105, -0.22), "part_ext": 0.048, "y_embed": 0.28, "hp": 260.0, "shield_gen": true},
		{"name": "PROW BATTERY", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.42, 0.44, 0.48), "pos": Vector3(0.0, 0.036, 0.18), "part_ext": 0.048, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
	],
	"finalizer.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.36, 0.39, 0.44), "pos": Vector3(-0.048, 0.092, -0.26), "part_ext": 0.040, "y_embed": 0.30, "hp": 280.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "geodesic_dome", "tint": Color(0.36, 0.39, 0.44), "pos": Vector3(0.048, 0.092, -0.26), "part_ext": 0.040, "y_embed": 0.30, "hp": 280.0, "shield_gen": true},
		{"name": "VENTRAL TURBOLASER", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.37, 0.42), "pos": Vector3(0.0, 0.025, 0.08), "part_ext": 0.046, "y_embed": 0.14, "hp": 260.0, "shield_gen": false},
	],
	"supremacy.glb": [
		{"name": "PORT WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.36, 0.40), "pos": Vector3(-0.22, 0.038, 0.02), "part_ext": 0.032, "y_embed": 0.14, "hp": 320.0, "shield_gen": false},
		{"name": "STBD WING BATTERY", "part_glb": "res://assets/og/turret_8.glb", "tint": Color(0.34, 0.36, 0.40), "pos": Vector3(0.22, 0.038, 0.02), "part_ext": 0.032, "y_embed": 0.14, "hp": 320.0, "shield_gen": false},
		{"name": "CENTRAL SHIELD DOME", "part_kind": "geodesic_dome", "tint": Color(0.38, 0.40, 0.45), "pos": Vector3(0.0, 0.056, -0.08), "part_ext": 0.036, "y_embed": 0.28, "hp": 360.0, "shield_gen": true},
	],
	"vong_dreadnought.glb": [
		{"name": "DOVIN BASAL NODE A", "part_kind": "blister_gen", "tint": Color(0.46, 0.32, 0.26), "pos": Vector3(-0.10, 0.08, -0.05), "part_ext": 0.048, "y_embed": 0.22, "hp": 260.0, "shield_gen": true},
		{"name": "DOVIN BASAL NODE B", "part_kind": "blister_gen", "tint": Color(0.46, 0.32, 0.26), "pos": Vector3(0.10, 0.08, -0.05), "part_ext": 0.048, "y_embed": 0.22, "hp": 260.0, "shield_gen": true},
		{"name": "PLASMA SPITTER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.52, 0.34, 0.24), "pos": Vector3(0.0, 0.06, 0.22), "part_ext": 0.044, "y_embed": 0.16, "hp": 240.0, "shield_gen": false},
	],
	"vong_worldship.glb": [
		{"name": "WORLD SHIELD CORE A", "part_kind": "blister_gen", "tint": Color(0.48, 0.30, 0.24), "pos": Vector3(-0.16, 0.12, 0.02), "part_ext": 0.052, "y_embed": 0.22, "hp": 340.0, "shield_gen": true},
		{"name": "WORLD SHIELD CORE B", "part_kind": "blister_gen", "tint": Color(0.48, 0.30, 0.24), "pos": Vector3(0.16, 0.12, 0.02), "part_ext": 0.052, "y_embed": 0.22, "hp": 340.0, "shield_gen": true},
	],
	"bblucrehulk.glb": [
		{"name": "PORT SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(-0.34, 0.036, 0.0), "part_ext": 0.054, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "STBD SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(0.34, 0.036, 0.0), "part_ext": 0.054, "y_embed": 0.22, "hp": 240.0, "shield_gen": true},
		{"name": "CORE TURRET", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.60, 0.64, 0.70), "pos": Vector3(0.0, 0.11, 0.0), "part_ext": 0.052, "y_embed": 0.16, "hp": 280.0, "shield_gen": false},
	],
	"recusant.glb": [
		{"name": "SENSOR CORE", "part_kind": "geodesic_dome", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.082, -0.18), "part_ext": 0.048, "y_embed": 0.28, "hp": 220.0, "shield_gen": true},
		{"name": "PROW TURBOLASER", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.055, 0.24), "part_ext": 0.048, "y_embed": 0.16, "hp": 210.0, "shield_gen": false},
	],
}

var display_name: String = "Star Destroyer"
var faction: String = "empire"
var hit_radius: float = 110.0
var hp: float = 2800.0
var max_hp: float = 2800.0
var alive: bool = true
var neutral_observer: bool = false
var scripted_cinema: bool = false
var shields_up: bool = true
var hardpoints_left: int = 0
var _vfx: SpaceVFX
var _broadside_cd: float = 0.35
var _subsystems: Array[Node3D] = []
var _enemy_targets: Array[Node3D] = []
var _dying: bool = false
var _death_t: float = 0.0
var _death_boom_cd: float = 0.0
var _extent: float = 400.0
var min_sink_y: float = -99999.0
var _glb_path: String = ""
var _hull_root: Node3D = null
var _model_root: Node3D = null

func setup(p_name: String, glb: String, p_faction: String, extent: float, p_vfx: SpaceVFX, rot_y_deg: float = 0.0, custom_subsystems: Array = []) -> void:
	display_name = p_name
	faction = p_faction
	_vfx = p_vfx
	_extent = extent
	_glb_path = glb
	hit_radius = extent * 0.28
	max_hp = maxf(1800.0, extent * 5.2)
	hp = max_hp

	# Rotate HullRoot (not model) so normalized GLB coordinates match model space 1-to-1.
	_hull_root = Node3D.new()
	_hull_root.name = "HullRoot"
	_hull_root.rotation_degrees.y = rot_y_deg
	add_child(_hull_root)

	_model_root = ShipCatalog.instantiate_glb(glb, extent, 0.0, false)
	_hull_root.add_child(_model_root)

	if _vfx != null:
		_vfx.register_target(self)
	_build_subsystems(custom_subsystems)
	CollisionBaker.attach_mesh_colliders(self, 2, true, 4.0)

func set_colliders_enabled(enabled: bool) -> void:
	CollisionBaker.set_colliders_enabled(self, enabled)

func set_enemy_targets(pool: Array[Node3D]) -> void:
	_enemy_targets = pool

func get_collision_radius() -> float:
	return _extent * 0.24

func get_alive_subsystems() -> Array[Node3D]:
	var out: Array[Node3D] = []
	for s in _subsystems:
		if is_instance_valid(s) and bool(s.get("alive")):
			out.append(s)
	return out

func get_shield_gens_alive() -> int:
	var n := 0
	for s in _subsystems:
		if is_instance_valid(s) and bool(s.get("alive")) and bool(s.get("is_shield_gen")):
			n += 1
	return n

func _calc_aabb_in_ancestor(target: Node3D, ancestor: Node3D) -> AABB:
	var res := AABB()
	var has_any := false
	var stack: Array[Node] = [target]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var ma := mi.mesh.get_aabb()
				var xf := _transform_to_ancestor(mi, ancestor)
				for ci in range(8):
					var pt := xf * ma.get_endpoint(ci)
					if not has_any:
						res = AABB(pt, Vector3.ZERO)
						has_any = true
					else:
						res = res.expand(pt)
		for ch in cur.get_children():
			stack.append(ch)
	return res

func _transform_to_ancestor(node: Node3D, ancestor: Node3D) -> Transform3D:
	var xf := Transform3D.IDENTITY
	var cur: Node = node
	while cur != null and cur != ancestor:
		if cur is Node3D:
			xf = (cur as Node3D).transform * xf
		cur = cur.get_parent()
	return xf

func _tint_part_recursive(node: Node, tint: Color) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		if mi.mesh != null:
			for s in range(mi.mesh.get_surface_count()):
				var mat := mi.get_active_material(s)
				if mat is StandardMaterial3D:
					var dup := mat.duplicate() as StandardMaterial3D
					dup.albedo_color = tint
					dup.metallic = maxf(dup.metallic, 0.36)
					dup.roughness = maxf(dup.roughness, 0.56)
					mi.set_surface_override_material(s, dup)
	for ch in node.get_children():
		_tint_part_recursive(ch, tint)

func _make_part_material(tint: Color) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = tint
	m.metallic = 0.42
	m.roughness = 0.58
	var alb := ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_albedo.jpg")
	var nrm := ShipCatalog._load_pbr_tex("res://assets/textures/imperial_hull_normal.jpg")
	if alb != null:
		m.albedo_texture = alb
	if nrm != null:
		m.normal_enabled = true
		m.normal_texture = nrm
		m.normal_scale = 0.85
	m.uv1_triplanar = true
	m.uv1_scale = Vector3(1.5, 1.5, 1.5)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return m

func _make_geodesic_shield_dome(ext: float, tint: Color) -> Node3D:
	# Faceted ISD-72x geodesic shield dome seated on a compact steel tripod neck.
	var root := Node3D.new()
	var hull_mat := _make_part_material(tint)
	var neck_mat := _make_part_material(tint.darkened(0.28))

	var base := MeshInstance3D.new()
	var bm := CylinderMesh.new()
	bm.top_radius = ext * 0.24
	bm.bottom_radius = ext * 0.34
	bm.height = ext * 0.26
	bm.radial_segments = 10
	base.mesh = bm
	base.position.y = -ext * 0.14
	base.material_override = neck_mat
	root.add_child(base)

	var neck := MeshInstance3D.new()
	var nm := CylinderMesh.new()
	nm.top_radius = ext * 0.18
	nm.bottom_radius = ext * 0.22
	nm.height = ext * 0.24
	nm.radial_segments = 8
	neck.mesh = nm
	neck.position.y = ext * 0.04
	neck.material_override = neck_mat
	root.add_child(neck)

	var dome := MeshInstance3D.new()
	var sm := SphereMesh.new()
	sm.radius = ext * 0.36
	sm.height = ext * 0.68
	sm.radial_segments = 12
	sm.rings = 6
	dome.mesh = sm
	dome.position.y = ext * 0.28
	dome.material_override = hull_mat
	root.add_child(dome)

	var collar := MeshInstance3D.new()
	var cm := CylinderMesh.new()
	cm.top_radius = ext * 0.38
	cm.bottom_radius = ext * 0.38
	cm.height = ext * 0.07
	cm.radial_segments = 12
	collar.mesh = cm
	collar.position.y = ext * 0.28
	collar.material_override = neck_mat
	root.add_child(collar)

	return root

func _make_hull_blister(ext: float, tint: Color) -> Node3D:
	# Sleek low-profile Mon Calamari / Rebel / CIS dorsal shield generator blister.
	var root := Node3D.new()
	var hull_mat := _make_part_material(tint)
	var trim_mat := _make_part_material(tint.darkened(0.24))

	var skirt := MeshInstance3D.new()
	var sk := CylinderMesh.new()
	sk.top_radius = ext * 0.44
	sk.bottom_radius = ext * 0.56
	sk.height = ext * 0.18
	sk.radial_segments = 14
	skirt.mesh = sk
	skirt.scale = Vector3(0.86, 1.0, 1.24)
	skirt.position.y = -ext * 0.06
	skirt.material_override = trim_mat
	root.add_child(skirt)

	var dome := MeshInstance3D.new()
	var dm := SphereMesh.new()
	dm.radius = ext * 0.42
	dm.height = ext * 0.36
	dm.is_hemisphere = true
	dm.radial_segments = 14
	dm.rings = 6
	dome.mesh = dm
	dome.scale = Vector3(0.86, 0.72, 1.24)
	dome.position.y = ext * 0.02
	dome.material_override = hull_mat
	root.add_child(dome)

	var vane := MeshInstance3D.new()
	var vm := BoxMesh.new()
	vm.size = Vector3(ext * 0.14, ext * 0.08, ext * 0.68)
	vane.mesh = vm
	vane.position.y = ext * 0.16
	vane.material_override = trim_mat
	root.add_child(vane)

	return root

func _build_subsystems(custom_list: Array) -> void:
	var defs: Array = custom_list
	if defs.is_empty():
		var key: String = _glb_path.get_file().to_lower()
		if CAPITAL_HARDPOINTS.has(key):
			defs = CAPITAL_HARDPOINTS[key]
		else:
			defs = [
				{"name": "SHIELD GEN", "part_kind": "blister_gen", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.08, -0.22), "part_ext": 0.048, "y_embed": 0.18, "hp": 220.0, "shield_gen": true},
				{"name": "DORSAL TURRET", "part_glb": "res://assets/og/turret_4.glb", "tint": Color(0.58, 0.62, 0.68), "pos": Vector3(0.0, 0.05, 0.12), "part_ext": 0.048, "y_embed": 0.16, "hp": 220.0, "shield_gen": false},
			]

	for d in defs:
		var node := _CapitalSubsystem.new()
		node.parent_cap = self
		node.vfx = _vfx
		node.display_name = str(d.get("name", "SUBSYSTEM"))
		node.faction = faction
		node.hp = float(d.get("hp", 220.0))
		node.max_hp = node.hp
		node.is_shield_gen = bool(d.get("shield_gen", false))
		var bound_real := false
		var part_tint: Color = d.get("tint", Color(0.62, 0.65, 0.70))

		# Mode A: Bind directly to a real split sub-mesh inside the capital ship GLB.
		if d.has("mesh_node") and _model_root != null:
			var mn: String = str(d["mesh_node"])
			var found := _model_root.find_child(mn, true, false) as Node3D
			if found != null:
				var ab := _calc_aabb_in_ancestor(found, _hull_root)
				if ab.size.length_squared() > 0.0001:
					node.position = ab.get_center()
					node.hit_radius = clampf(ab.size.length() * 0.65, 18.0, _extent * 0.13)
					node.wreck_scale = clampf(minf(ab.size.x, ab.size.z) * 0.56, 6.0, _extent * 0.065)
					node.target_meshes.append(found)
					bound_real = true

		# Mode B: Procedural hull-matched geodesic dome or sleek Rebel/CIS dorsal blister.
		if not bound_real and d.has("part_kind"):
			var pk: String = str(d["part_kind"])
			var p_ext_frac: float = float(d.get("part_ext", 0.048))
			var p_ext: float = _extent * p_ext_frac
			var y_embed: float = float(d.get("y_embed", 0.25))
			var norm_p: Vector3 = d.get("pos", Vector3.ZERO)
			var part_node: Node3D = _make_geodesic_shield_dome(p_ext, part_tint) if pk == "geodesic_dome" else _make_hull_blister(p_ext, part_tint)
			node.position = Vector3(norm_p.x, norm_p.y + y_embed * p_ext_frac, norm_p.z) * _extent
			node.hit_radius = clampf(p_ext * 0.90, 16.0, _extent * 0.11)
			node.wreck_scale = clampf(p_ext * 0.58, 5.0, _extent * 0.06)
			node.add_child(part_node)
			node.target_meshes.append(part_node)
			bound_real = true

		# Mode C: Mount a real 3D Star Wars turret hardware GLB flush into the hull surface.
		if not bound_real and d.has("part_glb"):
			var p_glb: String = str(d["part_glb"])
			var p_ext_frac2: float = float(d.get("part_ext", 0.05))
			var p_ext2: float = _extent * p_ext_frac2
			var y_embed2: float = float(d.get("y_embed", 0.18))
			var p_rot: float = float(d.get("rot_y", 0.0))
			var norm_p2: Vector3 = d.get("pos", Vector3.ZERO)
			var part_model := ShipCatalog.instantiate_glb(p_glb, p_ext2, p_rot, false)
			_tint_part_recursive(part_model, part_tint)
			node.position = Vector3(norm_p2.x, norm_p2.y + y_embed2 * p_ext_frac2, norm_p2.z) * _extent
			node.hit_radius = clampf(p_ext2 * 0.85, 16.0, _extent * 0.11)
			node.wreck_scale = clampf(p_ext2 * 0.55, 5.0, _extent * 0.06)
			node.add_child(part_model)
			node.target_meshes.append(part_model)
			bound_real = true

		if not bound_real:
			node.queue_free()
			continue

		_hull_root.add_child(node)
		_subsystems.append(node)
		if _vfx != null:
			_vfx.register_target(node)
	hardpoints_left = _subsystems.size()

func _on_sub_destroyed(sub: Node3D, by_player: bool) -> void:
	hardpoints_left = get_alive_subsystems().size()
	if _vfx != null:
		_vfx.spawn_explosion(sub.global_position, clampf(_extent * 0.011, 2.8, 5.8), Color(0.32, 0.86, 1.0) if bool(sub.get("is_shield_gen")) else Color(1.0, 0.52, 0.14), true)
	if get_shield_gens_alive() == 0:
		shields_up = false
	hp -= max_hp * 0.20
	subsystem_destroyed.emit(display_name, str(sub.get("display_name")), faction, by_player)
	if hp <= 0.0 and alive and not _dying:
		_start_death(by_player)

func apply_hit(dmg: float, from_player: bool) -> void:
	if not alive or _dying:
		return
	var eff_dmg := dmg * (0.45 if shields_up else 1.15)
	hp -= eff_dmg
	if hp <= 0.0:
		_start_death(from_player)

func _start_death(by_player: bool) -> void:
	if _dying:
		return
	_dying = true
	_death_t = 0.0
	_death_boom_cd = 0.1
	hp = 0.0
	capital_destroyed.emit(display_name, faction, by_player)
	if _vfx != null:
		_vfx.spawn_explosion(global_position, 9.0, Color(1.0, 0.56, 0.14), true)

func _process(delta: float) -> void:
	if not alive:
		return
	if _dying:
		if scripted_cinema:
			return
		_death_t += delta
		_death_boom_cd -= delta
		rotation.z += delta * 0.08
		if position.y > min_sink_y:
			position.y = maxf(min_sink_y, position.y - delta * 18.0)
		if _death_boom_cd <= 0.0 and _vfx != null:
			_death_boom_cd = randf_range(0.35, 0.72)
			var off := Vector3(randf_range(-_extent * 0.28, _extent * 0.28), randf_range(-_extent * 0.08, _extent * 0.12), randf_range(-_extent * 0.30, _extent * 0.30))
			_vfx.spawn_explosion(global_position + off, randf_range(4.2, 7.6), Color(1.0, 0.50, 0.12), true)
		if _death_t >= 4.6:
			alive = false
			visible = false
			CollisionBaker.set_colliders_enabled(self, false)
		return

	if _vfx == null:
		return
	if scripted_cinema and (not shields_up or _dying):
		return
	_broadside_cd -= delta
	if _broadside_cd <= 0.0:
		_broadside_cd = randf_range(0.40, 0.85)
		var col := Color(0.24, 1.0, 0.36) if faction == "empire" else Color(1.0, 0.26, 0.18)
		var off := Vector3(randf_range(-_extent * 0.28, _extent * 0.28), randf_range(-_extent * 0.04, _extent * 0.08), randf_range(-_extent * 0.22, _extent * 0.22))
		var orig := global_position + off
		var dir := Vector3(randf_range(-0.6, 0.6), randf_range(-0.18, 0.25), 1.0 if faction == "empire" else -1.0).normalized()
		if not _enemy_targets.is_empty() and randf() < 0.70:
			var picked: Node3D = _enemy_targets[randi() % _enemy_targets.size()]
			if picked != null and is_instance_valid(picked) and bool(picked.get("alive")) and not (neutral_observer and picked.is_in_group("player")):
				if orig.distance_to(picked.global_position) < 2200.0:
					dir = (picked.global_position - orig).normalized()
		_vfx.fire_bolt(orig, dir, 520.0, col, 2.2, 1.85, faction, 10.0, false)


class _CapitalSubsystem extends Node3D:
	var parent_cap: SquadronCapital = null
	var vfx: SpaceVFX = null
	var display_name: String = "SUBSYSTEM"
	var faction: String = "empire"
	var hp: float = 220.0
	var max_hp: float = 220.0
	var hit_radius: float = 26.0
	var wreck_scale: float = 12.0
	var alive: bool = true
	var is_shield_gen: bool = false
	var target_meshes: Array[Node3D] = []
	var _wreck_root: Node3D = null
	var _smoke_nodes: Array[MeshInstance3D] = []
	var _smoke_mats: Array[ShaderMaterial] = []
	var _ember_mats: Array[StandardMaterial3D] = []
	var _wreck_t: float = 0.0

	func apply_hit(dmg: float, from_player: bool) -> void:
		if not alive:
			return
		hp -= dmg
		if hp <= 0.0:
			destroy_part(from_player)

	func destroy_part(from_player: bool) -> void:
		if not alive:
			return
		alive = false
		hp = 0.0
		# Hide the real 3D model part itself while keeping self visible for the smoking hull breach!
		for m in target_meshes:
			if m != null and is_instance_valid(m):
				m.visible = false
				CollisionBaker.set_colliders_enabled(m, false)
		_spawn_wreckage()
		if parent_cap != null and is_instance_valid(parent_cap):
			parent_cap._on_sub_destroyed(self, from_player)

	func _spawn_wreckage() -> void:
		if _wreck_root != null:
			return
		_wreck_root = Node3D.new()
		_wreck_root.name = "DestroyedBreachWreckage"
		add_child(_wreck_root)

		var sc := maxf(4.0, wreck_scale)

		# Tight charred scorched crater seated cleanly inside the destroyed dome/turret socket.
		var char_mat := StandardMaterial3D.new()
		char_mat.albedo_color = Color(0.055, 0.05, 0.05)
		char_mat.metallic = 0.45
		char_mat.roughness = 0.90

		var crater := MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = sc * 0.36
		cm.bottom_radius = sc * 0.48
		cm.height = sc * 0.14
		cm.radial_segments = 12
		crater.mesh = cm
		crater.position.y = -sc * 0.24
		crater.material_override = char_mat
		_wreck_root.add_child(crater)

		# Jagged bent hull armor ribs poking out of the breach socket.
		for ri in range(3):
			var rib := MeshInstance3D.new()
			var bm := BoxMesh.new()
			bm.size = Vector3(sc * 0.14, sc * 0.44, sc * 0.10)
			rib.mesh = bm
			var ang := float(ri) * 2.09 + 0.4
			rib.position = Vector3(cos(ang) * sc * 0.24, -sc * 0.10, sin(ang) * sc * 0.24)
			rib.rotation_degrees = Vector3(randf_range(-28.0, 28.0), rad_to_deg(ang), randf_range(-34.0, 34.0))
			rib.material_override = char_mat
			_wreck_root.add_child(rib)

		# Glowing molten orange hull embers inside the scorched crater.
		for ei in range(2):
			var emb := MeshInstance3D.new()
			var em_m := SphereMesh.new()
			em_m.radius = sc * (0.16 if ei == 0 else 0.11)
			em_m.height = em_m.radius * 1.15
			em_m.radial_segments = 10
			em_m.rings = 6
			var emat := StandardMaterial3D.new()
			emat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			emat.albedo_color = Color(1.0, 0.48, 0.12)
			emat.emission_enabled = true
			emat.emission = Color(1.0, 0.38, 0.06)
			emat.emission_energy_multiplier = 3.6 if ei == 0 else 2.8
			emb.mesh = em_m
			emb.material_override = emat
			emb.position = Vector3((-0.10 if ei == 0 else 0.12) * sc, -sc * 0.14, (0.06 if ei == 0 else -0.10) * sc)
			emb.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			_wreck_root.add_child(emb)
			_ember_mats.append(emat)

		# Billowing dark soot smoke billboards rising above the hull breach.
		if vfx != null:
			vfx._ensure_vfx_textures()
			var soot_sh: Shader = vfx._soot_shader
			var puff_t: Texture2D = vfx._puff_tex
			if soot_sh != null:
				for si in range(2):
					var sn := MeshInstance3D.new()
					sn.mesh = vfx._quad_mesh
					sn.scale = Vector3.ONE * sc * (1.8 if si == 0 else 2.2)
					sn.position = Vector3((si - 0.5) * sc * 0.32, sc * (0.42 + float(si) * 0.55), 0.0)
					var smat := ShaderMaterial.new()
					smat.shader = soot_sh
					if puff_t != null:
						smat.set_shader_parameter("puff_tex", puff_t)
					smat.set_shader_parameter("ember_col", Color(1.0, 0.40, 0.08))
					smat.set_shader_parameter("ember_amt", 0.52 if si == 0 else 0.20)
					smat.set_shader_parameter("opacity", 0.80 if si == 0 else 0.58)
					sn.material_override = smat
					sn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					_wreck_root.add_child(sn)
					_smoke_nodes.append(sn)
					_smoke_mats.append(smat)

	func _process(delta: float) -> void:
		if alive or _wreck_root == null:
			return
		_wreck_t += delta
		for ei in range(_ember_mats.size()):
			var pulse := 2.4 + 1.4 * sin(_wreck_t * (5.2 + float(ei) * 1.9))
			_ember_mats[ei].emission_energy_multiplier = pulse
		var sc := maxf(4.0, wreck_scale)
		for si in range(_smoke_nodes.size()):
			var ph := fmod(_wreck_t * 0.34 + float(si) * 0.5, 1.0)
			_smoke_nodes[si].position.y = lerpf(sc * 0.12, sc * 2.15, ph)
			_smoke_nodes[si].scale = Vector3.ONE * sc * lerpf(1.2, 2.8, ph)
			_smoke_mats[si].set_shader_parameter("opacity", sin(ph * PI) * 0.78)
			_smoke_mats[si].set_shader_parameter("ember_amt", (1.0 - ph) * 0.62)
