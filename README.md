<div align="center">

# 🌅 Sunset Launcher

**Build, update and launch Xbox Series compatibility layers from one app.**

[![Latest release](https://img.shields.io/github/v/release/PelvisBass/Sunset-Launcher?style=flat-square&color=f792b8)](https://github.com/PelvisBass/Sunset-Launcher/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/PelvisBass/Sunset-Launcher/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/PelvisBass/Sunset-Launcher/actions/workflows/ci.yml)
![Platforms](https://img.shields.io/badge/platforms-Linux%20%7C%20Windows-ffab83?style=flat-square)
[![License: MIT](https://img.shields.io/badge/license-MIT-80d8c8?style=flat-square)](LICENSE)

<img src="docs/images/library.png" alt="Sunset Launcher library with Darner selected, showing update status, shader cache size, Proton version and launch options" width="860">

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
| [Darner](https://git.gtahub.st/TrustNo1/Darner) (formerly VIctory-NVIDIA) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-TUFF](https://github.com/GamingCommunityCC/VIctory-TUFF) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [VIctory-xmem](https://github.com/lobomfz/VIctory-xmem) | ✅ Managed by its own scripts, for AMD cards | — Linux only |
| [VIctory xmem for NVIDIA](https://github.com/CrumbleCode/VIctory-xmem-Nvidia) | ✅ Managed by its own scripts, for NVIDIA RTX cards | — Linux only |
| [RAZDA4A ENGINE](https://github.com/crossducking/RAZDA4A-ENGINE) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon RDNA 2 or newer |
| [Miranda](https://github.com/OBERON-gg/miranda) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [Broadside-RT](https://github.com/Kemerd/Broadside-RT) (formerly VIctory-NVIDIA-RT) | ✅ Proton (experimental) | ✅ Native, for NVIDIA RTX cards |
| [CNF (larp)](https://github.com/larpcity/larp) | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| CNF (larp, prebuilt), from [its releases](https://github.com/larpcity/larp/releases) | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| Gimzzy (larp), from its source zip | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| Gimzzy (larp, prebuilt), from its release zip | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| larp-dilih (DropItLikeItsHot, prebuilt), from [its releases](https://github.com/RicerBoy/DropItLikeItsHot/releases) | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards |
| LarpCity Neo (prebuilt, experimental), from [its releases](https://github.com/larpcity/larpcity-neo/releases) | ✅ Proton (untested) | ✅ Native, for NVIDIA and AMD cards |
| [MiniXS](https://github.com/Androtim/MiniXS) | ✅ Proton (experimental) | ✅ Native, for NVIDIA and AMD cards |
| [VODKA](https://github.com/skuza-oss/vodka) | ✅ Proton, experimental | ✅ Native, for NVIDIA RTX cards |
| [larp-more-better](https://git.gtahub.st/larp-more-better/larp-more-better) | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards; AMD cards get FSR |
| larp-more-better (prebuilt, test releases), from [its releases](https://github.com/larp-more-better/larp-more-better/releases) | ✅ Proton (experimental) | ✅ Native, for NVIDIA cards; AMD cards get FSR |
| [mythical - larp](https://radicle.network/nodes/iris.radicle.network/rad%3Az2tadPKSM3uTodtWFW6Fxwco7aksS) | ✅ Its own Proton launcher | — |
| [nativ64 (Linux native)](https://git.gtahub.st/Panzanella/linux-native) | ✅ Native Linux, no Wine | — |
| Whiplash NVIDIA (from the official zip) | ✅ Proton (experimental) | ✅ Native, for NVIDIA GeForce cards |
| Whiplash AMD (from the official zip) | ✅ Proton (experimental) | ✅ Native, for AMD Radeon RDNA 2 or newer |

Any other layer can be added from its repository's address on the **Custom** tab (see below).

CNF's prebuilt larp, larp-dilih, LarpCity Neo and prebuilt larp-more-better come from their teams' GitHub releases: **Install** downloads the newest release's zip for your graphics card (AMD's where the team makes one for AMD cards, otherwise NVIDIA's), keeps it only when it matches the SHA-256 GitHub lists for it, and imports the layer's folder from it; **Update & build** and **Check for updates** follow their releases. A newer release is whatever its team uploads: what is said below of each zip's files was checked for the release named, not for later ones. Whiplash and Gimzzy come as zips with no releases: select **Install** on the layer and choose the folder you extracted the zip to. Layers whose repositories were taken down (Victory itself, victory-fork, DexNom Runtime, Scarlett 3070, and in December 2026 XCL, TuxBox, Cool Fox and foxhound) are no longer listed; their folders stay in the data folder until you remove them. Whether a particular title runs depends on the upstream project, the build and your hardware.

## ✨ Features

- **Install tab:** pick a layer and select **Install** to clone and build it. Your library lists only the layers you've installed.
- **Source check before building:** installing a layer clones or imports its source and scans it the way the Custom tab does (what runs or downloads while it builds, programs that come built, common signs of malware) before anything runs. You see what it found and choose **Build** or **Cancel**; a warning has to be acknowledged first.
- **See changes before updating:** **See changes** fetches upstream without touching your checkout and lists its new commits, the files they change and anything that stands out in the lines they add. **Update & build** from there, or close it.
- **Missing tools, named:** when a build needs something you don't have, the launcher says what it is and the command that installs it on your system: `pacman`, `dnf`, `apt` or `zypper` by your Linux distribution, or `winget` on Windows. **Copy commands** puts them on the clipboard.
- **Custom tab:** paste a layer's Git address (GitHub, Codeberg, GitLab or any other host). The launcher clones it, works out how to build and launch it, and reads its console switch, its other command-line options and its launch scripts. You check and edit the recipe before anything builds.
- **Build tools on Windows:** the launcher checks for Git, Rust and the Visual Studio C++ Build Tools, and installs whichever are missing with winget when you install a layer.
- **Settings stay in the layer:** game settings are each layer's own in-game menu (F1 on the VIctory forks, F10 on CNF). The launcher starts each layer with what its upstream launcher or script sets, and leaves the menu's saved settings alone.
- **Build and run-time files fetched for you:** Microsoft's current DirectX Shader Compiler for building CNF (larp) on Windows, as a Windows SDK's own can be too old for its shaders; Microsoft's D3DCompiler for the Victory forks under Proton (so Series S draws), NVIDIA's DLSS files for the NVIDIA forks and CNF, and AMD's FidelityFX files for RAZDA4A ENGINE and CNF, after you agree. Only the needed files are taken from each vendor's archive or repository, and each is checked against a pinned SHA-256.
- **Shader warm-up:** compile a game's shaders before you play with each layer's own warm-up tool, with live progress, speed, time left, free RAM and the warm-up's own RAM. It can also make the GPU pipelines your earlier sessions recorded, and run automatically before a launch after a layer update.
- **One-click updates:** track each layer's upstream commit. At startup each build shows **Up to date** or **Update available**, and **Update & build all** follows the library order, which you can change by dragging.
- **Proton on Linux:** finds Steam, Flatpak, umu, Lutris and Heroic Proton builds. It prefers `umu-run`, and each project gets its own prefix and its own uncapped GPU pipeline cache.
- **HDR on Linux:** an HDR switch for the layers with HDR10 output (Darner, Broadside-RT, CNF's larp, Gimzzy, larp-dilih, VODKA, larp-more-better and mythical). It turns the layer's HDR on and draws the game through Wayland, which HDR needs. If the chosen Proton has no Wayland support, as Steam's own has not, it switches to an installed one that does, such as GE-Proton. You need a Wayland desktop with HDR turned on for the display.
- **Console choice:** run a game as a Series X or Series S with one click, for every layer that takes the console at launch.
- **Window choice (CNF):** start larp windowed or in borderless fullscreen. **Game's choice** (the default) leaves it to larp's F10 *Display mode* and Alt+Enter, which larp remembers; Windowed or Borderless sets `LARP_DISPLAY_MODE` for the launch. larp draws at the title's resolution and stretches it to the window, so a window resized while playing can look blocky; starting borderless avoids that.
- **Centered 16:9 window (KDE Plasma):** one more Window choice for CNF and the other larp layers. It opens the game without a frame in the middle of the screen, as the largest 16:9 window that fits: 2560x1440 on a 5120x1440 screen. larp itself makes black bars for other shapes by shrinking the picture and stretching it back up, which looks blocky; here there is nothing to shrink. Set F10's *Resolution* to the window's height for an unscaled picture. The desktop stays visible on both sides. With HDR on, Wine leaves the window a few pixels smaller.
- **Launch options:** per-project settings in the style of Steam's launch options. `VAR=value` entries set environment variables and win over the layer's own, and the remaining arguments go where each layer expects them. **Preset** lists everything a layer starts with, marking what you've overridden.
- **Shader cache:** shows each project's shader and pipeline cache size and clears it on request. For CNF (larp) that takes its compiled pipelines (`pipelines/blobs-*`, often several GB, with an old folder left by each driver or Proton update) but keeps its lists of the pipelines earlier runs made, so it compiles them again at the menu on its next start. A pipeline folder moved with `LARP_PIPELINE_CACHE_DIR` is not cleared.
- **Saves:** every save of the installed layers in one list, by layer and title. Back a save up, restore an earlier backup, copy it to another layer, or export and import it as a zip that Darner's F1 **EXPORT SAVE** and **IMPORT SAVE** also read. **Share between layers** keeps one save for a title across the layers you pick: it is brought into each layer as you launch it.
- **Shared game path:** pick a game once and launch it with any layer.
- **Activity log:** live output from every job, with the last two job logs kept in `logs` in the data folder, named by when they started, the layer and the job (such as `2026-12-07 09-40-54 CNF (larp) build.log`).

<img src="docs/images/warmup.png" alt="Warm-up page making Darner's GPU pipelines at 64 percent, with done, speed, time left, free RAM and warm-up RAM" width="860">

## 🚀 Quick start

1. Open **Install** and select **Install** on a layer.
   - **Windows:** the **Build tools** card shows what's missing. The launcher offers to install it with winget and asks before it starts. Windows then asks for administrator permission. The C++ Build Tools (about 7 GB) are the largest and take a while.
   - **Linux:** install Git and the tools in the layer's **Requirements** (usually Rust plus a few extras) first.
2. The launcher checks the source and shows what it found; select **Build**. If a tool is still missing, it tells you which and the command that installs it on your distribution, and the layer shows **Needs setup**. Once it builds, it moves to **Library**.
3. Set **Shared game path**, pick a **Proton version** on Linux, and select **Launch**. Use **Warm-up** first to compile the game's shaders ahead of time.

<img src="docs/images/saves.png" alt="Saves page listing one title's saves in Darner, Miranda and CNF, with Darner and Miranda sharing it" width="860">

<details>
<summary><b>Layer notes</b></summary>

**The VIctory-NVIDIA family** (Darner, VIctory-TUFF, Miranda, Broadside-RT, Whiplash NVIDIA)

- The launcher runs each fork's `victory.exe play` itself (what a double click on it runs), so you don't need its `.cmd` launchers. `VICTORY_*` launch options are passed as `--set`, which `play` needs.
- **Darner** is VIctory-NVIDIA renamed and moved to its own host, [git.gtahub.st](https://git.gtahub.st/TrustNo1/Darner) (after GitHub, Codeberg and CodeFloe): `darner.exe`, `DARNER_*` settings (pass those in Launch options) and `%LOCALAPPDATA%\darner`. An existing VIctory-NVIDIA, Codeberg or CodeFloe checkout is switched to it on its next build, and Darner moves its old settings folder over at its first start.
- **Settings, the console included,** are the fork's F1 menu's, which saves them itself; the launcher leaves them alone. A console saved there wins over `play --series-s`, so there is no Console picker for these forks.
- **DLSS and frame generation:** the launcher asks once, when it builds, whether to download NVIDIA's Streamline files (8 files, about 70 MB, from NVIDIA's GitHub release), plus Ray Reconstruction's 2 files (about 46 MB) for Broadside-RT. They work on Windows and under Proton, which provides NVIDIA's NVAPI and NGX on NVIDIA cards. Proton's NVAPI has no Reflex Sync, so the launcher keeps Streamline's own per-frame error out of the log there (`VICTORY_LOG=info`, or `DARNER_LOG=info` for Darner, in Launch options brings it back).
- **Under Proton**, F1 changes that restart the game close it instead, so start it again.
- **Broadside-RT** (formerly VIctory-NVIDIA-RT): starts with `PLAY.cmd`'s fast settings and its loading fix, and gets Ray Reconstruction's DLSS files too. Under Proton the first start after a build runs slowly; start it again.
- **VIctory-TUFF:** pipelines wait at most 25 ms, as the fork recommends (`VICTORY_PIPELINE_WAIT_MS` in Launch options changes it).
- **Miranda:** as its script launcher does, the launcher keeps fills in order on the card and uses larger worker pools on CPUs with 16 or more logical processors.
- **Whiplash:** it comes as a zip from the official Whiplash post, not a repository. **Install** asks for the folder you extracted it to (the one holding `Whiplash-AMD`, `Whiplash-NVIDIA` and `Whiplash-Launcher`), copies both layers into local Git checkouts and builds them with the diag profile, as the team's notes do. For a newer zip, extract it and select **Import newer zip & build**; update checks leave Whiplash out. Neither layer sends anything over the network. **Whiplash AMD** runs `victory run` with the switches of the team's `play.ps1`. Whiplash's release is for Windows; under Proton it is experimental.

**Other layers**

- **CNF (larp):** CNF's VIctory fork for NVIDIA cards (AMD cards get FSR). **CNF (larp)** clones [its repository](https://github.com/larpcity/larp) and builds `larp` with Cargo; a checkout imported from the earlier `src.zip` moves to the repository on its next build. Its replacement shaders are compiled with DXC while it builds: on Windows the launcher downloads Microsoft's current release for it (a Windows SDK's own DXC can be too old), and on Linux install it (Arch: `directx-shader-compiler`). Setting `DXC` uses another. It takes NVIDIA's DLSS and AMD's FSR files from the launcher's downloads. **CNF (larp, prebuilt)** downloads its team's newest release (`larp-…-windows-FULL.zip`, or `larp-…-amd-windows-amd-FULL.zip` on AMD cards; pre-releases are left out) and imports its `Larp` folder. Its `larp.exe` is unsigned and cannot be read, so prefer the source build where you can. Both run `larp run`, skip the intro video as larp's scripts do and save in their own data folder. Under Proton they start with what larp's own `linux/run.sh` sets: vkd3d-proton keeps its pipelines in larp's cache, DirectStorage gets more workers, 128 MB of staging and a 64 GB store, the title aims for 60 fps, and on NVIDIA cards NVAPI is on and the NVIDIA card is used over an integrated one (RADV on AMD cards). **Preset** lists them, and Launch options override any of them. With `LARP_PIPELINE_BLOBS=0`, add `VKD3D_CONFIG=` too, as run.sh does. Settings are the F10 menu's; larp's own options (such as `--card-budget 6000`) and `LARP_` switches go in **Launch options**. larp loads any `.dll` or `.asi` put in a `mods` folder beside it or in `%LOCALAPPDATA%\larp\mods` (`LARP_NO_MODS=1` turns that off).
- **Gimzzy (larp):** Gimzzy's fork of CNF's larp, with mouse and keyboard (ported from Darner), keyboard button prompts, Streamline frame generation and MFG Unlocker loading. It has no public repository: **Gimzzy (larp)** imports its source zip (`GimzzyLarpV…-Src.zip`; choose the folder you extracted it to) and builds it as CNF (larp) is built, and **Gimzzy (larp, prebuilt)** imports its release zip (choose the folder holding `bin\larp.exe`, such as `GimzzyLarpV4`); for a newer zip, select **Import newer zip & build**. Both run as CNF's larp does, with their own data folder and the same F10 menu. Mouse and keyboard is on, as Gimzzy's `play.cmd` has it: the keys start from the zip's `bindings.ini`, copied once into the layer's data folder, so keys rebound in F10 > Keybinds stay through a newer zip (delete that copy to start again from the zip's keys, or add `LARP_MNK_BINDINGS=` to **Launch options** to turn mouse and keyboard off). Gimzzy has no Linux script, so under Proton it starts with the CNF settings it reads (vkd3d-proton keeping its pipelines in larp's cache, the 64 GB DirectStorage store, 60 fps, NVAPI on NVIDIA cards). The prebuilt zip's DLSS, FSR, Streamline, Direct3D 12 and SDL3 files are the same, by SHA-256, as the ones the launcher fetches or CNF ships, and its `bin\mfg\MFGUnlocker.dll` is the same as [MFG Unlocker](https://github.com/dashdogy/MFG-Unlocker)'s v1.7.3 release; Gimzzy's larp loads it at start unless F10 turns *MFG Unlocker* off. Its `larp.exe` is unsigned, so prefer the source build where you can.
- **larp-dilih (prebuilt):** RicerBoy's [DropItLikeItsHot](https://github.com/RicerBoy/DropItLikeItsHot), CNF's larp with the DILIH work and community fixes ported in. Its repository leaves out the replacement shaders, so the launcher downloads its newest release zip (`Larp-dilih-….zip`; playtest pre-releases are left out), which has them compiled. It runs as CNF's larp does, finding its shaders and `controls.ini` in the package, and under Proton it starts with CNF's Linux settings. As of 1.2.4.3, the zip's DLSS, FSR, Streamline and Direct3D 12 files are the same, by SHA-256, as the ones the launcher fetches, its SDL3 is SDL's official 3.4.22 and its Visual C++ runtime is Microsoft-signed. Its `larp.exe` is unsigned. The zip's own `larp-launcher.exe` is not used.
- **LarpCity Neo (prebuilt):** larp's team's experimental C++ edition of larp, a rewrite in progress that keeps the released larp's GPU and shader code (so the picture is meant to match it) and has had far less testing. Its build needs Microsoft's C++ compiler and its own README puts a built `larp.exe` into a release zip, so the launcher downloads its newest test release (`larpcity-neo-…-windows-nvidia-FULL.zip`, or the AMD zip on AMD cards). It runs `larp run` as CNF's larp does, with its own data folder, and starts with what its `launch.ps1` sets: 60 fps, high pipeline preload, pipelines made on a worker rather than at their first draw, adaptive triggers, automatic button prompts and the trainer. Neo is Windows only upstream; under Proton it starts with CNF's Linux settings as well and is untested. As of neo-t5, its DLSS, FSR, Direct3D 12 and Visual C++ files are the same, by SHA-256, as the ones the launcher fetches or larp ships, and its SDL3 is SDL's official 3.4.0. Its `larp.exe` is unsigned. The zip's own `LarpNeo.exe` launcher is not used. Neo problems go to [its issues](https://github.com/larpcity/larpcity-neo/issues), not larp's.
- **MiniXS:** Androtim's larp fork tuned for the lowest VRAM and RAM use on 8–16 GB NVIDIA and AMD cards. The launcher clones [its repository](https://github.com/Androtim/MiniXS) and builds `MiniXS.exe` with Cargo, its replacement shaders compiled into the program with DXC (as for CNF (larp)), and starts it with `MiniXS run`, larp's own arguments, so its console, window, Launch options and settings work as CNF's do. Under Proton it starts with CNF's Linux settings. On Windows it uses Windows' own Direct3D 12 unless `MiniXS.exe get-d3d12` has put Microsoft's Agility SDK beside it; its `nv-profile` command (NVIDIA's shader heap, as administrator) is left to you.
- **VODKA:** skuza's larp fork aimed at higher frame rates and steady VRAM, with VI-Ultrawide built in. Its team builds and tests on NVIDIA RTX cards only (they say AMD cards often crash) and needs an AVX2 CPU. The launcher clones [its repository](https://github.com/skuza-oss/vodka) and builds `vodka.exe` with Cargo, for x86-64-v3 CPUs as its team's releases are and with its replacement shaders compiled with DXC as for CNF (larp), and starts it with larp's `run` arguments, so its console, window, Launch options and settings work as CNF's do; DLSS, Streamline, DLSS Ray Reconstruction (F10's own switch), FSR and Intel's XeSS come from the launcher's downloads. **Frame rate cap** sets the most frames a second the game renders for a launch (30, 40 or 60, the 60 it starts with under Proton at first); **Game's choice** leaves it to F10's own cap. For XeSS frame generation, agree to Intel's files when the launcher asks at Install or Update, then in F10's Picture page set Upscaler to DLSS, FSR or XeSS, Frame generation to 2x and Frame generator to xess, and restart the game. Intel makes one frame for each of the game's (2x) on cards other than its own. On Windows it wants Microsoft's Direct3D 12 Agility SDK 1.620.2 in a `D3D12` folder beside `vodka.exe` (its `scripts\get-runtimes.ps1 -Components D3D12` fetches it). Its team calls Linux support experimental. Under Proton it starts with the CNF Linux settings it reads and, as its `linux/run.sh` does, keeps a log of its own (`runtime/last-run.log` in the layer's folder), since Proton can lose its output. Its own desktop launcher, which now runs on Linux too, is not built or used; its `LARP_` switches (such as `LARP_ULTRAWIDE=0` or `LARP_MFG_UNLOCKER=<path>`) go in **Launch options**.
- **larp-more-better:** a larp fork with native shader translation, DLSS Ray Reconstruction, and DLSS, FSR and Intel XeSS frame generation. The launcher clones [its repository](https://git.gtahub.st/larp-more-better/larp-more-better) (its host can be slow) and builds `larp.exe`. On an AMD Zen 5 processor it is compiled for Zen 5 (`-C target-cpu=znver5`), as the team's `larp-znver5.exe` is. The replacement shader pack and desktop launcher of its Windows release are not in the build, so the game's own shaders are translated. NVIDIA's files (Ray Reconstruction's too), AMD's and Intel's are downloaded after you agree. In F10, set Upscaler to `dlss-rr` for Ray Reconstruction and Frame generation to 2x or more; for XeSS frame generation put `LARP_XESS_FG=2` in Launch options. Its team can publish a release as a fresh Git history, which Update follows when your checkout has no commits of its own.
- **larp-more-better (prebuilt):** larp-more-better as its team builds it, for trying its releases before their source is published. Its releases are test releases (pre-releases), so the launcher downloads the newest one's whole zip (`LarpMoreBetter-….zip`) from the team's [GitHub mirror](https://github.com/larp-more-better/larp-more-better/releases), where it is one file rather than the three parts on its own site; the `-dropin` zips, which only update an older folder, are left out. The zip ships two builds: `bin\larp.exe` for any x86-64-v3 processor, and `bin\larp-znver5.exe` for AMD Zen 5 (Ryzen 9000 and later). The launcher starts the Zen 5 build on a Zen 5 processor, as the team's own launcher does, and says so in the output. Ryzen 7000 processors are AM5 too, but they are Zen 4 and get `larp.exe`. Its DLSS, frame generation, Ray Reconstruction and FSR files come with the zip, and larp-more-better finds them itself. Only Intel's XeSS files are downloaded. Its settings file `lmb.toml`, which F10 writes, is kept in the layer's runtime folder, so an update keeps it. As of 0.7.0-hotfix2, the zip's Streamline, DLSS, FSR, Direct3D 12, SDL3 and Visual C++ files are the same, by SHA-256, as the ones the launcher fetches or CNF's and larp-dilih's packages ship. Its `larp.exe` and `larp-znver5.exe` are unsigned, and the source of 0.7.0 was not yet in its repository. The zip's own `larp-launcher.exe` is not used.
- **mythical - larp:** cnf's larp with Linux tooling of its own (a Proton launcher, patched vkd3d-proton for RADV, HDR10, DualSense over HID, KBM). It lives on Radicle; the launcher clones it over HTTPS from the iris seed node. Its `build.sh` cross-builds `larp.exe` and fetches the Windows SDK, a native `d3dcompiler_47.dll` and the FSR, DLSS and Streamline files, each pinned by SHA-256; with no terminal to ask, the launcher's build accepts their licences. **Launch** runs its `start.sh` with the game folder and console: it finds a Proton itself and keeps its prefix, data, cache and logs in the build folder. `start.sh` flags (such as `--gamescope`) go in **Launch options**; its other settings are environment variables or its `options.ini`. Its repository ships prebuilt patched vkd3d-proton DLLs (vkd3d-proton 71cae091b065 with the patches in `patches/`, per its Linux guide), which the launcher did not rebuild.
- **nativ64 (Linux native):** Panzanella's native Linux port: the title's own code runs as a Linux process and larp's Direct3D 12 goes to Vulkan through a patched vkd3d-proton, with no Wine or Proton. Its `build.sh` builds everything from pinned sources (it needs meson, ninja, cmake, glslang, widl, a C/C++ compiler and Python 3.11; `./build.sh check` in the build folder names what is missing). **Launch** opens nativ64's own launcher, which reads the game folder from `~/.config/nativ64-launcher/config.toml` (`game_dir = "…"`, the folder holding `MicrosoftGame.config`); choose your card and a profile on its Settings, optionally Prepare, then Play.
- **VIctory xmem for NVIDIA:** VIctory-xmem for NVIDIA RTX cards on Linux. A Vulkan layer of its own maps the NVIDIA driver's memory at the title's addresses, so title memory is not copied every frame. It needs NVIDIA's open kernel modules (driver 615 or 620.73), Resizable BAR and a card with 12 GB or more; `run.sh doctor` in its build folder checks the machine. The build runs its `setup.sh` with `ACCEPT_MS_LICENSE=1`, as setup.sh asks for Microsoft's license for the Windows SDK and MSVC (fetched through xwin) and cannot ask without a terminal. It builds vkd3d-proton, the layer, a wineserver and VIctory, all inside the build folder; the layer is only named in `run.sh`'s environment and is never installed for other programs. It starts at 2560×1440; run.sh's and the layer's switches go in **Launch options** (`VICTORY_` entries are passed to run.sh as it expects). AMD's FSR 4 path is left out, as it needs AMD's driver files. The first launch prepares every pipeline, which takes hours on NVIDIA.
- **RAZDA4A ENGINE** (formerly RAZDA4A XEN): a Victory fork for AMD Radeon RDNA 2 or newer, tuned for 6-core CPUs and 16 GB of RAM. Its `main` branch is a prebuilt package; the launcher builds its `dev` branch's source instead. It starts with its launcher's Main profile. Its PC FSR upscaling and frame generation need AMD's FidelityFX SDK 2.4.0 DLLs, which the launcher offers to download from AMD's GitHub when it builds (3 signed files, about 83 MB, each checked against a pinned SHA-256): the same files RAZDA4A ships. Without them, add `VICTORY_FSR_PC=0` to **Launch options**. It starts as a Series S, as its launchers do. On Windows 10 it needs Microsoft's newer Direct3D 12 runtime in a `D3D12` folder beside `victory.exe`.
- **VIctory-xmem:** VIctory for AMD cards on Linux, with a patched RADV that maps the title's memory straight into the GPU. The build runs its `setup.sh`, which fetches and builds Mesa, vkd3d-proton, a wineserver for the Wine it uses (a Steam Proton it finds, else the system Wine) and VIctory, then `setup.sh fsr4` for FSR 4 (skipped with a note without a Steam Proton). It needs the tools its build names (LLVM's clang-cl, lld-link and llvm-lib, MinGW-w64 with widl, ninja, glslangValidator, make, flex, bison), `systemd-run --user` and unprivileged user namespaces. The launcher runs its `run.sh` with the game's dump folder and passes settings after the mode as `NAME=value`. The first launch prepares every pipeline before the game opens (several minutes, about 6 GiB). Its prefix, caches, saves and logs stay in its build folder's `local/`.
- **Microsoft's D3DCompiler on Linux:** Wine's own shader compiler can't build some of the title's shaders, which shows in Series S mode. For the Victory forks, the launcher fetches Microsoft's redistributable `d3dcompiler_47.dll` (about 5 MB, from the Windows SDK package on NuGet), puts it beside `victory.exe` and adds `d3dcompiler_47=n,b` to `WINEDLLOVERRIDES`. A copy you already put there is left alone, and your own `WINEDLLOVERRIDES` entries are added after the launcher's.

**Custom layers**

Detection is a best guess, so check each recipe before building. Layers on the **Install** tab are set up and tested by hand.

- **Look up** clones the repository into the data folder and reads it without running anything. It recognises Cargo, CMake, Meson, Make, .NET, Python launchers, build scripts and programs that come built.
- **Rust layers:** the launcher reads the program's command line (clap, or a hand-parsed one), picks the command that starts a title (`play`, `run` and the like) and lists its other switches as hints for Launch options. It also detects the console choice (a `--console` option), `--set`-style settings, the shader warm-up (`shaders`, `warm`, `translate --cache`) and the Windows target from `rust-toolchain.toml`.
- **VIctory-style layers:** the in-game F1 menu is noted and left to set the game settings. The layer's settings prefix (`VICTORY_`, `DARNER_` or a new one), its cache and data folders, and NVIDIA's DLSS and AMD's FidelityFX files are detected too.
- **Launch scripts:** the `.cmd`, `.bat`, `.ps1` or `.sh` that plays (by its name) gives the switches the layer starts with; Launch options win over them.
- **Before you build:** the review window lists what was found and what was guessed, plus what the repository runs or downloads while it builds, programs it comes with and other repositories it pulls in. It also flags common signs of malware (encoded PowerShell, `curl | sh`, Defender changes, autostart entries, browser or wallet data). These are quick text checks, not a security review: building runs the repository's code, so only add layers from people you trust. A warning has to be acknowledged before **Save and build**.
- **Editing:** every field of the recipe can be changed: build tools, build steps, the program (a pattern such as `build/**/layer.exe` works), the launch and warm-up commands, the settings prefix and the branch. **Edit everything as JSON…** opens the whole layer, its launch settings included. **Look up again** reads the repository afresh. Custom layers are saved in `custom/` in the data folder.

**Saves**

- **Where saves are:** each layer's own data folder (`runtime/data` in its build, or `local/data` for VIctory-xmem and VIctory xmem for NVIDIA), one folder per title ID.
- **Game settings stay put:** a save is the title's `saves` and `storage` folders. The game's own settings container is never copied, so each layer keeps its own.
- **Backups:** every restore, copy, import and shared-save sync backs up the save it replaces first, under `saves/backups/` in the data folder. The last 20 automatic backups of each save are kept; **Back up** makes ones that are never pruned.
- **Sharing:** when you launch a layer, the launcher first brings in the copy of each shared title that another layer changed since the last sync. If more than one layer changed it, nothing is copied: the Saves page asks you to pick the save to keep. Close the game before changing its saves; Darner and larp can restart themselves, so a game may still be running after its launch shows as ended.

**Launching and warming up**

- **Launch arguments** go to the layer. Arguments after `--` go to the game.
- **Warm-up progress:** the Victory forks report a running count without a total. On Linux, the warm-up runs through Proton's `runinprefix` so its progress reaches the launcher.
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

**Adding a layer:** add a `Project` with a `Recipe` per OS to [`catalog.py`](src/sunset_launcher/catalog.py). A recipe lists the required tools, build steps, the artifact, the launch command, the runtime, the settings it starts with (`launch_env`, from its upstream launcher) and its consoles (`console_modes`, with `console_args` or `console_env` where the console is not a `--console` option). Game settings stay in the layer's own menu.

## 📄 License and credits

MIT licensed. Release bundles include Qt, PySide6 and CPython under their own licenses; see `THIRD_PARTY_NOTICES.txt` in the download. The banner photo is [*Miami Sunset*](https://commons.wikimedia.org/wiki/File:Miami_Sunset_\(45863661094\).jpg) by Joe deSousa, released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
