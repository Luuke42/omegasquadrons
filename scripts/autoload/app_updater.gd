extends Node

# Auto-Updater Autoload for Omega Squadrons (v0.25.13).
# Checks GitHub Releases in Luuke42/omegasquadrons (gs-v* tags).
# Supports OmegaSim-style In-App Direct OTA .pck updates (Android + Windows standalone, zero browser/reinstall),
# legacy Windows standalone atomic ZIP self-update, and Windows Git-Launcher ff-only pull on origin/main.
# Strictly 7-bit ASCII.

signal check_finished(info: Dictionary)
signal progress_changed(state: String, pct: float, message: String)

const RELEASES_API: String = "https://api.github.com/repos/Luuke42/omegasquadrons/releases?per_page=15"
const RELEASES_PAGE: String = "https://github.com/Luuke42/omegasquadrons/releases"
const FALLBACK_VERSION: String = "0.25.13"
const USER_AGENT: String = "OmegaSquadrons-Updater"

var checking: bool = false
var downloading: bool = false
var update_available: bool = false
var latest_version: String = ""
var latest_tag: String = ""
var apk_url: String = ""
var apk_size_mb: float = 0.0
var win_zip_url: String = ""
var win_zip_size_mb: float = 0.0
var release_url: String = RELEASES_PAGE
var release_notes: String = ""
var status_text: String = "Ready to check for updates."
var git_behind_count: int = 0

var _check_http: HTTPRequest = null
var _manifest_http: HTTPRequest = null
var _dl_http: HTTPRequest = null
var _dl_target_path: String = ""
var _dl_kind: String = ""
var _last_progress_ms: int = 0

var _pending_best_release: Dictionary = {}
var _ota_expected_sha256: String = ""
var _ota_expected_bytes: int = 0
var _ota_remote_assets_hash: String = ""
var _ota_mode: String = ""
var _ota_tier: String = ""
var _ota_tier_label: String = ""
var _ota_download_url: String = ""
var _ota_size_mb: float = 0.0
var _ota_requires_new_binary: bool = false

func _ready() -> void:
	_check_http = HTTPRequest.new()
	_check_http.name = "UpdateCheckHTTP"
	_check_http.timeout = 12.0
	_check_http.use_threads = true
	_check_http.max_redirects = 8
	add_child(_check_http)
	_check_http.request_completed.connect(_on_check_completed)

	_manifest_http = HTTPRequest.new()
	_manifest_http.name = "UpdateManifestHTTP"
	_manifest_http.timeout = 12.0
	_manifest_http.use_threads = true
	_manifest_http.max_redirects = 8
	add_child(_manifest_http)
	_manifest_http.request_completed.connect(_on_manifest_completed)

	_dl_http = HTTPRequest.new()
	_dl_http.name = "UpdateDownloadHTTP"
	_dl_http.timeout = 300.0
	_dl_http.use_threads = true
	_dl_http.max_redirects = 8
	_dl_http.download_chunk_size = 65536
	add_child(_dl_http)
	_dl_http.request_completed.connect(_on_download_completed)

func _process(_delta: float) -> void:
	if not downloading or _dl_http == null:
		return
	var now_ms: int = Time.get_ticks_msec()
	if now_ms - _last_progress_ms < 120:
		return
	_last_progress_ms = now_ms
	var got: int = _dl_http.get_downloaded_bytes()
	var total: int = _dl_http.get_body_size()
	if _dl_kind == "ota_pck":
		if total <= 0 and _ota_expected_bytes > 0:
			total = _ota_expected_bytes
		elif total <= 0 and _ota_size_mb > 0.01:
			total = int(_ota_size_mb * 1048576.0)
	else:
		if total <= 0 and win_zip_size_mb > 0.01:
			total = int(win_zip_size_mb * 1048576.0)
	var pct: float = 0.0
	if total > 0:
		pct = clampf((float(got) / float(total)) * 100.0, 0.0, 99.0)
		status_text = "Download: %.1f / %.1f MB (%.0f%%)" % [float(got) / 1048576.0, float(total) / 1048576.0, pct]
	else:
		status_text = "Download: %.1f MB..." % [float(got) / 1048576.0]
	progress_changed.emit("downloading", pct, status_text)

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

static func parse_semver(ver_str: String) -> Array[int]:
	var clean := _normalize_ver_string(ver_str)
	var parts := clean.split(".")
	var major: int = _extract_leading_int(parts[0]) if parts.size() > 0 else 0
	var minor: int = _extract_leading_int(parts[1]) if parts.size() > 1 else 0
	var patch: int = _extract_leading_int(parts[2]) if parts.size() > 2 else 0
	return [major, minor, patch]

static func is_newer_version(remote_ver: String, local_ver: String) -> bool:
	var r := parse_semver(remote_ver)
	var l := parse_semver(local_ver)
	for i in range(3):
		if r[i] != l[i]:
			return r[i] > l[i]
	return false

