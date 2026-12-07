--[[
	Arco 4:3 & AYANEO Pocket DMG Mod Configuration

	All settings are exposed in Options -> Pocket DMG / 4:3 Mod
	and persisted automatically in global.sav.
]]

local mod_4x3 = {}

mod_4x3.presets = {
	{
		name = "pocket_dmg",
		description = "1240x1080 Pocket DMG OLED 1:1 -> Journey 310x270 (UI 4x), Combat 310x270 (4x)",
		target_resolutions = {
			{
				size = vec2(1240, 1080),
				scale = {
					journey = 4,
					combat = 4,
				},
			},
		},
		canvas_filter = "nearest",
	},
	{
		name = "balanced",
		description = "1440x1080 canvas -> Journey 288x216 (scale 5), Combat 360x270 (scale 4)",
		target_resolutions = {
			{
				size = vec2(2880, 2160),
				scale = {
					journey = 10,
					combat = 8,
				},
			},
			{
				size = vec2(1440, 1080),
				scale = {
					journey = 5,
					combat = 4,
				},
			},
		},
		canvas_filter = "linear",
	},
	{
		name = "native_crisp",
		description = "1024x768 native 1:1 -> Journey 341x256 (scale 3), Combat 341x256 (scale 3)",
		target_resolutions = {
			{
				size = vec2(1024, 768),
				scale = {
					journey = 3,
					combat = 3,
				},
			},
		},
		canvas_filter = "nearest",
	},
	{
		name = "vert_plus",
		description = "1280x960 canvas -> Journey 320x240 (scale 4), Combat 427x320 (scale 3)",
		target_resolutions = {
			{
				size = vec2(2560, 1920),
				scale = {
					journey = 8,
					combat = 6,
				},
			},
			{
				size = vec2(1280, 960),
				scale = {
					journey = 4,
					combat = 3,
				},
			},
		},
		canvas_filter = "linear",
	},
}

-- Default preset: Pocket DMG native 1240x1080 on Android, Balanced 4:3 on desktop
local is_android = love and love.system and love.system.getOS() == "Android"
mod_4x3.current_index = is_android and 1 or 2

-- Tunable UI & Camera settings (all exposed in Options -> Pocket DMG / 4:3 Mod)
mod_4x3.journey_zoom = "auto"           -- "auto", 4, 5, 6
mod_4x3.journey_pan_mode = "keep_onscreen" -- "keep_onscreen", 20, 40, 60
mod_4x3.combat_ui_scale = is_android and 1.25 or 1.0 -- 1.0, 1.15, 1.25, 1.35, 1.5
mod_4x3.combat_world_zoom = 1.0         -- 1.0, 1.15, 1.25
mod_4x3.hover_bar_pos = "top_left"      -- "top_left", "top_center", "bottom"
mod_4x3.item_popup_scale = is_android and 1.5 or 1.25 -- 1.0, 1.25, 1.5, 1.75
mod_4x3.dialogue_full_width = true      -- true / false
mod_4x3.dialogue_font_size = 7          -- 6, 7, 8, 9

local full_width_styles = {
	chat = true,
	narrator = true,
	tutorial = true,
	exp = true,
	tutorial_icon = true,
	guilt = true,
}

-- Compute responsive full-width dialogue bubble width for the current viewport
function mod_4x3.dialogue_width(style_name, style, args, default_width)
	local base_width = style.width or default_width
	if not mod_4x3.dialogue_full_width or style.fixed_size then
		return base_width
	end

	local key = style_name or "chat"
	if not full_width_styles[key] then
		return base_width
	end

	local vw = display.width_scaled
	local shift = style.shift or 0
	local screen_margin = 8

	-- Reserve gutter space for 32px portrait + 4px gap on chat bubbles so portraits never clip
	local portrait_gutter = 0
	if key == "chat" or (args and args.portrait) then
		portrait_gutter = 36
	end

	local full_w = math.floor(vw - 2 * (screen_margin + shift + portrait_gutter))
	return math.max(base_width, full_w)
end

function mod_4x3.get_journey_cam_scale()
	if type(mod_4x3.journey_zoom) == "number" then
		return mod_4x3.journey_zoom
	end
	return math.max(display.scale, display.height / 180)
end

function mod_4x3.current()
	return mod_4x3.presets[mod_4x3.current_index]
end

function mod_4x3.set_preset(name)
	for i, p in ipairs(mod_4x3.presets) do
		if p.name == name then
			mod_4x3.current_index = i
			print("[Arco 4:3 Mod] Active preset -> " .. p.name .. ": " .. p.description)
			return p
		end
	end
	return mod_4x3.current()
end

