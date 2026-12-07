# Arco 4:3 & Handheld Mod (AYANEO Pocket DMG / Android APK Builder)

<img src="screenshots/pocket-dmg.jpg" alt="Arco running on the Ayaneo Pocket DMG with 4:3 aspect ratio" width="512px">

I wanted to play **[Arco](https://arco.game/)**  on my Ayaneo Pocket DMG with a native aspect ratio, so I created this mod for it. 

what this repo does/have:

- A build script so you can patch your own Arco files with "4:3" support (Pocket DMG is actually squarish (~8:7))
- The new code lives on the mod folder
- The Patches to modify the Arco propietary code live on patches.

> **Disclaimer:** This repository contains **zero game assets** from Arco. You must supply your own legally purchased copy (`Arco.exe`, `Arco.love`, or `Arco.app`) to build a patched game.

---

## Features
- **Native Pocket DMG (`1240×1080`) & 4:3 support, in detail:**
   - for most scenes we zoom in matching the height of the original drawings and the camera now pans while you move the characters.
   - UI elements have been adjusted, made bigger and moved around a little. Dialogue UI, Combat UI and when getting a new Item.
- **New menu section `Options → Pocket DMG / 4:3 Mod`:** to Fine-tune UI scaling (saved automatically in `global.sav`)
- Feature to export/import saves from the Android `Download/ArcoSaves` folder so you can bring in progress from other systems. (and export it back)
   - when the game starts it will check for that folder and import the saves it finds there (global.sav and the saves folder) you can also trigger the import/export from the new menu section.

## Screenshots

<table>
  <tr>
    <td align="center"><img src="screenshots/arco-main-menu-4x3.png" alt="Arco 4:3 main menu" width="100%"></td>
    <td align="center"><img src="screenshots/arco-options-menu-4x3.png" alt="Pocket DMG / 4:3 mod options" width="100%"></td>
  </tr>
  <tr>
    <td align="center"><img src="screenshots/arco-journey-4x3.png" alt="Arco 4:3 journey scene" width="100%"></td>
    <td align="center"><img src="screenshots/arco-combat-4x3.png" alt="Arco 4:3 combat scene" width="100%"></td>
  </tr>
</table>

---

## Requirements

- **Your own purchased copy of Arco** (Steam Windows `Arco.exe`, macOS `Arco.app`, or Linux `Arco.love`)
- **Python 3.10+** (uses only the Python standard library)
- **Java (OpenJDK 11+)** — *only required if building `--target apk`*

---

## Quick Start

### Agents.md
There is Agents.md file you can point your own agents to and have them help you run this scripts. 

### 1. Build a Native Android APK (e.g., AYANEO Pocket DMG)

```bash
# From Windows Steam install:
python3 build.py --input "C:/Program Files (x86)/Steam/steamapps/common/Arco/Arco.exe" --target apk

# From macOS Steam install:
python3 build.py --input "/Users/<you>/Library/Application Support/Steam/steamapps/common/Arco/Arco.app" --target apk

# From Linux / Steam Deck:
python3 build.py --input "/path/to/Arco.love" --target apk
```

On first run, `build.py` automatically downloads the official open-source `love-11.4-android.apk`, `apktool.jar`, and `uber-apk-signer.jar` into `apk_tools/` and produces a ready-to-install, signed **`dist/Arco-4x3.apk`**.

### 2. Other Build Targets

```bash
# Patched .love archive (macOS / Linux / PortMaster)
python3 build.py --input "/path/to/Arco.love" --target love

# Patched Windows fused .exe (Windows / Steam Deck / GameHub)
python3 build.py --input "/path/to/Arco.exe" --target exe

# Build all three (.love, .exe, .apk)
python3 build.py --input "/path/to/Arco.love" --target all
```
---

## Android Setup & Transferring Steam Saves

1. Copy `dist/Arco-4x3.apk` to your Android handheld and install it.
2. *(Optional, for save import/export)* Grant **All files access** to Arco:
   - Open Android **Settings → Apps → Special app access → All files access → Arco → Allow**.
3. Copy your Steam saves (`global.sav` and `alpha_save/`):
   - **macOS:** `~/Library/Application Support/LOVE/arco/save/`
   - **Windows:** `%APPDATA%\LOVE\arco\save\`
   - **Steam Deck (Proton):** `/home/deck/.local/share/Steam/steamapps/compatdata/2366970/pfx/drive_c/users/steamuser/AppData/Roaming/LOVE/arco/save/`
   - Paste them into **`/sdcard/Download/ArcoSaves/`** on your Android handheld.
4. Launch **Arco** — saves import automatically on boot, and you can manually trigger **Sync Saves Now** or **Export Saves** (to `/sdcard/Download/ArcoSaves/export/`) anytime from **Options → Pocket DMG / 4:3 Mod**.


---

## Learning

The code for this mod was Generated using the Gemini Neon LLM Model, I have also produced the [Learn](Learn.md) file to explain how things work internally, while the LLM made the progress really fast I think it is worth it to look under the hood. 


---

## License

The mod code (`mod/src/mod_4x3.lua`), build script (`build.py`), and patch definitions (`patches/arco-4x3.patch`) are licensed under the [MIT License](LICENSE). Arco and all its original assets belong to their respective creators.


