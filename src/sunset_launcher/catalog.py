"""Upstream build and launch recipes for the launcher library."""

import os
from dataclasses import dataclass, replace
from typing import Literal

from .f1_menus import MENUS

# Logical processors: some upstream launchers tune by them.
_CPUS = os.cpu_count() or 0


@dataclass(frozen=True)
class Step:
    command: tuple[str, ...]
    label: str
    working_directory: str = "{repo}"


@dataclass(frozen=True)
class Option:
    value: str
    label: str
    # Arguments for the launch command, and settings passed like launch_env.
    args: tuple[str, ...] = ()
    settings: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Choice:
    """A game setting the launcher offers as a picker. The first option is the default."""

    key: str
    label: str
    options: tuple[Option, ...]
    tip: str = ""

    def option(self, value: str | None) -> Option:
        return next((option for option in self.options if option.value == value), self.options[0])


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
    # Console models a run can present, default first: "auto", "series-x" or "series-s". A layer takes the
    # choice as {console_mode} in its command, or through console_env with console_env_values per mode.
    console_modes: tuple[str, ...] = ()
    console_env: str = ""
    console_env_values: tuple[tuple[str, str], ...] = ()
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
    # The pipeline warm-up takes the picked game settings as the launch does (arguments and settings_arg settings):
    # it makes the pipelines for the settings a run will have.
    warmup_pipelines_choices: bool = False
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
    # Game settings picked in the launcher. An in-game menu that saves the same settings to menu_file (under
    # %LOCALAPPDATA%) would win over them, so before each launch its menu_keys are taken out of that file and the
    # picked values of those keys written into it, as the menu saves them (an empty value: the switch unset).
    choices: tuple[Choice, ...] = ()
    menu_file: str = ""
    menu_keys: tuple[str, ...] = ()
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
    # The picked game settings' arguments go after Launch options' own instead of before them: for a layer whose
    # settings include arguments for the title, after `--`.
    choice_args_last: bool = False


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