function mod_4x3.cycle()
	mod_4x3.current_index = (mod_4x3.current_index % #mod_4x3.presets) + 1
	local p = mod_4x3.current()
	print("[Arco 4:3 Mod] Switched preset -> " .. p.name .. ": " .. p.description)
	return p
end

-- Clamp the +10px rightward menu nudge so 268px panels keep a clean right margin at 288px width
function mod_4x3.menu_nudge_x()
	if display and display.width_scaled and display.width_scaled < 300 then
		return 5
	end
	return 10
end

-- Compute uniform scale so a fixed-aspect sprite (e.g. 320x180 title bg) covers the viewport
function mod_4x3.scale_to_cover(tex, extra_pixels)
	extra_pixels = extra_pixels or 0
	local tw, th = tex:getDimensions()
	local vw, vh = display:dimensions_scaled()
	local sx = (vw + extra_pixels) / tw
	local sy = (vh + extra_pixels) / th
	local s = math.max(1, sx, sy)
	return vec2(s, s)
end

-- Android public save sync: /sdcard/Download/ArcoSaves/
-- Lets users freely copy Steam Deck/PC saves via ZArchiver or FTP without Android/data/ restrictions
mod_4x3.android_save_root = "/sdcard/Download/ArcoSaves"

local function _read_ext_file(path)
	local f = io.open(path, "rb")
	if not f then return nil end
	local data = f:read("*a")
	f:close()
	return data
end

local function _write_ext_file(path, data)
	local f = io.open(path, "wb")
	if not f then return false end
	f:write(data)
	f:close()
	return true
end

local function _ext_mtime(path)
	local p = io.popen('stat -c %Y "' .. path .. '" 2>/dev/null')
	if not p then return 0 end
	local out = p:read("*a")
	p:close()
	return tonumber(out) or 0
end

local function _ext_list_dir(dir)
	local p = io.popen('ls -1 "' .. dir .. '" 2>/dev/null')
	if not p then return {} end
	local items = {}
	for line in p:lines() do
		if line ~= "" then
			table.insert(items, line)
		end
	end
	p:close()
	return items
end

local function _ext_file_exists(path)
	local f = io.open(path, "rb")
	if f then
		f:close()
		return true
	end
	return false
end

function mod_4x3.android_sync_in(force)
	if not (love and love.system and love.system.getOS() == "Android") then
		return 0
	end
	local imported = 0
	pcall(function()
		local base = mod_4x3.android_save_root
		-- Support both Download/ArcoSaves/save/alpha_save and Download/ArcoSaves/alpha_save
		local nested = base .. "/save"
		local src = base
		if _ext_file_exists(nested .. "/global.sav") or #_ext_list_dir(nested .. "/alpha_save") > 0 then
			src = nested
		end

		love.filesystem.createDirectory("save")
		love.filesystem.createDirectory("save/alpha_save")

		local function maybe_import(ext_path, love_path)
			if not _ext_file_exists(ext_path) then return end
			local info = love.filesystem.getInfo(love_path, "file")
			local ext_t = _ext_mtime(ext_path)
			if force or (not info) or (ext_t > (info.modtime or 0)) then
				local data = _read_ext_file(ext_path)
				if data then
					love.filesystem.write(love_path, data)
					imported = imported + 1
					print("[Arco 4:3 Mod] Imported save: " .. love_path)
				end
			end
		end

		maybe_import(src .. "/global.sav", "save/global.sav")
		for _, fname in ipairs(_ext_list_dir(src .. "/alpha_save")) do
			maybe_import(src .. "/alpha_save/" .. fname, "save/alpha_save/" .. fname)
		end
	end)
	return imported
end

function mod_4x3.android_sync_out()
	if not (love and love.system and love.system.getOS() == "Android") then
		return 0
	end
	local exported = 0
	pcall(function()
		local base = mod_4x3.android_save_root
		os.execute('mkdir -p "' .. base .. '/alpha_save" 2>/dev/null')

		local function maybe_export(love_path, ext_path)
			local info = love.filesystem.getInfo(love_path, "file")
			if not info then return end
			local ext_exists = _ext_file_exists(ext_path)
			local ext_t = ext_exists and _ext_mtime(ext_path) or 0
			if (not ext_exists) or ((info.modtime or 0) > ext_t) then
				local data = love.filesystem.read(love_path)
				if data and _write_ext_file(ext_path, data) then
					exported = exported + 1
				end
			end
		end

		maybe_export("save/global.sav", base .. "/global.sav")
		for _, fname in ipairs(love.filesystem.getDirectoryItems("save/alpha_save")) do
			maybe_export("save/alpha_save/" .. fname, base .. "/alpha_save/" .. fname)
		end
	end)
	return exported
end

-- Explicitly export a full snapshot of all saves to /sdcard/Download/ArcoSaves/export/
function mod_4x3.android_export_saves()
	local exported = 0
	pcall(function()
		local export_base
		if love and love.system and love.system.getOS() == "Android" then
			export_base = mod_4x3.android_save_root .. "/export"
		else
			export_base = love.filesystem.getSaveDirectory() .. "/export"
		end
		os.execute('mkdir -p "' .. export_base .. '/alpha_save" 2>/dev/null')

		local function copy_out(love_path, ext_path)
			local data = love.filesystem.read(love_path)
			if data and _write_ext_file(ext_path, data) then
				exported = exported + 1
			end
		end

		copy_out("save/global.sav", export_base .. "/global.sav")
		for _, fname in ipairs(love.filesystem.getDirectoryItems("save/alpha_save")) do
			copy_out("save/alpha_save/" .. fname, export_base .. "/alpha_save/" .. fname)
		end
		print("[Arco 4:3 Mod] Exported " .. tostring(exported) .. " files to " .. export_base)
	end)
	return exported
end

return mod_4x3
