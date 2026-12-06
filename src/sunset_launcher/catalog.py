"""Upstream build and launch recipes for the launcher library."""

import os
from dataclasses import dataclass, replace
from typing import Literal

# Logical processors: some upstream launchers tune by them.
_CPUS = os.cpu_count() or 0


@dataclass(frozen=True)
class Step:
    command: tuple[str, ...]
    label: str
    working_directory: str = "{repo}"


@dataclass(frozen=True)
class Recipe:
    dependencies: tuple[str, ...]
    steps: tuple[Step, ...]
    artifact: str
    command: tuple[str, ...]
    runtime: Literal["proton", "native", "managed"]
    requirements: tuple[str, ...] = ()
    working_directory: str = "{repo}"
    prepared_wine_env: tuple[tuple[str, str], ...] = ()
    launch_note: str = ""
    launch_url: str = ""
    rust_target: str = ""
    needs_dxc: bool = False
    needs_xwin_sdk: bool = False
    companion_outputs: tuple[str, ...] = ()
    # Folders named to the layer by a variable: under the layer's runtime folder, or "{repo}/..." in its source.
    launch_paths: tuple[tuple[str, str], ...] = ()
    # "xcl", "tuxbox", or a VIctory-style program's name (victory, darner, ...), whose <NAME>_CACHE_DIR it sets.
    shader_cache: str | None = None
    # Shown in the Launch options field. {options} in command marks where its arguments go.
    options_hint: str = ""
    launch_env: tuple[tuple[str, str], ...] = ()
    # More of the same for one graphics card vendor ("nvidia" or "amd"), as the layer's own launch script picks them.
    gpu_env: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()
    # Console models a run can present, default first: "auto", "series-x" or "series-s". A layer takes the
    # choice as {console_mode} in its command, or through console_env with console_env_values per mode.
    console_modes: tuple[str, ...] = ()
    console_env: str = ""
    console_env_values: tuple[tuple[str, str], ...] = ()
    # Arguments a console mode adds before Launch options' own (TuxBox's `--graphics-profile series-s`).
    console_args: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # Where the layer keeps its titles' data (`<title id>/saves`), for the Saves page, when its launch_paths have no
    # <PREFIX>DATA_DIR: a path under the project's runtime folder, or "{repo}/..." in its checkout.
    saves_dir: str = ""
    # Shader warm-up runs like `command`, through the same runtime and cache settings, so a launch
    # finds what it made. {game_dir} is the game's folder and {options} takes the worker count.
    warmup: tuple[str, ...] = ()
    warmup_jobs_arg: str = ""
    warmup_jobs_env: tuple[str, ...] = ()
    # What the upstream command reports: an overall total, a total per game file, a running count, or nothing.
    warmup_progress: Literal["total", "file", "count", "none"] = "none"
    # A second warm-up command: the GPU pipelines earlier runs recorded, made ahead so a run does not stop for
    # them. It takes much longer than the shaders, so only a warm-up the user starts runs it, not one before a launch.
    warmup_pipelines: tuple[str, ...] = ()
    # A launch command that replaces the VICTORY_* environment with its own takes its settings as arguments:
    # launch_env and Launch options' VICTORY_* entries are passed as `<settings_arg> NAME=VALUE` before {options}.
    settings_arg: str = ""
    # What the layer's own switches begin with: settings_arg passes these, and the layer's run-time folders and
    # NVIDIA's files are named by them. Darner (VIctory-NVIDIA renamed) uses DARNER_.
    setting_prefix: str = "VICTORY_"
    # A launch script that clears VICTORY_* itself and takes settings as bare NAME=VALUE words after its mode: the
    # same settings go there, for a warm-up as well as a launch.
    settings_words: bool = False
    # Environment the layer reads before it applies its settings: always passed as environment, never as settings_arg.
    run_env: tuple[tuple[str, str], ...] = ()
    # Under Proton: Microsoft's D3DCompiler beside the artifact, loaded over Wine's own (d3dcompiler_47=n,b).
    native_d3dcompiler: bool = False
    # NVIDIA's Streamline and DLSS files, fetched after the user agrees and named by VICTORY_STREAMLINE_DIR.
    streamline: bool = False
    # With streamline: also DLSS Ray Reconstruction's two files, fetched with the others.
    ray_reconstruction: bool = False
    # AMD's FidelityFX DLLs (FSR upscaling and frame generation), fetched after the user agrees and named by
    # <setting_prefix>FIDELITYFX_DIR.
    fidelityfx: bool = False
    # The variables that name the folders of NVIDIA's and AMD's fetched files, when not <setting_prefix>STREAMLINE_DIR
    # and <setting_prefix>FIDELITYFX_DIR (larp loads DLSS's and FSR's own DLLs from LARP_DLSS_PATH and LARP_FSR_PATH).
    streamline_env: str = ""
    fidelityfx_env: str = ""


def launch_settings(recipe: Recipe, vendor: str) -> tuple[tuple[str, str], ...]:
    """The settings a layer starts with: its own, then those for this graphics card's vendor."""
    return (*recipe.launch_env, *dict(recipe.gpu_env).get(vendor, ()))


@dataclass(frozen=True)
class Project:
    key: str
    name: str
    description: str
    repository: str
    setup_url: str
    recipes: dict[str, Recipe]
    game_input: Literal["file", "either"]
    accent: str
    upstream_unavailable: str = ""
    # Earlier upstream addresses. A checkout still pointing at one is moved to `repository`.
    previous_repositories: tuple[str, ...] = ()
    # The branch to build when it is not the repository's default one; updates follow that branch.
    branch: str = ""
    # A layer handed out as a zip rather than a repository: the folder its source has in the extracted zip. Install
    # asks for the extracted folder and imports every project of the same bundle_name from it into a local checkout.
    bundle: str = ""
    bundle_name: str = ""
    # The file that marks the layer's folder in the zip. Any other than Cargo.toml is the layer's own, so a folder
    # holding it is taken whatever its name (a zip without a top folder is extracted to a folder of any name).
    bundle_marker: str = "Cargo.toml"
    # Added by the user from its address on the Custom page, and saved in the data folder.
    custom: bool = False


# XCL passes everything after the game path to the game. It reads its own settings from the environment.
XCL_LAUNCH = ("{artifact}", "run", "{game}", "{options}")
XCL_OPTIONS = "e.g. XCL_NETWORK=1 DXVK_HUD=fps · other arguments go to the game"
XCL_WINDOWS_OPTIONS = "e.g. XCL_NETWORK=1 · other arguments go to the game"

# `xcl shaders --precompile` fills the DXIL cache a run reads, and --pipelines the driver's pipeline cache.
# XCL reads the console from the title's files unless XCL_DEVICE_TYPE overrides it.
XCL_CONSOLE = dict(
    console_modes=("auto", "series-x", "series-s"),
    console_env="XCL_DEVICE_TYPE",
    console_env_values=(("series-x", "anaconda"), ("series-s", "lockhart")),
)
XCL_WARMUP = dict(
    warmup=("{artifact}", "shaders", "{game_dir}", "--precompile", "--pipelines"),
    warmup_jobs_env=("XCL_DXC_THREADS",),
    warmup_progress="total",
)

