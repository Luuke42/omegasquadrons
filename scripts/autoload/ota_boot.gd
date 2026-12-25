extends Node

# In-App Direct OTA Resource Pack Bootloader & Watchdog for Omega Squadrons.
# Registered as the FIRST autoload (before SquadronState) so mounted .pck packs
# override scripts, scenes, and assets on cold start and live hot-reload.
# Strictly 7-bit ASCII.

const OTA_DIR: String = "user://ota"
const STATE_FILE: String = "user://ota/ota_state.cfg"
const LOCAL_OTA_COMPAT: int = 1
const STREAM_CHUNK_BYTES: int = 262144

var base_version: String = "0.25.11"
var base_assets_hash: String = ""
var ota_active: bool = false
var active_version: String = ""
var active_tag: String = ""
var active_tier: String = ""
var active_assets_hash: String = ""
var active_assets_pck: String = ""
var active_code_pck: String = ""
var ota_pending: bool = false
var rolled_back_version: String = ""
var last_boot_note: String = ""
var mounted_packs: PackedStringArray = PackedStringArray()
var _hot_reload_pending: bool = false

func _init() -> void:
	_load_base_manifest()
	if not _is_automated_run():
		boot_mount_if_configured(STATE_FILE, OTA_DIR, false)

static func _extract_leading_int(tok: String) -> int:
	var s := tok.strip_edges()
	var digits := ""
	for i in range(s.length()):
		var ch := s.substr(i, 1)
		if ch >= "0" and ch <= "9":
			digits += ch
		else:
			break
	return int(digits) if not digits.is_empty() else 0

static func _normalize_ver_string(ver_str: String) -> String:
	var s := ver_str.strip_edges()
	if s.to_lower().begins_with("gs-"):
		s = s.substr(3)
	if s.begins_with("v") or s.begins_with("V"):
		s = s.substr(1)
	var dash_idx := s.find("-")
	if dash_idx >= 0:
		s = s.substr(0, dash_idx)
	var plus_idx := s.find("+")
	if plus_idx >= 0:
		s = s.substr(0, plus_idx)
	return s.strip_edges()

static func _parse_semver(ver_str: String) -> Array[int]:
	var clean := _normalize_ver_string(ver_str)
	var parts := clean.split(".")
	var major: int = _extract_leading_int(parts[0]) if parts.size() > 0 else 0
	var minor: int = _extract_leading_int(parts[1]) if parts.size() > 1 else 0
	var patch: int = _extract_leading_int(parts[2]) if parts.size() > 2 else 0
	return [major, minor, patch]

static func _is_newer_version(remote_ver: String, local_ver: String) -> bool:
	var r := _parse_semver(remote_ver)
	var l := _parse_semver(local_ver)
	for i in range(3):
		if r[i] != l[i]:
			return r[i] > l[i]
	return false

static func _sanitize_tag(tag: String) -> String:
	var raw := tag.strip_edges().to_lower()
	var out := ""
	for i in range(raw.length()):
		var ch := raw.substr(i, 1)
		var is_alnum := (ch >= "a" and ch <= "z") or (ch >= "0" and ch <= "9")
		if is_alnum or ch == "." or ch == "_" or ch == "-":
			out += ch
		else:
			out += "_"
	while out.begins_with("."):
		out = out.substr(1)
	return out if not out.is_empty() else "ota"

static func _resolve_disk_path(path: String) -> String:
	var p := path.strip_edges()
	if p.is_empty():
		return ""
	if p.begins_with("user://") or p.begins_with("res://"):
		return ProjectSettings.globalize_path(p)
	return p

static func _disk_file_exists(path: String) -> bool:
	var abs_p := _resolve_disk_path(path)
	if abs_p.is_empty():
		return false
	var f := FileAccess.open(abs_p, FileAccess.READ)
	if f == null:
		return false
	f.close()
	return true

