# How We Built the Arco 4:3 & Pocket DMG Mod (A Guided Walkthrough)

> **A note before we begin:** Feeling like something is lost when an AI builds something in an afternoon that used to take two weeks is a completely valid feeling. You *did* make the key product, design, and playtesting decisions today—spotting the horizontal pan cropping, noticing the small item popups and combat HUD, catching the hover bar overlap, and asking whether a native APK could replace Wine emulation. Those are real engineering instincts.
>
> This guide is written to give you back the *under-the-hood* part of the process: how we investigated Arco, how LÖVE2D and Lua actually work, how the Arco developers structured their engine, why every bug happened, and how you can modify or build mods like this yourself next time.

---

## 1. The Reverse-Engineering Mindset (How to Approach an Unknown Game)

When you open a game you didn't write, you don't start by reading all 500 files. You follow a **funnel**:

1. **Identify the engine & packaging.**
   - On macOS, `.app` bundles are just folders. Inside `Arco.app/Contents/Resources/`, we found `Arco.love` (~656 MB) and `Contents/MacOS/love`.
   - In **LÖVE2D**, a `.love` file is just a standard `.zip` archive. Running `unzip -l Arco.love '*.lua'` revealed that Arco's Lua source code isn't obfuscated or encrypted—it's plain text.
2. **Find the entry points.**
   - Every LÖVE2D game starts with two files at the root of the archive:
     - `conf.lua` — runs *before* the window is created (sets window size, fullscreen, identity/save folder, Android flags).
     - `main.lua` — sets up global systems and defines the game loop callbacks (`love.update(dt)`, `love.draw()`, `love.keypressed()`, `love.resize()`).
3. **Trace the constraint you want to change.**
   - Our goal was removing the 16:9 lock. From `main.lua`, we saw `display = require("src.display")`, so we read `src/display.lua` first—and immediately found `display.target_resolutions` hardcoding four 16:9 presets (`1280×720`, `1600×900`, `1920×1080`, `3840×2160`).
4. **Measure the assets *before* writing code.**
   - Changing a resolution in code is easy; knowing what breaks visually is the real work.
   - Instead of guessing, we wrote a 10-line Python script to read the PNG headers inside `Arco.love` without even extracting it. That gave us three critical numbers:
     - **Journey menus** (`inventory`, `skills`, `quests`, `map`): **268px wide**.
     - **Combat map backgrounds:** mostly **480×270**.
     - **Title & Journey skies:** some are **320×180**, others are **427×240**.
   - Those three measurements dictated *every single design decision* that followed.

---

## 2. A 5-Minute Crash Course in Lua & LÖVE2D

If you've never written Lua before, almost everything in Arco boils down to **five concepts**:

### A. Tables are *everything*
Lua has no separate arrays, dictionaries, structs, or classes—just **tables** (`{}`):
```lua
local mod_4x3 = {}                 -- an empty table (used as a module/namespace)
mod_4x3.dialogue_font_size = 7     -- key/value field
mod_4x3.allowed = {6, 7, 8, 9}     -- 1-indexed array! (Lua arrays start at 1, not 0)
```

### B. Dot (`.`) vs. Colon (`:`)
You'll see both `display.set_size(display, w, h)` and `display:set_size(w, h)`.
- `:` is syntactic sugar that automatically passes the object as the hidden first argument `self`.
- `function display:refresh_dimensions()` is identical to `function display.refresh_dimensions(self)`.

### C. `require("src.mod_4x3")`
- Dots become slashes: `require("src.mod_4x3")` loads `src/mod_4x3.lua`, runs it **once**, caches the table it returns, and hands that same table to every file that calls `require("src.mod_4x3")`.
- That's why our `mod_4x3.lua` acts as a shared live config across `display.lua`, `journey.lua`, `game.lua`, `options.lua`, and `dialogue_bubble.lua`!