XCL_RECIPES = {
    "linux": Recipe(
        dependencies=("cargo",),
        steps=(
            Step(
                (
                    "cargo", "build", "--locked", "--release", "--workspace",
                    "--target", "x86_64-pc-windows-gnu", "--target-dir", "target",
                ),
                "Cross-compile XCL for Windows",
            ),
        ),
        artifact="target/x86_64-pc-windows-gnu/release/xcl.exe",
        command=XCL_LAUNCH,
        runtime="proton",
        requirements=(
            "Install Rust with rustup and add the target with "
            "rustup target add x86_64-pc-windows-gnu.",
            "Install the POSIX-thread MinGW-w64 x86-64 toolchain. If needed, set "
            "CARGO_TARGET_X86_64_PC_WINDOWS_GNU_LINKER to x86_64-w64-mingw32-gcc-posix.",
            "Place the same-release Microsoft DXC DLLs, dxcompiler.dll and dxil.dll, beside xcl.exe.",
        ),
        prepared_wine_env=(
            ("WINEDLLOVERRIDES", "d3d12,d3d12core,dxgi,d3d11,d3d10core=n,b"),
            ("VKD3D_CONFIG", "ignore_shared_fence"),
            ("XCL_NETWORK", "0"),
            ("WINEDEBUG", "-all"),
        ),
        options_hint=XCL_OPTIONS,
        launch_note="Stock Proton can fail before rendering. Under Wine prefix, you can select a dedicated "
        "prefix with DXVK and an XCL-compatible vkd3d-proton build.",
        rust_target="x86_64-pc-windows-gnu",
        shader_cache="xcl",
        **XCL_WARMUP,
        **XCL_CONSOLE,
    ),
    "windows": Recipe(
        dependencies=("cargo",),
        steps=(
            Step(
                ("cargo", "build", "--locked", "--release", "--workspace", "--target-dir", "target"),
                "Build XCL for Windows",
            ),
        ),
        artifact="target/release/xcl.exe",
        command=XCL_LAUNCH,
        runtime="native",
        options_hint=XCL_WINDOWS_OPTIONS,
        requirements=(
            "Install Rust with the x64 MSVC toolchain, Visual Studio C++ Build Tools and the Windows SDK.",
            "XCL requires a D3D12 GPU with mesh shaders and Shader Model 6.6, DXC and Windows Gaming Services.",
        ),
        shader_cache="xcl",
        **XCL_WARMUP,
        **XCL_CONSOLE,
    ),
}


# Victory accepts its flags anywhere and passes arguments after -- to the title.
VICTORY_LAUNCH = ("{artifact}", "run", "{game}", "--console", "{console_mode}", "--execute", "{options}")
# Victory and its forks default to Series X.
VICTORY_CONSOLES = ("series-x", "series-s")
VICTORY_OPTIONS = "e.g. --unimplemented zero · put -- before arguments for the game"

# `victory translate --cache` is upstream's warm-up. Its --pipelines step is left out: under Proton
# it has no pipeline library to keep pipelines in, and it aborts with exit code 3.
VICTORY_WARMUP = dict(
    warmup=("{artifact}", "translate", "{game_dir}", "--cache", "{options}"),
    warmup_jobs_arg="--jobs",
    warmup_progress="file",
)
# Cool Fox and its successors translate every shader with `victory shaders` and report a running count.
FORK_WARMUP = dict(
    warmup=("{artifact}", "shaders", "{game_dir}", "{options}"),
    warmup_jobs_arg="--jobs",
    warmup_progress="count",
    # `victory warm`: every pipeline earlier runs wrote down, made in processes of its own. It keeps what it made
    # per translator and driver, so a later one adds only new pipelines until an update changes the translator.
    warmup_pipelines=("{artifact}", "warm", "{options}"),
)

VICTORY_RECIPES = {
    "linux": Recipe(
        dependencies=("cargo", "cargo-xwin", "clang-cl", "lld-link"),
        steps=(
            Step(
                (
                    "cargo", "xwin", "build", "--locked", "--release", "--target",
                    "x86_64-pc-windows-msvc", "--target-dir", "target", "-p", "victory",
                ),
                "Cross-compile Victory for Windows",
            ),
        ),
        artifact="target/x86_64-pc-windows-msvc/release/victory.exe",
        command=VICTORY_LAUNCH,
        runtime="proton",
        requirements=(
            "Install Rust with rustup, then install LLVM with clang-cl and lld-link.",
            "Run cargo install --locked cargo-xwin. The repository selects its own Rust toolchain and Windows target.",
        ),
        options_hint=VICTORY_OPTIONS,
        launch_note="Linux compatibility is experimental.",
        rust_target="x86_64-pc-windows-msvc",
        shader_cache="victory",
        **VICTORY_WARMUP,
        console_modes=VICTORY_CONSOLES,
        # Wine's compiler cannot build some of the title's shaders, which shows in Series S mode.
        native_d3dcompiler=True,
    ),
    "windows": Recipe(
        dependencies=("cargo",),
        steps=(
            Step(
                ("cargo", "build", "--locked", "--release", "--target-dir", "target", "-p", "victory"),
                "Build Victory for Windows",
            ),
        ),
        artifact="target/release/victory.exe",
        command=VICTORY_LAUNCH,
        runtime="native",
        requirements=("Install Rust with rustup, Visual Studio C++ Build Tools and the Windows SDK.",),
        options_hint=VICTORY_OPTIONS,
        shader_cache="victory",
        **VICTORY_WARMUP,
        console_modes=VICTORY_CONSOLES,
    ),
}


TUXBOX_STEPS = (
    Step(("{python}", "-m", "venv", "{venv}"), "Set up the TuxBox Python environment"),
    Step(
        ("{venv_python}", "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"),
        "Install TuxBox Python dependencies",
    ),
    Step(("{venv_python}", "build.py"), "Build TuxBox providers and the Lanes demo"),
)
# TuxBox passes everything after the game path to the game, so its options come first.
TUXBOX_LAUNCH = ("{venv_python}", "tuxbox.py", "run", "{options}", "{game}")
TUXBOX_OPTIONS = "e.g. --app-id <Id> --log-file <path>"

TUXBOX_ARTIFACT = "build/lanes/lanes.exe"
TUXBOX_PROVIDERS = (
    "build/xmem-smoke/xmem.dll", "build/xmem-smoke/tuxbox_xhttp.dll",
    "build/d3d12-smoke/d3d12_xs.dll", "build/xg-provider/xg_xs.dll",
    "build/xapu/xapu.dll", "build/xapu/chad.dll", "build/acphal/AcpHal.dll",
    "build/xcrdapi/xcrdapi.dll", "build/gameinput/GameInput.dll",
    "build/xgameruntime/xgameruntime.dll", "build/bvh/XboxBvhBuilder.dll",
    "build/dxc-utils/dxcompiler_xs.dll",
    "build/lanes/xmem.dll", "build/lanes/tuxbox_xhttp.dll",
    "build/lanes/d3d12_xs.dll", "build/lanes/GameInput.dll",
)
TUXBOX_RUST = "Install Rust 1.95 or newer and run rustup target add x86_64-pc-windows-msvc."
TUXBOX_DXC = "Install Microsoft's dxc on PATH or set DXC to its executable."
TUXBOX_STAGING = "Some titles need the built providers staged in a working copy before launching."
TUXBOX_LAUNCH_GUIDE = "https://github.com/brcly/TuxBox/blob/main/examples/lanes/README.md#build-and-play"
TUXBOX_RECIPES = {
    "linux": Recipe(
        dependencies=("cargo", "clang-cl", "lld-link"),
        steps=TUXBOX_STEPS,
        artifact=TUXBOX_ARTIFACT,
        command=TUXBOX_LAUNCH,
        runtime="managed",
        requirements=(
            TUXBOX_RUST,
            "Install clang-cl, lld-link and Python's venv support. Run cargo install --locked cargo-xwin "
            "and cargo xwin cache xwin --xwin-arch x86_64 once, or set XWIN_SDK_ROOT to an existing xwin tree.",
            TUXBOX_DXC,
            "For launch, install umu-run, Steam's Proton Experimental, a C compiler and Vulkan headers.",
        ),
        launch_note=f"TuxBox manages Proton on Linux. {TUXBOX_STAGING}",
        options_hint=TUXBOX_OPTIONS,
        launch_url=TUXBOX_LAUNCH_GUIDE,
        # Its --graphics-profile: the packaged settings (a Series X), or Series S mode in a temporary prefix copy.
        console_modes=VICTORY_CONSOLES,
        console_args=(("series-x", ("--graphics-profile", "packaged")), ("series-s", ("--graphics-profile", "series-s"))),
        rust_target="x86_64-pc-windows-msvc",
        needs_dxc=True,
        needs_xwin_sdk=True,
        companion_outputs=TUXBOX_PROVIDERS,
        shader_cache="tuxbox",
        # TuxBox prepares shaders with its own per-title profiles and reports no counts.
        warmup=("{venv_python}", "tuxbox.py", "run", "--prepare-only", "{game}"),
    ),
    # TuxBox targets Linux. Windows users can run the upstream project directly.
}


