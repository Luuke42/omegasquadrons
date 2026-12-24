extends Node

# Cloudflare Workers + EU Durable Objects 6v6 WebSocket Client for Omega Squadrons.
# Strictly supports ONLY the 2 dedicated Cloudflare Starfighter Assault servers:
#   - cw-main  (Clone Wars Assault 6v6: Republic vs. CIS)
#   - gcw-main (Galactic Civil War Assault 6v6: Rebellion vs. Empire)
# Strictly 7-bit ASCII.

signal servers_updated(servers: Array, error_text: String)
signal welcome_received(info: Dictionary)
signal peer_joined(peer: Dictionary)
signal peer_state(peer_id: String, msg: Dictionary)
signal peer_fired(peer_id: String, msg: Dictionary)
signal peer_ship_changed(peer_id: String, ship_id: String)
signal peer_left(peer_id: String)
signal local_hit(dmg: float)
signal map_changed(map_id: String)
signal connect_error(reason: String)
signal disconnected(reason: String)

const CLOUDFLARE_SERVERS: Array[Dictionary] = [
	{
		"id": "cw-main",
		"name": "CLONE WARS ASSAULT (6v6)",
		"era": "clone_wars",
		"allianceLabel": "REPUBLIC",
		"empireLabel": "CIS",
		"default_map": "coruscant",
		"card": "res://assets/maps/coruscant.jpg",
		"maxPlayers": 12,
		"maxPerFaction": 6,
	},
	{
		"id": "gcw-main",
		"name": "GALACTIC CIVIL WAR ASSAULT (6v6)",
		"era": "gcw",
		"allianceLabel": "REBELLION",
		"empireLabel": "EMPIRE",
		"default_map": "scarif",
		"card": "res://assets/maps/endor_executor.jpg",
		"maxPlayers": 12,
		"maxPerFaction": 6,
	},
]

const LEGACY_MAP_ALIASES: Dictionary = {
	"cloud_city": "bespin_sunset",
	"cloud_city_day": "bespin_day",
	"asteroid_cove": "hoth_asteroids",
	"supremacy_battle": "supremacy_dqar",
}

var _http: HTTPRequest
var _ws: WebSocketPeer = null
var _welcomed: bool = false
var _connecting: bool = false
var _pending: Dictionary = {}
var _accum: float = 0.0
var _ping_accum: float = 0.0
var _connect_timeout_t: float = 0.0
var ping_ms: int = 0
var local_id: String = ""
var current_room_id: String = ""
var current_map_id: String = ""
var active_peers: Dictionary = {}
var last_servers: Dictionary = {}
var servers_online: bool = false

func _ready() -> void:
	_http = HTTPRequest.new()
	_http.timeout = 7.0
	_http.request_completed.connect(_on_http_done)
	add_child(_http)
	_seed_default_server_cache()

func _seed_default_server_cache() -> void:
	last_servers.clear()
	for spec in CLOUDFLARE_SERVERS:
		var sid: String = str(spec["id"])
		last_servers[sid] = {
			"id": sid,
			"name": str(spec["name"]),
			"era": str(spec["era"]),
			"allianceLabel": str(spec["allianceLabel"]),
			"empireLabel": str(spec["empireLabel"]),
			"mapId": str(spec["default_map"]),
			"maxPlayers": int(spec["maxPlayers"]),
			"maxPerFaction": int(spec["maxPerFaction"]),
			"players": 0,
			"allianceCount": 0,
			"empireCount": 0,
			"online": false,
		}

static func normalize_map_id(raw_id: String) -> String:
	var key: String = raw_id.strip_edges().to_lower()
	if LEGACY_MAP_ALIASES.has(key):
		return str(LEGACY_MAP_ALIASES[key])
	return key

static func get_server_spec(room_id: String) -> Dictionary:
	for spec in CLOUDFLARE_SERVERS:
		if str(spec["id"]) == room_id:
			return spec
	return CLOUDFLARE_SERVERS[0]

static func is_valid_room_id(room_id: String) -> bool:
	return room_id == "cw-main" or room_id == "gcw-main"

func get_server_info(room_id: String) -> Dictionary:
	if last_servers.has(room_id):
		return last_servers[room_id] as Dictionary
	var sp: Dictionary = get_server_spec(room_id)
	return {
		"id": str(sp["id"]),
		"name": str(sp["name"]),
		"era": str(sp["era"]),
		"allianceLabel": str(sp["allianceLabel"]),
		"empireLabel": str(sp["empireLabel"]),
		"mapId": str(sp["default_map"]),
		"maxPlayers": 12,
		"maxPerFaction": 6,
		"players": 0,
		"allianceCount": 0,
		"empireCount": 0,
		"online": false,
	}