static func _copy_file_streaming(src_abs: String, dst_abs: String) -> bool:
	var rf := FileAccess.open(src_abs, FileAccess.READ)
	if rf == null:
		return false
	var wf := FileAccess.open(dst_abs, FileAccess.WRITE)
	if wf == null:
		rf.close()
		return false
	var remaining: int = rf.get_length()
	while remaining > 0:
		var to_read: int = mini(STREAM_CHUNK_BYTES, remaining)
		var chunk := rf.get_buffer(to_read)
		if chunk.is_empty():
			break
		wf.store_buffer(chunk)
		remaining -= chunk.size()
	wf.flush()
	wf.close()
	rf.close()
	return remaining == 0

static func compute_file_sha256(abs_path: String) -> String:
	var p := _resolve_disk_path(abs_path)
	if p.is_empty():
		return ""
	var f := FileAccess.open(p, FileAccess.READ)
	if f == null:
		return ""
	var ctx := HashingContext.new()
	if ctx.start(HashingContext.HASH_SHA256) != OK:
		f.close()
		return ""
	var remaining: int = f.get_length()
	while remaining > 0:
		var to_read: int = mini(STREAM_CHUNK_BYTES, remaining)
		var chunk := f.get_buffer(to_read)
		if chunk.is_empty():
			break
		ctx.update(chunk)
		remaining -= chunk.size()
	f.close()
	if remaining != 0:
		return ""
	return ctx.finish().hex_encode().to_lower()

func _load_base_manifest() -> void:
	var cfg_ver := str(ProjectSettings.get_setting("application/config/version", "0.17.6")).strip_edges()
	base_version = cfg_ver if not cfg_ver.is_empty() else "0.17.6"
	base_assets_hash = ""
	var parsed: Variant = null
	var f := FileAccess.open("res://ota_manifest.json", FileAccess.READ)
	if f != null:
		var txt := f.get_as_text()
		f.close()
		parsed = JSON.parse_string(txt)
	elif ResourceLoader.exists("res://ota_manifest.json"):
		var res := ResourceLoader.load("res://ota_manifest.json")
		if res is JSON:
			parsed = (res as JSON).data
	if parsed is Dictionary:
		var d: Dictionary = parsed
		var mv := str(d.get("baseVersion", "")).strip_edges()
		if not mv.is_empty():
			base_version = mv
		base_assets_hash = str(d.get("assetsHash", "")).strip_edges()

func _is_automated_run() -> bool:
	if DisplayServer.get_name() == "headless":
		return true
	for a in OS.get_cmdline_args():
		if a == "--headless" or a == "--script" or a == "-s" or a == "--selftest" or a == "--selftest-only":
			return true
	for ua in OS.get_cmdline_user_args():
		if ua == "--selftest-only" or ua == "--selftest" or ua.begins_with("--out="):
			return true
	return false

static func _delete_pck_files_in_dir(ota_dir_path: String, keep_names: Dictionary = {}) -> void:
	var abs_dir := _resolve_disk_path(ota_dir_path)
	if abs_dir.is_empty() or not DirAccess.dir_exists_absolute(abs_dir):
		return
	var da := DirAccess.open(abs_dir)
	if da == null:
		return
	da.list_dir_begin()
	var fname := da.get_next()
	while not fname.is_empty():
		if not da.current_is_dir() and fname.to_lower().ends_with(".pck"):
			if not keep_names.has(fname):
				DirAccess.remove_absolute(abs_dir.path_join(fname))
		fname = da.get_next()
	da.list_dir_end()

static func _clear_ota_section(cfg: ConfigFile) -> void:
	cfg.set_value("ota", "version", "")
	cfg.set_value("ota", "tag", "")
	cfg.set_value("ota", "tier", "")
	cfg.set_value("ota", "assets_hash", "")
	cfg.set_value("ota", "assets_pck", "")
	cfg.set_value("ota", "code_pck", "")
	cfg.set_value("ota", "pending", false)
	cfg.set_value("ota", "boot_attempts", 0)
	cfg.set_value("ota", "prev_version", "")
	cfg.set_value("ota", "prev_tag", "")
	cfg.set_value("ota", "prev_tier", "")
	cfg.set_value("ota", "prev_assets_hash", "")
	cfg.set_value("ota", "prev_assets_pck", "")
	cfg.set_value("ota", "prev_code_pck", "")
	cfg.set_value("ota", "rolled_back_version", "")