VICTORY_LAUNCH_PATHS = (("VICTORY_CACHE_DIR", "cache"), ("VICTORY_DATA_DIR", "data"))


# The original codec-d/cool_fox repository is unavailable. This mirror has the same history.
COOL_FOX_REPOSITORY = "https://github.com/DoubleGhosty/cool_fox"
COOL_FOX_PREVIOUS = ("https://github.com/codec-d/cool_fox",)
# Upstream's launchers, each a preset of renderer switches (they set what is not set yet; the cache and log folders
# are the launcher's). Play-VIctory.cmd: pareto-residency for 8 GB and up, with NVIDIA's async submission paths off
# (with THIN the head skin is not drawn, JOIN_PARTS repeats video frames), or its "fast" mode, which turns them on.
def _env(text: str) -> tuple[tuple[str, str], ...]:
    return tuple(tuple(pair.split("=", 1)) for pair in text.split())


COOL_FOX_STANDARD = _env(
    "VICTORY_AMBIENT_AIR=1.5 VICTORY_TEXTURE_NO_WAIT=1 VICTORY_WIDE_BACK=1 VICTORY_CARD_REHASH_RUNS=1 "
    "VICTORY_JOIN_COPIES=1 VICTORY_INDIRECT_WINDOW=1 VICTORY_RELAY_COPY=1 VICTORY_CARD_STEPS=2 VICTORY_INDIRECT_BATCH=2 "
    "VICTORY_MAP_THREADS=1 VICTORY_CARD_AWAKE=1 VICTORY_SHOW_AFTER=1 VICTORY_AMBIENT=constant:0.8 VICTORY_TEXTURE_GUARD=0 "
    "VICTORY_THIN=0 VICTORY_JOIN_PARTS=0 VICTORY_PORT_GUARD=1 VICTORY_PORT_JOURNAL=1 VICTORY_PORT_CONSTANTS=0 "
    "VICTORY_PORT_CBV=0 VICTORY_LIBRARY_STORE_LATER=1 VICTORY_PIPELINE_WAIT_MS=0 VICTORY_UPLOAD_AHEAD=1 "
    "VICTORY_LEVELS_ON_DEMAND=1 VICTORY_CARD_BUFFERS_MIN_KB=64 VICTORY_POKE=b99f876b74d4a77f@71b6330:1 VICTORY_LOG=warn"
)
COOL_FOX_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build Cool Fox"),),
        command=("{artifact}", "run", "{game}", "--console", "{console_mode}", "--execute", "{options}"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        launch_env=COOL_FOX_STANDARD,
        **FORK_WARMUP,
        # Upstream starts Series X: on an 8 GB card Series S leaves out faces and skin.
        console_modes=VICTORY_CONSOLES,
        options_hint="e.g. VICTORY_PORT_CONSTANTS=1 · put -- before arguments for the game",
        launch_note=(
            "Uses the switches of upstream's Play-VIctory launcher."
            + (" Proton launch is experimental." if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


# Broadside-RT, called VIctory-NVIDIA-RT until its repository was renamed (same history).
NVIDIA_RT_REPOSITORY = "https://github.com/Kemerd/Broadside-RT"
# PLAY.cmd only builds `victory.exe play` arguments, so the launcher runs `play` itself. `play` sets its own
# switches and drops other VICTORY_* variables, so the preset goes in as --set. Resolution, DLSS, frame
# generation, HDR and the console are left to the in-game F1 menu, which saves them.
# PLAY.cmd's "fast" speed setting, its recommended one.
NVIDIA_RT_FAST = (
    ("VICTORY_PIPELINE_WAIT_ONCE", "1"), ("VICTORY_PIPELINE_WAIT_BACKLOG", "64"),
    ("VICTORY_PIPELINE_SLOW_WORKERS", "8"), ("VICTORY_TEXTURE_LOOK_ONCE", "1"), ("VICTORY_TEXTURE_READ_AHEAD", "1"),
    ("VICTORY_STAGING_NO_ZERO", "1"), ("VICTORY_SEND_COPIED_FIND", "1"), ("VICTORY_FILES_BUFFERED", "1"),
    ("VICTORY_MEMORY_FRESH", "1"), ("VICTORY_MEMORY_ARENAS_AHEAD", "1"), ("VICTORY_MEMORY_QUIET", "1"),
    ("VICTORY_MEMORY_LAND_SENT", "1"), ("VICTORY_MEMORY_ASK_RUNS", "1"), ("VICTORY_MEMORY_LEAN", "1"),
    ("VICTORY_MEMORY_DIRTY", "1"), ("VICTORY_MEMORY_BUFFER_FAULTS", "1"), ("VICTORY_MEMORY_FAULT_PAGES", "40000"),
    ("VICTORY_REFRESH_PROBE_US", "300"), ("VICTORY_DECLARE_ACROSS_LISTS", "1"), ("VICTORY_REFRESH_PROBE_TEXTURES", "1"),
    ("VICTORY_REFRESH_SPLIT", "1"), ("VICTORY_WAIT_SPLIT", "1"), ("VICTORY_DSTORAGE_STATS", "1"),
    ("VICTORY_PIPELINE_PIECES", "1"), ("VICTORY_PIPELINE_PIECES_REFUSE_UNTRANSLATED", "1"),
    ("VICTORY_PIPELINE_PIECES_ONLY", "graphics"), ("VICTORY_REFRESH_SET", "1"), ("VICTORY_TITLE_WRITE_RANGE", "1"),
    ("VICTORY_UNDER_PARTS", "1"), ("VICTORY_SEND_THREAD", "1"),
)


def bare_setting(var: str, *prefixes: str) -> str:
    """A switch's name without the layer's prefix (VICTORY_ or DARNER_ unless others are given)."""
    for prefix in prefixes or ("VICTORY_", "DARNER_"):
        if var.startswith(prefix):
            return var.removeprefix(prefix)
    return var


_bare = bare_setting


# The console, like everything else, is the F1 menu's: its saved CONSOLE row wins over `play --series-s`.
# PLAY.cmd's loading fix, always on.
NVIDIA_RT_LAUNCH_ENV = (("VICTORY_PIPELINE_SAMPLER_TABLE", "1"),)
NVIDIA_RT_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build Broadside-RT"),),
        command=("{artifact}", "play", "{game}", "{options}"),
        settings_arg="--set",
        streamline=True,
        ray_reconstruction=True,
        # The first start of a new build plays briefly, then restarts itself through PowerShell, which Proton
        # does not have: the game would just close. A later start runs at full speed anyway.
        launch_env=NVIDIA_RT_LAUNCH_ENV + NVIDIA_RT_FAST
        + ((("VICTORY_WARMUP_RESTART", "0"),) if host == "linux" else ()),
        launch_paths=(("VICTORY_CACHE_DIR", "cache"), ("VICTORY_DATA_DIR", "data")),
        # Proton reports Windows 10, and `play` then offers Microsoft's Direct3D 12 runtime for Windows 10's own,
        # which cannot run the game's shaders. Proton's Direct3D 12 is vkd3d-proton (shader model 6.9 on an RTX 5070),
        # which neither needs nor loads it. The fork's own stand-in for the version skips the offer; its shader
        # model check still runs. A Windows 11 build number.
        # Proton's NVAPI has no NvAPI_D3D_SetReflexSync, so with frame generation Streamline logs an error for it
        # every frame (tens of thousands a session). `streamline=off` drops Streamline's own messages only; the
        # fork's lines about it, such as "DLSS loaded", stay. VICTORY_LOG=info in Launch options brings them back.
        run_env=(("VICTORY_WINDOWS_BUILD", "22631"), ("VICTORY_LOG", "info,streamline=off")) if host == "linux" else (),
        **FORK_WARMUP,
        console_modes=(),
        options_hint="e.g. VICTORY_X=1 · other play arguments",
        launch_note=(
            "Settings are the F1 menu's. "
            + "DLSS and frame generation use NVIDIA's files, which the launcher offers to download when it builds. "
            + ("The first start after a build runs slowly; start it again. F1 changes that restart the game "
               "close it under Proton instead, so start it again." if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


# The VIctory-NVIDIA forks' recipe (TUFF, Miranda, victory-fork, Whiplash NVIDIA). VIctory-NVIDIA itself is Darner now.
VICTORY_NVIDIA_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build VIctory-NVIDIA"),),
        command=("{artifact}", "play", "{game}", "{options}"),
        settings_arg="--set",
        streamline=True,
        launch_paths=(("VICTORY_CACHE_DIR", "cache"), ("VICTORY_DATA_DIR", "data")),
        # As for Broadside-RT: a Windows 11 build so `play` does not offer Windows 10's Direct3D runtime, and
        # Streamline's per-frame Reflex Sync errors, which Proton's NVAPI cannot answer, kept out of the log.
        run_env=(("VICTORY_WINDOWS_BUILD", "22631"), ("VICTORY_LOG", "info,streamline=off")) if host == "linux" else (),
        **FORK_WARMUP,
        console_modes=(),
        options_hint="e.g. VICTORY_X=1 · other play arguments",
        launch_note=(
            "Settings are the F1 menu's. "
            + "DLSS and frame generation use NVIDIA's files, which the launcher offers to download when it builds. "
            + "With frame generation on or ready, the first start of a new build makes every shader before the game "
              "starts. "
            + ("F1 changes that restart the game close it under Proton instead, so start it again."
               if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


DARNER_REPOSITORY = "https://git.gtahub.st/TrustNo1/Darner"
# Codeberg and then CodeFloe took it down (December 2026); the same history goes on at git.gtahub.st, which its
# own update check names.
DARNER_PREVIOUS = ("https://github.com/trustno1-coder/VIctory-NVIDIA", "https://codeberg.org/TrustNo1-Coder/Darner",
                   "https://codefloe.com/TrustNo1/Darner")
# VIctory-NVIDIA, renamed after its GitHub repository was taken down: darner.exe, DARNER_ switches,
# %LOCALAPPDATA%\darner, and a new history of its own. At its first start it moves %LOCALAPPDATA%\victory there and
# takes VICTORY_ switches as DARNER_ ones where those are unset; the launcher passes the new names, since `play` sets
# its own DARNER_ defaults, which an old name would not override.


NVIDIA_RECIPES = {
    host: replace(
        recipe,
        steps=(Step(
            tuple("darner" if part == "victory" else part for part in recipe.steps[0].command), "Build Darner",
            recipe.steps[0].working_directory,
        ),),
        artifact=recipe.artifact.replace("/victory.exe", "/darner.exe"),
        setting_prefix="DARNER_",
        shader_cache="darner",
        launch_paths=(("DARNER_CACHE_DIR", "cache"), ("DARNER_DATA_DIR", "data")),
        run_env=tuple((f"DARNER_{_bare(key)}", value) for key, value in recipe.run_env),
        options_hint="e.g. DARNER_X=1 · other play arguments",
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}


TUFF_REPOSITORY = "https://github.com/GamingCommunityCC/VIctory-TUFF"
# The fork's recommended start: a frame waits at most 25 ms for pipelines being made, not 500.
TUFF_LAUNCH_ENV = (("VICTORY_PIPELINE_WAIT_MS", "25"),)
TUFF_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build VIctory-TUFF"),),
        launch_env=TUFF_LAUNCH_ENV,
        # Streamline's per-frame Reflex Sync errors under Proton, as for VIctory-NVIDIA. This fork has no
        # VICTORY_WINDOWS_BUILD, and no Windows 10 Direct3D runtime to offer.
        run_env=(("VICTORY_LOG", "info,streamline=off"),) if host == "linux" else (),
        options_hint="e.g. VICTORY_ASYNC_AB=30 · other play arguments",
        launch_note=(
            "Settings are the F1 menu's. "
            + "Pipelines wait at most 25 ms, as the fork recommends (VICTORY_PIPELINE_WAIT_MS in Launch options "
              "changes it). "
            + "DLSS and frame generation use NVIDIA's files, which the launcher offers to download when it builds."
            + (" F1 changes that restart the game close it under Proton instead, so start it again."
               if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}


FOXHOUND_REPOSITORY = "https://github.com/readmet3xt-lab/foxhound"
# The Victory fork VIctory-NVIDIA and its forks come from, tuned for NVIDIA RTX. It has no `victory play`: its own
# launcher (Foxhound.exe, launcher/Launcher.cs) sets these switches, the ones tested on an RTX 4070 SUPER, and starts
# `victory run <exe> --console <profile> --execute`, at 1440p on Series X with DLSS balanced, full screen, as that
# launcher starts. Launch options change the rest.
FOXHOUND_LEAVE_OUT = "02384a60fda6f2d0,731a39171b568298"
FOXHOUND_LAUNCH_ENV = (
    ("VICTORY_THIN", "1"), ("VICTORY_JOIN_PARTS", "8"), ("VICTORY_RELAY", "2"), ("VICTORY_RELAY_COPY", "1"),
    ("VICTORY_WIDE_BACK", "1"), ("VICTORY_CARD_REHASH_RUNS", "1"), ("VICTORY_JOIN_COPIES", "1"),
    ("VICTORY_CARD_STEPS", "2"), ("VICTORY_CARD_AWAKE", "1"), ("VICTORY_CARD_BUFFERS_MIN_KB", "64"),
    ("VICTORY_INDIRECT_WINDOW", "1"), ("VICTORY_INDIRECT_BATCH", "2"), ("VICTORY_UPLOAD_AHEAD", "1"),
    ("VICTORY_SHOW_AFTER", "1"), ("VICTORY_MAP_THREADS", "1"), ("VICTORY_WC_NO_BACK", "1"),
    ("VICTORY_WC_NO_BACK_MIN_KB", "1024"), ("VICTORY_SOFT_VIEWS", "copies"), ("VICTORY_TEXTURE_POOL", "1"),
    ("VICTORY_RIPE_BLOCKS", "0"), ("VICTORY_TEXTURE_NO_WAIT", "1"), ("VICTORY_TEXTURE_CATCHUP", "0"),
    ("VICTORY_TEXTURE_STAGE_MS", "16"), ("VICTORY_LEVELS_ON_DEMAND", "0"), ("VICTORY_PRELUDE_UPLOADS", "1"),
    ("VICTORY_SHOW_NEW_LATER", "1"), ("VICTORY_POOL_SMALL", "0"), ("VICTORY_TABLED_REREAD", "1"),
    ("VICTORY_QUEUE_HOST_TEXTURES", "0"), ("VICTORY_TEXSPK_PASS_MS", "8"), ("VICTORY_PASSES_HOT", "1"),
    ("VICTORY_FAULT_UNLOCKED", "1"), ("VICTORY_STORE_BESIDE", "1"), ("VICTORY_GUARD_HOT", "50"),
    ("VICTORY_HEAP_SYNC_FIRST", "1"), ("VICTORY_SYNC_IN_PLACE", "1"), ("VICTORY_SPANS_QUICK", "1"),
    ("VICTORY_SYNC_FINE", "1"), ("VICTORY_HEAP_SYNC_AT_SUBMIT", "1"), ("VICTORY_HELPER_PRIORITY", "1"),
    ("VICTORY_AMBIENT", "0.8"), ("VICTORY_AMBIENT_AIR", "1.5"), ("VICTORY_AMBIENT_SPECULAR", "1"),
    ("VICTORY_EARLY_DEPTH", "1"), ("VICTORY_LEAVE_OUT", FOXHOUND_LEAVE_OUT), ("VICTORY_PIPELINE_BOOK", "1"),
    # v0.8.2: the next submission prepared while one is sent, the write watch asked beside the first steps, card
    # steps' slots on the sender.
    ("VICTORY_SUBMIT_SPLIT", "1"), ("VICTORY_ASK_FIRST", "1"), ("VICTORY_OFF_LINE", "1"),
    ("VICTORY_DLSS", "1"), ("VICTORY_DLSS_MODE", "balanced"), ("VICTORY_DISPLAY", "fullscreen"), ("VICTORY_LOG", "info"),
)
FOXHOUND_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build foxhound"),),
        command=("{artifact}", "run", "{game}", "--console", "{console_mode}", "--execute", "{options}"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        **FORK_WARMUP,
        launch_env=FOXHOUND_LAUNCH_ENV,
        streamline=True,
        console_modes=VICTORY_CONSOLES,
        # 1440p output needs Series X: `victory run` refuses it on Series S.
        console_env="VICTORY_NATIVE_1440P",
        console_env_values=(("series-x", "1"),),
        options_hint="Put -- before arguments for the game",
        launch_note=(
            "Uses the switches foxhound's own launcher sets, at 1440p on Series X. DLSS uses NVIDIA's files, which the launcher offers to download when it "
            "builds." + (" Proton launch is experimental." if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


RAZDA4A_REPOSITORY = "https://github.com/crossducking/RAZDA4A-ENGINE"
# RAZDA4A ENGINE (formerly RAZDA4A XEN): a VIctory fork for AMD Radeon RDNA2 or newer on 16 GB PCs. Its main branch is
# a prebuilt package; the launcher builds the dev branch's source instead. Its RAZDA4A XEN.bat (and the .NET launcher
# beside it) clears VICTORY_*, sets the switches below and starts `victory run --console series-s <exe> --execute`;
# Launch options change its settings window's switches. Its PC FidelityFX (FSR) upscaling and frame
# generation load AMD's signed DLLs, which the launcher fetches from AMD with the user's agreement.
RAZDA4A_LAUNCH_ENV = _env(
    "VICTORY_LOG=warn,victory_gpu::host=info,victory_gpu::pipeline=info "
    "VICTORY_AMBIENT=0.75 VICTORY_AMBIENT_AIR=1.5 VICTORY_AMBIENT_REFLECT=1.0 VICTORY_SCALAR_SPLITS=0 "
    "VICTORY_SHOW_AFTER=1 VICTORY_KEEP_SHOWN=2 VICTORY_TEXTURE_AWAY_MS=10000 VICTORY_TEXTURE_NO_WAIT=1 "
    "VICTORY_TEXTURE_LOOK_MS=350 VICTORY_SKIP_PIPELINES=240cb516c1af0bc3 "
    "VICTORY_FIDELITYFX_FRAMEGEN=0 VICTORY_FRAMEGEN_AHEAD=1 VICTORY_SUBMIT_FRAMES=2 VICTORY_FRAMEGEN_EMA=1 "
    "VICTORY_FRAMEGEN_HUDLESS=1 VICTORY_ALLOW_TEARING=1 VICTORY_VSYNC=0 VICTORY_FRAME_INTERVAL_MS=0 "
    "VICTORY_TITLE_FPS=60 VICTORY_FILE_PHYSICAL=0 VICTORY_STAGING_BAR=0 VICTORY_STAGE3_UNPIN_AFFINITY=1 "
    "VICTORY_LANE_CORE=1 VICTORY_HEAP_RECHECK=0 VICTORY_WC_NO_BACK=1 VICTORY_WC_KEEP_STORES=1 "
    "VICTORY_WC_NO_BACK_MIN_KB=256 VICTORY_JOIN_PARTS=12 VICTORY_THIN=1 VICTORY_THIN_THREADS=5 "
    "VICTORY_LAND_THREADS=2 VICTORY_LAND_SKIP=1 VICTORY_WIDE_BACK=1 VICTORY_WIDE_SPIN=0 VICTORY_HELPER_PRIORITY=1 "
    "VICTORY_COMPUTE_WAIT_MS=5000 VICTORY_COMPUTE_LATE_WAIT_MS=400 VICTORY_SCREEN_WAIT_MS=500 "
    "VICTORY_PIPELINE_WAIT_MS=200 VICTORY_PIPELINE_FIRST_WAIT_MS=12 VICTORY_PIPELINE_FIRST_CS_MS=20 "
    "VICTORY_PIPELINE_WORKERS=2 VICTORY_SCREEN_WORKERS=1 VICTORY_LIBRARY=1 VICTORY_LIBRARY_STORE_LATER=1 "
    "VICTORY_LIBRARY_SAVE_S=60 VICTORY_PIPELINE_BOOK=1 VICTORY_CARD_STEPS=2 VICTORY_PLACED_ORDER=1 "
    "VICTORY_FETCH_CHECK=1 VICTORY_RELAY=2 VICTORY_RELAY_COPY=1 VICTORY_CARD_REHASH_RUNS=1 VICTORY_JOIN_COPIES=1 "
    "VICTORY_JOIN_BARRIERS=1 VICTORY_UP_QUEUE=1 VICTORY_INDIRECT_WINDOW=0 VICTORY_INDIRECT_BATCH=1 "
    "VICTORY_MAP_THREADS=1 VICTORY_CARD_AWAKE=1 VICTORY_UPLOAD_AHEAD=1 VICTORY_HOLES_ONCE=30 VICTORY_FILE_CACHE=1 "
    "VICTORY_CLOSED_PLAN=1 VICTORY_PORT_JOURNAL=1 VICTORY_PORT_GUARD=1 VICTORY_PORT_DESCRIPTORS=1 "
    "VICTORY_SWEEP_ASYNC=1 VICTORY_RESIDENCY=1 VICTORY_SEGMENT_TIGHT=92 VICTORY_WAIT_RESIDENT=textures "
    "VICTORY_SCRATCH_SPARE_MB=128 VICTORY_READ_KEEP_MB=32 VICTORY_STAGING_IDLE_MS=1500 VICTORY_WINDOW_IDLE_MS=2500 "
    "VICTORY_KEEP_FREED=0 VICTORY_LIST_IDLE_MOST=512 VICTORY_LIST_IDLE_TRIM_S=60 VICTORY_LATE_WAIT_LISTS=256 "
    "VICTORY_BURY_LAG=4 VICTORY_SNAPSHOT_POOL=32 VICTORY_KBM_PC=1 VICTORY_PANEL=1 VICTORY_PANEL_POS=top-right "
    "VICTORY_FSR_PC=1"
)


RAZDA4A_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build RAZDA4A ENGINE"),),
        launch_paths=VICTORY_LAUNCH_PATHS,
        launch_env=RAZDA4A_LAUNCH_ENV,
        **FORK_WARMUP,
        fidelityfx=True,
        # Its launchers start the Series S profile.
        console_modes=("series-s", "series-x"),
        options_hint="e.g. VICTORY_PIPELINE_WORKERS=4 · put -- before arguments for the game",
        launch_note=(
            "For AMD Radeon RDNA2 or newer with 8 GB of video memory or more, an AVX2 CPU and 16 GB of RAM. Built "
            "from its dev branch's source. FSR and frame generation use AMD's FidelityFX files, which the launcher "
            "offers to download when it builds."
            + (" Proton launch is experimental." if host == "linux" else
               " On Windows 10 it needs Microsoft's newer Direct3D 12 runtime in a D3D12 folder beside victory.exe.")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


XMEM_REPOSITORY = "https://github.com/lobomfz/VIctory-xmem"
# VIctory on Linux with an AMD card: a patched RADV maps the title's memory straight into the GPU. Its own setup.sh
# fetches and builds Mesa, vkd3d-proton, a wineserver for the Wine it finds (Proton when there is one), the Windows
# SDK and VIctory, and run.sh runs it in its own prefix, without network, under a memory cap. Everything stays in the
# checkout: deps/ for the builds, local/ for the prefix, caches, saves and logs.
XMEM_RUN = ("env", "GAME={game_dir}", "bash", "run.sh")
XMEM_RECIPES = {
    "linux": Recipe(
        dependencies=(
            "bash", "curl", "unzip", "tar", "xz", "python3", "ninja", "glslangValidator", "clang-cl", "lld-link",
            "llvm-lib", "x86_64-w64-mingw32-gcc", "x86_64-w64-mingw32-strip", "widl", "cargo", "rustup", "make",
            "flex", "bison", "systemd-run", "unshare",
        ),
        steps=(
            Step(("bash", "setup.sh"), "Build Mesa, vkd3d-proton, wineserver and VIctory-xmem (setup.sh)"),
            # FSR 4's files, for VICTORY_FSR_4K: AMD's upscaler, its driver part and Proton's bridge DLL. Without a
            # Steam Proton the step says so and the build stands.
            Step(("bash", "-c", "./setup.sh fsr4 || echo 'FSR 4 skipped: setup.sh fsr4 needs a Proton (PROTON=/path in run.conf)'"),
                 "Fetch FSR 4 (setup.sh fsr4)"),
        ),
        artifact="target/x86_64-pc-windows-msvc/release/victory.exe",
        command=(*XMEM_RUN, "play", "CONSOLE={console_mode}", "{options}"),
        runtime="managed",
        requirements=(
            "Install Rust with rustup, clang-cl, lld-link and llvm-lib (LLVM), MinGW-w64 with widl, ninja, "
            "glslangValidator, make, flex, bison, curl, unzip, xz and Python 3 with venv. setup.sh fetches the "
            "Windows SDK, Mesa and vkd3d-proton itself.",
            "It runs through a Steam Proton it finds (Proton - Experimental, GE-Proton or proton-cachyos), else the "
            "system Wine, for which it builds a patched wineserver. It needs systemd-run --user and unprivileged "
            "user namespaces (unshare).",
            "For an AMD Radeon card: the patched RADV is AMD's Vulkan driver.",
        ),
        launch_note=(
            "For AMD cards. Choose the game's dump folder (or its executable). The first launch prepares every "
            "pipeline before the game opens: several minutes and about 6 GiB of cache; launch again to resume. "
            "Saves, caches and logs stay in the build folder's local/."
        ),
        options_hint="e.g. VICTORY_AMBIENT_FILTER=2 · other run.sh VAR=value settings",
        launch_url=f"{XMEM_REPOSITORY}#run",
        rust_target="x86_64-pc-windows-msvc",
        launch_env=(("VICTORY_OUTPUT", "2560x1440"),),
        settings_words=True,
        # run.sh's VICTORY_DATA_DIR: local/data in the checkout.
        saves_dir="{repo}/local/data",
        console_modes=("series-x", "series-s"),
        warmup=(*XMEM_RUN, "shaders", "{options}"),
        warmup_progress="count",
        warmup_pipelines=(*XMEM_RUN, "warm", "{options}"),
    ),
}

XMEM_NVIDIA_REPOSITORY = "https://github.com/CrumbleCode/VIctory-xmem-Nvidia"
XMEM_NVIDIA_RECIPES = {
    "linux": Recipe(
        dependencies=(
            "bash", "curl", "unzip", "tar", "xz", "python3", "ninja", "glslangValidator", "clang-cl", "lld-link",
            "llvm-lib", "x86_64-w64-mingw32-gcc", "x86_64-w64-mingw32-strip", "widl", "cargo", "rustup", "cc",
            "systemd-run", "unshare",
        ),
        steps=(
            # Without a terminal setup.sh stops to ask for Microsoft's license for the Windows SDK; upstream xmem's
            # setup.sh accepts it through xwin without asking. The launcher's requirements say so.
            Step(("env", "ACCEPT_MS_LICENSE=1", "bash", "setup.sh"),
                 "Build vkd3d-proton, the NVIDIA layer, wineserver and VIctory (setup.sh)"),
        ),
        artifact="target/x86_64-pc-windows-msvc/release/victory.exe",
        command=(*XMEM_RUN, "play", "CONSOLE={console_mode}", "{options}"),
        runtime="managed",
        requirements=(
            "An NVIDIA RTX card with 12 GB or more, NVIDIA's open kernel modules (driver 615 or 620.73; not "
            "620.70.x) and Resizable BAR on. `run.sh doctor` in the build folder checks all of it.",
            "Install Rust with rustup, LLVM 19 or newer (clang-cl, lld-link, llvm-lib), MinGW-w64 with widl, ninja, "
            "glslangValidator, a C compiler, curl, unzip, xz and Python 3 with venv. setup.sh names what is missing.",
            "The build fetches the Windows SDK and MSVC with xwin, which accepts Microsoft's license for them.",
            "It runs through a Steam Proton it finds (GE-Proton, Proton - Experimental or proton-cachyos), else the "
            "system Wine. It needs systemd-run --user and unprivileged user namespaces (unshare).",
        ),
        launch_note=(
            "For NVIDIA RTX cards. Choose the game's dump folder (or its executable). The first launch prepares "
            "every pipeline before the game opens, which takes hours on NVIDIA; launch again to resume. Close the "
            "game from its window so the driver keeps its shader cache. Saves, caches and logs stay in local/."
        ),
        options_hint="e.g. VICTORY_UM_CARD_KEEP_MB=6144 · other run.sh VAR=value settings",
        launch_url=f"{XMEM_NVIDIA_REPOSITORY}#run",
        rust_target="x86_64-pc-windows-msvc",
        launch_env=(("VICTORY_OUTPUT", "2560x1440"),),
        settings_words=True,
        # run.sh's VICTORY_DATA_DIR: local/data in the checkout.
        saves_dir="{repo}/local/data",
        console_modes=("series-x", "series-s"),
        warmup=(*XMEM_RUN, "shaders", "{options}"),
        warmup_progress="count",
        warmup_pipelines=(*XMEM_RUN, "warm", "{options}"),
    ),
}


MIRANDA_REPOSITORY = "https://github.com/OBERON-gg/miranda"
# A VIctory-NVIDIA fork with its history kept, at work on picture faults and memory. Its `play` takes the same
# options as VIctory-NVIDIA's (no FSR 4) and sets most of its launcher's switches itself. What only its script
# launcher (scripts\\play-foxhound.ps1) adds: fills kept in order on the card, and larger worker pools on CPUs with
# 16 or more logical processors (from 24, more land threads).
MIRANDA_LAUNCH_ENV = (("VICTORY_PLACED_ORDER", "1"),) + ((
    ("VICTORY_THIN_THREADS", "12"), ("VICTORY_UNDER_THREADS", "8"), ("VICTORY_LAND_THREADS", "8" if _CPUS >= 24 else "6"),
) if _CPUS >= 16 else ())
MIRANDA_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build Miranda"),),
        launch_env=MIRANDA_LAUNCH_ENV,
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}


# Whiplash has no public repository: it comes as a zip from the team's post, holding Whiplash-Launcher, Whiplash-AMD
# and Whiplash-NVIDIA. Install asks for the extracted folder and imports the two layers into local Git checkouts.
# A VIctory-NVIDIA based layer: its `whiplash-nvidia.exe play` takes VIctory-NVIDIA's options, without other
# resolutions than 4K (Series X's stock output, rendered at 1440p), ultra performance DLSS or FSR 4. The team's
# release notes build the diag profile with diagnostics. Its settings are the F1 menu's.
def _diag_step(step: Step, label: str, binary: str) -> Step:
    """A release build step as the team's diag build with diagnostics, as their notes compile it."""
    at = step.command.index("--release")
    command = (*step.command[:at], "--profile", "diag", *step.command[at + 1:], "--features", "diagnostics", "--bin", binary)
    return Step(command, label, step.working_directory)


WHIPLASH_NVIDIA_RECIPES = {
    host: replace(
        recipe,
        steps=(_diag_step(recipe.steps[0], "Build Whiplash NVIDIA (diag, as the team's notes say)", "whiplash-nvidia"),),
        artifact=recipe.artifact.replace("/release/victory.exe", "/diag/whiplash-nvidia.exe"),
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}

# Whiplash AMD runs as `victory run <exe> --console <profile> --execute` with the switches the team's scripts/play.ps1
# and the Whiplash launcher set: its team default (Series X, ray tracing on), or play.ps1 -Safe without the newer ways.
WHIPLASH_AMD_LAUNCH_ENV = (
    ("VICTORY_TEXTURE_NO_WAIT", "1"), ("VICTORY_RELAY", "2"), ("VICTORY_WIDE_BACK", "1"),
    ("VICTORY_CARD_REHASH_RUNS", "1"), ("VICTORY_JOIN_COPIES", "1"), ("VICTORY_INDIRECT_WINDOW", "1"),
    ("VICTORY_RELAY_COPY", "1"), ("VICTORY_CARD_STEPS", "2"), ("VICTORY_INDIRECT_BATCH", "2"),
    ("VICTORY_MAP_THREADS", "1"), ("VICTORY_TITLE_PRIORITIES", "0"), ("VICTORY_CARD_AWAKE", "1"),
    ("VICTORY_SHOW_AFTER", "1"), ("VICTORY_AMBIENT", "0.8"),
    # Pipelines the title makes are written down, so the warm-up's `victory warm --used` has them to make.
    ("VICTORY_PIPELINE_BOOK", "1"),
    # The team default: the newer ways on, the game's ray tracing on, warnings logged.
    ("VICTORY_THIN", "1"), ("VICTORY_JOIN_PARTS", "8"), ("VICTORY_UPLOAD_AHEAD", "1"), ("VICTORY_BVH_BUILDER", "1"),
    ("VICTORY_LOG", "warn"),
)
WHIPLASH_AMD_RECIPES = {
    host: replace(
        recipe,
        steps=(_diag_step(recipe.steps[0], "Build Whiplash AMD (diag, as the team's notes say)", "victory"),),
        artifact=recipe.artifact.replace("/release/", "/diag/"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        launch_env=WHIPLASH_AMD_LAUNCH_ENV,
        **FORK_WARMUP,
        options_hint="e.g. VICTORY_TEXTURE_MAX=0 · put -- before arguments for the game",
        launch_note="For AMD Radeon RDNA 2 or newer. The team measures on 64 GB of RAM for now."
        + (" Linux support is not in Whiplash's release yet; Proton launch is experimental." if host == "linux" else ""),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


# CNF's larp: a VIctory fork. Its source is on GitHub (it was first handed out as src.zip, whose imported checkouts
# move to the repository on their next build); larp.zip, the program as its team built it (no top folder:
# bin\larp.exe beside its launch scripts), is imported from its extracted folder, as Whiplash's zip is. Its settings
# are the F10 menu's, saved in its data folder (a LARP_ variable in Launch options fixes one for the run). The title
# gets -skipToIIS, as its launch.ps1 passes unless asked for the intro.
LARP_REPOSITORY = "https://github.com/gamingwithhomie/larp"
LARP_LAUNCH = ("{artifact}", "run", "{game}", "--execute", "--console", "{console_mode}", "{options}", "--", "-skipToIIS")
LARP_OPTIONS = "e.g. --card-budget 6000 LARP_DLSS_PRESET=K · larp's own options"


# Under Proton, larp starts with what its team's linux/run.sh (in their linux-proton zips) sets: vkd3d-proton keeps
# pipelines in larp's cache rather than a second one of its own, DirectStorage gets more workers, staging and a
# 64 GB store, the title aims for 60 fps, and the card's vendor picks NVAPI and the device to use (a laptop's NVIDIA
# card over its integrated one) or RADV. Its DLSS, Reflex and frame generation defaults stay the F10 menu's.
_CPUS = os.cpu_count() or 8
LARP_LINUX = dict(
    runtime="proton",
    launch_note="Linux runs through Proton with the settings of larp's own Linux script. With LARP_PIPELINE_BLOBS=0 "
                "in Launch options, add VKD3D_CONFIG= too, as that script leaves vkd3d-proton's cache setting out then.",
    native_d3dcompiler=True,
    launch_env=(
        ("VKD3D_CONFIG", "pipeline_library_app_cache"),
        ("LARP_FRAME_RATE", "60"),
        ("LARP_DSTORAGE_WORKERS", str(min(16, max(4, _CPUS * 2 // 3)))),
        ("LARP_DSTORAGE_STAGING_MB", "128"),
        ("LARP_DSTORAGE_CACHE_GB", "64"),
    ),
    gpu_env=(
        ("nvidia", (
            ("PROTON_FORCE_NVAPI", "1"), ("VKD3D_FILTER_DEVICE_NAME", "NVIDIA"), ("DXVK_FILTER_DEVICE_NAME", "NVIDIA"),
        )),
        ("amd", (("AMD_VULKAN_ICD", "RADV"),)),
    ),
)
LARP_COMMON = dict(
    command=LARP_LAUNCH,
    options_hint=LARP_OPTIONS,
    shader_cache="larp",
    setting_prefix="LARP_",
    console_modes=VICTORY_CONSOLES,
)
LARP_REQUIREMENTS = ("An NVIDIA card with a current driver, as larp's team says; AMD cards get FSR.",)
# Built from source: shaders/replace's HLSL is compiled with dxc into target/shader-replace, which larp finds beside
# a cross-built exe but not beside a Windows one, so it is named. DLSS and FSR come from the launcher's downloads.
LARP_SOURCE_COMMON = dict(
    **LARP_COMMON,
    launch_paths=(("LARP_DATA_DIR", "data"), ("LARP_SHADER_REPLACE", "{repo}/target/shader-replace")),
    streamline=True,
    streamline_env="LARP_DLSS_PATH",
    fidelityfx=True,
    fidelityfx_env="LARP_FSR_PATH",
)
LARP_SOURCE_RECIPES = {
    "linux": Recipe(
        dependencies=("cargo", "cargo-xwin", "clang-cl", "lld-link"),
        needs_dxc=True,
        steps=(Step(("cargo", "xwin", "build", "--locked", "--release", "--target", "x86_64-pc-windows-msvc",
                     "--target-dir", "target", "-p", "larp"), "Cross-compile larp for Windows"),),
        artifact="target/x86_64-pc-windows-msvc/release/larp.exe",
        requirements=(
            "Install Rust with rustup, LLVM with clang-cl and lld-link, and cargo-xwin (cargo install --locked "
            "cargo-xwin). The source selects its own Rust toolchain.",
            "Its replacement shaders are compiled with DXC: put dxc on the PATH or name it in DXC.",
            *LARP_REQUIREMENTS,
        ),
        rust_target="x86_64-pc-windows-msvc",
        **LARP_SOURCE_COMMON,
        **LARP_LINUX,
    ),
    "windows": Recipe(
        dependencies=("cargo",),
        steps=(Step(("cargo", "build", "--locked", "--release", "--target-dir", "target", "-p", "larp"),
                    "Build larp for Windows"),),
        artifact="target/release/larp.exe",
        runtime="native",
        requirements=(
            "Install Rust with rustup, Visual Studio C++ Build Tools and the Windows SDK (its dxc compiles the "
            "replacement shaders).",
            "On Windows 10, the package's D3D12 folder (Microsoft's newer Direct3D 12) may be needed beside larp.exe.",
            *LARP_REQUIREMENTS,
        ),
        **LARP_SOURCE_COMMON,
    ),
}
# larp.zip as packed: bin\larp.exe with Microsoft's Direct3D 12 runtime, SDL3, the compiled replacement shaders and
# DLSS's and FSR's DLLs beside it (the same files, by SHA-256, the launcher fetches from NVIDIA and AMD).
LARP_PACKAGE_COMMON = dict(
    **LARP_COMMON,
    dependencies=(),
    steps=(),
    artifact="bin/larp.exe",
    launch_paths=(("LARP_DATA_DIR", "data"), ("LARP_DLSS_PATH", "{repo}/bin/dlss"), ("LARP_FSR_PATH", "{repo}/bin/fsr")),
)
LARP_PACKAGE_RECIPES = {
    "linux": Recipe(requirements=LARP_REQUIREMENTS, **LARP_PACKAGE_COMMON, **LARP_LINUX),
    "windows": Recipe(requirements=("Windows 10 or 11 x64.", *LARP_REQUIREMENTS), runtime="native", **LARP_PACKAGE_COMMON),
}

PROJECTS = (
    Project(
        key="xcl",
        name="XCL",
        description="Xbox Series compatibility layer with an RDNA2 shader recompiler.",
        repository="https://github.com/xcl-dev/xcl",
        setup_url="https://github.com/xcl-dev/xcl#readme",
        recipes=XCL_RECIPES,
        game_input="either",
        accent="#f792b8",
        upstream_unavailable="XCL's repository was taken down by a DMCA notice (December 2026). A build you have still launches; it cannot be installed or updated.",
    ),
    Project(
        key="tuxbox",
        name="TuxBox",
        description="Xbox Series compatibility layer with its own game runner and shader preparation.",
        repository="https://github.com/brcly/TuxBox",
        setup_url="https://github.com/brcly/TuxBox/blob/main/examples/lanes/README.md#build-requirements",
        recipes=TUXBOX_RECIPES,
        game_input="either",
        accent="#80d8c8",
        upstream_unavailable="TuxBox's repository was taken down by a DMCA notice (December 2026). A build you have still launches; it cannot be installed or updated.",
    ),
    Project(
        key="cool_fox",
        name="Cool Fox",
        description="Victory fork with graphics and memory residency tuning.",
        repository=COOL_FOX_REPOSITORY,
        setup_url=f"{COOL_FOX_REPOSITORY}#run-the-codec_d-windows-build",
        recipes=COOL_FOX_RECIPES,
        previous_repositories=COOL_FOX_PREVIOUS,
        game_input="file",
        accent="#fbc590",
        upstream_unavailable="Cool Fox's mirror is gone too (December 2026). A build you have still launches; it cannot be installed or updated.",
    ),
    Project(
        key="foxhound",
        name="foxhound",
        description="The Victory fork VIctory-NVIDIA comes from, tuned for NVIDIA RTX: DLSS, frame generation, native 1440p.",
        repository=FOXHOUND_REPOSITORY,
        setup_url=f"{FOXHOUND_REPOSITORY}#build-it-yourself-instead",
        recipes=FOXHOUND_RECIPES,
        game_input="file",
        accent="#f4a259",
        upstream_unavailable="foxhound's repository is gone (December 2026). A build you have still launches; it cannot be installed or updated.",
    ),
    Project(
        key="nvidia",
        name="Darner",
        description="VIctory-NVIDIA, renamed: for NVIDIA RTX cards with DLSS, frame generation and the title's ray tracing.",
        repository=DARNER_REPOSITORY,
        setup_url=f"{DARNER_REPOSITORY}#quick-start-how-to-run-it",
        recipes=NVIDIA_RECIPES,
        previous_repositories=DARNER_PREVIOUS,
        game_input="file",
        accent="#7fd36b",
    ),
    Project(
        key="tuff",
        name="VIctory-TUFF",
        description="VIctory-NVIDIA fork working on smoothness: async compute and shorter waits for pipelines.",
        repository=TUFF_REPOSITORY,
        setup_url=f"{TUFF_REPOSITORY}#quick-start-how-to-run-it",
        recipes=TUFF_RECIPES,
        game_input="file",
        accent="#e3a6f0",
    ),
    Project(
        key="xmem",
        name="VIctory-xmem",
        description="VIctory for AMD cards on Linux: a patched RADV maps the title's memory straight into the GPU.",
        repository=XMEM_REPOSITORY,
        setup_url=f"{XMEM_REPOSITORY}#run",
        recipes=XMEM_RECIPES,
        game_input="either",
        accent="#ff8f7a",
    ),
    Project(
        key="xmem_nvidia",
        name="VIctory xmem for NVIDIA",
        description="VIctory-xmem for NVIDIA RTX cards on Linux: a Vulkan layer maps the driver's memory at the title's addresses.",
        repository=XMEM_NVIDIA_REPOSITORY,
        setup_url=f"{XMEM_NVIDIA_REPOSITORY}#run",
        recipes=XMEM_NVIDIA_RECIPES,
        game_input="either",
        accent="#76b900",
    ),
    Project(
        key="razda4a",
        name="RAZDA4A ENGINE",
        description="Victory fork for AMD Radeon RDNA2 and newer on 16 GB PCs, with FSR and FSR 3 frame generation.",
        repository=RAZDA4A_REPOSITORY,
        setup_url=f"{RAZDA4A_REPOSITORY}/tree/dev#quick-start",
        recipes=RAZDA4A_RECIPES,
        branch="dev",
        game_input="file",
        accent="#e8505b",
    ),
    Project(
        key="miranda",
        name="Miranda",
        description="VIctory-NVIDIA fork at work on picture faults and memory, with larger worker pools on big CPUs.",
        repository=MIRANDA_REPOSITORY,
        setup_url=f"{MIRANDA_REPOSITORY}#quick-start-how-to-run-it",
        recipes=MIRANDA_RECIPES,
        game_input="file",
        accent="#8fc7ff",
    ),
    Project(
        key="nvidia_rt",
        name="Broadside-RT",
        description="VIctory-NVIDIA fork (formerly VIctory-NVIDIA-RT) with faster rendering, 32:9, HDR10 and ray tracing on the RTX cores.",
        repository=NVIDIA_RT_REPOSITORY,
        previous_repositories=("https://github.com/Kemerd/VIctory-NVIDIA-RT",),
        setup_url=f"{NVIDIA_RT_REPOSITORY}#the-launcher-playcmd",
        recipes=NVIDIA_RT_RECIPES,
        game_input="file",
        accent="#b7e36a",
    ),
    Project(
        key="cnf",
        name="CNF (larp)",
        description="CNF's larp, a VIctory fork for NVIDIA cards with DLSS, FSR and frame generation, built from its source.",
        repository=LARP_REPOSITORY,
        setup_url=f"{LARP_REPOSITORY}#building-from-source",
        recipes=LARP_SOURCE_RECIPES,
        game_input="file",
        accent="#f2c14e",
    ),
    Project(
        key="cnf_package",
        name="CNF (larp, prebuilt)",
        description="CNF's larp as its team built it, imported from larp.zip: nothing to compile.",
        repository="",
        setup_url="",
        recipes=LARP_PACKAGE_RECIPES,
        game_input="file",
        accent="#d9a62e",
        bundle="larp",
        bundle_name="larp",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="whiplash_nvidia",
        name="Whiplash NVIDIA",
        description="Whiplash's layer for NVIDIA GeForce cards, built from the official Whiplash zip.",
        repository="",
        setup_url="",
        recipes=WHIPLASH_NVIDIA_RECIPES,
        game_input="file",
        accent="#ff6b6b",
        bundle="Whiplash-NVIDIA",
        bundle_name="Whiplash",
    ),
    Project(
        key="whiplash_amd",
        name="Whiplash AMD",
        description="Whiplash's layer for AMD Radeon cards, built from the official Whiplash zip.",
        repository="",
        setup_url="",
        recipes=WHIPLASH_AMD_RECIPES,
        game_input="file",
        accent="#ff9f6b",
        bundle="Whiplash-AMD",
        bundle_name="Whiplash",
    ),
)

# Layers the user added on the Custom page, loaded from the data folder when the window opens.
CUSTOM_PROJECTS: list[Project] = []


def all_projects() -> tuple[Project, ...]:
    return (*PROJECTS, *CUSTOM_PROJECTS)
