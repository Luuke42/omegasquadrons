extends Node

# Auto-Updater Autoload for Omega Squadrons (v0.16.5).
# Checks GitHub Releases strictly filtered to gs-v* tags so Escape Order 42 releases are ignored.
# Supports Android APK browser handoff, Windows standalone atomic ZIP self-update, and Windows Git-Launcher ff-only pull.
# Strictly 7-bit ASCII.

signal check_finished(info: Dictionary)
signal progress_changed(state: String, pct: float, message: String)

const RELEASES_API: String = "https://api.github.com/repos/Luuke42/order42/releases?per_page=15"
const RELEASES_PAGE: String = "https://github.com/Luuke42/order42/releases"
const FALLBACK_VERSION: String = "0.16.5"
const USER_AGENT: String = "GodotSquadrons-Updater"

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
var status_text: String = "Bereit fuer Update-Pruefung."
var git_behind_count: int = 0

var _check_http: HTTPRequest = null
var _dl_http: HTTPRequest = null
var _dl_target_path: String = ""
var _last_progress_ms: int = 0

func _ready() -> void:
	_check_http = HTTPRequest.new()
	_check_http.name = "UpdateCheckHTTP"
	_check_http.timeout = 12.0
	_check_http.use_threads = true
	_check_http.max_redirects = 8
	add_child(_check_http)
	_check_http.request_completed.connect(_on_check_completed)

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
		var rel_win_url := ""
		var rel_win_mb := 0.0
		var assets_raw = rel.get("assets", [])
		if assets_raw is Array:
			for a_item in assets_raw:
				if not (a_item is Dictionary):
					continue
				var asset: Dictionary = a_item
				var aname := str(asset.get("name", "")).strip_edges()
				var lname := aname.to_lower()
				var durl := str(asset.get("browser_download_url", "")).strip_edges()
				var sz_mb := float(asset.get("size", 0)) / 1048576.0
				if durl.is_empty():
					continue
				if lname.begins_with("godot-squadrons") and lname.ends_with(".apk"):
					# Prefer tagged APK name when available, else first matching APK
					if rel_apk_url.is_empty() or ("gs-v" in lname):
						rel_apk_url = durl
						rel_apk_mb = sz_mb
				elif lname.begins_with("godot-squadrons-windows") and lname.ends_with(".zip"):
					if rel_win_url.is_empty() or ("x64" in lname):
						rel_win_url = durl
						rel_win_mb = sz_mb

		if rel_apk_url.is_empty() and rel_win_url.is_empty():
			continue

		if (not best_found) or is_newer_version(ver_clean, best_ver):
			best_found = true
			best_ver = ver_clean
			best_tag = tag
			best_apk_url = rel_apk_url
			best_apk_mb = rel_apk_mb
			best_win_url = rel_win_url
			best_win_mb = rel_win_mb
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
	var active_sz := apk_size_mb if mode == "android_apk" else win_zip_size_mb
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
	}

func _check_windows_git_behind() -> int:
	var repo_dir := _get_git_repo_dir()
	var fetch_out: Array = []
	var fetch_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "fetch", "origin", "godot-squadrons", "--quiet"]), fetch_out, true)
	if fetch_rc != 0:
		return 0
	var rev_out: Array = []
	var rev_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "rev-list", "HEAD..origin/godot-squadrons", "--count"]), rev_out, true)
	if rev_rc != 0 or rev_out.is_empty():
		return 0
	return maxi(0, _extract_leading_int(str(rev_out[0])))

func check_for_updates(manual: bool = false) -> void:
	if checking or downloading:
		return
	checking = true
	status_text = "Suche nach Omega Squadrons Updates..."
	progress_changed.emit("checking", 0.0, status_text)

	if get_platform_mode() == "windows_git" and manual:
		git_behind_count = _check_windows_git_behind()

	if _check_http == null:
		checking = false
		status_text = "HTTP-Updater nicht initialisiert."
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
			status_text = "Git-Update verfuegbar (%d Commits hinter origin/godot-squadrons)." % git_behind_count
			progress_changed.emit("ready", 0.0, status_text)
		else:
			status_text = "Update-Anfrage fehlgeschlagen (Err %d)." % err
			progress_changed.emit("error", 0.0, status_text)
		check_finished.emit(get_info())

func _on_check_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	checking = false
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
			var remote_newer: bool = bool(best.get("available", false))
			var git_newer: bool = (mode == "windows_git" and git_behind_count > 0)
			update_available = remote_newer or git_newer
			if remote_newer:
				status_text = "Update v%s (%s) verfuegbar!" % [latest_version, latest_tag]
			elif git_newer:
				status_text = "Git-Update verfuegbar (%d neue Commits auf godot-squadrons)." % git_behind_count
			elif not latest_version.is_empty():
				status_text = "Installierte Version v%s ist aktuell (Release: v%s)." % [cur_ver, latest_version]
			else:
				status_text = "Installierte Version v%s ist aktuell." % cur_ver
			progress_changed.emit("ready", 0.0, status_text)
		else:
			update_available = (mode == "windows_git" and git_behind_count > 0)
			status_text = "Unerwartete Antwort vom Release-Server."
			progress_changed.emit("error", 0.0, status_text)
	else:
		if mode == "windows_git" and git_behind_count > 0:
			update_available = true
			status_text = "Git-Update verfuegbar (%d neue Commits auf godot-squadrons)." % git_behind_count
			progress_changed.emit("ready", 0.0, status_text)
		else:
			status_text = "Update-Pruefung fehlgeschlagen (HTTP %d, Code %d)." % [response_code, result]
			progress_changed.emit("error", 0.0, status_text)
	check_finished.emit(get_info())