func _reset_runtime_vars() -> void:
	ota_active = false
	active_version = ""
	active_tag = ""
	active_tier = ""
	active_assets_hash = ""
	active_assets_pck = ""
	active_code_pck = ""
	ota_pending = false
	rolled_back_version = ""
	last_boot_note = ""
	mounted_packs = PackedStringArray()

func _save_cfg(cfg: ConfigFile, state_path: String) -> int:
	var abs_state := _resolve_disk_path(state_path)
	var parent_dir := abs_state.get_base_dir()
	if not parent_dir.is_empty():
		DirAccess.make_dir_recursive_absolute(parent_dir)
	return cfg.save(state_path)

func boot_mount_if_configured(state_path: String = STATE_FILE, ota_dir_path: String = OTA_DIR, dry_run: bool = false, override_base_version: String = "") -> Dictionary:
	var eff_base_ver: String = override_base_version.strip_edges() if not override_base_version.strip_edges().is_empty() else base_version
	_reset_runtime_vars()

	var cfg := ConfigFile.new()
	if cfg.load(state_path) != OK or not cfg.has_section("ota"):
		return {
			"ok": true,
			"ota_active": false,
			"active_version": "",
			"rolled_back_version": "",
			"mounted": PackedStringArray(),
			"reset_for_new_binary": false,
			"note": "",
		}

	var ver: String = str(cfg.get_value("ota", "version", "")).strip_edges()
	var tag: String = str(cfg.get_value("ota", "tag", "")).strip_edges()
	var tier: String = str(cfg.get_value("ota", "tier", "")).strip_edges()
	var ahash: String = str(cfg.get_value("ota", "assets_hash", "")).strip_edges()
	var apck: String = str(cfg.get_value("ota", "assets_pck", "")).strip_edges()
	var cpck: String = str(cfg.get_value("ota", "code_pck", "")).strip_edges()
	var pending: bool = bool(cfg.get_value("ota", "pending", false))
	var attempts: int = int(cfg.get_value("ota", "boot_attempts", 0))

	var prev_ver: String = str(cfg.get_value("ota", "prev_version", "")).strip_edges()
	var prev_tag: String = str(cfg.get_value("ota", "prev_tag", "")).strip_edges()
	var prev_tier: String = str(cfg.get_value("ota", "prev_tier", "")).strip_edges()
	var prev_ahash: String = str(cfg.get_value("ota", "prev_assets_hash", "")).strip_edges()
	var prev_apck: String = str(cfg.get_value("ota", "prev_assets_pck", "")).strip_edges()
	var prev_cpck: String = str(cfg.get_value("ota", "prev_code_pck", "")).strip_edges()

	# 1. New-APK / New-EXE Auto-Reset when binary is equal to or newer than OTA version.
	if not ver.is_empty() and not _is_newer_version(ver, eff_base_ver):
		_clear_ota_section(cfg)
		_save_cfg(cfg, state_path)
		if not dry_run:
			_delete_pck_files_in_dir(ota_dir_path)
		_reset_runtime_vars()
		last_boot_note = "New app version detected - OTA reset."
		return {
			"ok": true,
			"ota_active": false,
			"active_version": "",
			"rolled_back_version": "",
			"mounted": PackedStringArray(),
			"reset_for_new_binary": true,
			"note": last_boot_note,
		}

	# 2. Watchdog (Wachhund) Rollback if previous pending boot never confirmed.
	if pending and attempts >= 1:
		rolled_back_version = ver
		ver = prev_ver
		tag = prev_tag
		tier = prev_tier
		ahash = prev_ahash
		apck = prev_apck
		cpck = prev_cpck
		pending = false
		attempts = 0
		if not ver.is_empty() and not _is_newer_version(ver, eff_base_ver):
			ver = ""
			tag = ""
			tier = ""
			ahash = ""
			apck = ""
			cpck = ""
		cfg.set_value("ota", "version", ver)
		cfg.set_value("ota", "tag", tag)
		cfg.set_value("ota", "tier", tier)
		cfg.set_value("ota", "assets_hash", ahash)
		cfg.set_value("ota", "assets_pck", apck)
		cfg.set_value("ota", "code_pck", cpck)
		cfg.set_value("ota", "pending", false)
		cfg.set_value("ota", "boot_attempts", 0)
		cfg.set_value("ota", "rolled_back_version", rolled_back_version)
		_save_cfg(cfg, state_path)
		last_boot_note = "Watchdog rollback from v%s completed." % rolled_back_version
	elif pending:
		attempts += 1
		cfg.set_value("ota", "boot_attempts", attempts)
		_save_cfg(cfg, state_path)

	# 3. Validate referenced .pck files exist on disk; fall back to prev_* or built-in cleanly.
	var active_invalid: bool = false
	if not apck.is_empty() and not _disk_file_exists(apck):
		active_invalid = true
	if not cpck.is_empty() and not _disk_file_exists(cpck):
		active_invalid = true
	if not ver.is_empty() and apck.is_empty() and cpck.is_empty():
		active_invalid = true

	if active_invalid:
		var prev_valid: bool = false
		if not prev_ver.is_empty() and _is_newer_version(prev_ver, eff_base_ver):
			var has_prev_pck := (not prev_apck.is_empty()) or (not prev_cpck.is_empty())
			var prev_a_ok := prev_apck.is_empty() or _disk_file_exists(prev_apck)
			var prev_c_ok := prev_cpck.is_empty() or _disk_file_exists(prev_cpck)
			prev_valid = has_prev_pck and prev_a_ok and prev_c_ok
		if prev_valid:
			ver = prev_ver
			tag = prev_tag
			tier = prev_tier
			ahash = prev_ahash
			apck = prev_apck
			cpck = prev_cpck
			pending = false
			attempts = 0
			last_boot_note = "OTA package missing - rolled back to v%s." % ver
		else:
			ver = ""
			tag = ""
			tier = ""
			ahash = ""
			apck = ""
			cpck = ""
			pending = false
			attempts = 0
			last_boot_note = "OTA package missing - reset to built-in app version."
		cfg.set_value("ota", "version", ver)
		cfg.set_value("ota", "tag", tag)
		cfg.set_value("ota", "tier", tier)
		cfg.set_value("ota", "assets_hash", ahash)
		cfg.set_value("ota", "assets_pck", apck)
		cfg.set_value("ota", "code_pck", cpck)
		cfg.set_value("ota", "pending", false)
		cfg.set_value("ota", "boot_attempts", 0)
		_save_cfg(cfg, state_path)

	active_version = ver
	active_tag = tag
	active_tier = tier
	active_assets_hash = ahash
	active_assets_pck = apck
	active_code_pck = cpck
	ota_pending = pending

	# 4. Mount layered packs: assets_pck first, then code_pck on top.
	var packs_to_mount: PackedStringArray = PackedStringArray()
	if not active_assets_pck.is_empty():
		packs_to_mount.append(active_assets_pck)
	if not active_code_pck.is_empty():
		packs_to_mount.append(active_code_pck)

	var mount_ok: bool = true
	if not dry_run:
		for p in packs_to_mount:
			var abs_p := _resolve_disk_path(p)
			if ProjectSettings.load_resource_pack(abs_p, true):
				mounted_packs.append(p)
			else:
				mount_ok = false
				push_error("OtaBoot: failed to load resource pack: %s" % abs_p)
		if not mount_ok:
			last_boot_note = "Failed to mount OTA package."

	ota_active = not active_version.is_empty() and (not mounted_packs.is_empty() or (dry_run and (not active_assets_pck.is_empty() or not active_code_pck.is_empty())))
	return {
		"ok": mount_ok,
		"ota_active": ota_active,
		"active_version": active_version,
		"rolled_back_version": rolled_back_version,
		"mounted": mounted_packs,
		"reset_for_new_binary": false,
		"note": last_boot_note,
	}

