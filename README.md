<div align="center">

# 🌅 Sunset Launcher

**Build, update and launch Xbox Series compatibility layers from one app.**

[![Latest release](https://img.shields.io/github/v/release/PelvisBass/Sunset-Launcher?style=flat-square&color=f792b8)](https://github.com/PelvisBass/Sunset-Launcher/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/PelvisBass/Sunset-Launcher/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/PelvisBass/Sunset-Launcher/actions/workflows/ci.yml)
![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20Windows-ffab83?style=flat-square)
[![License: MIT](https://img.shields.io/badge/license-MIT-80d8c8?style=flat-square)](LICENSE)

<img src="docs/images/library.png" alt="Sunset Launcher library with XCL selected, showing build status, shader cache size, Proton version and launch options" width="860">

</div>

Sunset Launcher clones each compatibility layer from upstream and compiles it with your local toolchain. It keeps each build current and launches your game through it, using Proton on Linux or running it natively on Windows.

## ⬇️ Download

| Platform | Download | Run |
| --- | --- | --- |
| 🐧 **Linux** x86-64 (glibc 2.35+, e.g. Ubuntu 22.04 or newer) | [`SunsetLauncher-linux-x86_64.tar.gz`](https://github.com/PelvisBass/Sunset-Launcher/releases/latest) | Extract it, then run `SunsetLauncher/SunsetLauncher` |
| 🪟 **Windows** x86-64 | [`SunsetLauncher-windows-x86_64.zip`](https://github.com/PelvisBass/Sunset-Launcher/releases/latest) | Extract it, then run `SunsetLauncher\SunsetLauncher.exe` |

Keep the extracted folder together, including `_internal`. The Windows build is unsigned, so SmartScreen may ask once: select **More info**, then **Run anyway**. Checksums are in `SHA256SUMS` on each release, and the launcher tells you when a newer release is out.

## 🎮 Supported layers

| Project | Linux | Windows |
| --- | --- | --- |
| [XCL](https://github.com/xcl-dev/xcl) | ✅ Proton (experimental) | ✅ Native |
| [TuxBox](https://github.com/brcly/TuxBox) | ✅ Managed by TuxBox | — Linux only |
| [Cool Fox](https://github.com/DoubleGhosty/cool_fox) (mirror) | ✅ Proton (experimental) | ✅ Native |
| [foxhound](https://github.com/readmet3xt-lab/foxhound) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [Darner](https://codeberg.org/TrustNo1-Coder/Darner) (formerly VIctory-NVIDIA) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-TUFF](https://github.com/GamingCommunityCC/VIctory-TUFF) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-xmem](https://github.com/lobomfz/VIctory-xmem) | ✅ Managed by its own scripts, for AMD cards | — Linux only |
| [VIctory xmem for NVIDIA](https://github.com/CrumbleCode/VIctory-xmem-Nvidia) | ✅ Managed by its own scripts, for NVIDIA RTX cards | — Linux only |
| [RAZDA4A ENGINE](https://github.com/crossducking/RAZDA4A-ENGINE) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon RDNA 2 or newer |
| [Miranda](https://github.com/OBERON-gg/miranda) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [Broadside-RT](https://github.com/Kemerd/Broadside-RT) (formerly VIctory-NVIDIA-RT) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| CNF (larp), built from its src.zip | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| CNF (larp, prebuilt), from its larp.zip | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| Whiplash NVIDIA (from the official zip) | ✅ Proton (experimental) | ✅ Native, for NVIDIA GeForce cards |
| Whiplash AMD (from the official zip) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon RDNA 2 or newer |

Any other layer can be added from its repository's address on the **Custom** tab (see below).

Whiplash and CNF have no public repository: select **Install** on the layer and choose the folder you extracted its zip to. Cool Fox builds from a mirror of its offline original. Victory itself and the forks whose repositories were taken down (victory-fork, DexNom Runtime, Scarlett 3070) are no longer listed; their folders stay in the data folder until you remove them. Whether a particular title runs depends on the upstream project, the build and your hardware.

## ✨ Features

- **Install tab:** pick a layer and select **Install** to clone and build it. Your library lists only the layers you've installed.
- **Custom tab (experimental):** paste a layer's Git address (GitHub, Codeberg, GitLab or any other host). The launcher clones it, works out how to build and launch it, and turns its command-line options, in-game F1 menu and launch scripts into game settings. You check and edit the recipe before anything builds.
- **Build tools on Windows:** the launcher checks for Git, Rust and the Visual Studio C++ Build Tools, and installs whichever are missing with winget when you install a layer.
- **Game settings:** every setting a layer's own launcher, script or in-game menu offers is a picker in the launcher, slow and experimental ones included. For the VIctory-NVIDIA forks that is every `play` option, every `PLAY.cmd` question and every row of the in-game F1 menu, with the menu's own labels and help. They fold away to one line that says what you changed.
- **Run-time files fetched for you:** Microsoft's D3DCompiler for the Victory forks under Proton (so Series S draws), NVIDIA's DLSS files for the NVIDIA forks, and AMD's FidelityFX files for RAZDA4A ENGINE, after you agree. Only the needed files are taken from each vendor's archive or repository, and each is checked against a pinned SHA-256.
- **Shader warm-up:** compile a game's shaders before you play with each layer's own warm-up tool, with live progress, speed, time left, free RAM and the warm-up's own RAM. It can also make the GPU pipelines your earlier sessions recorded, and run automatically before a launch after a layer update.
- **One-click updates:** track each layer's upstream commit. At startup each build shows **Up to date** or **Update available**, and **Update & build all** follows the library order, which you can change by dragging.
- **Proton on Linux:** finds Steam, Flatpak, umu, Lutris and Heroic Proton builds. It prefers `umu-run`, and each project gets its own prefix and its own uncapped GPU pipeline cache.
- **Console choice:** run a game as a Series X or Series S with one click, for every layer that supports it.
- **Launch options:** per-project settings in the style of Steam's launch options. `VAR=value` entries set environment variables and win over the layer's own, and the remaining arguments go where each layer expects them. **Preset** lists everything a launch will set, marking what you've overridden.
- **Shader cache:** shows each project's cache size and clears it on request.
- **Shared game path:** pick a game once and launch it with any layer.
- **Activity log:** live output from every job, with the last two job logs kept.

<img src="docs/images/warmup.png" alt="Warm-up page compiling XCL shaders at 64 percent, with done, speed, time left, free RAM and warm-up RAM" width="860">

## 🚀 Quick start

1. Open **Install** and select **Install** on a layer.
   - **Windows:** the **Build tools** card shows what's missing. The launcher offers to install it with winget and asks before it starts. Windows then asks for administrator permission. The C++ Build Tools (about 7 GB) are the largest and take a while.
   - **Linux:** install Git and the tools in the layer's **Requirements** (usually Rust plus a few extras) first.
2. If something is still missing, the layer shows **Needs setup** and **Activity** lists what to install. Once it builds, it moves to **Library**.
3. Set **Shared game path**, pick a **Proton version** on Linux, and select **Launch**. Use **Warm-up** first to compile the game's shaders ahead of time.

<details>
<summary><b>Layer notes</b></summary>

**The VIctory-NVIDIA family** (Darner, VIctory-TUFF, Miranda, Broadside-RT, Whiplash NVIDIA)

- The launcher runs each fork's `victory.exe play` itself (what a double click on it runs), so you don't need its `.cmd` launchers. `VICTORY_*` launch options are passed as `--set`, which `play` needs.
- **Darner** is VIctory-NVIDIA renamed and moved to Codeberg: `darner.exe`, `DARNER_*` settings (pass those in Launch options) and `%LOCALAPPDATA%\darner`. Its history starts over there, so an existing VIctory-NVIDIA checkout is switched to it on its next build, and Darner moves its old settings folder over at its first start. Its F1 menu adds a ray tracing row (software or hardware), NIS sharpening, a video memory limit, texture quality, ultra performance for weak PCs, and the stats panel's sections.
- **Game settings** has every `play` option and every row of the fork's F1 menu. Before each start the launcher writes your picks into the F1 menu's own settings file, as the menu saves them, so they win over earlier F1 changes and switch things off the way the menu does. Rows you leave at their default keep what `play` starts with. `scripts/sync_f1_menus.py` reads the menus again from the forks' current sources.
- **DLSS and frame generation:** the launcher asks once, when it builds, whether to download NVIDIA's Streamline files (8 files, about 70 MB, from NVIDIA's GitHub release), plus Ray Reconstruction's 2 files (about 46 MB) for Broadside-RT. They work on Windows and under Proton, which provides NVIDIA's NVAPI and NGX on NVIDIA cards. Proton's NVAPI has no Reflex Sync, so the launcher keeps Streamline's own per-frame error out of the log there (`VICTORY_LOG=info`, or `DARNER_LOG=info` for Darner, in Launch options brings it back).
- **Under Proton**, F1 changes that restart the game close it instead, so start it again.
- **Broadside-RT** (formerly VIctory-NVIDIA-RT): adds `PLAY.cmd`'s questions: resolution (up to 32:9; another width 1440 high with `VICTORY_DISPLAY_WIDE=<width>x1440`), Ray Reconstruction, Reflex, HDR10 and its paper white, ultrawide interface, speed, and every ray tracing mode: emulated, or on the RTX cores (native with the card's triangle, native, guided, bound only, and three check modes that measure into the log). Under Proton the first start after a build runs slowly; start it again.
- **VIctory-TUFF:** adds its performance mode, adaptive frame rate target and async compute. Pipelines wait at most 25 ms, as the fork recommends (`VICTORY_PIPELINE_WAIT_MS` in Launch options changes it).
- **Miranda:** adds its two experiments (one copy of each memory window on the card, the console's FP16 rounding modes). As its script launcher does, the launcher keeps fills in order on the card and uses larger worker pools on CPUs with 16 or more logical processors.
- **CNF (larp):** CNF's VIctory fork, handed out as two zips. **CNF (larp)** builds `src.zip`: **Install** asks for the folder you extracted it to (the `src` folder, with its `.larp-root` marker, or the folder holding it) and builds `larp` with Cargo. Its replacement shaders are compiled with DXC while it builds, so on Linux install it (Arch: `directx-shader-compiler`) or name it in `DXC`. It takes NVIDIA's DLSS and AMD's FSR files from the launcher's downloads, which it offers when it builds. **CNF (larp, prebuilt)** imports `larp.zip` as its team built it: choose the extracted folder (the one with `bin\larp.exe`), and there is nothing to compile. The package's own DLSS and FSR files are the same, by SHA-256, as NVIDIA's and AMD's, and its Microsoft DLLs carry Microsoft's signature; `larp.exe` and `SDL3.dll` are unsigned and cannot be read, so the source build is the one to prefer where you can. Both run `larp run` with saves in their own data folder. **Game settings** has every setting of its F10 menu (resolution, upscaler and mode, sharpening, frame generation and its generator, Reflex, texture detail); each starts at **In-game menu (F10)**, which leaves it to the menu, as a value set here fixes it for the run. The frame-rate cap starts at 60, as the package's `options.ini` does. It also has the DLSS preset, the streamed and card memory budgets, the F9 panel at start, thread placement and the intro video (skipped, as the package's scripts do). For a newer zip, extract it and select **Import newer zip & build**.
- **Whiplash:** it comes as a zip from the official Whiplash post, not a repository. **Install** asks for the folder you extracted it to (the one holding `Whiplash-AMD`, `Whiplash-NVIDIA` and `Whiplash-Launcher`), copies both layers into local Git checkouts and builds them with the diag profile, as the team's notes do. For a newer zip, extract it and select **Import newer zip & build**; update checks leave Whiplash out. Neither layer sends anything over the network. **Whiplash AMD** runs `victory run` with the switches of the team's `play.ps1`. Whiplash's release is for Windows; under Proton it is experimental.

**Other layers**

- **XCL:** **Game settings** has its run-time switches (frame clock, movies, speech, RAM cap, startup preparation, shader translation and texture streaming). On Linux, stock Proton can fail before rendering: under **Wine prefix**, select a prefix prepared with DXVK and an XCL-compatible vkd3d-proton build, and place the matching x64 `dxcompiler.dll` and `dxil.dll` from a [DXC release](https://github.com/microsoft/DirectXShaderCompiler/releases) beside `xcl.exe`. **Console** also offers **Automatic**, which uses the game's own setting.
- **foxhound:** the Victory fork VIctory-NVIDIA (now Darner) comes from. It has no `victory play`, so the launcher sets the switches its own `Foxhound.exe` sets and runs `victory run`. **Game settings** has that app's settings, where the resolution also picks the console profile. Its F1 settings window belongs to `Foxhound.exe`, so change settings in Sunset Launcher instead.
- **Cool Fox:** **Game settings** picks one of upstream's four launchers: 8 GB and up (or its fast mode, which turns NVIDIA's async submission paths on), 16 GB, 4 GB (choose **Series S** with it) and AMD. Its original repository is offline, so the launcher builds from a mirror with the same history, and existing checkouts switch to it on their next update.
- **VIctory xmem for NVIDIA:** VIctory-xmem for NVIDIA RTX cards on Linux. A Vulkan layer of its own maps the NVIDIA driver's memory at the title's addresses, so title memory is not copied every frame. It needs NVIDIA's open kernel modules (driver 615 or 620.73), Resizable BAR and a card with 12 GB or more; `run.sh doctor` in its build folder checks the machine. The build runs its `setup.sh` with `ACCEPT_MS_LICENSE=1`, as setup.sh asks for Microsoft's license for the Windows SDK and MSVC (fetched through xwin) and cannot ask without a terminal. It builds vkd3d-proton, the layer, a wineserver and VIctory, all inside the build folder; the layer is only named in `run.sh`'s environment and is never installed for other programs. **Game settings** has run.sh's and the layer's switches: ray tracing (off by default upstream), render scale down to 0.5, the texture pool's options, what a waiting texture shows, movies, sound and passing the account screen. AMD's FSR 4 path is left out, as it needs AMD's driver files. The first launch prepares every pipeline, which takes hours on NVIDIA.
- **RAZDA4A ENGINE** (formerly RAZDA4A XEN): a Victory fork for AMD Radeon RDNA 2 or newer, tuned for 6-core CPUs and 16 GB of RAM. Its `main` branch is a prebuilt package; the launcher builds its `dev` branch's source instead. **Game settings** has its launchers' Main and Safe mode profiles, FidelityFX frame generation and every setting of its settings window. Its PC FSR upscaling and frame generation need AMD's FidelityFX SDK 2.4.0 DLLs, which the launcher offers to download from AMD's GitHub when it builds (3 signed files, about 83 MB, each checked against a pinned SHA-256): the same files RAZDA4A ships. Without them, turn **PC FidelityFX upscaling** off. It starts as a Series S, as its launchers do. On Windows 10 it needs Microsoft's newer Direct3D 12 runtime in a `D3D12` folder beside `victory.exe`.
- **VIctory-xmem:** VIctory for AMD cards on Linux, with a patched RADV that maps the title's memory straight into the GPU. The build runs its `setup.sh`, which fetches and builds Mesa, vkd3d-proton, a wineserver for the Wine it uses (a Steam Proton it finds, else the system Wine) and VIctory, then `setup.sh fsr4` for FSR 4 (skipped with a note without a Steam Proton). It needs the tools its build names (LLVM's clang-cl, lld-link and llvm-lib, MinGW-w64 with widl, ninja, glslangValidator, make, flex, bison), `systemd-run --user` and unprivileged user namespaces. The launcher runs its `run.sh` with the game's dump folder and passes settings after the mode as `NAME=value`. The first launch prepares every pipeline before the game opens (several minutes, about 6 GiB). Its prefix, caches, saves and logs stay in its build folder's `local/`.
- **TuxBox:** selects its own Proton through umu, and **Game settings** has its `run` switches. Some titles need its built providers staged first. See the [Lanes example](https://github.com/brcly/TuxBox/blob/main/examples/lanes/README.md#build-and-play).
- **Microsoft's D3DCompiler on Linux:** Wine's own shader compiler can't build some of the title's shaders, which shows in Series S mode. For the Victory forks, the launcher fetches Microsoft's redistributable `d3dcompiler_47.dll` (about 5 MB, from the Windows SDK package on NuGet), puts it beside `victory.exe` and adds `d3dcompiler_47=n,b` to `WINEDLLOVERRIDES`. A copy you already put there is left alone, and your own `WINEDLLOVERRIDES` entries are added after the launcher's.

**Custom layers**

Custom layers are experimental: detection is a best guess, so check each recipe before building. Layers on the **Install** tab are set up and tested by hand.

- **Look up** clones the repository into the data folder and reads it without running anything. It recognises Cargo, CMake, Meson, Make, .NET, Python launchers, build scripts and programs that come built.
- **Rust layers:** the launcher reads the program's command line (clap, or a hand-parsed one), picks the command that starts a title (`play`, `run` and the like) and offers its switches with fixed values as game settings. It also detects the console choice, `--set`-style settings, the shader warm-up (`shaders`, `warm`, `translate --cache`) and the Windows target from `rust-toolchain.toml`.
- **VIctory-style layers:** every row of the in-game F1 menu becomes a game setting, written into the menu's settings file before each start, as for the built-in forks. The layer's settings prefix (`VICTORY_`, `DARNER_` or a new one), its cache and data folders, and NVIDIA's DLSS and AMD's FidelityFX files are detected too.
- **Launch scripts:** each `.cmd`, `.bat`, `.ps1` or `.sh` that sets the layer's switches becomes a preset under **Launch script**.
- **Before you build:** the review window lists what was found and what was guessed, plus what the repository runs or downloads while it builds, programs it comes with and other repositories it pulls in. It also flags common signs of malware (encoded PowerShell, `curl | sh`, Defender changes, autostart entries, browser or wallet data). These are quick text checks, not a security review: building runs the repository's code, so only add layers from people you trust. A warning has to be acknowledged before **Save and build**.
- **Editing:** every field of the recipe can be changed: build tools, build steps, the program (a pattern such as `build/**/layer.exe` works), the launch and warm-up commands, the settings prefix and the branch. **Edit everything as JSON…** opens the whole layer, game settings included. **Look up again** reads the repository afresh. Custom layers are saved in `custom/` in the data folder.

**Launching and warming up**

- **Launch argument placement:**

  | Layer | Where launch arguments go |
  | --- | --- |
  | XCL | To the game |
  | The Victory forks | To the layer. Arguments after `--` go to the game |
  | TuxBox | To the layer |

- **Warm-up progress:** XCL reports overall progress and time left. The Victory forks report a running count without a total. TuxBox prepares shaders with its own per-title profiles and reports no counts. On Linux, the warm-up runs through Proton's `runinprefix` so its progress reaches the launcher.
- **GPU pipelines:** what you wait for in game is the GPU making pipelines, not the shader translation. For the forks with a `victory warm` (and VIctory-xmem's `run.sh warm`), a warm-up you start on the Warm-up page also makes every pipeline your earlier sessions recorded. It takes longer than the shaders alone, most of all the first time and after a layer update. **Pause** freezes it and **Cancel** stops it; either way the next warm-up continues where it stopped. A warm-up before a launch skips this step.
- **Parallel compiles:** each compile can hold over a gigabyte of RAM in the driver. Lower **Parallel compiles** on the Warm-up page if free RAM runs low.

**Housekeeping**

- **Windows without winget:** on older Windows 10 builds without App Installer, the **Build tools** card opens each tool's download page instead. Install them, then select **Check again**.
- **Build tools in the data folder:** on Linux, tools placed under `build-tools/` in the data folder are picked up. These include Cargo and Rustup, MinGW-w64, DXC and the cargo-xwin SDK cache.
- **Delete build…** removes only recorded build outputs and moves the layer back to **Install** (or leaves it on **Custom**). Checkouts, caches, saves, game files and prefixes stay.
- **Open data folder** holds the checkouts, preferences and logs.

</details>

## 🛠️ Build from source

With [uv](https://docs.astral.sh/uv/getting-started/installation/) installed:

```sh
uv run --locked sunset-launcher                                  # run from source
uv run --locked python -m unittest discover -s tests             # run the tests
uv run --locked --extra bundle python scripts/build_bundle.py    # build dist/SunsetLauncher
```

<details>
<summary><b>Without uv (Python 3.10+)</b></summary>

```sh
python3 -m venv .venv && .venv/bin/pip install . && .venv/bin/sunset-launcher
```

On Windows, use `py -m venv .venv`, then `.venv\Scripts\pip install .` and `.venv\Scripts\sunset-launcher.exe`.

</details>

**Adding a layer:** add a `Project` with a `Recipe` per OS to [`catalog.py`](src/sunset_launcher/catalog.py). A recipe lists the required tools, build steps, the artifact, the launch command, the runtime and the layer's game settings. For a VIctory-NVIDIA fork, `python3 scripts/sync_f1_menus.py <key>=<checkout>` reads its F1 menu into [`f1_menus.py`](src/sunset_launcher/f1_menus.py), and `f1_choices("<key>")` turns the rows into game settings.

## 📄 License and credits

MIT licensed. Release bundles include Qt, PySide6 and CPython under their own licenses; see `THIRD_PARTY_NOTICES.txt` in the download. The banner photo is [*Miami Sunset*](https://commons.wikimedia.org/wiki/File:Miami_Sunset_\(45863661094\).jpg) by Joe deSousa, released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