func install_update() -> bool:
	if downloading:
		return false
	var mode := get_platform_mode()
	if mode == "android_apk":
		var target := apk_url if not apk_url.is_empty() else release_url
		status_text = "Oeffne Android APK Download..."
		progress_changed.emit("installing", 100.0, status_text)
		OS.shell_open(target)
		return true

	if mode == "windows_standalone":
		if win_zip_url.is_empty():
			status_text = "Kein Windows-ZIP im Release - oeffne GitHub Releases..."
			progress_changed.emit("installing", 100.0, status_text)
			OS.shell_open(release_url if not release_url.is_empty() else RELEASES_PAGE)
			return true
		var upd_dir := ProjectSettings.globalize_path("user://updates")
		DirAccess.make_dir_recursive_absolute(upd_dir)
		_dl_target_path = upd_dir.path_join("Godot-Squadrons-Update.zip")
		if FileAccess.file_exists(_dl_target_path):
			DirAccess.remove_absolute(_dl_target_path)
		_dl_http.download_file = _dl_target_path
		var headers := PackedStringArray(["User-Agent: " + USER_AGENT])
		var err := _dl_http.request(win_zip_url, headers)
		if err != OK:
			status_text = "Download-Start fehlgeschlagen (Err %d)." % err
			progress_changed.emit("error", 0.0, status_text)
			return false
		downloading = true
		_last_progress_ms = 0
		status_text = "Lade Windows-Update herunter..."
		progress_changed.emit("downloading", 0.0, status_text)
		return true

	if mode == "windows_git":
		var repo_dir := _get_git_repo_dir()
		var st_out: Array = []
		var st_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "status", "--porcelain"]), st_out, true)
		var dirty_txt := str(st_out[0]).strip_edges() if not st_out.is_empty() else ""
		if st_rc != 0 or not dirty_txt.is_empty():
			status_text = "Lokale Aenderungen gefunden - bitte zuerst sichern oder Release oeffnen"
			progress_changed.emit("error", 0.0, status_text)
			return false
		status_text = "Lade Updates via git pull --ff-only..."
		progress_changed.emit("installing", 40.0, status_text)
		var pull_out: Array = []
		var pull_rc: int = OS.execute("git", PackedStringArray(["-C", repo_dir, "pull", "--ff-only", "origin", "godot-squadrons"]), pull_out, true)
		if pull_rc != 0:
			status_text = "Git-Update fehlgeschlagen - bitte Release oeffnen oder manuell pullen."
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
		status_text = "Update installiert - starte Omega Squadrons neu..."
		progress_changed.emit("installing", 100.0, status_text)
		OS.create_process(exe_path, cli_args, false)
		get_tree().quit()
		return true

	open_releases_page()
	return true

func _on_download_completed(result: int, response_code: int, _headers: PackedStringArray, _body: PackedByteArray) -> void:
	downloading = false
	if result != HTTPRequest.RESULT_SUCCESS or response_code < 200 or response_code >= 300:
		status_text = "Download fehlgeschlagen (HTTP %d, Code %d)." % [response_code, result]
		progress_changed.emit("error", 0.0, status_text)
		return
	var fa := FileAccess.open(_dl_target_path, FileAccess.READ)
	var fsz: int = fa.get_length() if fa != null else 0
	if fa != null:
		fa.close()
	if fsz < 65536:
		status_text = "Heruntergeladene ZIP-Datei unvollstaendig."
		progress_changed.emit("error", 0.0, status_text)
		return

	var upd_dir := ProjectSettings.globalize_path("user://updates")
	var ps1_path := upd_dir.path_join("apply_gs_update.ps1")
	var install_dir := OS.get_executable_path().get_base_dir()
	var exe_name := OS.get_executable_path().get_file()
	if exe_name.is_empty():
		exe_name = "Godot-Squadrons.exe"
	var pid := OS.get_process_id()
	var zip_win := _dl_target_path.replace("/", "\\")
	var dir_win := install_dir.replace("/", "\\")
	var ps1_win := ps1_path.replace("/", "\\")

	var script_lines := PackedStringArray([
		"$ErrorActionPreference = 'Stop'",
		"$targetPid = %d" % pid,
		"$zipPath = '%s'" % zip_win.replace("'", "''"),
		"$installDir = '%s'" % dir_win.replace("'", "''"),
		"$exeName = '%s'" % exe_name.replace("'", "''"),
		"for ($i = 0; $i -lt 60; $i++) {",
		"    if (-not (Get-Process -Id $targetPid -ErrorAction SilentlyContinue)) { break }",
		"    Start-Sleep -Milliseconds 500",
		"}",
		"Expand-Archive -Path $zipPath -DestinationPath $installDir -Force",
		"Remove-Item -Path $zipPath -Force -ErrorAction SilentlyContinue",
		"$launchExe = Join-Path $installDir 'Godot-Squadrons.exe'",
		"if (-not (Test-Path $launchExe)) { $launchExe = Join-Path $installDir $exeName }",
		"if (Test-Path $launchExe) { Start-Process -FilePath $launchExe -WorkingDirectory $installDir }",
	])
	var wf := FileAccess.open(ps1_path, FileAccess.WRITE)
	if wf == null:
		status_text = "Konnte Update-Skript nicht schreiben."
		progress_changed.emit("error", 0.0, status_text)
		return
	wf.store_string("\r\n".join(script_lines) + "\r\n")
	wf.close()

	status_text = "Installiere Update und starte neu..."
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

func open_releases_page() -> void:
	var target := release_url if not release_url.is_empty() else RELEASES_PAGE
	OS.shell_open(target)