func get_effective_assets_hash() -> String:
	if ota_active and not active_assets_hash.is_empty():
		return active_assets_hash
	return base_assets_hash

func stage_and_activate_pck(staging_abs_path: String, new_version: String, new_tag: String, tier: String, new_assets_hash: String, expected_sha256: String, state_path: String = STATE_FILE, ota_dir_path: String = OTA_DIR) -> Dictionary:
	var src_abs := _resolve_disk_path(staging_abs_path)
	if src_abs.is_empty() or not _disk_file_exists(src_abs):
		return {"ok": false, "error": "Staging package not found."}
	var fa := FileAccess.open(src_abs, FileAccess.READ)
	if fa == null:
		return {"ok": false, "error": "Failed to open staging package."}
	var flen: int = fa.get_length()
	fa.close()
	if flen < 1024:
		DirAccess.remove_absolute(src_abs)
		return {"ok": false, "error": "OTA package is too small or corrupted."}

	var actual_sha := compute_file_sha256(src_abs)
	var exp_clean := expected_sha256.strip_edges().to_lower()
	if not exp_clean.is_empty():
		if actual_sha.is_empty() or actual_sha != exp_clean:
			DirAccess.remove_absolute(src_abs)
			return {"ok": false, "error": "SHA-256 checksum mismatch."}

	var ota_abs_dir := _resolve_disk_path(ota_dir_path)
	DirAccess.make_dir_recursive_absolute(ota_abs_dir)

	var safe_tier := _sanitize_tag(tier)
	var safe_tag := _sanitize_tag(new_tag if not new_tag.strip_edges().is_empty() else new_version)
	var final_name := "%s_%s.pck" % [safe_tier, safe_tag]
	var final_path := ota_dir_path.path_join(final_name)
	var final_abs := _resolve_disk_path(final_path)

	if src_abs != final_abs:
		if _disk_file_exists(final_abs):
			DirAccess.remove_absolute(final_abs)
		var mv_err := DirAccess.rename_absolute(src_abs, final_abs)
		if mv_err != OK:
			if not _copy_file_streaming(src_abs, final_abs):
				DirAccess.remove_absolute(final_abs)
				return {"ok": false, "error": "Failed to move OTA package to target directory."}
			DirAccess.remove_absolute(src_abs)

	var cfg := ConfigFile.new()
	var had_state := (cfg.load(state_path) == OK and cfg.has_section("ota"))
	var cur_ver: String = str(cfg.get_value("ota", "version", "")).strip_edges() if had_state else ""
	var cur_tag: String = str(cfg.get_value("ota", "tag", "")).strip_edges() if had_state else ""
	var cur_tier: String = str(cfg.get_value("ota", "tier", "")).strip_edges() if had_state else ""
	var cur_ahash: String = str(cfg.get_value("ota", "assets_hash", "")).strip_edges() if had_state else ""
	var cur_apck: String = str(cfg.get_value("ota", "assets_pck", "")).strip_edges() if had_state else ""
	var cur_cpck: String = str(cfg.get_value("ota", "code_pck", "")).strip_edges() if had_state else ""

	cfg.set_value("ota", "prev_version", cur_ver)
	cfg.set_value("ota", "prev_tag", cur_tag)
	cfg.set_value("ota", "prev_tier", cur_tier)
	cfg.set_value("ota", "prev_assets_hash", cur_ahash)
	cfg.set_value("ota", "prev_assets_pck", cur_apck)
	cfg.set_value("ota", "prev_code_pck", cur_cpck)

	var next_apck: String = ""
	var next_cpck: String = ""
	var next_ahash: String = new_assets_hash.strip_edges()
	if tier == "code_patch":
		next_apck = cur_apck
		next_cpck = final_path
		if next_ahash.is_empty():
			next_ahash = cur_ahash if not cur_ahash.is_empty() else base_assets_hash
	else:
		next_apck = final_path
		next_cpck = ""

	cfg.set_value("ota", "version", new_version.strip_edges())
	cfg.set_value("ota", "tag", new_tag.strip_edges())
	cfg.set_value("ota", "tier", tier.strip_edges())
	cfg.set_value("ota", "assets_hash", next_ahash)
	cfg.set_value("ota", "assets_pck", next_apck)
	cfg.set_value("ota", "code_pck", next_cpck)
	cfg.set_value("ota", "pending", true)
	cfg.set_value("ota", "boot_attempts", 0)
	cfg.set_value("ota", "rolled_back_version", "")

	var save_err := _save_cfg(cfg, state_path)
	if save_err != OK:
		return {"ok": false, "error": "Failed to save OTA state (Err %d)." % save_err}
	ota_pending = true
	return {"ok": true, "path": final_path, "sha256": actual_sha}