static func select_best_gs_release(releases_arr: Array, current_ver: String) -> Dictionary:
	var best_found: bool = false
	var best_ver: String = ""
	var best_tag: String = ""
	var best_apk_url: String = ""
	var best_apk_mb: float = 0.0
	var best_win_url: String = ""
	var best_win_mb: float = 0.0
	var best_rel_url: String = RELEASES_PAGE
	var best_notes: String = ""
	var best_manifest_url: String = ""
	var best_code_url: String = ""
	var best_code_mb: float = 0.0
	var best_code_bytes: int = 0
	var best_and_ota_url: String = ""
	var best_and_ota_mb: float = 0.0
	var best_and_ota_bytes: int = 0
	var best_win_ota_url: String = ""
	var best_win_ota_mb: float = 0.0
	var best_win_ota_bytes: int = 0
	var best_asset_urls: Dictionary = {}

	for item in releases_arr:
		if not (item is Dictionary):
			continue
		var rel: Dictionary = item
		if bool(rel.get("draft", false)) or bool(rel.get("prerelease", false)):
			continue
		var tag := str(rel.get("tag_name", "")).strip_edges()
		if not tag.to_lower().begins_with("gs-v"):
			continue

		var sv := parse_semver(tag)
		if sv[0] == 0 and sv[1] == 0 and sv[2] == 0:
			continue
		var ver_clean := "%d.%d.%d" % [sv[0], sv[1], sv[2]]

		var rel_apk_url := ""
		var rel_apk_mb := 0.0
		var rel_apk_prio := 0
		var rel_win_url := ""
		var rel_win_mb := 0.0
		var rel_win_prio := 0
		var rel_manifest_url := ""
		var rel_manifest_prio := 0
		var rel_code_url := ""
		var rel_code_mb := 0.0
		var rel_code_bytes := 0
		var rel_code_prio := 0
		var rel_and_ota_url := ""
		var rel_and_ota_mb := 0.0
		var rel_and_ota_bytes := 0
		var rel_and_ota_prio := 0
		var rel_win_ota_url := ""
		var rel_win_ota_mb := 0.0
		var rel_win_ota_bytes := 0
		var rel_win_ota_prio := 0
		var rel_asset_urls: Dictionary = {}

		var assets_raw = rel.get("assets", [])
		if assets_raw is Array:
			for a_item in assets_raw:
				if not (a_item is Dictionary):
					continue
				var asset: Dictionary = a_item
				var aname := str(asset.get("name", "")).strip_edges()
				var lname := aname.to_lower()
				var durl := str(asset.get("browser_download_url", "")).strip_edges()
				var sz_bytes: int = int(asset.get("size", 0))
				var sz_mb := float(sz_bytes) / 1048576.0
				if durl.is_empty():
					continue
				rel_asset_urls[lname] = {
					"url": durl,
					"bytes": sz_bytes,
					"size_mb": sz_mb,
				}
				# Prefer primary omega-squadrons* release assets first, while preserving full
				# backward compatibility with legacy godot-squadrons* release assets.
				if lname == "omega-squadrons-version.json" or lname == "godot-squadrons-version.json":
					var m_prio := 2 if lname.begins_with("omega-squadrons") else 1
					if m_prio > rel_manifest_prio:
						rel_manifest_prio = m_prio
						rel_manifest_url = durl
				elif lname == "omega-squadrons-patch-code.pck" or lname == "godot-squadrons-patch-code.pck":
					var c_prio := 2 if lname.begins_with("omega-squadrons") else 1
					if c_prio > rel_code_prio:
						rel_code_prio = c_prio
						rel_code_url = durl
						rel_code_mb = sz_mb
						rel_code_bytes = sz_bytes
				elif lname == "omega-squadrons-android-ota.pck" or lname == "godot-squadrons-android-ota.pck":
					var a_prio := 2 if lname.begins_with("omega-squadrons") else 1
					if a_prio > rel_and_ota_prio:
						rel_and_ota_prio = a_prio
						rel_and_ota_url = durl
						rel_and_ota_mb = sz_mb
						rel_and_ota_bytes = sz_bytes
				elif lname == "omega-squadrons-windows-ota.pck" or lname == "godot-squadrons-windows-ota.pck":
					var w_prio := 2 if lname.begins_with("omega-squadrons") else 1
					if w_prio > rel_win_ota_prio:
						rel_win_ota_prio = w_prio
						rel_win_ota_url = durl
						rel_win_ota_mb = sz_mb
						rel_win_ota_bytes = sz_bytes
				elif (lname.begins_with("omega-squadrons") or lname.begins_with("godot-squadrons")) and lname.ends_with(".apk"):
					# Prefer omega-squadrons* over legacy godot-squadrons*, and tagged gs-v* within each
					var apk_base := 3 if lname.begins_with("omega-squadrons") else 1
					var apk_prio := apk_base + (1 if ("gs-v" in lname) else 0)
					if apk_prio > rel_apk_prio:
						rel_apk_prio = apk_prio
						rel_apk_url = durl
						rel_apk_mb = sz_mb
				elif (lname.begins_with("omega-squadrons-windows") or lname.begins_with("godot-squadrons-windows")) and lname.ends_with(".zip"):
					# Prefer omega-squadrons-windows* over legacy godot-squadrons-windows*, and x64 within each
					var win_base := 3 if lname.begins_with("omega-squadrons") else 1
					var win_prio := win_base + (1 if ("x64" in lname) else 0)
					if win_prio > rel_win_prio:
						rel_win_prio = win_prio
						rel_win_url = durl
						rel_win_mb = sz_mb

		if rel_apk_url.is_empty() and rel_win_url.is_empty() and rel_code_url.is_empty() and rel_and_ota_url.is_empty() and rel_win_ota_url.is_empty():
			continue

		if (not best_found) or is_newer_version(ver_clean, best_ver):
			best_found = true
			best_ver = ver_clean
			best_tag = tag
			best_apk_url = rel_apk_url
			best_apk_mb = rel_apk_mb
			best_win_url = rel_win_url
			best_win_mb = rel_win_mb
			best_manifest_url = rel_manifest_url
			best_code_url = rel_code_url
			best_code_mb = rel_code_mb
			best_code_bytes = rel_code_bytes
			best_and_ota_url = rel_and_ota_url
			best_and_ota_mb = rel_and_ota_mb
			best_and_ota_bytes = rel_and_ota_bytes
			best_win_ota_url = rel_win_ota_url
			best_win_ota_mb = rel_win_ota_mb
			best_win_ota_bytes = rel_win_ota_bytes
			best_asset_urls = rel_asset_urls
			var hurl := str(rel.get("html_url", "")).strip_edges()
			best_rel_url = hurl if not hurl.is_empty() else (RELEASES_PAGE + "/tag/" + tag)
			best_notes = str(rel.get("body", "")).strip_edges().left(320)

	return {
		"version": best_ver,
		"tag": best_tag,
		"available": is_newer_version(best_ver, current_ver) if best_found else false,
		"apk_url": best_apk_url,
		"apk_size_mb": best_apk_mb,
		"win_zip_url": best_win_url,
		"win_zip_size_mb": best_win_mb,
		"release_url": best_rel_url,
		"notes": best_notes,
		"manifest_url": best_manifest_url,
		"code_patch_url": best_code_url,
		"code_patch_size_mb": best_code_mb,
		"code_patch_bytes": best_code_bytes,
		"android_ota_url": best_and_ota_url,
		"android_ota_size_mb": best_and_ota_mb,
		"android_ota_bytes": best_and_ota_bytes,
		"windows_ota_url": best_win_ota_url,
		"windows_ota_size_mb": best_win_ota_mb,
		"windows_ota_bytes": best_win_ota_bytes,
		"asset_urls": best_asset_urls,
	}

