extends Node

# Cloudflare Workers + SQLite Durable Objects 6v6 WebSocket Client (shares backend with Open Squadrons).
# Supports live map rotation packets ("map"), peer_joined/left, hit sync, and ping latency.
# Strictly 7-bit ASCII.

signal servers_updated(servers: Array, error_text: String)
signal welcome_received(info: Dictionary)
signal peer_joined(peer: Dictionary)
signal peer_state(peer_id: String, msg: Dictionary)
signal peer_fired(peer_id: String, msg: Dictionary)
signal peer_left(peer_id: String)
signal local_hit(dmg: float)
signal map_changed(map_id: String)
signal connect_error(reason: String)

var _http: HTTPRequest
var _ws: WebSocketPeer = null
var _welcomed: bool = false
var _connecting: bool = false
var _pending: Dictionary = {}
var _accum: float = 0.0
var _ping_accum: float = 0.0
var ping_ms: int = 0
var local_id: String = ""
var current_room_id: String = ""
var current_map_id: String = ""
var active_peers: Dictionary = {}

func _ready() -> void:
	_http = HTTPRequest.new()
	_http.timeout = 8.0
	_http.request_completed.connect(_on_http_done)
	add_child(_http)

func fetch_servers() -> void:
	if _http.get_http_client_status() != HTTPClient.STATUS_DISCONNECTED:
		_http.cancel_request()
	var url := SquadronState.mp_server_url.strip_edges().trim_suffix("/") + "/api/servers"
	var err := _http.request(url)
	if err != OK:
		servers_updated.emit([], "Server URL invalid / offline (use Bot-Backfill 6v6 Rotating Room)")

func _on_http_done(result: int, code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	if result != HTTPRequest.RESULT_SUCCESS or code < 200 or code >= 300:
		servers_updated.emit([], "Cloudflare Worker offline / unreachable (Bot-Backfill 6v6 Room works immediately!)")
		return
	var parsed = JSON.parse_string(body.get_string_from_utf8())
	if parsed is Dictionary and parsed.has("servers"):
		servers_updated.emit(parsed["servers"], "")
	else:
		servers_updated.emit([], "Invalid server list response")

func is_online() -> bool:
	return _ws != null and _welcomed and _ws.get_ready_state() == WebSocketPeer.STATE_OPEN

func connect_room(room_id: String, faction: String, ship_id: String, callsign: String) -> void:
	disconnect_room()
	var base := SquadronState.mp_server_url.strip_edges().trim_suffix("/")
	var ws_base := base.replace("https://", "wss://").replace("http://", "ws://")
	_ws = WebSocketPeer.new()
	if _ws.connect_to_url(ws_base + "/ws/" + room_id) != OK:
		_ws = null
		connect_error.emit("WebSocket open failed")
		return
	_connecting = true
	current_room_id = room_id
	_pending = {"t": "join", "name": callsign.left(18), "faction": faction, "ship": ship_id}

func disconnect_room() -> void:
	if _ws != null:
		_ws.close()
		_ws = null
	_welcomed = false
	_connecting = false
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

func _process(delta: float) -> void:
	if _ws == null:
		return
	_ws.poll()
	var st := _ws.get_ready_state()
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
					current_map_id = str(d.get("mapId", ""))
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
				"s":
					peer_state.emit(str(d.get("id", "")), d)
				"f":
					peer_fired.emit(str(d.get("id", "")), d)
				"hit":
					local_hit.emit(float(d.get("dmg", 10.0)))
				"map":
					var mid := str(d.get("mapId", ""))
					if not mid.is_empty():
						current_map_id = mid
						map_changed.emit(mid)
				"pong":
					ping_ms = maxi(0, Time.get_ticks_msec() - int(d.get("ts", Time.get_ticks_msec())))
				"error":
					connect_error.emit(str(d.get("message", "Server error")))
	elif st == WebSocketPeer.STATE_CLOSED:
		var was_conn := _connecting or not _welcomed
		_ws = null
		_connecting = false
		_welcomed = false
		if was_conn:
			connect_error.emit("Connection closed (Worker unreachable)")
