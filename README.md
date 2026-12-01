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
| [Victory](https://github.com/Marvisak/VIctory) | ✅ Proton (experimental) | ✅ Native |
| [TuxBox](https://github.com/brcly/TuxBox) | ✅ Managed by TuxBox | — Linux only |
| [victory-fork](https://github.com/fxceless/victory-fork) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [DexNom Runtime](https://github.com/DexNom/VIctory) (marked outdated upstream) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon cards |
| [Cool Fox](https://github.com/DoubleGhosty/cool_fox) (mirror) | ✅ Proton (experimental) | ✅ Native |
| [Scarlett 3070](https://github.com/Yaekai/victory-scarlett-3070) | ✅ Proton (experimental) | ✅ Native, tuned for 8 GB NVIDIA cards |
| [foxhound](https://github.com/readmet3xt-lab/foxhound) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-NVIDIA](https://github.com/trustno1-coder/VIctory-NVIDIA) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-TUFF](https://github.com/GamingCommunityCC/VIctory-TUFF) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-xmem](https://github.com/lobomfz/VIctory-xmem) | ✅ Managed by its own scripts, for AMD cards | — Linux only |
| [Miranda](https://github.com/OBERON-gg/miranda) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-NVIDIA-RT](https://github.com/Kemerd/VIctory-NVIDIA-RT) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| Whiplash NVIDIA (from the official zip) | ✅ Proton (experimental) | ✅ Native, for NVIDIA GeForce cards |
| Whiplash AMD (from the official zip) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon RDNA 2 or newer |

Whiplash has no public repository: it comes as a zip from the official Whiplash post. Select **Install** on either Whiplash layer and choose the folder you extracted it to (the one holding `Whiplash-AMD`, `Whiplash-NVIDIA` and `Whiplash-Launcher`), and the launcher builds both layers from it. Cool Fox's original repository is offline, so the launcher builds from a mirror with the same history, and existing checkouts switch to it on their next update. Whether a particular title runs depends on the upstream project, the build and your hardware.

## ✨ Features

- **Install tab:** pick a layer and select **Install** to clone and build it. Your library lists only the layers you've installed.
- **Build tools on Windows:** the launcher checks for Git, Rust and the Visual Studio C++ Build Tools, and installs whichever are missing with winget when you install a layer.
- **Run-time files fetched for you:** Microsoft's D3DCompiler for Victory and its forks under Proton (so Series S draws), and NVIDIA's DLSS files (with Ray Reconstruction's for VIctory-NVIDIA-RT) for victory-fork, foxhound, VIctory-NVIDIA, VIctory-TUFF, Miranda and VIctory-NVIDIA-RT after you agree. Only the needed files are taken from each vendor's archive, and each is checked against a pinned SHA-256.
- **Shader warm-up:** compile a game's shaders before you play, with live progress, speed, time left, free RAM and the warm-up's own RAM. It can run automatically before a launch after a layer update. Uses each layer's own warm-up tool (XCL, Victory, victory-fork, DexNom Runtime, Cool Fox, Scarlett 3070, foxhound, VIctory-NVIDIA, VIctory-TUFF, VIctory-xmem, Miranda, VIctory-NVIDIA-RT, both Whiplash layers and TuxBox).
- **One-click updates:** track each layer's upstream commit. **Update & build all** follows the library order, which you can change by dragging.
- **Update checks:** at startup the launcher shows **Up to date** or **Update available** for each build.
- **Proton on Linux:** finds Steam, Flatpak, umu, Lutris and Heroic Proton builds. It prefers `umu-run`, and each project gets its own prefix.
- **Console choice:** run a game as a Series X or Series S with one click, for every layer that supports it.
- **Launch options:** per-project settings in the style of Steam's launch options. `VAR=value` entries set environment variables, and the remaining arguments go where each layer expects them.
- **Presets:** layers that ship tuned settings (Scarlett 3070 and VIctory-NVIDIA-RT) list them under **Preset**, marking any you've overridden in Launch options. Cool Fox's four upstream launchers (8 GB and its fast mode, 16 GB, 4 GB, AMD) are picked under Game settings.
- **Game settings:** every setting each layer's own launcher or script offers is picked in the launcher, slow or experimental ones included. For the VIctory-NVIDIA forks (VIctory-NVIDIA, victory-fork, VIctory-TUFF, Miranda, VIctory-NVIDIA-RT) that is every option their `play` and `PLAY.cmd` take and every row of their in-game F1 menu, with the menu's own labels and help: console, picture, window, DLSS and its model, Ray Reconstruction, frame generation, Reflex, HDR, frame cap, light and reflection estimates, fog, water, every ray tracing mode, controls, overlays and the renderer's switches. The launcher saves its picks into the F1 menu's own file before each start, so they win over the menu and turn switches off the way the menu does. foxhound's, DexNom's `victory-play`, Scarlett 3070's `play-3070.ps1`, VIctory-xmem's `run.sh`, TuxBox's `run` and XCL's run-time switches are offered too. `scripts/sync_f1_menus.py` reads the F1 menus again from the forks' current sources.
- **Shader cache:** shows each project's cache size at startup and clears it on request. Under Proton each layer gets its own GPU driver pipeline cache with no size cap, as Steam gives each game, so pipelines aren't pushed out and made again in a later session.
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
<summary><b>Layer notes and tips</b></summary>

- **XCL on Linux:** stock Proton can fail before rendering. Under **Wine prefix**, select a prefix prepared with DXVK and an XCL-compatible vkd3d-proton build. Place the matching x64 `dxcompiler.dll` and `dxil.dll` from a [DXC release](https://github.com/microsoft/DirectXShaderCompiler/releases) beside `xcl.exe`.
- **Microsoft's D3DCompiler on Linux:** Wine's own shader compiler can't build some of the title's shaders, which shows in Series S mode. For Victory and its forks, the launcher fetches Microsoft's redistributable `d3dcompiler_47.dll` (about 5 MB, from the Windows SDK package on NuGet) when it builds, puts it beside `victory.exe` and adds `d3dcompiler_47=n,b` to `WINEDLLOVERRIDES`. A copy you already put there is left alone. Your own `WINEDLLOVERRIDES` entries are added after the launcher's.
- **DexNom Runtime on Linux:** the build needs PowerShell (`pwsh`) to download and verify its format tables.
- **Cool Fox and Scarlett 3070:** each comes preset with its upstream renderer settings ([Cool Fox](https://github.com/DoubleGhosty/cool_fox#run-the-codec_d-windows-build), [Scarlett 3070](https://github.com/Yaekai/victory-scarlett-3070#build-and-run-quick-start)). Add `VAR=value` in **Launch options** to override any of them.
- **Cool Fox on a 4 GB card:** add `VICTORY_CARD_BUFFERS_MB=256 VICTORY_CARD_BUFFERS_MIN_KB=4096 VICTORY_D3D12_BACKGROUND=0` to **Launch options** and choose **Series S**, as upstream's `Play-VIctory-4GB.cmd` does.
- **foxhound:** the Victory fork VIctory-NVIDIA and its forks come from, tuned for NVIDIA RTX. It has no `victory play`, so the launcher sets the switches its own launcher (`Foxhound.exe`) sets and runs `victory run`. **Game settings** has that launcher's settings: resolution (which also picks the console profile, since 1440p needs Series X; plus its script's 1080p upscaled to 1440p), DLSS, display, frame generation (DLSS 2x to 4x, AMD FSR 3, or set up for Lossless Scaling), VRAM limit, texture loading, water, dark areas, frame rate and log, and the title's ray tracing (`VICTORY_BVH_BUILDER`, slow and broken on this base). Its F1 settings window belongs to its own launcher, so change settings in Sunset Launcher instead. DLSS uses the same NVIDIA files as the other NVIDIA forks.
- **VIctory-NVIDIA:** the fork VIctory-NVIDIA-RT is based on. The launcher runs its `victory.exe play` (what a double click on it runs) and passes its `VICTORY_*` launch options as `--set`. **Game settings** has its console, picture, window, DLSS (with ultra performance), frame generation (off, ready for F1, or 2x to 6x), frame generation type (auto, DLSS, AMD FSR 3, or experimental FSR 4; FSR needs AMD's files, which `victory.exe get-fsr` fetches), frame cap and ray tracing (the game's own, the F1 menu's RAY TRACING, `VICTORY_BVH_BUILDER`: slower and needs more card memory). The launcher clears what the F1 menu saved for those before each start; F1 still sets the rest. DLSS uses the same NVIDIA files as VIctory-NVIDIA-RT. With frame generation on or ready, the first start of a new build makes every shader before the game starts. Under Proton, F1 changes that restart the game close it instead, so start it again.
- **VIctory-TUFF:** a VIctory-NVIDIA fork working on smoothness, run through its `victory.exe play` as VIctory-NVIDIA is, with the same NVIDIA files and warm-up. **Game settings** has its console, picture (including 1920 × 1080), DLSS, frame generation, frame cap, async compute (`VICTORY_ASYNC_QUEUE`, the title's compute work on a queue of its own; experimental and off by default) and ray tracing (its F1 menu's RAY TRACING (SLOW, BROKEN), `VICTORY_BVH_BUILDER`). Pipelines wait at most 25 ms, as the fork recommends; `VICTORY_PIPELINE_WAIT_MS` in Launch options changes it. The launcher clears what the F1 menu and the fork's trainer (Insert) saved for those settings before each start. Under Proton, F1 changes that restart the game close it instead, so start it again.
- **Miranda:** a VIctory-NVIDIA fork at work on picture faults and memory, run through its `victory.exe play` as VIctory-NVIDIA is, with the same NVIDIA files and warm-up. **Game settings** has VIctory-NVIDIA's (frame generation type without FSR 4) and Miranda's two experiments: one copy of each memory window on the card (`VICTORY_WINDOWS_BAR_MB=12288`, less RAM, off upstream while a wall fault is looked into) and the console's FP16 rounding modes (`VICTORY_FP16_ROUND_MODES`). As its script launcher does, the launcher keeps fills in order on the card (`VICTORY_PLACED_ORDER=1`) and, on CPUs with 16 or more logical processors, uses larger worker pools.
- **VIctory-xmem:** VIctory for AMD cards on Linux, with a patched RADV that maps the title's memory straight into the GPU. It brings its own tools: the build runs its `setup.sh`, which fetches and builds Mesa, vkd3d-proton, a wineserver for the Wine it uses (a Steam Proton it finds, else the system Wine) and VIctory, then `setup.sh fsr4` for FSR 4 (skipped, with a note, without a Steam Proton). It needs the tools its build names (LLVM's clang-cl, lld-link and llvm-lib, MinGW-w64 with widl, ninja, glslangValidator, make, flex, bison), `systemd-run --user` and unprivileged user namespaces. The launcher runs its `run.sh` with the game's dump folder (choose the folder or the executable in it); its settings go after the mode as `NAME=value`, since `run.sh` clears `VICTORY_*` itself. **Game settings** has the console, output size, render scale, FSR 4 to 4K, ray tracing and sound. The first launch prepares every pipeline before the game opens (several minutes, about 6 GiB). Its prefix, caches, saves and logs stay in its build folder's `local/`.
- **VIctory-NVIDIA-RT:** the launcher runs its `victory.exe play` itself, so you don't need `PLAY.cmd`. **Game settings** has every `PLAY.cmd` question and what `play` and the F1 menu add: console, resolution (another width 1440 high: `VICTORY_DISPLAY_WIDE=<width>x1440` in Launch options), window, DLSS (with ultra performance), Ray Reconstruction (on with DLSS, as `PLAY.cmd` starts), frame generation and its type, Reflex, HDR10 with its paper white, frame cap, ultrawide interface, speed (fast is PLAY.cmd's recommended one), ray tracing (the title's own, emulated, or on the RTX cores: native with the card's triangle, native, guided, bound only, and the three check modes that measure into the log), the native modes' walk mask, and the F1 menu's older ray tracing (`VICTORY_BVH_BUILDER`). The launcher clears what the F1 menu saved for those before each start; F1 still sets the rest. Its `VICTORY_*` launch options are passed as `--set`, which `play` needs. For DLSS and frame generation, the launcher asks once whether to download NVIDIA's Streamline files (8 files, about 70 MB, from NVIDIA's GitHub release) when it builds, and for this fork also Ray Reconstruction's 2 files (about 46 MB) from the same release; a launch fetches those two if an earlier download lacks them. That works on Windows and under Proton, which provides NVIDIA's NVAPI and NGX on NVIDIA cards. Under Proton the first start after a build runs slowly, so start it again. Proton's NVAPI has no Reflex Sync, so Streamline would log an error every frame with frame generation on; the launcher leaves Streamline's own messages out of the game's log under Proton (`VICTORY_LOG=info` in Launch options brings them back). Game settings fold away to one line when you don't need them.
- **Whiplash:** **Install** asks for the folder the official Whiplash zip was extracted to, copies `Whiplash-NVIDIA` and `Whiplash-AMD` into local Git checkouts and builds both with the diag profile, as the team's notes do. The zip's own launcher isn't used: Sunset Launcher builds, warms up and starts the layers itself. For a newer zip, extract it and select **Import newer zip & build**; files the new zip dropped are removed, and **Update & build all** and update checks leave Whiplash out. Neither layer sends anything over the network: the title reaches only the PC itself (loopback). **Whiplash NVIDIA** runs `whiplash-nvidia.exe play` like VIctory-NVIDIA, with every row of its F1 menu under **Game settings** (console, window, DLSS and its model preset, frame generation and its type, frame cap, the full BVH ray tracing, on by default as the team plays, real bounce light, ambient, reflection and fog fallbacks, water lighting, heat haze, the FPS counter and F3 overlay, cursor lock, keyboard layout and the advanced and command submission switches). Its output is 4K on Series X; Series S takes its size from the DLSS mode. **Whiplash AMD** runs `victory run` with the switches of the team's `play.ps1`: **Game settings** has its team default or safe mode, ray tracing (on by default), the Whiplash launcher's resolutions, FSR at 4K and the log level. Whiplash's release is for Windows; under Proton it is experimental.
- **Scarlett 3070 on 12 GB or more:** add `VICTORY_TEXTURE_MIP_DROP=0` to **Launch options** for full-resolution textures, and choose **Series X** on a faster GPU.
- **Console:** pick **Series X** or **Series S** for Victory and its forks. Scarlett 3070 defaults to Series S, the others to Series X. XCL also offers **Automatic**, which uses the game's own setting, and passes your choice as `XCL_DEVICE_TYPE`.
- **TuxBox:** selects its own Proton through umu. Some titles need its built providers staged first. See the [Lanes example](https://github.com/brcly/TuxBox/blob/main/examples/lanes/README.md#build-and-play).
- **Launch argument placement:**

  | Layer | Where launch arguments go |
  | --- | --- |
  | XCL | To the game |
  | Victory and its forks | To the layer. Arguments after `--` go to the game |
  | TuxBox | To the layer |

- **Windows without winget:** on older Windows 10 builds without App Installer, the **Build tools** card opens each tool's download page instead. Install them, then select **Check again**.
- **Build tools in the data folder:** on Linux, tools placed under `build-tools/` in the data folder are picked up. These include Cargo and Rustup, MinGW-w64, DXC and the cargo-xwin SDK cache.
- **Warm-up progress:** XCL reports overall progress and time left. Victory works through the game's files one at a time, so its percentage and time left are for the current file. Cool Fox, Scarlett 3070, foxhound, VIctory-NVIDIA, VIctory-TUFF, VIctory-xmem, Miranda, VIctory-NVIDIA-RT and the Whiplash layers report a running count without a total. TuxBox prepares shaders with its own per-title profiles and reports no counts. DexNom Runtime's `victory warm` reports a running count. On Linux, the warm-up runs through Proton's `runinprefix` so its progress reaches the launcher. Victory's warm-up translates shaders only: its pipeline pre-build has nowhere to keep pipelines under Proton and stops the run.
- **GPU pipelines:** what you wait for in game is the GPU making pipelines, not the shader translation. For victory-fork (whose `victory warm` takes your game settings, as its Build-Shaders.cmd does), Cool Fox, Scarlett 3070, foxhound, VIctory-NVIDIA, VIctory-TUFF, VIctory-xmem, Miranda, VIctory-NVIDIA-RT and the Whiplash layers, a warm-up you start on the Warm-up page also runs the layer's `victory warm`, which makes every pipeline your earlier sessions recorded. It takes longer than the shaders alone, most of all the first time and after a layer update; other times it only adds new pipelines. **Pause** freezes it where it is and **Cancel** stops it; either way the next warm-up continues where it stopped. A warm-up before a launch skips this step.
- **Parallel compiles:** each compile can hold over a gigabyte of RAM in the driver. Lower **Parallel compiles** on the Warm-up page if free RAM runs low.
- **Delete build…** removes only recorded build outputs and moves the layer back to **Install**. Checkouts, caches, saves, game files and prefixes stay.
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

**Adding a layer:** add a `Project` with a `Recipe` per OS to [`catalog.py`](src/sunset_launcher/catalog.py). A recipe lists the required tools, build steps, the artifact, the launch command and the runtime.

## 📄 License and credits

MIT licensed. Release bundles include Qt, PySide6 and CPython under their own licenses; see `THIRD_PARTY_NOTICES.txt` in the download. The banner photo is [*Miami Sunset*](https://commons.wikimedia.org/wiki/File:Miami_Sunset_\(45863661094\).jpg) by Joe deSousa, released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