static func _resolve_ota_entry(entry_raw: Variant, release_info: Dictionary, url_key: String, bytes_key: String, mb_key: String) -> Dictionary:
	var entry: Dictionary = entry_raw if entry_raw is Dictionary else {}
	var asset_urls: Dictionary = release_info.get("asset_urls", {}) if release_info.get("asset_urls", {}) is Dictionary else {}
	var resolved_url: String = str(entry.get("url", "")).strip_edges()
	var resolved_bytes: int = int(entry.get("bytes", 0))
	var resolved_mb: float = 0.0
	var fname := str(entry.get("file", "")).strip_edges().to_lower()
	if resolved_url.is_empty() and not fname.is_empty() and asset_urls.has(fname):
		var ainfo: Dictionary = asset_urls[fname]
		resolved_url = str(ainfo.get("url", "")).strip_edges()
		if resolved_bytes <= 0:
			resolved_bytes = int(ainfo.get("bytes", 0))
		resolved_mb = float(ainfo.get("size_mb", 0.0))
	if resolved_url.is_empty():
		resolved_url = str(release_info.get(url_key, "")).strip_edges()
	if resolved_bytes <= 0:
		resolved_bytes = int(release_info.get(bytes_key, 0))
	if resolved_bytes > 0:
		resolved_mb = float(resolved_bytes) / 1048576.0
	elif resolved_mb <= 0.0:
		resolved_mb = float(release_info.get(mb_key, 0.0))
	var sha := str(entry.get("sha256", "")).strip_edges().to_lower()
	return {
		"url": resolved_url,
		"sha256": sha,
		"bytes": resolved_bytes,
		"size_mb": resolved_mb,
	}