func refresh_runtime_caches() -> void:
	# Force-reload cached UI & scene scripts in-place after live OTA .pck mount so new static
	# helpers (e.g. SwUiTheme.draw_hud_icon) and UI updates take effect immediately without restart.
	var hot_scripts: Array[String] = [
		"res://scripts/ui/sw_hud_icons.gd",
		"res://scripts/ui/sw_ui_theme.gd",
		"res://scripts/ui/flight_hud.gd",
		"res://scripts/ui/mobile_touch_controls.gd",
		"res://scripts/ui/star_wars_wipe.gd",
		"res://scripts/boot_loader.gd",
		"res://scenes/main_menu.gd",
		"res://scenes/starfighter_battle.gd",
		"res://scenes/flight_mission.gd",
	]
	for sp in hot_scripts:
		if ResourceLoader.exists(sp):
			ResourceLoader.load(sp, "", ResourceLoader.CACHE_MODE_IGNORE)
	var cat := get_node_or_null("/root/ShipCatalog")
	if cat != null and cat.has_method("clear_scene_cache"):
		cat.call("clear_scene_cache")
	var cfx := get_node_or_null("/root/CinemaFX")
	if cfx != null:
		if cfx.has_method("clear_tex_cache"):
			cfx.call("clear_tex_cache")
		else:
			var tc: Variant = cfx.get("_tex_cache")
			if tc is Dictionary:
				(tc as Dictionary).clear()
	var fa := get_node_or_null("/root/FlightAudio")
	if fa != null:
		var fc: Variant = fa.get("_cache")
		if fc is Dictionary:
			(fc as Dictionary).clear()