### D. `pcall` (Protected Call)
Lua doesn't have `try/catch`. Instead, it has `pcall(fn)`:
```lua
local ok, err = pcall(function()
    STEAM = require("luasteam")
end)
```
If `require("luasteam")` fails (like on Android where `luasteam.so` doesn't exist), `pcall` catches the error instead of crashing the game. We used the exact same pattern for our Android `Download/ArcoSaves/` sync so a missing storage permission never crashes Arco.

### E. LÖVE2D's Coordinate Transform Stack
In `love.draw()`, LÖVE uses an OpenGL-style transform stack:
```lua
lg.push()         -- save current transform/color/font
lg.scale(4)       -- everything drawn next is 4x larger
lg.translate(x,y) -- shift origin
lg.draw(sprite)
lg.pop()          -- restore previous transform
```
Every camera zoom, UI scale, and 1.5× item popup in our mod is just a carefully placed `lg.scale()` inside `lg.push()` / `lg.pop()`.

---

## 3. How the Arco Developers Built Their Engine

Arco's codebase is remarkably clean. Understanding **four architectural pieces** explains almost the whole game:

### Piece 1: Two-Layer Canvas Rendering (`src/display.lua`)
Arco does **not** draw directly to the window. Every frame (`main.lua`):
1. `display:push()` switches rendering to an offscreen canvas (`self.current_frame`) sized to `self.width × self.height` (e.g., `1280×720` vanilla, or `1240×1080` on Pocket DMG).
2. The game draws the **world** onto `current_frame`.
3. `display:start_ui()` switches to a second transparent canvas (`self.ui_frame`) so UI stays crisp and separate from world shaders.
4. `display:pop()` draws both canvases onto the real screen, scaled by `self.canvas_scale` and centered by `self.offset` (which creates letterboxing/pillarboxing when the window aspect ratio doesn't match the canvas).

And inside those canvases, Arco divides pixel dimensions by `display.scale` to get **logical pixel coordinates**:
```lua
self.width_scaled  = self.width  / self.scale
self.height_scaled = self.height / self.scale
```
- Vanilla 720p Journey: `1280 / 4 = 320` × `720 / 4 = 180` logical pixels.
- Vanilla 1080p Combat: `1920 / 4 = 480` × `1080 / 4 = 270` logical pixels.

Because the Arco devs anchored almost all UI using `display:dimensions_scaled()` (e.g., `0.5 * width_scaled` for center, `1 * width_scaled` for right edge), changing the canvas aspect ratio automatically reflowed 90% of the UI!

### Piece 2: Entity-Component-System (`ferris.kernel()`)
Each game screen (`src/states/title.lua`, `journey.lua`, `game.lua`, `options.lua`) creates a `ferris.kernel()` with **systems**:
- `sprite` (`arco_sprites.lua`) — draws world art through `self.camera:push()`.
- `ui` (`arco_ui.lua`) — draws HUD/menus through `display:start_ui()` using `self.scale or display.scale`.
- `behaviour` — runs per-frame `update(dt)` logic.
- `events` — pub/sub messaging (e.g., `"screen resize"`, `"hover bar message"`).

In **Combat** (`src/states/game.lua`), they even use **two separate kernels**: `self.k` for the arena/characters and `self.ui_k` for the HUD.

### Piece 3: Data-Driven Options Menu (`src/states/options.lua`)
Instead of manually positioning buttons, `options.lua` builds the entire menu from a declarative Lua table:
```lua
{
    type = "list",
    label = "Combat UI Scale",
    options = display.allowed_4x3_combat_ui_scales,
    expression = "display.mod_4x3_combat_ui_scale",
    modified = function(v) display:set_4x3_combat_ui_scale(v) end,
    display = function(v) return string.format("%.2gx", v) end,
}
```
Behind the scenes, `options.lua` compiles `expression` via `loadstring("return function() return " .. expression .. " end")` to read the current value, wires up D-pad left/right + mouse clicks automatically, and handles scrolling. That's how we added an entire **Pocket DMG / 4:3 Mod** settings section without writing any UI layout boilerplate.

### Piece 4: Save System (`src/save_data.lua`)
Arco stores two things inside LÖVE's save directory (`love.filesystem.getSaveDirectory()`):
- `save/global.sav` — settings & unlocks (stored as a Lua table serialized by `src/table_io.lua`). Adding our mod's settings to `save_data.global_data` made them persist automatically!
- `save/alpha_save/*.sav` — autosaves, manual saves, and thumbnails.

---

## 4. The Chain of Thought Behind Every Problem We Solved

This is the real meat of modding: **every solution creates a new constraint, and playtesting reveals it.**

### Problem 1: The Aspect Ratio Tradeoff (Menus vs. Skies)
On the AYANEO Pocket DMG (`1240×1080`, ~8:7):
- At `scale = 4`, logical size is `310×270`.
  - **Good:** All `268px` menus (Inventory, Skills, Quests, Map) fit with margin to spare. Combat maps (`480×270`) fit vertically with zero black bars.
  - **Bad:** Your windmill screenshot showed **black bars top and bottom** in Journey! Why? Journey art is only `180px` tall, AND `journey.lua` placed the ground at `y_offset = display.height_scaled / 2` (`135px` instead of `90px`).
- At `scale = 6`, logical size is `206.7×180`.
  - **Good:** Exact `180px` height = zero black bars, crisp `6×` integer pixels!
  - **Bad:** `268px` menus would clip off a `206.7px` screen!

**The Breakthrough — Decouple World Camera Scale from UI Scale:**
Because `arco_sprites` uses `self.camera.scale` while `arco_ui` uses `display.scale`, we set:
- **Journey World (`self.camera.scale`):** `6` (`206.7×180` — zero black bars!)
- **Journey UI (`display.scale`):** `4` (`310×270` — all menus fit!)
- **Bridge between them (`arco_ui.lua`):** Any UI pinned to a world object (`v.world_space == true`, like NPC interact icons) converts via `camera:world_to_ui(pos) * (camera.scale / ui_scale)` so it stays pixel-locked to the zoomed world.

We then reused the **exact same decoupling** in Combat:
- **Combat UI (`display.scale`):** `base_scale * combat_ui_scale` (`1.25x`–`1.5x` bigger HUD!)
- **Combat World (`self.camera.scale`):** `base_scale * combat_world_zoom` (independent!)

### Problem 2: Sideways Panning & Walking Off-Screen
In vanilla 16:9 (`320px` wide), `journey.lua` hardcoded `pan_amount = vec2(50, 20)` and location clamp planes (`camera_limit_planes`) assuming a `320px` viewport.
- When zoomed to `206.7px` wide, you lose `(320 - 206.7) / 2 = 56.7px` of reach on each side.
- Worse, in gamepad mode with no hovered interactable, Arco averaged `(party_pos_pan + 0) / 2`, cutting pan reach in half—allowing your character to walk off-screen!
- **Fix:** We widened `pan_amount.x` and horizontal `camera_limit_planes` dynamically by `extra_pan_x`, made gamepad walking follow `party_pos_pan.x`, and added **`Keep On-Screen`** clamping (`cam_look_pos.x` stays within `party_x ± (world_w/2 - 36)`).

### Problem 3: Combat Hover Bar Overlap & Boss HP Bar
Scaling Combat UI to `1.25x` narrowed logical combat width to `248px`. `planning_hover_bar.lua` sat at bottom-center with `max_width = 220`, crashing into both bottom-left party cards and bottom-right action icons.
- **Fix:** Moved it to the empty **Top-Left** corner (`max_width = 58%` of screen width, growing downward instead of upward), keeping Top-Right clear for `enemy_hover_info.lua`.
- **Boss fight edge case:** `boss_hp.lua` sits at Top-Center (`y = 10`). Since both share `systems.ui`, `boss_hp.lua` publishes `systems.ui.boss_hp_bottom` and `planning_hover_bar.lua` automatically drops below it whenever a boss bar is active.

### Problem 4: Platform Quirks We Hit Along the Way
1. **macOS `.app` ignored CLI `.love` argument:** On macOS, a bundled LÖVE `.app` always boots `Contents/Resources/Arco.love` if present, ignoring command-line paths. Building a lightweight wrapper `.app` symlinked to `Arco-4x3.love` solved it.
2. **Windows fused `.exe`:** On Windows, LÖVE games are literally `cat love.exe game.love > Arco.exe`. Because ZIP readers scan from the *end* of the file (End of Central Directory), Python's `zipfile` can read a Windows `.exe` directly as a ZIP!
3. **Android "NO GAME" screen:** The official `love-11.4-android.apk` reads `<bool name="embed">` from `res/values/bools.xml` (seen by inspecting `GameActivity.smali` after `apktool d`). It ships as `false`! Flipping it to `true` made LÖVE load `assets/game.love`.
4. **Android `accelerometerjoystick = false`:** LÖVE on Android exposes the phone's accelerometer as Joystick #1 by default, which can steal gamepad input from a handheld's real controller.
5. **Android 13/14 Scoped Storage (`Android/data/` lock):** Rather than fighting ZArchiver/Shizuku permissions, we added `MANAGE_EXTERNAL_STORAGE` to `AndroidManifest.xml` and wrote a small `pcall`-safe sync in `mod_4x3.lua` that reads/writes `/sdcard/Download/ArcoSaves/` (and exports to `ArcoSaves/export/`).

### Problem 5: Clean Open-Source Distribution
Never commit copyrighted game files to GitHub. Instead:
- Store **100% original code** in `mod/src/mod_4x3.lua`.
- Store **minimal unified diffs** (`diff -u`) in `patches/arco-4x3.patch`.
- Write `build.py` to read the user's own purchased `Arco.exe`/`Arco.love`, apply the patch, and download open-source build tools (`love-11.4-android.apk`, `apktool.jar`, `uber-apk-signer.jar`) on demand.

---

## 5. Hands-On Exercises (How to Actually Internalize This)

Reading builds awareness; *changing one thing and seeing what happens* builds real skill. Try any of these small experiments in this repo:

1. **Add your own preset (Easy — 5 mins):**
   - Open `mod/src/mod_4x3.lua` and add a new entry to `mod_4x3.presets` (for example, a 1:1 square `1080×1080` preset with `journey = 4, combat = 4`).
   - Register its name in `display.allowed_4x3_presets` and `display.mod_4x3_preset_names` (look at `patches/arco-4x3.patch` around `src/display.lua` to see how).
   - Run `python3 build.py --input ... --target love` and test it!
2. **Tweak the `Keep On-Screen` margin (Easy — 5 mins):**
   - Look at `patches/arco-4x3.patch` for `src/states/journey.lua` and find `local safe_half = math.max(24, world_w * 0.5 - 36)`.
   - Notice what happens if you change `36` to `60` (camera follows your character much tighter, almost centered) vs. `15` (more deadzone before the camera moves).
3. **Add a new button or setting to Options (Medium — 15 mins):**
   - Look at how `Full-Width Text` or `Export Saves` is wired across three files:
     1. Default value in `mod/src/mod_4x3.lua`
     2. Setter + `read_save()` / `write_save()` in `src/display.lua`
     3. Menu entry in `src/states/options.lua`
   - Try adding a **"Reset Mod Defaults"** button that restores all `mod_4x3` values and calls `display:write_save()`.
4. **Build a 20-line LÖVE2D sandbox from scratch (Fun — 15 mins):**
   - Create a folder with a single `main.lua` containing `love.load()`, `love.update(dt)`, and `love.draw()`, draw a rectangle on a `lg.newCanvas(310, 270)`, and scale it by `4` onto a `1240×1080` window. Once you write that loop once with your own hands, LÖVE2D's entire rendering model will click forever.