static func select_ota_package(manifest: Dictionary, release_info: Dictionary, platform_mode: String, local_assets_hash: String, local_ota_compat: int = 1) -> Dictionary:
	var remote_ota_compat: int = int(manifest.get("otaCompat", 1))
	var remote_assets_hash: String = str(manifest.get("assetsHash", "")).strip_edges()
	var local_hash_clean: String = local_assets_hash.strip_edges()
	var ota_dict: Dictionary = manifest.get("ota", {}) if manifest.get("ota", {}) is Dictionary else {}

	var code_info := _resolve_ota_entry(ota_dict.get("codePatch", {}), release_info, "code_patch_url", "code_patch_bytes", "code_patch_size_mb")
	var and_info := _resolve_ota_entry(ota_dict.get("androidFull", {}), release_info, "android_ota_url", "android_ota_bytes", "android_ota_size_mb")
	var win_info := _resolve_ota_entry(ota_dict.get("windowsFull", {}), release_info, "windows_ota_url", "windows_ota_bytes", "windows_ota_size_mb")

	var rel_url := str(release_info.get("release_url", RELEASES_PAGE)).strip_edges()
	var rel_apk_url := str(release_info.get("apk_url", "")).strip_edges()
	var rel_apk_mb: float = float(release_info.get("apk_size_mb", 0.0))
	var rel_win_zip_url := str(release_info.get("win_zip_url", "")).strip_edges()
	var rel_win_zip_mb: float = float(release_info.get("win_zip_size_mb", 0.0))

	if remote_ota_compat > local_ota_compat:
		var bin_url := rel_apk_url if (platform_mode == "android_apk" and not rel_apk_url.is_empty()) else (rel_win_zip_url if (platform_mode == "windows_standalone" and not rel_win_zip_url.is_empty()) else rel_url)
		var bin_mb := rel_apk_mb if platform_mode == "android_apk" else rel_win_zip_mb
		return {
			"mode": "requires_binary",
			"tier": "",
			"label": "New APK/EXE required",
			"url": bin_url,
			"sha256": "",
			"size_mb": bin_mb,
			"bytes": 0,
			"assets_hash": remote_assets_hash,
		}

	var code_url := str(code_info.get("url", ""))
	if not local_hash_clean.is_empty() and local_hash_clean != "dev-local" and not remote_assets_hash.is_empty() and local_hash_clean == remote_assets_hash and not code_url.is_empty():
		return {
			"mode": "in_app_ota",
			"tier": "code_patch",
			"label": "In-App Quick Patch (Code/Scenes)",
			"url": code_url,
			"sha256": str(code_info.get("sha256", "")),
			"size_mb": float(code_info.get("size_mb", 0.0)),
			"bytes": int(code_info.get("bytes", 0)),
			"assets_hash": remote_assets_hash,
		}

	var and_url := str(and_info.get("url", ""))
	if platform_mode == "android_apk" and not and_url.is_empty():
		return {
			"mode": "in_app_ota",
			"tier": "android_full",
			"label": "In-App Full Package (Android)",
			"url": and_url,
			"sha256": str(and_info.get("sha256", "")),
			"size_mb": float(and_info.get("size_mb", 0.0)),
			"bytes": int(and_info.get("bytes", 0)),
			"assets_hash": remote_assets_hash,
		}

	var win_ota_url := str(win_info.get("url", ""))
	if platform_mode == "windows_standalone" and not win_ota_url.is_empty():
		return {
			"mode": "in_app_ota",
			"tier": "windows_full",
			"label": "In-App Full Package (Windows)",
			"url": win_ota_url,
			"sha256": str(win_info.get("sha256", "")),
			"size_mb": float(win_info.get("size_mb", 0.0)),
			"bytes": int(win_info.get("bytes", 0)),
			"assets_hash": remote_assets_hash,
		}

	if platform_mode == "windows_standalone" and not rel_win_zip_url.is_empty():
		return {
			"mode": "windows_zip_legacy",
			"tier": "zip",
			"label": "Windows ZIP",
			"url": rel_win_zip_url,
			"sha256": "",
			"size_mb": rel_win_zip_mb,
			"bytes": 0,
			"assets_hash": remote_assets_hash,
		}

	return {
		"mode": "manual_release",
		"tier": "",
		"label": "Releases Page",
		"url": rel_url if not rel_url.is_empty() else RELEASES_PAGE,
		"sha256": "",
		"size_mb": rel_apk_mb if platform_mode == "android_apk" else rel_win_zip_mb,
		"bytes": 0,
		"assets_hash": remote_assets_hash,
	}

func _get_git_repo_dir() -> String:
	var res_dir := ProjectSettings.globalize_path("res://")
	if res_dir.ends_with("/") or res_dir.ends_with("\\"):
		res_dir = res_dir.left(res_dir.length() - 1)
	return res_dir

func _has_git_dir_at_res() -> bool:
	if OS.has_feature("standalone"):
		return false
	var res_dir := _get_git_repo_dir()
	if res_dir.is_empty() or res_dir.begins_with("res://"):
		return false
	var git_path := res_dir.path_join(".git")
	return DirAccess.dir_exists_absolute(git_path) or FileAccess.file_exists(git_path)

func get_current_version() -> String:
	var ob := get_node_or_null("/root/OtaBoot")
	if ob != null and bool(ob.get("ota_active")):
		var ov := str(ob.get("active_version")).strip_edges()
		if not ov.is_empty():
			return ov
	var st := get_node_or_null("/root/SquadronState")
	if st != null:
		var v := str(st.get("app_version")).strip_edges()
		if not v.is_empty():
			return v
	return str(ProjectSettings.get_setting("application/config/version", FALLBACK_VERSION))

func get_platform_mode() -> String:
	if OS.has_feature("android"):
		return "android_apk"
	if OS.has_feature("windows"):
		if _has_git_dir_at_res():
			return "windows_git"
		return "windows_standalone"
	return "desktop"

func get_platform_label() -> String:
	match get_platform_mode():
		"android_apk":
			return "Android APK"
		"windows_git":
			return "Windows PC (Git-Launcher)"
		"windows_standalone":
			return "Windows PC (Standalone)"
		_:
			return "Desktop"