# The README's switches for how a title runs, and its preparation and streaming switches.
XCL_CHOICES = (
    Choice("frame_clock", "Frame clock", (
        Option("title", "The title's own"),
        Option("60", "60 Hz", settings=(("XCL_FRAME_INTERVAL_US", "16667"),)),
        Option("120", "120 Hz", settings=(("XCL_FRAME_INTERVAL_US", "8333"),)),
        Option("240", "240 Hz", settings=(("XCL_FRAME_INTERVAL_US", "4167"),)),
        Option("uncapped", "Uncapped", settings=(("XCL_FRAME_INTERVAL_US", "uncapped"),)),
    ), tip="XCL_FRAME_INTERVAL_US: an upper bound on the console frame clock's interval."),
    Choice("bink", "Movies", (
        Option("play", "Play"),
        Option("once", "Skip logos and intros", settings=(("XCL_SKIP_BINK", "1"),)),
        Option("all", "Skip all, looping ones too", settings=(("XCL_SKIP_BINK", "all"),)),
    ), tip="XCL_SKIP_BINK: Bink 2 movies taken straight to their last frame."),
    Choice("tts", "Speech synthesis", (
        Option("on", "On"), Option("off", "Off", settings=(("XCL_MUTE_TTS", "1"),)),
    ), tip="XCL_MUTE_TTS: the title gets no Windows speech synthesis (closed captions and high contrast stay)."),
    Choice("ram", "RAM cap", (
        Option("none", "None"), Option("auto", "Keep 6 GB of RAM free", settings=(("XCL_RAM_MB", "auto"),)),
    ), tip="XCL_RAM_MB=auto: a hard maximum for the working set that keeps XCL_RAM_FREE_MB of RAM available."),
    Choice("prepare", "Startup preparation", (
        Option("on", "On"),
        Option("no_graphics", "Without graphics history", settings=(("XCL_PREPARE_GRAPHICS", "0"),)),
        Option("cache_only", "Only from a complete cache", settings=(("XCL_PREPARE_CACHE_ONLY", "1"),)),
        Option("off", "Off (unstaged titles)", settings=(("XCL_PREPARE", "0"),)),
    ), tip="Shader and pipeline preparation in the game window before the title runs. Cache only stops the launch "
           "when the complete native cache cannot be reused."),
    Choice("direct_dxil", "Shader translation", (
        Option("direct", "Straight to DXIL"),
        Option("hlsl_graphics", "Vertex and pixel through HLSL", settings=(("XCL_DIRECT_DXIL", "1"),)),
        Option("hlsl", "All through HLSL", settings=(("XCL_DIRECT_DXIL", "0"),)),
    ), tip="XCL_DIRECT_DXIL: a shader the direct translator cannot handle goes through HLSL and DXC anyway."),
    Choice("per_lane", "Per-lane wave branches", (
        Option("off", "Off"), Option("on", "On", settings=(("XCL_PER_LANE", "1"),)),
    ), tip="XCL_PER_LANE: compute groups of complete native waves can use the per-lane form for whole-wave branches."),
    Choice("pso_disk_cache", "Driver pipeline blobs on disk", (
        Option("default", "Default (off on AMD)"),
        Option("on", "On", settings=(("XCL_PSO_DISK_CACHE", "1"),)),
        Option("off", "Off", settings=(("XCL_PSO_DISK_CACHE", "0"),)),
    ), tip="XCL_PSO_DISK_CACHE: driver blobs of pipelines that took 50 ms or more, kept for the next run."),
    Choice("texture_pages", "Texture backing as mips stream", (
        Option("off", "Off"), Option("on", "On", settings=(("XCL_TEXTURE_LEVEL_PAGES", "1"),)),
    ), tip="XCL_TEXTURE_LEVEL_PAGES: sampled title textures get backing as their mip levels stream in."),
    Choice("decompress", "Parallel decompression", (
        Option("off", "Off"), Option("on", "On", settings=(("XCL_DSTORAGE_PARALLEL_DECOMPRESS", "1"),)),
    ), tip="XCL_DSTORAGE_PARALLEL_DECOMPRESS: file-backed zlib DirectStorage requests decompressed on four workers."),
    Choice("page_mappings", "Queue page mappings", (
        Option("on", "On"), Option("off", "Off", settings=(("XCL_PAGE_MAPPINGS", "0"),)),
    ), tip="XCL_PAGE_MAPPINGS=0: the title's page mappings for streamed textures ignored, as before."),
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
        choices=XCL_CHOICES,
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
        choices=XCL_CHOICES,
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

# `tuxbox.py run`'s own switches.
TUXBOX_CHOICES = (
    Choice("graphics_profile", "Graphics profile", (
        Option("packaged", "Packaged settings", args=("--graphics-profile", "packaged")),
        Option("series-s", "Series S mode (experimental)", args=("--graphics-profile", "series-s")),
    ), tip="--graphics-profile: Project Scarlett's profiles. Series S mode runs in a temporary copy of the prefix."),
    Choice("overlay", "TuxBox panel", (
        Option("off", "Off"), Option("on", "On", args=("--overlay",)),
    ), tip="--overlay: frame rate, frame times, processor and memory use."),
    Choice("mangohud", "MangoHud", (
        Option("off", "Off"), Option("on", "On", args=("--mangohud",)),
    ), tip="--mangohud: Vulkan metrics, with frame times recorded beside the log file."),
    Choice("offline", "Network", (
        Option("on", "On"), Option("offline", "Offline", args=("--offline",)),
    ), tip="--offline: no network access, so the game cannot upload crash reports."),
    Choice("shader_prep", "Shader preparation", (
        Option("on", "On"), Option("off", "Skip for this launch", args=("--no-shader-prep",)),
    )),
    Choice("profile_pipelines", "Record pipeline creation", (
        Option("off", "Off"), Option("on", "On", args=("--profile-pipelines",)),
    ), tip="--profile-pipelines: vkd3d-proton pipeline creation times and keys beside the log file."),
)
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
        choices=TUXBOX_CHOICES,
        launch_url=TUXBOX_LAUNCH_GUIDE,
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
COOL_FOX_FAST = tuple({**dict(COOL_FOX_STANDARD), **dict(_env(
    "VICTORY_AMBIENT=0.8 VICTORY_ALIAS_COALESCE=1 VICTORY_THIN=1 VICTORY_JOIN_PARTS=8 VICTORY_PORT_CONSTANTS=1 "
    "VICTORY_PORT_CBV=1 VICTORY_PIPELINE_BOOK=1"
))}.items())
# Play-VIctory-16GB.cmd: Series X at its native 4K output, 2 GB of buffer copies on the card, 3 GB kept for targets.
COOL_FOX_16GB = _env(
    "VICTORY_AMBIENT_AIR=1.5 VICTORY_AMBIENT_MARCH=1.5 VICTORY_AMBIENT=constant:0.8 VICTORY_ASYNC_SUBMIT=1 "
    "VICTORY_SUBMIT_FRAMES=1 VICTORY_TEXTURE_NO_WAIT=1 VICTORY_WIDE_BACK=1 VICTORY_CARD_REHASH_RUNS=1 "
    "VICTORY_JOIN_COPIES=1 VICTORY_INDIRECT_WINDOW=1 VICTORY_RELAY_COPY=1 VICTORY_CARD_STEPS=2 VICTORY_INDIRECT_BATCH=2 "
    "VICTORY_MAP_THREADS=1 VICTORY_CARD_AWAKE=1 VICTORY_SHOW_AFTER=1 VICTORY_LIBRARY_STORE_LATER=1 "
    "VICTORY_PIPELINE_WAIT_MS=0 VICTORY_UPLOAD_AHEAD=1 VICTORY_DSTORAGE_STAGING_MB=256 VICTORY_D3D12_BACKGROUND=0 "
    "VICTORY_TEXTURE_GUARD=0 VICTORY_EARLY_TEXTURES_MS=50 VICTORY_TEXTURE_STAGE_MS=200 VICTORY_LEVELS_ON_DEMAND=1 "
    "VICTORY_LEVELS_MIN_KB=4096 VICTORY_CARD_BUFFERS_MIN_KB=64 VICTORY_CARD_BUFFERS_MB=2048 VICTORY_READBACK_POOL=1 "
    "VICTORY_CARD_ROOM_FOR_TARGETS_MB=3072 VICTORY_TEXTURE_ROOM_PERCENT=95 VICTORY_UNDER_THREADS=4 VICTORY_VIEW_THREADS=4 "
    "VICTORY_WIDE_SPIN=0 VICTORY_PORT_GUARD=1 VICTORY_PORT_JOURNAL=1 VICTORY_THIN=0 VICTORY_JOIN_PARTS=0 "
    "VICTORY_PORT_CONSTANTS=0 VICTORY_PORT_CBV=0 VICTORY_POKE=b99f876b74d4a77f@71b6330:1 VICTORY_LOG=warn"
)
# Play-VIctory-4GB.cmd: Series S at 1280x720 with half the render scale, small card buffers.
COOL_FOX_4GB = _env(
    "VICTORY_AMBIENT_AIR=1.5 VICTORY_AMBIENT=0.8 VICTORY_TEXTURE_NO_WAIT=1 VICTORY_RELAY=2 VICTORY_WIDE_BACK=1 "
    "VICTORY_CARD_REHASH_RUNS=1 VICTORY_JOIN_COPIES=1 VICTORY_INDIRECT_WINDOW=1 VICTORY_RELAY_COPY=1 VICTORY_CARD_STEPS=2 "
    "VICTORY_INDIRECT_BATCH=2 VICTORY_MAP_THREADS=1 VICTORY_TITLE_PRIORITIES=0 VICTORY_CARD_AWAKE=1 VICTORY_SHOW_AFTER=1 "
    "VICTORY_THIN=1 VICTORY_JOIN_PARTS=8 VICTORY_LIBRARY_STORE_LATER=1 VICTORY_PIPELINE_WAIT_MS=0 VICTORY_PORT_GUARD=1 "
    "VICTORY_PORT_JOURNAL=1 VICTORY_PORT_CONSTANTS=0 VICTORY_PORT_CBV=1 VICTORY_UPLOAD_AHEAD=1 VICTORY_LEVELS_ON_DEMAND=1 "
    "VICTORY_CARD_BUFFERS_MIN_KB=4096 VICTORY_CARD_BUFFERS_MB=256 VICTORY_CARD_ROOM_FOR_TARGETS_MB=1024 "
    "VICTORY_WC_NO_BACK=1 VICTORY_WC_NO_BACK_MIN_KB=1024 VICTORY_D3D12_BACKGROUND=0 "
    "VICTORY_POKE=b99f876b74d4a77f@71b6330:1 VICTORY_UPSCALER=6 VICTORY_RENDER_SCALE=0.5 VICTORY_OUTPUT=1280x720 "
    "VICTORY_PIPELINE_BOOK=1 VICTORY_WAVE_WIDE=last VICTORY_LOG=warn"
)
# Play-VIctory-AMD.cmd: RX 7000 and later with 16 GB, every renderer port but the constants heap in place, which it
# keeps on (its clamps batched) on 16 processor threads or fewer.
COOL_FOX_AMD = _env(
    "VICTORY_AMBIENT_AIR=1.5 VICTORY_TEXTURE_NO_WAIT=1 VICTORY_WIDE_BACK=1 VICTORY_CARD_REHASH_RUNS=1 "
    "VICTORY_JOIN_COPIES=1 VICTORY_INDIRECT_WINDOW=1 VICTORY_RELAY_COPY=1 VICTORY_CARD_STEPS=2 VICTORY_INDIRECT_BATCH=2 "
    "VICTORY_MAP_THREADS=1 VICTORY_CARD_AWAKE=1 VICTORY_SHOW_AFTER=1 VICTORY_AMBIENT=constant:0.8 VICTORY_TEXTURE_GUARD=0 "
    "VICTORY_THIN=1 VICTORY_JOIN_PARTS=8 VICTORY_UPLOAD_AHEAD=1"
) + ((("VICTORY_PORT_CONSTANTS", "1"), ("VICTORY_PORT_CONSTANTS_ORDER_ALONE", "0")) if _CPUS and _CPUS <= 16
     else (("VICTORY_PORT_CONSTANTS", "0"),)) + _env(
    "VICTORY_PORT_CBV=1 VICTORY_PORT_GUARD=1 VICTORY_PORT_JOURNAL=1 VICTORY_LIBRARY_STORE_LATER=1 "
    "VICTORY_PIPELINE_WAIT_MS=0 VICTORY_LEVELS_ON_DEMAND=1 VICTORY_CARD_BUFFERS_MIN_KB=64 "
    "VICTORY_POKE=b99f876b74d4a77f@71b6330:1 VICTORY_LOG=warn"
)
COOL_FOX_CHOICES = (
    Choice("preset", "Launcher", (
        Option("pareto", "Play-VIctory (8 GB and up)", settings=COOL_FOX_STANDARD),
        Option("fast", "Play-VIctory fast (async submission on)", settings=COOL_FOX_FAST),
        Option("16gb", "Play-VIctory-16GB (Series X, native 4K)", settings=COOL_FOX_16GB),
        Option("4gb", "Play-VIctory-4GB (pick Series S)", settings=COOL_FOX_4GB),
        Option("amd", "Play-VIctory-AMD (RX 7000+, 16 GB)", settings=COOL_FOX_AMD),
    ), tip="Upstream's launchers. On NVIDIA, fast mode can leave the head skin undrawn and repeat frames of the opening "
           "video. The 4 GB launcher starts Series S, the others Series X: pick the console to match."),
)
COOL_FOX_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build Cool Fox"),),
        command=("{artifact}", "run", "{game}", "--console", "{console_mode}", "--execute", "{options}"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        **FORK_WARMUP,
        choices=COOL_FOX_CHOICES,
        # Upstream starts Series X: on an 8 GB card Series S leaves out faces and skin.
        console_modes=VICTORY_CONSOLES,
        options_hint="e.g. VICTORY_PORT_CONSTANTS=1 · put -- before arguments for the game",
        launch_note=(
            "Uses the switches of the upstream launcher picked in Game settings."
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
# Shared by the VIctory-NVIDIA family, whose `play` takes the same console and frame cap options.
CONSOLE_CHOICE = Choice("console", "Console", (
    Option("series-x", "Series X"), Option("series-s", "Series S", args=("--series-s",)),
), tip="Series S renders at 1280x720 inside: faster and much softer. For weaker cards.")
FPS_CHOICE = Choice("fps", "Frame cap", tuple(
    Option(cap, label, args=("--fps", cap))
    for cap, label in (("1000", "None"), ("30", "30 (the game's own)"), ("60", "60"), ("120", "120"), ("144", "144"))
))
# `play --fg-type`, the F1 menu's FRAME GEN TYPE.
FG_TYPE_CHOICE = Choice("fg_type", "Frame generation type", (
    Option("auto", "Auto", args=("--fg-type", "auto")),
    Option("dlss", "DLSS", args=("--fg-type", "dlss")),
    Option("fsr", "AMD FSR 3", args=("--fg-type", "fsr")),
    Option("fsr4", "AMD FSR 4 (experimental, 2x at most)", args=("--fg-type", "fsr4")),
), tip="Auto: DLSS frame generation on an RTX 40 or later, else FSR 3. FSR 3 needs DLSS upscaling on and AMD's "
       "FidelityFX files, which `victory.exe get-fsr` fetches into %LOCALAPPDATA%\\victory; the launcher does not "
       "fetch them.")
# The F1 menu rows `play` takes as options, offered by the choices above; the GPU row lists the PC's cards, and
# KEY BINDINGS only opens a page.
# Darner's menu also has rows that are not switches: the page of rows shown, the presets (sets of other rows; the one
# that changes a start is offered on its own) and ray tracing (which stands for two switches, offered as one choice).
# Rows are named without their prefix here, VICTORY_ or DARNER_.
F1_PLAY_ROWS = frozenset({
    "MENU_DLSS", "MENU_FRAMEGEN", "MENU_FG_TYPE", "MENU_FPS", "MENU_CONSOLE", "MENU_RES", "ADAPTER",
    "MENU_KEY_BINDINGS", "MENU_PAGE", "MENU_PRESET", "MENU_RT",
})


def bare_setting(var: str, *prefixes: str) -> str:
    """A switch's name without the layer's prefix (VICTORY_ or DARNER_ unless others are given)."""
    for prefix in prefixes or ("VICTORY_", "DARNER_"):
        if var.startswith(prefix):
            return var.removeprefix(prefix)
    return var


_bare = bare_setting


def f1_rows(fork: str, skip: frozenset[str] | set[str] = frozenset()) -> tuple:
    """The rows of a fork's F1 menu (f1_menus.py) the launcher offers itself. skip: rows it offers otherwise, by
    their name with either prefix."""
    left_out = F1_PLAY_ROWS | {_bare(var) for var in skip}
    return tuple(row for row in MENUS[fork]["rows"] if _bare(row[0]) not in left_out and len(row[2]) > 1)


def f1_choices(fork: str, skip: frozenset[str] | set[str] = frozenset()) -> tuple[Choice, ...]:
    """Every other row of a fork's F1 menu as a game setting, with the menu's own labels and help. The first option
    is what `play` starts with (the menu's first value where play sets none) and sets nothing; the others are written
    into the menu's file as the menu saves them."""
    choices = []
    for var, label, values, default, about in f1_rows(fork, skip):
        default = default if default in dict(values) else values[0][0]
        ordered = sorted(values, key=lambda pair: pair[0] != default)
        choices.append(Choice(
            _bare(var).lower(), label,
            tuple(Option(value or "unset", text, settings=() if value == default else ((var, value),))
                  for value, text in ordered),
            tip=about,
        ))
    return tuple(choices)


def f1_keys(fork: str, skip: frozenset[str] | set[str] = frozenset()) -> tuple[str, ...]:
    return tuple(row[0] for row in f1_rows(fork, skip))


# The F1 rows the choices below offer as `play` options or with PLAY.cmd's own words.
NVIDIA_RT_OWN_ROWS = frozenset({
    "VICTORY_FULLSCREEN", "VICTORY_BVH_BUILDER", "VICTORY_RT_NATIVE", "VICTORY_RT_HW", "VICTORY_RT_HW_MASK",
    "VICTORY_HDR", "VICTORY_HDR_WHITE", "VICTORY_DLSS_RR", "VICTORY_REFLEX", "VICTORY_UI_LETTERBOX",
})
# PLAY.cmd's questions, as `play` options and switches, with what `play` and the F1 menu take beyond them, then
# every other row of the F1 menu.
NVIDIA_RT_CHOICES = (
    CONSOLE_CHOICE,
    Choice("resolution", "Resolution", (
        Option("1440", "2560 × 1440", args=("--res", "1440")),
        Option("1080to1440", "1080p upscaled to 1440p", args=("--res", "1080to1440")),
        Option("4k", "3840 × 2160 (4K)", args=("--res", "4k")),
        Option("wide", "5120 × 1440 (32:9)", args=("--res", "wide")),
        Option("ultrawide", "3440 × 1440 (21:9)", args=("--res", "ultrawide")),
    ), tip="The output size. Series X only: Series S keeps its own. Another width 1440 high: "
           "VICTORY_DISPLAY_WIDE=<width>x1440 in Launch options."),
    Choice("window", "Window", (
        Option("full", "Fullscreen", settings=(("VICTORY_FULLSCREEN", "1"),)),
        Option("window", "Windowed"),
    )),
    Choice("dlss", "DLSS", (
        Option("quality", "Quality", args=("--dlss", "quality")),
        Option("balanced", "Balanced", args=("--dlss", "balanced")),
        Option("performance", "Performance", args=("--dlss", "performance")),
        Option("ultraperformance", "Ultra performance", args=("--dlss", "ultraperformance")),
        Option("dlaa", "DLAA (native, slowest)", args=("--dlss", "dlaa")),
        Option("off", "Off (the game's upscaling)", args=("--dlss", "off")),
    ), tip="Needs NVIDIA's DLSS files, which the launcher offers to download when it builds."),
    Choice("rr", "Ray Reconstruction", (
        Option("on", "On", args=("--ray-reconstruction",)),
        Option("off", "Off", args=("--no-ray-reconstruction",)),
    ), tip="DLSS Ray Reconstruction in place of Super Resolution, drawn in the world at 16:9 and 32:9. Needs DLSS "
           "on, and NVIDIA's two files for it, which the launcher downloads with the DLSS files."),
    Choice("framegen", "Frame generation", (
        Option("ready", "Ready, switched on with F1"),
        *(Option(str(times), f"{times}x", args=("--framegen", str(times))) for times in range(2, 7)),
        Option("none", "Not loaded", args=("--no-framegen-ready",)),
    ), tip="DLSS frame generation needs an RTX 40 or later; 3x to 6x need an RTX 50. Not loaded leaves a little "
           "more memory for textures."),
    FG_TYPE_CHOICE,
    Choice("reflex", "NVIDIA Reflex", (
        Option("boost", "On + boost", settings=(("VICTORY_REFLEX", "boost"),)),
        Option("on", "On", settings=(("VICTORY_REFLEX", "on"),)),
        Option("off", "Off"),
    ), tip="Lower input lag. Frame generation turns it on anyway."),
    Choice("hdr", "HDR10", (
        Option("off", "Off"),
        *(Option(nits, f"On, paper white {nits} nits" + (" (recommended)" if nits == "203" else ""),
                 args=("--hdr",) + (() if nits == "203" else ("--hdr-white", nits)))
          for nits in ("203", "80", "100", "120", "160", "250", "300", "400")),
    ), tip="Turn HDR on in the system first. Paper white is how bright menus, text and any SDR picture are."),
    FPS_CHOICE,
    Choice("interface", "Ultrawide interface", (
        Option("band", "16:9 in the middle"),
        Option("stretch", "Stretched", settings=(("VICTORY_UI_LETTERBOX", "0"),)),
    ), tip="Menus and the interface on 21:9 and 32:9 screens. 16:9 screens see no difference."),
    Choice("speed", "Speed", (
        Option("fast", "Fast", settings=NVIDIA_RT_FAST),
        Option("plain", "Plain"),
    ), tip="Fast: pipelines from pieces and a parallel submitting thread. Plain: the upstream release's settings."),
    # PLAY.cmd's speed question's ray tracing modes, and the F1 menu's check modes.
    Choice("rt", "Ray tracing", (
        Option("off", "Off"),
        # "on", as this launcher saved it before the RTX modes: the same mode.
        Option("on", "The game's own, emulated (experimental)", settings=(("VICTORY_RT_NATIVE", "1"),)),
        *(Option(mode, label, settings=(("VICTORY_RT_NATIVE", "1"), ("VICTORY_RT_HW", hw))) for mode, label, hw in (
            ("native-card", "RTX cores, native with the card's triangle", "native-card"),
            ("native", "RTX cores, native", "native"),
            ("guided", "RTX cores, guided (experimental)", "1"),
            ("bound", "RTX cores, bound only (experimental, the older mode)", "bound"),
            ("check-native", "RTX cores, check native (measuring, slow)", "check-native"),
            ("check-guided", "RTX cores, check guided (measuring, slow)", "check-guided"),
            ("check", "RTX cores, check (measuring, slow)", "check"),
        )),
    ), tip="The title's own ray tracing: more light and reflections, a lower frame rate. Emulated walks it in "
           "shaders; the RTX modes send the walks to the card's ray tracing cores. Native with the card's triangle is "
           "PLAY.cmd's second speed choice, after Fast without ray tracing. The check modes count into the log."),
    Choice("rt_mask", "Ray tracing walk mask", (
        Option("off", "Off"),
        Option("on", "On", settings=(("VICTORY_RT_HW_MASK", "1"),)),
    ), tip="The native RTX modes skip the instances the walk itself would skip by its mask. Native modes only; off "
           "by default upstream, where it measured no gain."),
    Choice("bvh", "Older ray tracing", (
        Option("off", "Off"),
        Option("on", "On (slow, broken)", settings=(("VICTORY_BVH_BUILDER", "1"),)),
    ), tip="The F1 menu's RAY TRACING (SLOW, BROKEN), the structure builder of the base fork."),
) + f1_choices("nvidia_rt", NVIDIA_RT_OWN_ROWS)
# What the F1 menu saves for these settings; PLAY.cmd takes the same out before each start, and the launcher also
# the frame generation type, the walk mask and the older ray tracing, which it offers too.
NVIDIA_RT_MENU_KEYS = (
    "VICTORY_MENU_RES", "VICTORY_MENU_DLSS", "VICTORY_DLSS_RR", "VICTORY_MENU_FRAMEGEN", "VICTORY_MENU_FPS",
    "VICTORY_MENU_CONSOLE", "VICTORY_HDR", "VICTORY_HDR_WHITE", "VICTORY_DISPLAY_WIDE", "VICTORY_RT_NATIVE",
    "VICTORY_RT_HW", "VICTORY_UI_LETTERBOX", "VICTORY_FULLSCREEN", "VICTORY_REFLEX", "VICTORY_MENU_FG_TYPE",
    "VICTORY_RT_HW_MASK", "VICTORY_BVH_BUILDER", *f1_keys("nvidia_rt", NVIDIA_RT_OWN_ROWS),
)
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
        launch_env=NVIDIA_RT_LAUNCH_ENV + ((("VICTORY_WARMUP_RESTART", "0"),) if host == "linux" else ()),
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
        choices=NVIDIA_RT_CHOICES,
        menu_file="victory/victory-settings.txt",
        menu_keys=NVIDIA_RT_MENU_KEYS,
        options_hint="e.g. VICTORY_X=1 · other play arguments",
        launch_note=(
            "Game settings here win over the same ones in the F1 menu, which still sets everything else. "
            + "DLSS and frame generation use NVIDIA's files, which the launcher offers to download when it builds. "
            + ("The first start after a build runs slowly; start it again. F1 changes that restart the game "
               "close it under Proton instead, so start it again." if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


# The fork Broadside-RT comes from. Its `victory play` (what a double click on victory.exe runs) sets its own
# switches and clears other VICTORY_* variables, so settings go in as --set as for the RT fork. The F1 menu's saved
# console, picture, DLSS, frame generation, frame cap, window and ray tracing win over play's options, so the
# launcher clears them before each start. Every other row of the F1 menu follows them.
NVIDIA_PLAY_CHOICES = (
    CONSOLE_CHOICE,
    Choice("resolution", "Resolution", (
        Option("1440", "2560 × 1440", args=("--res", "1440")),
        Option("1080to1440", "1080p upscaled to 1440p", args=("--res", "1080to1440")),
        Option("4k", "3840 × 2160 (4K)", args=("--res", "4k")),
    ), tip="The output size. Series X only: on Series S the DLSS mode sets the picture."),
    Choice("window", "Window", (
        Option("window", "Windowed"),
        Option("full", "Fullscreen (no border)", settings=(("VICTORY_FULLSCREEN", "1"),)),
    )),
    Choice("dlss", "DLSS", (
        Option("quality", "Quality", args=("--dlss", "quality")),
        Option("balanced", "Balanced", args=("--dlss", "balanced")),
        Option("performance", "Performance", args=("--dlss", "performance")),
        Option("ultraperformance", "Ultra performance", args=("--dlss", "ultraperformance")),
        Option("dlaa", "DLAA (native, slowest)", args=("--dlss", "dlaa")),
        Option("off", "Off (the game's upscaling)", args=("--dlss", "off")),
    ), tip="Needs NVIDIA's DLSS files, which the launcher offers to download when it builds. DLAA is Quality on "
           "Series S."),
    Choice("framegen", "Frame generation", (
        Option("off", "Off"),
        Option("ready", "Ready, switched on with F1", args=("--framegen-ready",)),
        *(Option(str(times), f"{times}x", args=("--framegen", str(times))) for times in range(2, 7)),
    ), tip="DLSS frame generation needs an RTX 40 or later; 3x to 6x need an RTX 50. Ready but off still runs "
           "slower than off."),
    FG_TYPE_CHOICE,
    FPS_CHOICE,
    Choice("rt", "Ray tracing", (
        Option("off", "Off"),
        Option("on", "On (slower)", settings=(("VICTORY_BVH_BUILDER", "1"),)),
    ), tip="The game's own ray tracing: light, shadows and reflections, as the F1 menu's RAY TRACING. Slower, and it "
           "needs more of the card's memory. Off, a light estimate stands in."),
)
# The F1 rows those choices offer themselves.
NVIDIA_OWN_ROWS = frozenset({"VICTORY_FULLSCREEN", "VICTORY_BVH_BUILDER"})
NVIDIA_CHOICES = NVIDIA_PLAY_CHOICES + f1_choices("nvidia", NVIDIA_OWN_ROWS)
# What the F1 menu saves for those settings.
NVIDIA_PLAY_KEYS = (
    "VICTORY_MENU_CONSOLE", "VICTORY_MENU_RES", "VICTORY_MENU_S_RES", "VICTORY_MENU_DLSS", "VICTORY_MENU_FRAMEGEN",
    "VICTORY_MENU_FPS", "VICTORY_FULLSCREEN", "VICTORY_BVH_BUILDER", "VICTORY_MENU_FG_TYPE",
)
NVIDIA_MENU_KEYS = tuple(dict.fromkeys((*NVIDIA_PLAY_KEYS, *f1_keys("nvidia", NVIDIA_OWN_ROWS))))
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
        choices=NVIDIA_CHOICES,
        menu_file="victory/victory-settings.txt",
        menu_keys=NVIDIA_MENU_KEYS,
        options_hint="e.g. VICTORY_X=1 · other play arguments",
        launch_note=(
            "Game settings here win over the same ones in the F1 menu, which still sets everything else. "
            + "DLSS and frame generation use NVIDIA's files, which the launcher offers to download when it builds. "
            + "With frame generation on or ready, the first start of a new build makes every shader before the game "
              "starts. "
            + ("F1 changes that restart the game close it under Proton instead, so start it again."
               if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


DARNER_REPOSITORY = "https://codeberg.org/TrustNo1-Coder/Darner"
# VIctory-NVIDIA, renamed after its GitHub repository was taken down: darner.exe, DARNER_ switches,
# %LOCALAPPDATA%\darner, and a new history on Codeberg. At its first start it moves %LOCALAPPDATA%\victory there and
# takes VICTORY_ switches as DARNER_ ones where those are unset; the launcher passes the new names, since `play` sets
# its own DARNER_ defaults, which an old name would not override.


def _darner(choices: tuple[Choice, ...]) -> tuple[Choice, ...]:
    """VIctory-NVIDIA's choices under Darner's names."""
    def renamed(text: str) -> str:
        return text.replace("victory.exe", "darner.exe").replace("%LOCALAPPDATA%\\victory", "%LOCALAPPDATA%\\darner")
    return tuple(replace(
        choice, tip=renamed(choice.tip),
        options=tuple(replace(option, settings=tuple(
            (f"DARNER_{_bare(key)}" if key.startswith("VICTORY_") else key, value) for key, value in option.settings
        )) for option in choice.options),
    ) for choice in choices)


DARNER_CHOICES = _darner(tuple(choice for choice in NVIDIA_PLAY_CHOICES if choice.key != "rt")) + (
    # F1's RAY TRACING row: the two switches it stands for (they never run together).
    Choice("rt", "Ray tracing", (
        Option("off", "Off"),
        # "on", as the launcher saved VIctory-NVIDIA's software ray tracing.
        Option("on", "Software (the title's own, emulated)", settings=(("DARNER_BVH_BUILDER", "1"),)),
        Option("hardware", "Hardware (the card's RTX cores)", settings=(("DARNER_HW_RT", "1"),)),
    ), tip="The game's own ray tracing: light, shadows and reflections, as the F1 menu's RAY TRACING. Software walks "
           "it in translated shaders; hardware on the card's ray tracing cores. Slower, and it needs more of the card's "
           "memory. Off, a light estimate stands in."),
    Choice("ultra", "Ultra performance", (
        Option("off", "Off"),
        Option("on", "On (weak PCs: the cheapest picture)", settings=(("DARNER_MENU_ULTRA", "1"),)),
    ), tip="F1's ULTRA PERFORMANCE preset: ray tracing, the water light, the light, reflection and fog estimates, "
           "repainted textures and the gray shadow lift off, and the card's memory kept to 6 GB, whatever the other "
           "settings say. Its other presets (low to max) are sets of the settings below."),
) + tuple(
    # Its Series S row is called RESOLUTION, as the Series X one is.
    replace(choice, label="Series S resolution") if choice.key == "menu_s_res" else choice
    for choice in f1_choices("nvidia", NVIDIA_OWN_ROWS | {"VICTORY_HW_RT", "VICTORY_MENU_ULTRA"})
)
DARNER_MENU_KEYS = tuple(dict.fromkeys((
    *(f"DARNER_{_bare(key)}" for key in NVIDIA_PLAY_KEYS), "DARNER_HW_RT", "DARNER_MENU_ULTRA", "DARNER_MENU_PRESET",
    "DARNER_MENU_RT", *f1_keys("nvidia", NVIDIA_OWN_ROWS),
)))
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
        choices=DARNER_CHOICES,
        menu_file="darner/darner-settings.txt",
        menu_keys=DARNER_MENU_KEYS,
        options_hint="e.g. DARNER_X=1 · other play arguments",
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}


TUFF_REPOSITORY = "https://github.com/GamingCommunityCC/VIctory-TUFF"
# A VIctory-NVIDIA fork from before its window, ultra performance and ray tracing settings, working on smoothness:
# the title's compute on a compute queue of its own, and shorter waits for pipelines. Its `play` takes settings as
# --set, as VIctory-NVIDIA's does, and the F1 menu's saved console, picture, DLSS, frame generation and frame cap win
# over play's options, so the launcher writes its picks into the menu's file before each start (play applies every
# switch saved there, the async compute switch its removed trainer used to save among them). Since 30 November it
# also has a performance mode and an adaptive frame rate target.
TUFF_CHOICES = (
    CONSOLE_CHOICE,
    Choice("resolution", "Resolution", (
        Option("1440", "2560 × 1440", args=("--res", "1440")),
        Option("1080", "1920 × 1080", args=("--res", "1080")),
        Option("1080to1440", "1080p upscaled to 1440p", args=("--res", "1080to1440")),
        Option("4k", "3840 × 2160 (4K)", args=("--res", "4k")),
    ), tip="The output size. Series X only: Series S keeps its own."),
    Choice("dlss", "DLSS", (
        Option("quality", "Quality", args=("--dlss", "quality")),
        Option("balanced", "Balanced", args=("--dlss", "balanced")),
        Option("performance", "Performance", args=("--dlss", "performance")),
        Option("dlaa", "DLAA (native, slowest)", args=("--dlss", "dlaa")),
        Option("off", "Off (the game's upscaling)", args=("--dlss", "off")),
    ), tip="Needs NVIDIA's DLSS files, which the launcher offers to download when it builds."),
    Choice("framegen", "Frame generation", (
        Option("ready", "Ready, switched on with F1"),
        *(Option(str(times), f"{times}x", args=("--framegen", str(times))) for times in range(2, 7)),
        Option("none", "Not loaded", args=("--no-framegen-ready",)),
    ), tip="The fork's own runs use 2x. DLSS frame generation needs an RTX 40 or later; 3x to 6x need an RTX 50."),
    FPS_CHOICE,
    Choice("perf", "Performance mode", (
        Option("off", "Off"),
        Option("on", "On", args=("--perf",)),
    ), tip="play --perf: 1080p inside with DLSS Balanced unless picked otherwise above, async compute, the fork's "
           "patches that gate ray tracing and lower detail, and its adaptive frame rate governor."),
    Choice("adaptive_fps", "Adaptive frame rate target", (
        Option("off", "Off"),
        *(Option(fps, f"{fps} fps", args=("--adaptive-fps", fps)) for fps in ("30", "40", "45", "60")),
    ), tip="play --adaptive-fps: the fork's governor lowers crowd density and detail to hold this frame rate."),
    Choice("async", "Async compute", (
        Option("off", "Off"),
        Option("on", "On (experimental)", settings=(("VICTORY_ASYNC_QUEUE", "1"),)),
    ), tip="The title's compute work on a compute queue of its own, beside its drawing, as on the console "
           "(VICTORY_ASYNC_QUEUE). The fork measured 3 to 9 % less time a frame; it is off by default upstream."),
    Choice("rt", "Ray tracing", (
        Option("off", "Off"),
        Option("on", "On (slow, broken)", settings=(("VICTORY_BVH_BUILDER", "1"),)),
    ), tip="The game's own ray tracing, the F1 menu's RAY TRACING (SLOW, BROKEN): light, shadows and reflections. "
           "Off, a light estimate stands in."),
) + f1_choices("tuff", NVIDIA_OWN_ROWS)
TUFF_MENU_KEYS = tuple(dict.fromkeys((
    "VICTORY_MENU_CONSOLE", "VICTORY_MENU_RES", "VICTORY_MENU_DLSS", "VICTORY_MENU_FRAMEGEN", "VICTORY_MENU_FPS",
    "VICTORY_ASYNC_QUEUE", "VICTORY_BVH_BUILDER", *f1_keys("tuff", NVIDIA_OWN_ROWS),
)))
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
        choices=TUFF_CHOICES,
        menu_keys=TUFF_MENU_KEYS,
        options_hint="e.g. VICTORY_ASYNC_AB=30 · other play arguments",
        launch_note=(
            "Game settings here win over the same ones in the F1 menu, which still sets everything else. "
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
# `victory run <exe> --console <profile> --execute`. Its settings are the Game settings below, as that launcher maps
# them; a picked setting wins over these.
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
)
FOXHOUND_CHOICES = (
    # The 1440p output needs the Series X profile (`victory run` refuses it on Series S), so the resolution picks
    # the profile, as in foxhound's launcher. 1080p upscaled to 1440p is its script launcher's.
    Choice("resolution", "Resolution", (
        Option("1440", "1440p: Series X profile (tested)", args=("--console", "series-x"),
               settings=(("VICTORY_NATIVE_1440P", "1"),)),
        Option("1080to1440", "1080p upscaled to 1440p: Series X profile", args=("--console", "series-x"),
               settings=(("VICTORY_RENDER_1080P", "1"),)),
        Option("3440", "3440x1440 ultrawide: Series X profile (one display)", args=("--console", "series-x"),
               settings=(("VICTORY_NATIVE_ULTRAWIDE", "1"),)),
        Option("4k", "4K: Series X profile", args=("--console", "series-x")),
        Option("1080", "1080p class: Series S profile (lightest)", args=("--console", "series-s")),
    ), tip="The console profile the title runs on, and its output size. Series S is the lightest on the card's "
           "memory, for cards under 12 GB."),
    Choice("dlss", "DLSS", tuple(
        Option(mode, label, settings=(("VICTORY_DLSS", "1"), ("VICTORY_DLSS_MODE", mode)))
        for mode, label in (("balanced", "Balanced"), ("quality", "Quality"), ("performance", "Performance"),
                            ("dlaa", "DLAA (scene at full size)"))
    ) + (Option("off", "Off (the title's own upscaling)"),),
        tip="Needs NVIDIA's DLSS files, which the launcher offers to download when it builds. Balanced is foxhound's "
            "default since v0.8.2; its frame generation with Quality froze the development PC."),
    Choice("display", "Display", (
        Option("fullscreen", "Fullscreen (borderless)", settings=(("VICTORY_DISPLAY", "fullscreen"),)),
        Option("borderless", "Borderless window", settings=(("VICTORY_DISPLAY", "borderless"),)),
        Option("windowed", "Window with a title bar", settings=(("VICTORY_DISPLAY", "windowed"),)),
    )),
    Choice("framegen", "Frame generation", (
        Option("off", "Off"),
        Option("2", "DLSS 2x (RTX 40 or later)", settings=(("VICTORY_FRAMEGEN", "1"),)),
        *(Option(times, f"DLSS {times}x (RTX 50, untested upstream)",
                 settings=(("VICTORY_FRAMEGEN", "1"), ("VICTORY_FRAMEGEN_FRAMES", times))) for times in ("3", "4")),
        Option("fsr", "AMD FSR 3, 2x", settings=(("VICTORY_FSR_FRAMEGEN", "1"), ("VICTORY_FG_RECT", "auto"),
                                                ("VICTORY_FG_BARS_CLEAR", "1"))),
        Option("lossless", "Lossless Scaling (start it yourself)", settings=(
            ("VICTORY_DISPLAY", "windowed"), ("VICTORY_TEARING", "0"), ("VICTORY_HELPER_PRIORITY", "0"))),
    ), tip="DLSS frame generation needs DLSS on and full screen. FSR 3 needs AMD's FidelityFX files in a fidelityfx "
           "folder beside victory.exe, and DLSS upscaling on the Series X profile. Lossless Scaling sets the game up "
           "for that app, as foxhound's launcher does: a window, helper threads at normal priority. That launcher also "
           "leaves 2.5 GB of the card to the app: pick a VRAM limit about that much under your card's."),
    Choice("vram", "VRAM limit", (Option("auto", "Auto (what the driver reports)"),) + tuple(
        Option(gb, f"{gb} GB", settings=(("VICTORY_VRAM_BUDGET_MB", str(int(gb) * 1024)),))
        for gb in ("6", "8", "10", "12", "16", "20", "24")
    ), tip="The most of the card's memory the layer plans with. Upstream's tested setup uses 11.6 GB at 1440p."),
    Choice("textures", "Texture loading", (
        Option("sharp", "All detail loaded (sharp)"),
        Option("ondemand", "Detail on demand (less VRAM, can blur)", settings=(("VICTORY_LEVELS_ON_DEMAND", "1"),)),
    )),
    Choice("water", "Water", (
        Option("light", "With its light (dark patches can show)"),
        Option("nopatches", "No dark patches (darker water, faster)",
               settings=(("VICTORY_LEAVE_OUT", FOXHOUND_LEAVE_OUT + ",5dc3b25986622949,6f225b641c5b0708"),)),
    ), tip="Two of the water's light programs leave some tiles black on NVIDIA; leaving them out removes the "
           "patches, and the water looks darker and bluer."),
    Choice("ambient", "Dark areas", tuple(
        Option(level, label, settings=(("VICTORY_AMBIENT", level),)) for level, label in (
            ("0.8", "As tested (0.8)"), ("0.6", "Darker (0.6)"), ("1.0", "Brighter (1.0)"), ("1.3", "Bright (1.3)"),
            ("1.6", "Brightest (1.6)"),
        )
    ), tip="With ray tracing off, how much of the indirect-light estimate lifts rooms and shadows."),
    Choice("rt", "Ray tracing", (
        Option("off", "Off"),
        Option("on", "On (slow, broken)", settings=(("VICTORY_BVH_BUILDER", "1"),)),
    ), tip="The title's own ray tracing (VICTORY_BVH_BUILDER): slow and with a broken picture on this base."),
    Choice("fps", "Frame rate", (
        Option("title", "30 fps (the title's own)"),
        Option("40", "40 fps (experimental)", settings=(("VICTORY_FRAME_INTERVAL_MS", "25"),)),
        Option("60", "60 fps (up to 60; uneven in busy scenes)", settings=(("VICTORY_FRAME_INTERVAL_MS", "16.667"),)),
    ), tip="The rate the title is told to run at. foxhound recommends a steady 30; 60 raised light scenes to about 39 "
           "fps on its PC, while busy ones stay near 20-30. 60 also wants 30 GB of RAM and 12 processor threads."),
    Choice("log", "Log", (
        Option("full", "Full (for bug reports)", settings=(("VICTORY_LOG", "info"),)),
        Option("warn", "Warnings only", settings=(("VICTORY_LOG", "warn"),)),
    )),
)
FOXHOUND_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build foxhound"),),
        command=("{artifact}", "run", "{game}", "--execute", "{options}"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        **FORK_WARMUP,
        launch_env=FOXHOUND_LAUNCH_ENV,
        streamline=True,
        console_modes=(),
        choices=FOXHOUND_CHOICES,
        options_hint="Put -- before arguments for the game",
        launch_note=(
            "Uses the switches foxhound's own launcher sets. Its F1 settings window is part of that launcher, so "
            "change settings here instead. DLSS uses NVIDIA's files, which the launcher offers to download when it "
            "builds." + (" Proton launch is experimental." if host == "linux" else "")
        ),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


RAZDA4A_REPOSITORY = "https://github.com/crossducking/RAZDA4A-ENGINE"
# RAZDA4A ENGINE (formerly RAZDA4A XEN): a VIctory fork for AMD Radeon RDNA2 or newer on 16 GB PCs. Its main branch is
# a prebuilt package; the launcher builds the dev branch's source instead. Its RAZDA4A XEN.bat (and the .NET launcher
# beside it) clears VICTORY_*, sets the switches below and starts `victory run --console series-s <exe> --execute`;
# their settings window's profiles and settings are the game settings. Its PC FidelityFX (FSR) upscaling and frame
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
# Its Safe Mode profile (presets\4_Safe_Mode_8GB_12GB_VRAM.bat): VSync, tighter memory budgets for 8-12 GB cards.
RAZDA4A_SAFE = _env(
    "VICTORY_ALLOW_TEARING=0 VICTORY_VSYNC=1 VICTORY_SUBMIT_FRAMES=1 VICTORY_THIN_THREADS=4 VICTORY_FILE_PHYSICAL=1 "
    "VICTORY_STAGING_BAR=0 VICTORY_SEGMENT_TIGHT=85 VICTORY_TEXTURE_KEEP_PERCENT=54 VICTORY_TEXTURE_ROOM_PERCENT=74 "
    "VICTORY_TEXTURE_STAGE_MB=64 VICTORY_STAGING_MAX_MB=96 VICTORY_STAGING_IDLE_MS=1000 VICTORY_WINDOW_BUDGET_MB=96 "
    "VICTORY_WINDOW_IDLE_MS=2000 VICTORY_SEND_SPARE_MB=24 VICTORY_SCRATCH_SPARE_MB=32 VICTORY_READ_KEEP_MB=16 "
    "VICTORY_CARD_BUFFERS_MIN_KB=128 VICTORY_CARD_BUFFERS_MB=768 VICTORY_CARD_ROOM_FOR_TARGETS_MB=1536 "
    "VICTORY_LIST_IDLE_MOST=128 VICTORY_LIST_IDLE_TRIM_S=30 VICTORY_LATE_WAIT_LISTS=128 VICTORY_SNAPSHOT_POOL=24"
)


def _switch(key: str, label: str, var: str, values: tuple[tuple[str, str], ...], tip: str) -> Choice:
    """A setting of RAZDA4A's settings window: the first value is its launch script's, which the base sets."""
    return Choice(key, label, tuple(
        Option(value, text, settings=() if index == 0 else ((var, value),)) for index, (value, text) in enumerate(values)
    ), tip=tip)


RAZDA4A_CHOICES = (
    Choice("profile", "Profile", (
        Option("balanced", "Main (12-16 GB of video memory)"),
        Option("safe", "Safe mode (8 GB of video memory)", settings=RAZDA4A_SAFE),
    ), tip="Main: the verified Stage 3.8 setup. Safe mode: VSync, file-backed console memory and tighter memory "
           "budgets for 8 GB cards; it wins over the settings below that it sets."),
    _switch("fsr_pc", "PC FidelityFX upscaling (FSR)", "VICTORY_FSR_PC", (("1", "On"), ("0", "Off (the game's own)")),
            "AMD's PC FSR upscaler in place of the game's own, as RAZDA4A always starts. Needs AMD's FidelityFX "
            "files, which the launcher offers to download when it builds; without them the game stops at the start."),
    _switch("skip_intro", "Startup intro videos", "VICTORY_SKIP_INTRO", (("0", "Play"), ("1", "Skip")),
            "Fast-forwards the boot clips to their last frame; in-game videos stay."),
    _switch("vsync", "VSync", "VICTORY_VSYNC", (("0", "Off"), ("1", "On")),
            "Less tearing, a little more input latency. Safe mode turns it on."),
    _switch("tearing", "Allow tearing", "VICTORY_ALLOW_TEARING", (("1", "On"), ("0", "Off")),
            "With VSync off: the lowest latency, friendly to FreeSync and other variable refresh."),
    _switch("hudless", "HUD-less frame generation", "VICTORY_FRAMEGEN_HUDLESS", (("1", "On"), ("0", "Off")),
            "Frame generation gets the picture without the interface, so the HUD and minimap do not ghost."),
    _switch("panel", "Performance overlay (F3)", "VICTORY_PANEL", (("1", "On"), ("0", "Off")),
            "Native and generated frame rate, frame times, GPU, video memory, RAM and CPU. F3 toggles it."),
    _switch("panel_pos", "Overlay corner", "VICTORY_PANEL_POS", (
        ("top-right", "Top right"), ("top-left", "Top left"), ("bottom-right", "Bottom right"),
        ("bottom-left", "Bottom left"),
    ), "Top right keeps the game's top-left text clear."),
    _switch("file_physical", "File-backed console memory", "VICTORY_FILE_PHYSICAL", (
        ("0", "Off"), ("1", "On"), ("auto", "Auto"),
    ), "The console's physical memory in a sparse file on the SSD instead of RAM: about 3.5 GB less committed on "
       "16 GB PCs. Off by default since it stalled Windows 10 and PCs without Resizable BAR; Safe mode turns it on."),
    _switch("pipeline_workers", "Shader pipeline workers", "VICTORY_PIPELINE_WORKERS",
            (("2", "2"), ("4", "4"), ("6", "6")), "Background threads making GPU pipelines. 2 keeps 6-core CPUs responsive."),
    _switch("thin_threads", "Command list threads", "VICTORY_THIN_THREADS",
            (("5", "5"), ("4", "4"), ("6", "6"), ("8", "8")),
            "Threads translating the game's draw lists. 5 suits 6-core CPUs; 6 to 8 for 8 cores or more."),
    _switch("join_parts", "Joined list parts", "VICTORY_JOIN_PARTS", (("12", "12"), ("8", "8")),
            "12 keeps vehicle doors and sub-meshes whole on 6-core CPUs."),
    _switch("submit_frames", "Frames submitted ahead", "VICTORY_SUBMIT_FRAMES", (("2", "2"), ("1", "1")),
            "2: the most native frames; 1: the tightest pacing. Frame generation uses 1."),
    _switch("helper_priority", "Below-normal helper priority", "VICTORY_HELPER_PRIORITY", (("1", "On"), ("0", "Off")),
            "Background workers below normal priority, so the render threads stay responsive."),
    _switch("port_descriptors", "Descriptor write hooks", "VICTORY_PORT_DESCRIPTORS", (("1", "On"), ("0", "Off")),
            "Catches the game's descriptor writes instead of scanning whole heaps: a large CPU saving in busy scenes."),
    _switch("heap_recheck", "Heap recheck", "VICTORY_HEAP_RECHECK", (("0", "Off"), ("1", "On")),
            "Off skips redundant descriptor heap re-scans: 10-15 ms of CPU a frame in open-world streaming."),
    _switch("lane_core", "Dedicated submit core", "VICTORY_LANE_CORE", (("1", "On"), ("0", "Off")),
            "A clean CPU lane for the submitting thread, with the console's thread affinity virtualized."),
    # Last, so that it wins over the frames-ahead setting as RAZDA4A's launchers do.
    Choice("framegen", "AMD FidelityFX frame generation", (
        Option("off", "Off (pure native)"),
        Option("on", "On (2x, HUD-less)", settings=(
            ("VICTORY_FIDELITYFX_FRAMEGEN", "1"), ("VICTORY_FRAMEGEN_AHEAD", "0"), ("VICTORY_SUBMIT_FRAMES", "1"),
        )),
    ), tip="FSR 3.1 frame generation: one frame shown between each native one. Needs AMD's FidelityFX files."),
)
RAZDA4A_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build RAZDA4A ENGINE"),),
        launch_paths=VICTORY_LAUNCH_PATHS,
        launch_env=RAZDA4A_LAUNCH_ENV,
        **FORK_WARMUP,
        choices=RAZDA4A_CHOICES,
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
XMEM_CHOICES = (
    Choice("output", "Output", tuple(
        Option(size, label, settings=(("VICTORY_OUTPUT", size),)) for size, label in (
            ("2560x1440", "2560 × 1440"), ("1920x1080", "1920 × 1080"), ("3840x2160", "3840 × 2160 (4K)"),
            ("1664x936", "1664 × 936"), ("1280x720", "1280 × 720"), ("native", "The title's own"),
        )
    ), tip="The size the title renders and shows (VICTORY_OUTPUT)."),
    Choice("render_scale", "Render scale", (
        Option("default", "The title's (2/3)"),
        Option("1.0", "Full (1.0)", settings=(("VICTORY_RENDER_SCALE", "1.0"),)),
        Option("0.85", "0.85", settings=(("VICTORY_RENDER_SCALE", "0.85"),)),
        Option("0.75", "0.75", settings=(("VICTORY_RENDER_SCALE", "0.75"),)),
    ), tip="The title's own upscaler's scale on Series X (VICTORY_RENDER_SCALE). Upstream tested 1.0."),
    Choice("fsr_4k", "FSR 4 to 4K", (
        Option("off", "Off"),
        *(Option(mode, mode.title(), settings=(("VICTORY_FSR_4K", mode),)) for mode in ("quality", "balanced", "performance")),
    ), tip="AMD FSR 4 up to 3840 × 2160 on Series X (VICTORY_FSR_4K). Needs the FSR 4 files, which the build fetches "
           "when it finds a Steam Proton for AMD's bridge DLL."),
    Choice("upscaler", "Upscaler", (
        Option("title", "The title's pick"),
        Option("6", "The title's own", settings=(("VICTORY_UPSCALER", "6"),)),
        Option("7", "AMD FidelityFX", settings=(("VICTORY_UPSCALER", "7"),)),
    ), tip="VICTORY_UPSCALER: which upscaler the title uses (its own on Series X, FidelityFX on Series S)."),
    Choice("fullscreen", "Window", (
        Option("window", "Windowed"),
        Option("full", "Borderless full screen", settings=(("VICTORY_FULLSCREEN", "1"),)),
    ), tip="VICTORY_FULLSCREEN, at the screen's size (VICTORY_FULLSCREEN_RES=<w>x<h> in Launch options for another)."),
    Choice("rt", "Ray tracing", (
        # "off" was this launcher's first option before run.sh turned ray tracing on.
        Option("hardware", "On, with the card's node test"),
        Option("software", "On, without the card's node test", settings=(("VICTORY_BVH_HARDWARE", "0"),)),
        Option("off", "Off", settings=(("VICTORY_BVH_BUILDER", "0"),)),
    ), tip="The game's own ray tracing, on in run.sh since 30 November (VICTORY_BVH_BUILDER, VICTORY_BVH_HARDWARE)."),
    Choice("pages", "Title memory", (
        Option("moves", "Moves between RAM and card"),
        Option("stays", "Stays where it starts", settings=(("VICTORY_PAGES", "0"),)),
    ), tip="VICTORY_PAGES=0: title memory stays where it starts, RAM or card."),
    Choice("bink", "Movies", (
        Option("play", "Play"),
        Option("once", "Skip logos and intro", settings=(("VICTORY_SKIP_BINK", "1"),)),
        Option("all", "Skip all (menu backgrounds stay dark)", settings=(("VICTORY_SKIP_BINK", "all"),)),
    ), tip="VICTORY_SKIP_BINK: the title's Bink movies."),
    Choice("mute", "Sound", (
        Option("on", "On"),
        Option("mute", "Muted", settings=(("MUTE", "1"),)),
    ), tip="Muted plays into a silent PulseAudio or PipeWire sink of its own (needs pactl)."),
)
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
        settings_words=True,
        console_modes=("series-x", "series-s"),
        choices=XMEM_CHOICES,
        warmup=(*XMEM_RUN, "shaders", "{options}"),
        warmup_progress="count",
        warmup_pipelines=(*XMEM_RUN, "warm", "{options}"),
    ),
}

XMEM_NVIDIA_REPOSITORY = "https://github.com/CrumbleCode/VIctory-xmem-Nvidia"
# VIctory-xmem on Linux with an NVIDIA RTX card: NVIDIA's open kernel modules export the driver's memory as a dma-buf,
# and a Vulkan layer of its own (nvidia/um-layer, built into deps/ and named only in run.sh's environment) maps it
# at the title's addresses, so title memory is not copied every frame. setup.sh builds vkd3d-proton, that layer, a
# wineserver, the Windows SDK (through xwin) and VIctory; run.sh runs it as xmem's does. Ray tracing is off by default
# there (VICTORY_BVH_BUILDER=1 turns it on), and AMD's FSR 4 path is left out: it needs AMD's driver files.
XMEM_NVIDIA_CHOICES = (
    XMEM_CHOICES[0],
    Choice("render_scale", "Render scale", (
        Option("default", "The title's (2/3)"),
        Option("1.0", "Full (1.0)", settings=(("VICTORY_RENDER_SCALE", "1.0"),)),
        Option("0.85", "0.85", settings=(("VICTORY_RENDER_SCALE", "0.85"),)),
        Option("0.75", "0.75", settings=(("VICTORY_RENDER_SCALE", "0.75"),)),
        Option("0.5", "0.5 (17-24 % faster, softer)", settings=(("VICTORY_RENDER_SCALE", "0.5"),)),
    ), tip="The title's own upscaler's scale (VICTORY_RENDER_SCALE). 0.5 is 1280 × 720 inside 2560 × 1440."),
    next(choice for choice in XMEM_CHOICES if choice.key == "upscaler"),
    next(choice for choice in XMEM_CHOICES if choice.key == "fullscreen"),
    Choice("rt", "Ray tracing", (
        Option("off", "Off (a light estimate stands in)"),
        Option("on", "On", settings=(("VICTORY_BVH_BUILDER", "1"),)),
    ), tip="The title's ray tracing, off in run.sh since 4 December: about 4-6 fps more without it, and some dark "
           "rooms get an orange haze (VICTORY_BVH_BUILDER=1 turns it on)."),
    Choice("rt_skinning", "Skinning for ray tracing", (
        Option("keep", "Kept"),
        Option("skip", "Left out with ray tracing off", settings=(("VICTORY_SKIP_RT_SKINNING", "1"),)),
    ), tip="VICTORY_SKIP_RT_SKINNING: with ray tracing off, the skinning that only feeds the structure builder "
           "left out. Not measured upstream yet."),
    Choice("small_textures", "Small textures", (
        Option("4k", "At 4 KiB steps"),
        Option("64k", "At 64 KiB steps", settings=(("VICTORY_POOL_SMALL", "0"),)),
    ), tip="VICTORY_POOL_SMALL: about 1 GB more room for textures and fewer grey surfaces at 4 KiB (the default)."),
    Choice("small_apart", "Small texture blocks", (
        Option("apart", "Their own blocks"),
        Option("shared", "Shared with the others", settings=(("VICTORY_POOL_SMALL_APART", "0"),)),
    ), tip="VICTORY_POOL_SMALL_APART, with small textures at 4 KiB."),
    Choice("fullest", "Texture block order", (
        Option("first", "First with room"),
        Option("fullest", "Fullest with room", settings=(("VICTORY_POOL_FULLEST", "1"),)),
    ), tip="VICTORY_POOL_FULLEST: upstream measured no gain."),
    Choice("pool_move", "Move textures out of emptying blocks", (
        Option("off", "Off"),
        Option("on", "On", settings=(("VICTORY_POOL_MOVE", "1"),)),
    ), tip="VICTORY_POOL_MOVE: fewer grey slots, at the cost of uploading again."),
    Choice("waiting", "Textures still waiting", (
        Option("neutral", "Neutral texture"),
        Option("tiny", "A tiny copy of their own", settings=(("VICTORY_NO_NEUTRAL", "1"),)),
        Option("last", "What the slot showed before", settings=(("VICTORY_HELD_NEUTRAL", "0"),)),
    ), tip="What a texture slot shows until its texture is on the card (VICTORY_NO_NEUTRAL=1, VICTORY_HELD_NEUTRAL=0)."),
    Choice("gpu_written", "Textures the GPU wrote", (
        Option("kept", "Kept"),
        Option("overwrite", "Overwritten by uploads", settings=(("VICTORY_KEEP_GPU_WRITTEN", "0"),)),
    ), tip="VICTORY_KEEP_GPU_WRITTEN=0 brings back the \"confetti\" on faces and shirts."),
    Choice("pair_meet", "Waves that meet in branches", (
        Option("pairs", "Meet in pairs"),
        Option("wave64", "Keep waves of 64", settings=(("VICTORY_PAIR_MEET", "0"),)),
    ), tip="VICTORY_PAIR_MEET=0: waves of 64, which NVIDIA refuses."),
    Choice("prepare", "Known pipelines at the start", (
        Option("prepare", "Prepare"),
        Option("skip", "Skip", settings=(("VICTORY_PREPARE", "0"),)),
    ), tip="VICTORY_PREPARE=0 starts without preparing the known pipelines (hours the first time on NVIDIA)."),
    next(choice for choice in XMEM_CHOICES if choice.key == "bink"),
    Choice("auto_enter", "Account screen", (
        Option("off", "Press Enter yourself"),
        Option("pad", "Pass it by itself", settings=(("AUTO_ENTER", "1"),)),
        Option("xtest", "Pass it with X11 key events", settings=(("AUTO_ENTER", "xtest"),)),
    ), tip="AUTO_ENTER, where Enter does not reach the account screen."),
    next(choice for choice in XMEM_CHOICES if choice.key == "mute"),
)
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
        settings_words=True,
        console_modes=("series-x", "series-s"),
        choices=XMEM_NVIDIA_CHOICES,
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
MIRANDA_CHOICES = tuple(
    # No FSR 4 in this fork's `play`.
    replace(choice, options=choice.options[:3]) if choice is FG_TYPE_CHOICE else choice
    for choice in NVIDIA_PLAY_CHOICES
) + (
    Choice("window_copies", "Memory windows", (
        Option("two", "Two copies (default)"),
        Option("one", "One copy on the card (experimental)", settings=(("VICTORY_WINDOWS_BAR_MB", "12288"),)),
    ), tip="VICTORY_WINDOWS_BAR_MB=12288: one copy of each window of title memory, on the card, which the CPU writes "
           "directly. Miranda measured 4-8 GB less committed memory in one scene; it is off upstream while a wall "
           "paint fault is looked into."),
    Choice("fp16", "FP16 rounding modes", (
        Option("off", "Off"),
        Option("on", "On (experimental)", settings=(("VICTORY_FP16_ROUND_MODES", "1"),)),
    ), tip="Shaders keep the console's FP16 rounding modes (VICTORY_FP16_ROUND_MODES). Changes about 7 % of shaders, "
           "mostly in hair; which picture is closer is not known yet. Changes the shader cache."),
) + f1_choices("miranda", NVIDIA_OWN_ROWS)
MIRANDA_MENU_KEYS = tuple(dict.fromkeys((*NVIDIA_PLAY_KEYS, *f1_keys("miranda", NVIDIA_OWN_ROWS))))
MIRANDA_RECIPES = {
    host: replace(
        recipe,
        steps=(replace(recipe.steps[0], label="Build Miranda"),),
        launch_env=MIRANDA_LAUNCH_ENV,
        choices=MIRANDA_CHOICES,
        menu_keys=MIRANDA_MENU_KEYS,
    )
    for host, recipe in VICTORY_NVIDIA_RECIPES.items()
}


# Whiplash has no public repository: it comes as a zip from the team's post, holding Whiplash-Launcher, Whiplash-AMD
# and Whiplash-NVIDIA. Install asks for the extracted folder and imports the two layers into local Git checkouts.
# A VIctory-NVIDIA based layer: its `whiplash-nvidia.exe play` takes VIctory-NVIDIA's options, without other
# resolutions than 4K (Series X's stock output, rendered at 1440p), ultra performance DLSS or FSR 4. The team's
# release notes build the diag profile with diagnostics, and play with ray tracing on (VICTORY_BVH_BUILDER).
# Every row of its F1 menu is offered; the first option of each is the menu's own default.
def _toggle(key: str, label: str, var: str, on: str = "1", *, default_on: bool, tip: str = "",
            on_label: str = "On", off_label: str = "Off") -> Choice:
    # The default option sets nothing: `play` and the menu already start with it. Off clears a switch play sets.
    on_option = Option("on", on_label, settings=() if default_on else ((var, on),))
    off_option = Option("off", off_label, settings=((var, ""),) if default_on else ())
    return Choice(key, label, (on_option, off_option) if default_on else (off_option, on_option), tip=tip)


WHIPLASH_CHOICES = (
    CONSOLE_CHOICE,
    Choice("window", "Window", (
        Option("window", "Windowed"),
        Option("full", "Fullscreen (no border)", settings=(("VICTORY_FULLSCREEN", "1"),)),
    )),
    Choice("dlss", "DLSS", (
        Option("quality", "Quality", args=("--dlss", "quality")),
        Option("balanced", "Balanced", args=("--dlss", "balanced")),
        Option("performance", "Performance", args=("--dlss", "performance")),
        Option("dlaa", "DLAA (native, slowest)", args=("--dlss", "dlaa")),
        Option("off", "Off (the game's upscaling)", args=("--dlss", "off")),
    ), tip="Needs NVIDIA's DLSS files, which the launcher offers to download when it builds. On Series S the mode "
           "sets the render size: DLAA 1080p, Quality 720p, Balanced 626p, Performance 540p."),
    Choice("dlss_preset", "DLSS model preset", (
        Option("auto", "Chosen by DLSS"),
        *(Option(p, p.upper(), settings=(("VICTORY_DLSS_PRESET", p),)) for p in ("k", "j", "m", "l")),
    )),
    Choice("framegen", "Frame generation", (
        Option("off", "Off"),
        Option("ready", "Ready, switched on with F1", args=("--framegen-ready",)),
        *(Option(str(times), f"{times}x", args=("--framegen", str(times))) for times in range(2, 7)),
    ), tip="DLSS frame generation needs an RTX 40 or later; 3x to 6x need an RTX 50. Ready but off still runs "
           "slower than off."),
    Choice("fg_type", "Frame generation type", (
        Option("auto", "Auto", args=("--fg-type", "auto")),
        Option("dlss", "DLSS", args=("--fg-type", "dlss")),
        Option("fsr", "AMD FSR 3", args=("--fg-type", "fsr")),
    ), tip="Auto: DLSS frame generation on an RTX 40 or later, else FSR 3 (2x at most, needs AMD's FidelityFX files "
           "in VICTORY_FIDELITYFX_DIR; the launcher does not fetch them)."),
    Choice("fps", "Frame cap", tuple(
        Option(cap, label, args=("--fps", cap))
        for cap, label in (("1000", "None"), ("120", "120"), ("60", "60"), ("30", "30 (the game's own)"))
    )),
    Choice("rt", "Ray tracing: full BVH", (
        Option("on", "On", settings=(("VICTORY_BVH_BUILDER", "1"),)), Option("off", "Off"),
    ), tip="The team's default: the game's full ray tracing structure (experimental, a few frames a second for "
           "now). Off, a light estimate stands in."),
    Choice("bounce", "Real bounce light", (
        Option("off", "Off"),
        Option("on", "On (best picture, slower)", settings=(
            ("VICTORY_RT_RESOLVE", "1"), ("VICTORY_AMBIENT", ""), ("VICTORY_AMBIENT_AIR", ""),
            ("VICTORY_AMBIENT_SPECULAR", ""),
        )),
    ), tip="The game's own bounced light, with the light, fog and reflection estimates below cleared. About a "
           "quarter of the frame rate today."),
    Choice("ambient", "Ambient light fallback", (
        Option("0.8", "On (0.8)"),
        Option("1", "Brighter (1.0)", settings=(("VICTORY_AMBIENT", "1"),)),
        Option("0.5", "Dimmer (0.5)", settings=(("VICTORY_AMBIENT", "0.5"),)),
        Option("off", "Off", settings=(("VICTORY_AMBIENT", ""),)),
    ), tip="Runs whenever the full BVH does not. Real bounce light clears it."),
    _toggle("specular", "Reflection fallback", "VICTORY_AMBIENT_SPECULAR", default_on=True),
    Choice("fog", "Fog brightness clamp", (
        Option("1.5", "1.5"),
        Option("1", "1", settings=(("VICTORY_AMBIENT_AIR", "1"),)),
        Option("2", "2", settings=(("VICTORY_AMBIENT_AIR", "2"),)),
        Option("none", "None", settings=(("VICTORY_AMBIENT_AIR", ""),)),
    )),
    Choice("water", "Water lighting", (
        Option("on", "On"), Option("off", "Off", settings=(("VICTORY_WATER_LIGHT", "0"),)),
    ), tip="The water's own tiled lighting passes. Off leaves them out."),
    Choice("haze", "Heat haze and decal defrag", (
        Option("skip", "Skip (faster)"),
        Option("run", "Run (slower)", settings=(("VICTORY_LEAVE_OUT", ""),)),
    )),
    Choice("fps_line", "FPS counter", (
        Option("on", "On", settings=(("VICTORY_FPS_LINE", "1"),)),
        Option("off", "Off", settings=(("VICTORY_FPS_LINE", "0"),)),
    )),
    Choice("panel", "Performance overlay (F3)", (
        Option("off", "Off", settings=(("VICTORY_PANEL", "0"),)),
        Option("on", "On", settings=(("VICTORY_PANEL", "1"),)),
    )),
    _toggle("mouse", "Lock cursor to window", "VICTORY_MOUSE_CAPTURE", default_on=False),
    _toggle("ime", "Force English keyboard layout", "VICTORY_IME_ENGLISH", default_on=False),
    _toggle("early_depth", "Early depth test (early-Z)", "VICTORY_EARLY_DEPTH", default_on=True),
    Choice("wc_no_back", "Skip large GPU readbacks", (
        Option("off", "Off"), Option("on", "On", settings=(("VICTORY_WC_NO_BACK", "1"),)),
    ), tip="Off in play's own settings, on in the F1 menu's list."),
    _toggle("soft_views", "Soft views (no hitch at cuts)", "VICTORY_SOFT_VIEWS", "copies", default_on=True),
    _toggle("texture_no_wait", "Async texture uploads", "VICTORY_TEXTURE_NO_WAIT", default_on=True),
    *(Choice(key, label, (
        Option("2", "2"), Option("1", "1", settings=((var, "1"),)), Option("0", "Off", settings=((var, "0"),)),
    ), tip=tip) for key, label, var, tip in (
        ("relay", "Command relay", "VICTORY_RELAY", "2 is fastest. Off turns frame generation off."),
        ("card_steps", "GPU-side copies", "VICTORY_CARD_STEPS", "2 is fastest."),
        ("indirect_batch", "Draw call batching", "VICTORY_INDIRECT_BATCH", "2 is fastest."),
    )),
    Choice("card_min", "Compare on the card from", (
        Option("64", "64 KB"), Option("1024", "1024 KB", settings=(("VICTORY_CARD_BUFFERS_MIN_KB", "1024"),)),
    )),
    _toggle("thin", "Thin command lists", "VICTORY_THIN", default_on=True,
            tip="If characters' heads are missing, turn it off with async submission on: both off turns frame "
                "generation off."),
    Choice("join_parts", "Join submission parts", (
        Option("8", "8"), Option("1", "1 (Off)", settings=(("VICTORY_JOIN_PARTS", ""),)),
    )),
    _toggle("async_submit", "Async submission", "VICTORY_ASYNC_SUBMIT", default_on=False),
)
# What the F1 menu saves for those settings, cleared before each start so the launcher's choice wins.
WHIPLASH_MENU_KEYS = (
    *NVIDIA_PLAY_KEYS, "VICTORY_DLSS_PRESET", "VICTORY_RT_RESOLVE", "VICTORY_AMBIENT", "VICTORY_AMBIENT_SPECULAR",
    "VICTORY_AMBIENT_AIR", "VICTORY_WATER_LIGHT", "VICTORY_LEAVE_OUT", "VICTORY_FPS_LINE", "VICTORY_PANEL",
    "VICTORY_MOUSE_CAPTURE", "VICTORY_IME_ENGLISH", "VICTORY_EARLY_DEPTH", "VICTORY_WC_NO_BACK", "VICTORY_SOFT_VIEWS",
    "VICTORY_TEXTURE_NO_WAIT", "VICTORY_RELAY", "VICTORY_CARD_STEPS", "VICTORY_INDIRECT_BATCH",
    "VICTORY_CARD_BUFFERS_MIN_KB", "VICTORY_THIN", "VICTORY_JOIN_PARTS", "VICTORY_ASYNC_SUBMIT",
)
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
        choices=WHIPLASH_CHOICES,
        menu_keys=WHIPLASH_MENU_KEYS,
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
)
WHIPLASH_AMD_CHOICES = (
    Choice("switches", "Switch set", (
        Option("team", "Team default", settings=(
            ("VICTORY_THIN", "1"), ("VICTORY_JOIN_PARTS", "8"), ("VICTORY_UPLOAD_AHEAD", "1"),
        )),
        Option("safe", "Team safe mode", settings=(("VICTORY_UNDER_WIDE", "0"), ("VICTORY_LAND_ECHO", "0"))),
    ), tip="Safe mode is play.ps1 -Safe: without the newer, faster ways."),
    Choice("rt", "Ray tracing", (
        Option("on", "On", settings=(("VICTORY_BVH_BUILDER", "1"),)), Option("off", "Off (faster)"),
    ), tip="The team's default: the game's own ray tracing, through software intersection on the card for now."),
    Choice("resolution", "Resolution", tuple(
        Option(key, label, settings=tuple(
            (name, value) for name, value in (("VICTORY_OUTPUT", output), ("VICTORY_RENDER_SCALE", scale)) if value
        ))
        for key, label, output, scale in (
            ("default", "1440p → 4K (Series X default)", "", ""),
            ("960p-1440p", "960p → 1440p", "2560x1440", ""),
            ("720p-1080p", "720p → 1080p", "1920x1080", ""),
            ("480p-720p", "480p → 720p", "1280x720", ""),
            ("1080p-native", "1080p native", "1920x1080", "1.0"),
            ("1440p-native", "1440p native", "2560x1440", "1.0"),
            ("4k-native", "4K native", "3840x2160", "1.0"),
        )
    ), tip="The output size and render scale. The arrows are the game's 2/3 render scale to that output."),
    Choice("fsr_4k", "FSR at 4K", (
        Option("off", "Off"),
        *(Option(mode, mode.capitalize(), settings=(("VICTORY_FSR_4K", mode),))
          for mode in ("quality", "balanced", "performance")),
    ), tip="play.ps1 -Fsr4K: the title's own PC FidelityFX upscaling to 4K on Series X, from its retail build."),
    Choice("log", "Log", (
        Option("warn", "Warnings", settings=(("VICTORY_LOG", "warn"),)),
        Option("info", "Info", settings=(("VICTORY_LOG", "info"),)),
        Option("debug", "Debug (with D3D12 DRED)", settings=(("VICTORY_LOG", "debug"), ("VICTORY_D3D12_DRED", "light"))),
    ), tip="The Whiplash launcher's log level. Debug is its Advanced logging."),
)
WHIPLASH_AMD_RECIPES = {
    host: replace(
        recipe,
        steps=(_diag_step(recipe.steps[0], "Build Whiplash AMD (diag, as the team's notes say)", "victory"),),
        artifact=recipe.artifact.replace("/release/", "/diag/"),
        launch_paths=VICTORY_LAUNCH_PATHS,
        launch_env=WHIPLASH_AMD_LAUNCH_ENV,
        **FORK_WARMUP,
        choices=WHIPLASH_AMD_CHOICES,
        options_hint="e.g. VICTORY_TEXTURE_MAX=0 · put -- before arguments for the game",
        launch_note="For AMD Radeon RDNA 2 or newer. The team measures on 64 GB of RAM for now."
        + (" Linux support is not in Whiplash's release yet; Proton launch is experimental." if host == "linux" else ""),
    )
    for host, recipe in VICTORY_RECIPES.items()
}


# CNF's larp: a VIctory fork handed out as two zips, src.zip (the source, in a src folder with a .larp-root marker)
# and larp.zip (the program as its team built it, with no top folder: bin\larp.exe beside its launch scripts). Both
# are imported from their extracted folders, as Whiplash's zip is. Its settings are the F10 menu's, saved in its data
# folder: each LARP_ variable below fixes one for the run (the menu then cannot change it), so the first option of
# each leaves it to the menu. Its launch.ps1 sets LARP_FRAME_RATE from options.ini (60 as packed) and passes
# -skipToIIS to the title unless asked for the intro.
LARP_LAUNCH = ("{artifact}", "run", "{game}", "--execute", "--console", "{console_mode}", "{options}")
LARP_OPTIONS = "e.g. --card-budget 6000 LARP_DLSS_PRESET=K · larp's own options; the title's go after --"


def _larp_menu(key: str, label: str, variable: str, options: tuple[tuple[str, str], ...], tip: str) -> Choice:
    return Choice(key, label, (
        Option("menu", "In-game menu (F10)"),
        *(Option(value, text, settings=((variable, value),)) for value, text in options),
    ), tip=f"{tip} ({variable}; set here, the F10 menu cannot change it).")


LARP_CHOICES = (
    Choice("frame_rate", "Frame-rate cap", (
        Option("60", "60", settings=(("LARP_FRAME_RATE", "60"),)),
        Option("40", "40", settings=(("LARP_FRAME_RATE", "40"),)),
        Option("30", "30 (the console's)", settings=(("LARP_FRAME_RATE", "30"),)),
        Option("menu", "In-game menu (F10)"),
    ), tip="Frames a second the title aims for (LARP_FRAME_RATE). larp's options.ini sets 60, which wins over the "
           "F10 menu's cap."),
    _larp_menu("resolution", "Resolution", "LARP_RESOLUTION", tuple((size, size.replace("x", " × ")) for size in (
        "3840x2160", "2560x1440", "1920x1080", "1664x936", "1280x720")),
        "The title's output size, its window and back buffers, at the next start"),
    _larp_menu("upscaler", "Upscaler", "LARP_UPSCALER", (
        ("off", "The title's own"), ("dlss", "NVIDIA DLSS"), ("fsr", "AMD FSR")),
        "What upscales the picture in place of the title's own (FSR 4 on AMD cards that have it, else FSR 3.1)"),
    _larp_menu("upscaler_mode", "Upscaler mode", "LARP_UPSCALER_SCALE", (
        ("0.667", "Quality"), ("0.58", "Balanced"), ("0.5", "Performance"), ("0.333", "Ultra performance")),
        "Render size while DLSS or FSR upscales"),
    _larp_menu("sharpening", "Upscaler sharpening", "LARP_SHARPENING", (
        ("off", "Off"), *((f"0.{n}", f"0.{n}") for n in range(1, 10)), ("1", "1")),
        "FSR's sharpening under FSR, NVIDIA Image Scaling's under DLSS"),
    _larp_menu("frame_generation", "Frame generation", "LARP_FRAME_GENERATION", (
        ("off", "Off"), ("2x", "2x"), ("3x", "3x"), ("4x", "4x")),
        "Pictures generated between the title's frames (FSR makes one); needs DLSS or FSR upscaling"),
    _larp_menu("frame_generator", "Frame generator", "LARP_FRAME_GENERATOR", (
        ("dlss", "NVIDIA DLSS"), ("fsr", "AMD FSR")),
        "What generates the pictures between frames; either works with either upscaler"),
    _larp_menu("reflex", "NVIDIA Reflex", "LARP_REFLEX", (("off", "Off"), ("on", "On"), ("boost", "Boost")),
        "Lower latency on NVIDIA cards; Boost also holds the card at its highest clock"),
    _larp_menu("texture_detail", "Texture detail", "LARP_TEXTURE_DETAIL", (
        ("full", "Full"), ("1", "1 level down"), ("2", "2 levels down")),
        "Streamed textures coarser than the title asks, for a card whose memory fills"),
    Choice("dlss_preset", "DLSS preset", (
        Option("m", "M (larp's)"),
        *(Option(letter.lower(), letter, settings=(("LARP_DLSS_PRESET", letter),)) for letter in "ABCDEFGHIJKLNO"),
    ), tip="The DLSS model preset (LARP_DLSS_PRESET)."),
    Choice("stream_budget", "Streamed memory budget", (
        Option("default", "The title's"),
        *(Option(mb, f"{int(mb) // 1000} GB" if mb.endswith("000") else f"{mb} MB", args=("--stream-budget", mb))
          for mb in ("5000", "4000", "3000", "2000")),
    ), tip="--stream-budget: the title's budget for streamed textures and geometry, lower only (6236 MB as a "
           "Series X, 3977 as a Series S). For a card whose memory fills."),
    Choice("card_budget", "Card memory budget", (
        Option("default", "The system's"),
        *(Option(mb, f"{int(mb) // 1024} GB", args=("--card-budget", mb)) for mb in ("12288", "10240", "8192", "6144")),
    ), tip="--card-budget: the card memory larp goes by, where lower than the system's, for a card other programs share."),
    Choice("panel", "Performance panel (F9)", (
        Option("hidden", "Hidden at start"),
        Option("shown", "Shown at start", settings=(("LARP_PERF_OVERLAY", "1"),)),
    ), tip="LARP_PERF_OVERLAY: frame rate and time and memory, toggled with F9."),
    Choice("cores", "Thread placement", (
        Option("fast", "Fast cores"),
        Option("title", "As the title asks", settings=(("LARP_CORES", "title"),)),
        Option("free", "Not bound", settings=(("LARP_CORES", "free"),)),
    ), tip="LARP_CORES: where the title's threads run."),
    # Last: what follows `--` goes to the title.
    Choice("intro", "Intro video", (
        Option("skip", "Skip", args=("--", "-skipToIIS")),
        Option("play", "Play"),
    ), tip="The title's -skipToIIS, which larp's series-x.cmd passes unless given -Intro."),
)
LARP_LINUX = dict(
    runtime="proton",
    launch_note="Linux runs through Proton, which larp's team does not test; it is made for Windows and NVIDIA cards.",
    native_d3dcompiler=True,
)
LARP_COMMON = dict(
    command=LARP_LAUNCH,
    options_hint=LARP_OPTIONS,
    shader_cache="larp",
    setting_prefix="LARP_",
    console_modes=VICTORY_CONSOLES,
    choices=LARP_CHOICES,
    choice_args_last=True,
)
LARP_REQUIREMENTS = ("An NVIDIA card with a current driver, as larp's team says; AMD cards get FSR.",)
# Built from src.zip: shaders/replace's HLSL is compiled with dxc into target/shader-replace, which larp finds beside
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
    ),
    Project(
        key="nvidia",
        name="Darner",
        description="VIctory-NVIDIA, renamed: for NVIDIA RTX cards with DLSS, frame generation and the title's ray tracing.",
        repository=DARNER_REPOSITORY,
        setup_url=f"{DARNER_REPOSITORY}#quick-start-how-to-run-it",
        recipes=NVIDIA_RECIPES,
        previous_repositories=("https://github.com/trustno1-coder/VIctory-NVIDIA",),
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
        description="CNF's larp, a VIctory fork for NVIDIA cards with DLSS, FSR and frame generation, built from its src.zip.",
        repository="",
        setup_url="",
        recipes=LARP_SOURCE_RECIPES,
        game_input="file",
        accent="#f2c14e",
        bundle="src",
        bundle_name="CNF source",
        bundle_marker=".larp-root",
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