func _get_base_url() -> String:
	var u: String = SquadronState.mp_server_url.strip_edges().trim_suffix("/")
	if u.is_empty() or u == "https://open-squadrons-mp.workers.dev":
		u = SquadronState.DEFAULT_MP_SERVER_URL
	return u

func fetch_servers() -> void:
	if _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
		_http.cancel_request()
	var url := _get_base_url() + "/api/servers"
	var err := _http.request(url)
	if err != OK:
		servers_online = false
		_mark_cached_offline()
		servers_updated.emit(_ordered_server_list(), "Cloudflare Worker unreachable (%s)" % _get_base_url())

func _mark_cached_offline() -> void:
	for sid in last_servers.keys():
		var d: Dictionary = last_servers[sid] as Dictionary
		d["online"] = false

func _ordered_server_list() -> Array:
	var out: Array = []
	for spec in CLOUDFLARE_SERVERS:
		out.append(get_server_info(str(spec["id"])))
	return out

func _on_http_done(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	if result != HTTPRequest.RESULT_SUCCESS or code < 200 or code >= 300:
		servers_online = false
		_mark_cached_offline()
		var detail: String = "HTTP %d" % code if result == HTTPRequest.RESULT_SUCCESS else "Worker offline / not deployed yet"
		servers_updated.emit(_ordered_server_list(), "Cloudflare Worker offline (%s) - deploy cloudflare-multiplayer first" % detail)
		return
	var parsed = JSON.parse_string(body.get_string_from_utf8())
	if parsed is Dictionary and parsed.has("servers") and parsed["servers"] is Array:
		servers_online = true
		for raw_s in (parsed["servers"] as Array):
			if not (raw_s is Dictionary):
				continue
			var sd: Dictionary = raw_s as Dictionary
			var sid: String = str(sd.get("id", ""))
			if not is_valid_room_id(sid):
				continue
			var sp: Dictionary = get_server_spec(sid)
			var norm_map: String = normalize_map_id(str(sd.get("mapId", sp["default_map"])))
			last_servers[sid] = {
				"id": sid,
				"name": str(sd.get("name", sp["name"])),
				"era": str(sd.get("era", sp["era"])),
				"allianceLabel": str(sd.get("allianceLabel", sp["allianceLabel"])),
				"empireLabel": str(sd.get("empireLabel", sp["empireLabel"])),
				"mapId": norm_map if not norm_map.is_empty() else str(sp["default_map"]),
				"maxPlayers": int(sd.get("maxPlayers", 12)),
				"maxPerFaction": int(sd.get("maxPerFaction", 6)),
				"players": int(sd.get("players", sd.get("count", 0))),
				"allianceCount": int(sd.get("allianceCount", 0)),
				"empireCount": int(sd.get("empireCount", 0)),
				"online": true,
			}
		servers_updated.emit(_ordered_server_list(), "")
	else:
		servers_online = false
		_mark_cached_offline()
		servers_updated.emit(_ordered_server_list(), "Invalid Cloudflare server list response")

func is_online() -> bool:
	return _ws != null and _welcomed and _ws.get_ready_state() == WebSocketPeer.STATE_OPEN

func connect_room(room_id: String, faction: String, ship_id: String, callsign: String) -> void:
	disconnect_room()
	if not is_valid_room_id(room_id):
		connect_error.emit("Invalid server room (only cw-main or gcw-main allowed)")
		return
	var base := _get_base_url()
	var ws_base := base.replace("https://", "wss://").replace("http://", "ws://")
	_ws = WebSocketPeer.new()
	if _ws.connect_to_url(ws_base + "/ws/" + room_id) != OK:
		_ws = null
		connect_error.emit("WebSocket open failed (%s)" % ws_base)
		return
	_connecting = true
	_connect_timeout_t = 9.0
	current_room_id = room_id
	var clean_cs: String = callsign.strip_edges().left(18)
	if clean_cs.is_empty():
		clean_cs = "Pilot-42"
	_pending = {"t": "join", "name": clean_cs, "faction": faction, "ship": ship_id}

func disconnect_room() -> void:
	if _ws != null:
		_ws.close()
		_ws = null
	_welcomed = false
	_connecting = false
	_connect_timeout_t = 0.0
	_ping_accum = 0.0
	ping_ms = 0
	local_id = ""
	current_room_id = ""
	current_map_id = ""
	active_peers.clear()

func send_state(pos: Vector3, rot: Vector3, vel: Vector3, hull: float, shield: float, dt: float) -> void:
	if not is_online():
		return
	_accum += dt
	if _accum < 0.10:
		return
	_accum = 0.0
	_ws.send_text(JSON.stringify({
		"t": "s",
		"p": [snappedf(pos.x, 0.1), snappedf(pos.y, 0.1), snappedf(pos.z, 0.1)],
		"r": [snappedf(rot.x, 0.01), snappedf(rot.y, 0.01), snappedf(rot.z, 0.01)],
		"v": [snappedf(vel.x, 0.5), snappedf(vel.y, 0.5), snappedf(vel.z, 0.5)],
		"h": int(hull),
		"sh": int(shield),
	}))

func send_fire(o: Vector3, d: Vector3, kind: String, col: Color) -> void:
	if not is_online():
		return
	_ws.send_text(JSON.stringify({
		"t": "f",
		"o": [snappedf(o.x, 0.2), snappedf(o.y, 0.2), snappedf(o.z, 0.2)],
		"d": [snappedf(d.x, 0.01), snappedf(d.y, 0.01), snappedf(d.z, 0.01)],
		"k": kind,
		"c": [snappedf(col.r, 0.01), snappedf(col.g, 0.01), snappedf(col.b, 0.01)],
	}))

func send_hit(target_id: String, dmg: float, kind: String) -> void:
	if not is_online():
		return
	_ws.send_text(JSON.stringify({"t": "hit", "targetId": target_id, "dmg": int(dmg), "k": kind}))

func send_ship_change(ship_id: String) -> void:
	if not is_online():
		return
	_ws.send_text(JSON.stringify({"t": "ship", "ship": ship_id}))

func send_match_end() -> void:
	if not is_online():
		return
	_ws.send_text(JSON.stringify({"t": "match_end"}))

func _process(delta: float) -> void:
	if _ws == null:
		return
	_ws.poll()
	var st := _ws.get_ready_state()
	if st == WebSocketPeer.STATE_CONNECTING:
		_connect_timeout_t -= delta
		if _connect_timeout_t <= 0.0:
			disconnect_room()
			connect_error.emit("Connection timed out (Cloudflare Worker unreachable)")
		return
	if st == WebSocketPeer.STATE_OPEN:
		if _connecting:
			_connecting = false
			_ws.send_text(JSON.stringify(_pending))
		if _welcomed:
			_ping_accum += delta
			if _ping_accum >= 4.0:
				_ping_accum = 0.0
				_ws.send_text(JSON.stringify({"t": "ping", "ts": Time.get_ticks_msec()}))
		while _ws.get_available_packet_count() > 0:
			var d = JSON.parse_string(_ws.get_packet().get_string_from_utf8())
			if not (d is Dictionary):
				continue
			match str(d.get("t", "")):
				"welcome":
					_welcomed = true
					local_id = str(d.get("id", ""))
					current_room_id = str(d.get("roomId", current_room_id))
					current_map_id = normalize_map_id(str(d.get("mapId", "")))
					d["mapId"] = current_map_id
					active_peers.clear()
					for p in d.get("players", []):
						if p is Dictionary:
							active_peers[str(p.get("id", ""))] = p
					welcome_received.emit(d)
				"joined", "join":
					var p = d.get("player", d)
					if p is Dictionary and str(p.get("id", "")) != local_id and not str(p.get("id", "")).is_empty():
						active_peers[str(p.get("id", ""))] = p
						peer_joined.emit(p)
				"left", "leave":
					var lid := str(d.get("id", ""))
					active_peers.erase(lid)
					peer_left.emit(lid)
				"ship":
					var sp_id := str(d.get("id", ""))
					var new_ship := str(d.get("ship", ""))
					if not sp_id.is_empty() and not new_ship.is_empty():
						if active_peers.has(sp_id) and active_peers[sp_id] is Dictionary:
							(active_peers[sp_id] as Dictionary)["ship"] = new_ship
						peer_ship_changed.emit(sp_id, new_ship)
				"s":
					peer_state.emit(str(d.get("id", "")), d)
				"f":
					peer_fired.emit(str(d.get("id", "")), d)
				"hit":
					local_hit.emit(float(d.get("dmg", 10.0)))
				"map":
					var mid := normalize_map_id(str(d.get("mapId", "")))
					if not mid.is_empty():
						current_map_id = mid
						map_changed.emit(mid)
				"pong":
					ping_ms = maxi(0, Time.get_ticks_msec() - int(d.get("ts", Time.get_ticks_msec())))
				"error":
					connect_error.emit(str(d.get("message", "Server error")))
	elif st == WebSocketPeer.STATE_CLOSED:
		var was_conn := _connecting or not _welcomed
		var close_reason: String = _ws.get_close_reason()
		_ws = null
		_connecting = false
		_welcomed = false
		active_peers.clear()
		if was_conn:
			var msg := close_reason if not close_reason.is_empty() else "Cloudflare Worker unreachable / not deployed yet"
			connect_error.emit(msg)
		else:
			disconnected.emit(close_reason if not close_reason.is_empty() else "Disconnected from Cloudflare server")