func get_info() -> Dictionary:
	var mode := get_platform_mode()
	var ob := get_node_or_null("/root/OtaBoot")
	var ota_act: bool = bool(ob.get("ota_active")) if ob != null else false
	var ota_act_ver: String = str(ob.get("active_version")) if ob != null else ""
	var ota_rb_ver: String = str(ob.get("rolled_back_version")) if ob != null else ""

	var active_sz := _ota_size_mb if (_ota_mode == "in_app_ota" and _ota_size_mb > 0.01) else (apk_size_mb if mode == "android_apk" else win_zip_size_mb)
	if active_sz <= 0.0:
		active_sz = maxf(apk_size_mb, win_zip_size_mb)
	return {
		"installed_version": get_current_version(),
		"platform_mode": mode,
		"platform_label": get_platform_label(),
		"checking": checking,
		"downloading": downloading,
		"update_available": update_available,
		"latest_version": latest_version,
		"latest_tag": latest_tag,
		"apk_url": apk_url,
		"apk_size_mb": apk_size_mb,
		"win_zip_url": win_zip_url,
		"win_zip_size_mb": win_zip_size_mb,
		"asset_size_mb": active_sz,
		"release_url": release_url,
		"release_notes": release_notes,
		"status_text": status_text,
		"git_behind_count": git_behind_count,
		"ota_mode": _ota_mode,
		"ota_tier": _ota_tier,
		"ota_tier_label": _ota_tier_label,
		"ota_active": ota_act,
		"ota_active_version": ota_act_ver,
		"ota_rolled_back_version": ota_rb_ver,
		"ota_requires_new_binary": _ota_requires_new_binary,
		"ota_expected_sha256": _ota_expected_sha256,
	}

func _check_windows_git_behind() -> int:
	var repo_dir := _get_git_repo_dir()
	var fetch_out: Array = []
	var fetch_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "fetch", "origin", "main", "--quiet"]), fetch_out, true)
	if fetch_rc != 0:
		return 0
	var rev_out: Array = []
	var rev_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "rev-list", "HEAD..origin/main", "--count"]), rev_out, true)
	if rev_rc != 0 or rev_out.is_empty():
		return 0
	return maxi(0, _extract_leading_int(str(rev_out[0])))

func check_for_updates(manual: bool = false) -> void:
	if checking or downloading:
		return
	checking = true
	status_text = "Checking for Omega Squadrons updates..."
	progress_changed.emit("checking", 0.0, status_text)

	if get_platform_mode() == "windows_git" and manual:
		git_behind_count = _check_windows_git_behind()

	if _check_http == null:
		checking = false
		status_text = "HTTP updater not initialized."
		progress_changed.emit("error", 0.0, status_text)
		check_finished.emit(get_info())
		return

	var headers := PackedStringArray([
		"User-Agent: " + USER_AGENT,
		"Accept: application/vnd.github+json",
	])
	var err := _check_http.request(RELEASES_API, headers)
	if err != OK:
		checking = false
		if get_platform_mode() == "windows_git" and git_behind_count > 0:
			update_available = true
			status_text = "Git update available (%d commits behind origin/main)." % git_behind_count
			progress_changed.emit("ready", 0.0, status_text)
		else:
			status_text = "Update request failed (Err %d)." % err
			progress_changed.emit("error", 0.0, status_text)
		check_finished.emit(get_info())

func _reset_ota_selection() -> void:
	_ota_mode = ""
	_ota_tier = ""
	_ota_tier_label = ""
	_ota_download_url = ""
	_ota_expected_sha256 = ""
	_ota_expected_bytes = 0
	_ota_remote_assets_hash = ""
	_ota_size_mb = 0.0
	_ota_requires_new_binary = false

func _on_check_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	var cur_ver := get_current_version()
	var mode := get_platform_mode()
	if result == HTTPRequest.RESULT_SUCCESS and response_code == 200:
		var parsed = JSON.parse_string(body.get_string_from_utf8())
		if parsed is Array:
			var best := select_best_gs_release(parsed, cur_ver)
			latest_version = str(best.get("version", ""))
			latest_tag = str(best.get("tag", ""))
			apk_url = str(best.get("apk_url", ""))
			apk_size_mb = float(best.get("apk_size_mb", 0.0))
			win_zip_url = str(best.get("win_zip_url", ""))
			win_zip_size_mb = float(best.get("win_zip_size_mb", 0.0))
			release_url = str(best.get("release_url", RELEASES_PAGE))
			release_notes = str(best.get("notes", ""))
			_pending_best_release = best

			var manifest_url := str(best.get("manifest_url", "")).strip_edges()
			if not manifest_url.is_empty() and _manifest_http != null:
				var m_headers := PackedStringArray([
					"User-Agent: " + USER_AGENT,
					"Accept: application/json",
				])
				var merr := _manifest_http.request(manifest_url, m_headers)
				if merr == OK:
					return
			_finalize_check_with_manifest({})
			return
		else:
			checking = false
			_reset_ota_selection()
			update_available = (mode == "windows_git" and git_behind_count > 0)
			status_text = "Unexpected response from release server."
			progress_changed.emit("error", 0.0, status_text)
			check_finished.emit(get_info())
			return
	else:
		checking = false
		_reset_ota_selection()
		if mode == "windows_git" and git_behind_count > 0:
			update_available = true
			status_text = "Git update available (%d new commits on main)." % git_behind_count
			progress_changed.emit("ready", 0.0, status_text)
		else:
			status_text = "Update check failed (HTTP %d, Code %d)." % [response_code, result]
			progress_changed.emit("error", 0.0, status_text)
		check_finished.emit(get_info())

func _on_manifest_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	var manifest_dict: Dictionary = {}
	if result == HTTPRequest.RESULT_SUCCESS and response_code >= 200 and response_code < 300:
		var parsed = JSON.parse_string(body.get_string_from_utf8())
		if parsed is Dictionary:
			manifest_dict = parsed
	_finalize_check_with_manifest(manifest_dict)