func mount_active_packs_live(state_path: String = STATE_FILE, ota_dir_path: String = OTA_DIR) -> Dictionary:
	var res := boot_mount_if_configured(state_path, ota_dir_path, false)
	refresh_runtime_caches()
	var st := get_node_or_null("/root/SquadronState")
	if st != null and ota_active and not active_version.is_empty():
		st.set("app_version", active_version)
	return res

func confirm_ota_boot(state_path: String = STATE_FILE, ota_dir_path: String = OTA_DIR) -> bool:
	var cfg := ConfigFile.new()
	if cfg.load(state_path) != OK or not cfg.has_section("ota"):
		return false
	if not bool(cfg.get_value("ota", "pending", false)):
		return false
	cfg.set_value("ota", "pending", false)
	cfg.set_value("ota", "boot_attempts", 0)
	_save_cfg(cfg, state_path)
	ota_pending = false

	var keep: Dictionary = {}
	for key in ["assets_pck", "code_pck", "prev_assets_pck", "prev_code_pck"]:
		var p := str(cfg.get_value("ota", key, "")).strip_edges()
		if not p.is_empty():
			keep[p.get_file()] = true
	_delete_pck_files_in_dir(ota_dir_path, keep)
	return true

func reset_to_builtin(state_path: String = STATE_FILE, ota_dir_path: String = OTA_DIR) -> bool:
	var abs_state := _resolve_disk_path(state_path)
	if not abs_state.is_empty() and _disk_file_exists(abs_state):
		var rm_err := DirAccess.remove_absolute(abs_state)
		if rm_err != OK:
			var cfg := ConfigFile.new()
			_clear_ota_section(cfg)
			_save_cfg(cfg, state_path)
	_delete_pck_files_in_dir(ota_dir_path)
	_reset_runtime_vars()
	last_boot_note = "Reset to built-in app version."
	return true
