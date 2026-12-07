# AGENTS.md

Instructions for AI coding agents working on **arco-4x3-mod** — a 4:3, squarish/handheld (AYANEO Pocket DMG `1240×1080`), and native Android APK mod/patcher for **Arco** (LÖVE 11.4).

---

## 1. Critical Rules

- **Never commit copyrighted game files.** Do **not** add vanilla Arco `.lua` files, assets, `.love`, `.exe`, `.apk`, or `.sav` files to Git.
- **Keep vanilla changes as unified diffs.** All edits to Arco's original Lua files live exclusively in `patches/arco-4x3.patch`. New standalone mod code goes in `mod/src/` (currently `mod/src/mod_4x3.lua`).
- **Keep `build.py` zero-dependency & cross-platform.** Only use the Python 3.10+ standard library (plus `java` for APK packaging). Do not rely on macOS-only tools (`sips`, `codesign`), `git`, or GNU `patch`.
- **Keep Android save sync crash-proof.** Wrap all `io.open`, `io.popen`, and `os.execute` calls in `pcall(...)` so denied storage permissions never crash the game.

---

## 2. Repository Structure

- `build.py` — Cross-platform builder: reads user's purchased `Arco.love`, `Arco.app`, or fused Windows `Arco.exe`, applies `patches/arco-4x3.patch` in pure Python, injects `mod/`, and outputs `dist/Arco-4x3.{love,exe,apk}`.
- `mod/src/mod_4x3.lua` — Central mod configuration, resolution presets, dialogue width/font helpers, Journey zoom/pan helpers, and Android `/sdcard/Download/ArcoSaves/` sync + export.
- `patches/arco-4x3.patch` — Unified diff (`a/<path>` → `b/<path>`) targeting 17 vanilla Arco Lua files.
- `Learn.md` — Detailed walkthrough of Arco's architecture, LÖVE2D internals, and the design rationale behind every patch.

---

## 3. Build & Verification Commands

```bash
# Build patched .love (fast — ~3s on macOS/Linux with `zip`, ~15s pure-Python streaming)
python3 build.py --input "/path/to/Arco.love" --target love

# Build fused Windows .exe (accepts Arco.exe, Arco.love, or Arco.app)
python3 build.py --input "/path/to/Arco.exe" --target exe

# Build signed ARM64 Android APK (auto-downloads love-11.4-android.apk, apktool.jar, uber-apk-signer.jar into apk_tools/)
python3 build.py --input "/path/to/Arco.app" --target apk
```

When verifying edits:
1. Run `python3 build.py --input <user_arco> --target love` and confirm zero hunk-application errors.
2. On macOS, note that running `Arco.app/Contents/MacOS/love path/to/Arco-4x3.love` **ignores the CLI `.love` argument** because macOS LÖVE auto-boots `Contents/Resources/Arco.love`. To test on macOS, either use standalone `love` or copy `Arco.app` without `Arco.love` and symlink `Contents/Resources/Arco.love` to `dist/Arco-4x3.love`.

---

## 4. Arco Architecture & Asset Constraints (Read Before Editing)

### Two-Scale Rendering Model
Arco renders to two offscreen canvases (`display.current_frame` and `display.ui_frame`) sized to `display.width × display.height`:
- **UI scale** = `display.scale` (`display.width_scaled = display.width / display.scale`). Almost all HUD/menus position via `display:dimensions_scaled()`.
- **World camera scale** = `self.camera.scale` (independent of `display.scale`!).
- **World-space UI bridge** (`src/systems/arco_ui.lua`): Elements with `v.world_space == true` (e.g., NPC interact prompts, floating combat indicators) convert coordinates via `camera:world_to_ui(pos):smuli(camera.scale / ui_scale)`. Keep this multiplier intact whenever `camera.scale ~= display.scale`.

### Hard Asset Limits
- **Journey menus** (`inventory_ui`, `skill_ui`, `mission_ui`, `journey_map`): `268px` wide. Keep logical UI width `>= 280px` so menus never clip.
- **Journey scenes:** Designed for **`180px` vertical height** (`y_offset = 90`). Keep Journey world camera zoomed to `display.height / 180` (or user's `Journey Zoom` setting) to prevent top/bottom black bars.
- **Combat arenas:** Mostly **`480×270`**. Keep Combat world height `<= 270px` so edges don't show void; combat camera clamping (`game:update_camera()`) dynamically adjusts to `display.width / self.camera.scale`.
- **Title / Options / Load-Save / Summary backgrounds:** All share `title:add_background()` (`320×180` sprites), scaled uniformly via `mod_4x3.scale_to_cover(tex, bg_scroll_amount)`.

---

## 5. Common Tasks

### Adding a New Handheld Screen Preset (e.g., 1:1 `720×720` or 3:2 `1080×720`)
1. Add the preset entry to `mod_4x3.presets` in `mod/src/mod_4x3.lua` (choose `scale.journey` so `width / scale >= 280` for UI menus, and `canvas_filter = "nearest"` if matching native display pixels 1:1).
2. Add its key and display label to `display.allowed_4x3_presets` and `display.mod_4x3_preset_names` in `src/display.lua` (via `patches/arco-4x3.patch`).

### Adding a New Persisted Option in `Options → Pocket DMG / 4:3 Mod`
1. Add default field in `mod/src/mod_4x3.lua`.
2. Add `allowed_*`, `mod_4x3_*`, setter `display:set_4x3_*`, and save/load lines in `display:read_save()` / `display:write_save()` (`src/display.lua`).
3. Add a `type = "list"` or `type = "button"` entry under the `"Pocket DMG / 4:3 Mod"` heading in `src/states/options.lua` (set `manual_translate = true` on new list items so missing locale keys don't warn).

### Updating `patches/arco-4x3.patch` Cleanly
If modifying any vanilla Arco Lua file (or rebasing onto a newer Arco release):
1. Extract only the needed vanilla `.lua` files into a temporary directory outside the repo (or `work/`, which is `.gitignore`'d).
2. Apply the existing patch, make your edits, and test with `build.py`.
3. Regenerate `patches/arco-4x3.patch` using unified diff (`difflib.unified_diff` with `a/<relpath>` / `b/<relpath>`, `n=3`) against the untouched vanilla files, excluding `src/mod_4x3.lua`.
4. Verify `git status` shows no untracked game files or build artifacts.

---

## 6. Android Packaging Gotchas

- `love-11.4-android.apk` ships with `<bool name="embed">false</bool>` in `res/values/bools.xml` — `build.py` **must** flip this to `true` or the APK boots to LÖVE's "NO GAME" screen.
- `assets/game.love` **must** be listed under `doNotCompress: - love` in `apktool.yml` for fast builds and boot times.
- `t.accelerometerjoystick = false` in `conf.lua` prevents Android's accelerometer from stealing Joystick #1 from handheld gamepads.
- Changing `package` to `game.arco.arco4x3` in `AndroidManifest.xml` also requires updating `androidx-startup` `provider` `android:authorities` so it doesn't collide with `org.love2d.android`.
- `t.externalstorage = true` + `MANAGE_EXTERNAL_STORAGE` + `mod_4x3.android_sync_in/out/export` enables public save access at `/sdcard/Download/ArcoSaves/` (and `/sdcard/Download/ArcoSaves/export/`) once the user grants **All files access** in Android Settings.