func _finalize_check_with_manifest(manifest: Dictionary) -> void:
	checking = false
	var cur_ver := get_current_version()
	var mode := get_platform_mode()
	var ob := get_node_or_null("/root/OtaBoot")
	var local_hash: String = str(ob.call("get_effective_assets_hash")) if (ob != null and ob.has_method("get_effective_assets_hash")) else ""
	var local_compat: int = int(ob.get("LOCAL_OTA_COMPAT")) if (ob != null and ob.get("LOCAL_OTA_COMPAT") != null) else 1

	var pkg := select_ota_package(manifest, _pending_best_release, mode, local_hash, local_compat)
	_ota_mode = str(pkg.get("mode", ""))
	_ota_tier = str(pkg.get("tier", ""))
	_ota_tier_label = str(pkg.get("label", ""))
	_ota_download_url = str(pkg.get("url", ""))
	_ota_expected_sha256 = str(pkg.get("sha256", ""))
	_ota_expected_bytes = int(pkg.get("bytes", 0))
	_ota_size_mb = float(pkg.get("size_mb", 0.0))
	_ota_remote_assets_hash = str(pkg.get("assets_hash", ""))
	_ota_requires_new_binary = (_ota_mode == "requires_binary")

	var remote_newer: bool = bool(_pending_best_release.get("available", false))
	var git_newer: bool = (mode == "windows_git" and git_behind_count > 0)
	update_available = remote_newer or git_newer

	if remote_newer and _ota_requires_new_binary:
		status_text = "Update v%s requires a new APK/EXE (compatibility level)." % latest_version
	elif remote_newer and _ota_mode == "in_app_ota" and mode != "windows_git":
		status_text = "In-App Update v%s (%s, %.1f MB) available!" % [latest_version, _ota_tier_label, _ota_size_mb]
	elif remote_newer:
		status_text = "Update v%s (%s) available!" % [latest_version, latest_tag]
	elif git_newer:
		status_text = "Git update available (%d new commits on main)." % git_behind_count
	elif not latest_version.is_empty():
		status_text = "Installed version v%s is up to date (Release: v%s)." % [cur_ver, latest_version]
	else:
		status_text = "Installed version v%s is up to date." % cur_ver
	progress_changed.emit("ready", 0.0, status_text)
	check_finished.emit(get_info())

func cancel_update() -> void:
	if _dl_http != null:
		_dl_http.cancel_request()
	if not _dl_target_path.is_empty() and FileAccess.file_exists(_dl_target_path):
		DirAccess.remove_absolute(_dl_target_path)
	downloading = false
	_dl_kind = ""
	status_text = "Update cancelled."
	progress_changed.emit("cancelled", 0.0, status_text)

func _preserve_user_settings_before_update() -> void:
	# Persist all user preferences cleanly into user://settings.cfg (outside install/repo dir)
	# so changed settings never block updates and are always preserved across OTA/ZIP/Git updates.
	var st := get_node_or_null("/root/SquadronState")
	if st != null and st.has_method("save_settings"):
		st.call("save_settings")

func install_update() -> bool:
	if downloading:
		return false
	_preserve_user_settings_before_update()
	var mode := get_platform_mode()

	if mode == "windows_git":
		var repo_dir := _get_git_repo_dir()
		var st_out: Array = []
		var st_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "status", "--porcelain"]), st_out, true)
		var dirty_txt := str(st_out[0]).strip_edges() if not st_out.is_empty() else ""
		if st_rc == 0 and not dirty_txt.is_empty():
			status_text = "Backing up local changes before update..."
			progress_changed.emit("installing", 18.0, status_text)
			var stash_out: Array = []
			OS.execute("git", PackedStringArray(["-C", repo_dir, "stash", "push", "--include-untracked", "-m", "omega-auto-update-backup"]), stash_out, true)
		status_text = "Downloading updates from Luuke42/omegasquadrons..."
		progress_changed.emit("installing", 45.0, status_text)
		var fetch_out: Array = []
		OS.execute("git", PackedStringArray(["-C", repo_dir, "fetch", "origin", "main", "--quiet"]), fetch_out, true)
		var pull_out: Array = []
		var pull_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "pull", "--ff-only", "origin", "main"]), pull_out, true)
		if pull_rc != 0:
			var rst_out: Array = []
			pull_rc = OS.execute("git", PackedStringArray(["-C", repo_dir, "reset", "--hard", "origin/main"]), rst_out, true)
		if pull_rc != 0:
			status_text = "Git update failed - please check network or open Releases."
			progress_changed.emit("error", 0.0, status_text)
			return false
		var exe_path := OS.get_executable_path()
		var cli_args := PackedStringArray()
		for a in OS.get_cmdline_args():
			cli_args.append(a)
		var user_args := OS.get_cmdline_user_args()
		if not user_args.is_empty():
			cli_args.append("--")
			for ua in user_args:
				cli_args.append(ua)
		status_text = "Update installed (settings preserved) - restarting Omega Squadrons..."
		progress_changed.emit("installing", 100.0, status_text)
		OS.create_process(exe_path, cli_args, false)
		get_tree().quit()
		return true

	if _ota_mode == "requires_binary":
		status_text = "Engine update requires a new APK/EXE (compatibility level)."
		progress_changed.emit("error", 0.0, status_text)
		return false

	if _ota_mode == "in_app_ota" and (mode == "android_apk" or mode == "windows_standalone"):
		if _ota_download_url.is_empty() or _dl_http == null:
			status_text = "OTA download URL missing."
			progress_changed.emit("error", 0.0, status_text)
			return false
		var ota_dir := ProjectSettings.globalize_path("user://ota")
		DirAccess.make_dir_recursive_absolute(ota_dir)
		_dl_target_path = ota_dir.path_join("staging.pck")
		if FileAccess.file_exists(_dl_target_path):
			DirAccess.remove_absolute(_dl_target_path)
		_dl_http.download_file = _dl_target_path
		var ota_headers := PackedStringArray(["User-Agent: " + USER_AGENT])
		var ota_err := _dl_http.request(_ota_download_url, ota_headers)
		if ota_err != OK:
			status_text = "Failed to start OTA download (Err %d)." % ota_err
			progress_changed.emit("error", 0.0, status_text)
			return false
		downloading = true
		_dl_kind = "ota_pck"
		_last_progress_ms = 0
		status_text = "Downloading %s..." % (_ota_tier_label if not _ota_tier_label.is_empty() else "In-App Update")
		progress_changed.emit("downloading", 0.0, status_text)
		return true

	if mode == "windows_standalone" and _ota_mode == "windows_zip_legacy":
		if win_zip_url.is_empty() or _dl_http == null:
			status_text = "No Windows ZIP in release - please open RELEASES."
			progress_changed.emit("error", 0.0, status_text)
			return false
		var upd_dir := ProjectSettings.globalize_path("user://updates")
		DirAccess.make_dir_recursive_absolute(upd_dir)
		_dl_target_path = upd_dir.path_join("Omega-Squadrons-Update.zip")
		if FileAccess.file_exists(_dl_target_path):
			DirAccess.remove_absolute(_dl_target_path)
		_dl_http.download_file = _dl_target_path
		var headers := PackedStringArray(["User-Agent: " + USER_AGENT])
		var err := _dl_http.request(win_zip_url, headers)
		if err != OK:
			status_text = "Failed to start download (Err %d)." % err
			progress_changed.emit("error", 0.0, status_text)
			return false
		downloading = true
		_dl_kind = "win_zip"
		_last_progress_ms = 0
		status_text = "Downloading Windows update..."
		progress_changed.emit("downloading", 0.0, status_text)
		return true

	if mode == "android_apk":
		status_text = "This older release has no in-app package yet - please update once via RELEASES."
		progress_changed.emit("error", 0.0, status_text)
		return false

	open_releases_page()
	return true

func _on_download_completed(result: int, response_code: int, _headers: PackedStringArray, _body: PackedByteArray) -> void:
	downloading = false
	var kind := _dl_kind
	_dl_kind = ""
	if result != HTTPRequest.RESULT_SUCCESS or response_code < 200 or response_code >= 300:
		if kind == "ota_pck" and not _dl_target_path.is_empty() and FileAccess.file_exists(_dl_target_path):
			DirAccess.remove_absolute(_dl_target_path)
		status_text = "Download failed (HTTP %d, Code %d)." % [response_code, result]
		progress_changed.emit("error", 0.0, status_text)
		return

	if kind == "ota_pck":
		status_text = "Verifying SHA-256 integrity..."
		progress_changed.emit("verifying", 99.0, status_text)
		var ob := get_node_or_null("/root/OtaBoot")
		if ob == null or not ob.has_method("stage_and_activate_pck"):
			status_text = "OtaBoot autoload unavailable."
			progress_changed.emit("error", 0.0, status_text)
			return
		var stage_res: Dictionary = ob.call(
			"stage_and_activate_pck",
			_dl_target_path,
			latest_version,
			latest_tag,
			_ota_tier,
			_ota_remote_assets_hash,
			_ota_expected_sha256
		)
		if not bool(stage_res.get("ok", false)):
			status_text = str(stage_res.get("error", "OTA verification failed."))
			progress_changed.emit("error", 0.0, status_text)
			return
		var mount_res: Dictionary = ob.call("mount_active_packs_live")
		if not bool(mount_res.get("ok", false)):
			status_text = str(mount_res.get("note", "Failed to activate OTA package."))
			progress_changed.emit("error", 0.0, status_text)
			return
		ob.set("_hot_reload_pending", true)
		_preserve_user_settings_before_update()
		update_available = false
		status_text = "Update v%s installed (settings preserved) - reloading..." % latest_version
		progress_changed.emit("installing", 100.0, status_text)
		get_tree().change_scene_to_file("res://scenes/boot_loader.tscn")
		return

	var fa := FileAccess.open(_dl_target_path, FileAccess.READ)
	var fsz: int = fa.get_length() if fa != null else 0
	if fa != null:
		fa.close()
	if fsz < 65536:
		status_text = "Downloaded ZIP file is incomplete."
		progress_changed.emit("error", 0.0, status_text)
		return

	_preserve_user_settings_before_update()
	var upd_dir := ProjectSettings.globalize_path("user://updates")
	var ps1_path := upd_dir.path_join("apply_omega_update.ps1")
	var install_dir := OS.get_executable_path().get_base_dir()
	var exe_name := OS.get_executable_path().get_file()
	if exe_name.is_empty():
		exe_name = "Omega-Squadrons.exe"
	var pid := OS.get_process_id()
	var ps1_win := ps1_path.replace("/", "\\")

	var script_text := build_windows_zip_update_script(pid, _dl_target_path, install_dir, exe_name)
	var wf := FileAccess.open(ps1_path, FileAccess.WRITE)
	if wf == null:
		status_text = "Failed to write update script."
		progress_changed.emit("error", 0.0, status_text)
		return
	wf.store_string(script_text)
	wf.close()

	status_text = "Installing update and restarting..."
	progress_changed.emit("installing", 100.0, status_text)
	OS.create_process("powershell.exe", PackedStringArray([
		"-NoProfile",
		"-ExecutionPolicy",
		"Bypass",
		"-WindowStyle",
		"Hidden",
		"-File",
		ps1_win,
	]), false)
	get_tree().quit()

static func build_windows_zip_update_script(pid: int, zip_path: String, install_dir: String, running_exe_name: String) -> String:
	var exe_clean := running_exe_name.strip_edges()
	if exe_clean.is_empty():
		exe_clean = "Omega-Squadrons.exe"
	var zip_win := zip_path.replace("/", "\\")
	var dir_win := install_dir.replace("/", "\\")
	var script_lines := PackedStringArray([
		"$ErrorActionPreference = 'Stop'",
		"$targetPid = %d" % pid,
		"$zipPath = '%s'" % zip_win.replace("'", "''"),
		"$installDir = '%s'" % dir_win.replace("'", "''"),
		"$exeName = '%s'" % exe_clean.replace("'", "''"),
		"for ($i = 0; $i -lt 60; $i++) {",
		"    if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) { break }",
		"    Start-Sleep -Milliseconds 500",
		"}",
		"Expand-Archive -Path $zipPath -DestinationPath $installDir -Force",
		"Remove-Item -Path $zipPath -Force -ErrorAction SilentlyContinue",
		"$omegaExe = Join-Path $installDir 'Omega-Squadrons.exe'",
		"$omegaPck = Join-Path $installDir 'Omega-Squadrons.pck'",
		"$legacyExe = Join-Path $installDir 'Godot-Squadrons.exe'",
		"$legacyPck = Join-Path $installDir 'Godot-Squadrons.pck'",
		"$currentExe = Join-Path $installDir $exeName",
		"if ((Test-Path $omegaExe) -and (Test-Path $omegaPck)) {",
		"    if (((Get-Item $omegaExe).Length -gt 65536) -and ((Get-Item $omegaPck).Length -gt 65536)) {",
		"        try {",
		"            $wsh = New-Object -ComObject WScript.Shell",
		"            $lnkDirs = @(",
		"                [Environment]::GetFolderPath('Desktop'),",
		"                [Environment]::GetFolderPath('Programs'),",
		"                (Join-Path $env:APPDATA 'Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar')",
		"            )",
		"            foreach ($ld in $lnkDirs) {",
		"                if ($ld -and (Test-Path $ld)) {",
		"                    Get-ChildItem -Path $ld -Filter '*.lnk' -Recurse -ErrorAction SilentlyContinue | ForEach-Object {",
		"                        try {",
		"                            $sc = $wsh.CreateShortcut($_.FullName)",
		"                            if ($sc.TargetPath -and ($sc.TargetPath.ToLowerInvariant() -eq $legacyExe.ToLowerInvariant())) {",
		"                                $sc.TargetPath = $omegaExe",
		"                                if (-not $sc.WorkingDirectory) { $sc.WorkingDirectory = $installDir }",
		"                                $sc.Save()",
		"                            }",
		"                        } catch {}",
		"                    }",
		"                }",
		"            }",
		"        } catch {}",
		"        if (Test-Path $legacyExe) { Remove-Item -Path $legacyExe -Force -ErrorAction SilentlyContinue }",
		"        if (Test-Path $legacyPck) { Remove-Item -Path $legacyPck -Force -ErrorAction SilentlyContinue }",
		"    }",
		"}",
		"$launchExe = $omegaExe",
		"if (-not (Test-Path $launchExe)) { $launchExe = $currentExe }",
		"if (-not (Test-Path $launchExe)) { $launchExe = $legacyExe }",
		"if (Test-Path $launchExe) { Start-Process -FilePath $launchExe -WorkingDirectory $installDir }",
	])
	return "\r\n".join(script_lines) + "\r\n"

func confirm_ota_boot() -> bool:
	var ob := get_node_or_null("/root/OtaBoot")
	if ob != null and ob.has_method("confirm_ota_boot"):
		return bool(ob.call("confirm_ota_boot"))
	return false

func reset_to_builtin_and_reload() -> bool:
	var ob := get_node_or_null("/root/OtaBoot")
	if ob == null or not ob.has_method("reset_to_builtin"):
		return false
	ob.call("reset_to_builtin")
	var st := get_node_or_null("/root/SquadronState")
	if st != null:
		var bv := str(ob.get("base_version")).strip_edges()
		if not bv.is_empty():
			st.set("app_version", bv)
	status_text = "Reset to built-in app version - please restart the app."
	progress_changed.emit("ready", 0.0, status_text)
	check_finished.emit(get_info())
	get_tree().change_scene_to_file("res://scenes/boot_loader.tscn")
	return true

func open_releases_page() -> void:
	var target := release_url if not release_url.is_empty() else RELEASES_PAGE
	OS.shell_open(target)
