"""Upstream build and launch recipes for the launcher library."""

import os
from dataclasses import dataclass, replace
from typing import Literal

from .releases import ReleaseSource

# Logical processors: some upstream launchers tune by them.
_CPUS = os.cpu_count() or 0


@dataclass(frozen=True)
class Step:
    command: tuple[str, ...]
    label: str
    working_directory: str = "{repo}"


@dataclass(frozen=True)
class Picker:
    """A launch setting offered for a layer that its own launcher sets and its game menu cannot: (label, value)
    choices with the layer's own ("", left unset) first. A picked value goes in `env` for a launch; Launch options'
    own entry for the variable still wins."""

    key: str
    title: str
    env: str
    choices: tuple[tuple[str, str], ...]
    tip: str = ""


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
    # Flags clang-cl adds to every C and C++ file of a cross-build (through CL): code written for Microsoft's
    # compiler may use instructions that compiler allows without asking, which clang wants turned on.
    cross_c_flags: tuple[str, ...] = ()
    # Flags for every Rust crate of the build (through RUSTFLAGS), as the layer's own release script sets them.
    rust_flags: str = ""
    companion_outputs: tuple[str, ...] = ()
    # Folders named to the layer by a variable: under the layer's runtime folder, or "{repo}/..." in its source.
    launch_paths: tuple[tuple[str, str], ...] = ()
    # Files named to the layer by a variable, as (variable, file under the runtime folder, the copy it starts from:
    # "{repo}/..."). The copy is made at the first launch and never again, so what the layer writes there (keys
    # rebound in its menu) outlives a rebuild or a newer zip. With neither file, the variable is left unset.
    launch_files: tuple[tuple[str, str, str], ...] = ()
    # A VIctory-style program's name (victory, darner, larp, ...), whose <NAME>_CACHE_DIR it sets.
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
    # How the game's window starts, as (label, value) with the layer's own choice ("") first: a value goes in
    # display_env for the run, and the layer's own setting (its in-game menu, Alt+Enter) applies otherwise.
    display_env: str = ""
    display_modes: tuple[tuple[str, str], ...] = ()
    # The frame rates the title can be capped at, as (label, value) with the layer's own choice ("") first: a value
    # goes in frame_rate_env for the run, in place of the one launch_env starts with, which is what is picked at first.
    frame_rate_env: str = ""
    frame_rates: tuple[tuple[str, str], ...] = ()
    # Further launch settings offered for the layer, each a row of the Play section.
    pickers: tuple[Picker, ...] = ()
    # Arguments a console mode adds before Launch options' own.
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
    # The variable that names the folder of Intel's XeSS files (upscaling and frame generation), for a layer that
    # takes them: fetched after the user agrees.
    xess_env: str = ""
    # On Linux: what turns the layer's HDR10 output on. The launcher's HDR switch, offered where this is set, adds
    # it to a launch and has Proton draw through Wayland, since an X11 window cannot show HDR there.
    hdr_env: tuple[tuple[str, str], ...] = ()
    # Builds for one kind of processor (sysinfo.cpu_variant's name): a prebuilt layer's program for it, started in
    # place of the artifact when it is there, and the Rust flags a source build adds on it.
    cpu_artifacts: tuple[tuple[str, str], ...] = ()
    cpu_rust_flags: tuple[tuple[str, str], ...] = ()


def frame_rate_start(recipe: Recipe) -> str:
    """The frame rate cap a layer starts with when none was picked: its launch_env's, else its own choice ("")."""
    return dict(recipe.launch_env).get(recipe.frame_rate_env, "")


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
    # A bundle its team publishes as GitHub releases: Install and Update download the newest one and import it.
    release: ReleaseSource | None = None

    @property
    def page(self) -> str:
        """Where the layer comes from, to open: its repository, else its releases."""
        return self.repository or (self.release.page if self.release else "")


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
# The Victory forks translate every shader with `victory shaders` and report a running count.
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


VICTORY_LAUNCH_PATHS = (("VICTORY_CACHE_DIR", "cache"), ("VICTORY_DATA_DIR", "data"))


def _env(text: str) -> tuple[tuple[str, str], ...]:
    """Settings written as an upstream script sets them: NAME=value words."""
    return tuple(tuple(pair.split("=", 1)) for pair in text.split())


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
        hdr_env=(("VICTORY_HDR", "1"),) if host == "linux" else (),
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
        hdr_env=(("DARNER_HDR", "1"),) if host == "linux" else (),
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


# mythical - larp: cnf's larp with Linux tooling of its own, on Radicle (git over HTTPS from a seed node). Its
# build.sh cross-builds larp.exe and fetches what it needs, each download pinned by SHA-256; without a terminal it
# declines every licence, so the step accepts them. start.sh runs larp through a Proton it finds with the patched
# vkd3d-proton DLLs the repository ships, in its own prefix, without network; data, cache and logs stay in the
# checkout. Settings are its environment variables or options.ini there.
MYTHICAL_REPOSITORY = "https://iris.radicle.network/z2tadPKSM3uTodtWFW6Fxwco7aksS.git"
MYTHICAL_PAGE = "https://radicle.network/nodes/iris.radicle.network/rad%3Az2tadPKSM3uTodtWFW6Fxwco7aksS"
MYTHICAL_RECIPES = {
    "linux": Recipe(
        dependencies=("bash", "cargo", "rustup", "clang-cl", "lld-link", "llvm-lib", "curl", "tar", "sha256sum",
                      "unshare"),
        steps=(Step(("env", "XWIN_ACCEPT_LICENSE=1", "D3DCOMPILER_ACCEPT_LICENSE=1", "FSR_ACCEPT_LICENSE=1",
                     "DLSS_ACCEPT_LICENSE=1", "STREAMLINE_ACCEPT_LICENSE=1", "bash", "build.sh"),
                    "Build larp.exe and fetch its files (build.sh)"),),
        artifact="target/x86_64-pc-windows-msvc/release/larp.exe",
        command=("env", "GAME_DIR={game_dir}", "CONSOLE={console_mode}", "bash", "start.sh", "{options}"),
        runtime="managed",
        requirements=(
            "Install Rust with rustup and LLVM (clang-cl, lld-link, llvm-lib), with curl, tar and unshare. The source "
            "selects its own Rust toolchain.",
            "build.sh fetches the Windows SDK with xwin, a native d3dcompiler_47.dll, and AMD's FSR and NVIDIA's DLSS "
            "and Streamline files, accepting their licences, each checked against a pinned SHA-256.",
            "It runs through a Steam Proton it finds (Proton-CachyOS, GE-Proton or Steam's) with 64-bit DXVK.",
        ),
        launch_note="Runs mythical's start.sh: its own Proton prefix, data, cache and logs stay in the build folder. "
                    "Its settings go in Launch options as start.sh flags (such as --gamescope) or in its options.ini.",
        options_hint="e.g. --gamescope · --safe · start.sh's flags",
        # start.sh sets Wine's Wayland driver up itself, with the Proton it finds.
        hdr_env=(("WAYLAND", "1"), ("HDR", "on")),
        rust_target="x86_64-pc-windows-msvc",
        saves_dir="{repo}/data",
        console_modes=("series-x", "series-s"),
    ),
}

# Panzanella's nativ64: a native Linux port. The title's own x86-64 code runs as a Linux process, with larp
# turning its Direct3D 12 into Vulkan through a patched vkd3d-proton; no Wine or Proton. build.sh builds it all,
# pinned, into build/stage, the release's layout. Its own launcher picks the card, the profiles and the game
# folder (from ~/.config/nativ64-launcher/config.toml) and prepares the shaders, so Launch opens that launcher.
NATIV64_REPOSITORY = "https://git.gtahub.st/Panzanella/linux-native"
NATIV64_RECIPES = {
    "linux": Recipe(
        dependencies=("bash", "cargo", "rustup", "cc", "c++", "meson", "ninja", "cmake", "glslangValidator", "widl",
                      "git", "curl", "python3"),
        steps=(Step(("bash", "build.sh"), "Build nativ64, vkd3d-proton and its launcher (build.sh)"),),
        artifact="build/stage/run.sh",
        command=("bash", "run.sh", "{options}"),
        runtime="managed",
        requirements=(
            "Install Rust with rustup, a C and C++ compiler, meson, ninja, cmake, glslang, widl (Arch: wine), the "
            "Vulkan and zlib headers, git, curl, Python 3.11 and binutils. `./build.sh check` in the build folder "
            "names what is missing.",
            "An NVIDIA or AMD card with a current Vulkan driver.",
        ),
        launch_note="Launch opens nativ64's own launcher. Set the game folder (the one with MicrosoftGame.config) in "
                    "~/.config/nativ64-launcher/config.toml as game_dir = \"…\", choose your card and a profile on "
                    "Settings, optionally press Prepare, then Play.",
        options_hint="run.sh's options",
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
LARP_REPOSITORY = "https://github.com/larpcity/larp"
# Moved from its author's account to the larpcity organization in December 2026, history unchanged.
LARP_PREVIOUS = ("https://github.com/gamingwithhomie/larp",)
LARP_LAUNCH = ("{artifact}", "run", "{game}", "--execute", "--console", "{console_mode}", "{options}", "--", "-skipToIIS")
LARP_OPTIONS = "e.g. --card-budget 6000 LARP_DLSS_PRESET=K · larp's own options"


# Under Proton, larp starts with what its team's linux/run.sh (in their linux-proton zips) sets: vkd3d-proton keeps
# pipelines in larp's cache rather than a second one of its own, DirectStorage gets more workers, staging and a
# 64 GB store, the title aims for 60 fps, and the card's vendor picks NVAPI and the device to use (a laptop's NVIDIA
# card over its integrated one) or RADV. Its DLSS, Reflex and frame generation defaults stay the F10 menu's.
LARP_LINUX = dict(
    runtime="proton",
    launch_note="Linux runs through Proton with the settings of larp's own Linux script. With LARP_PIPELINE_BLOBS=0 "
                "in Launch options, add VKD3D_CONFIG= too, as that script leaves vkd3d-proton's cache setting out then.",
    native_d3dcompiler=True,
    launch_env=(
        ("VKD3D_CONFIG", "pipeline_library_app_cache"),
        ("LARP_FRAME_RATE", "60"),
        ("LARP_DSTORAGE_WORKERS", str(min(16, max(4, (_CPUS or 8) * 2 // 3)))),
        ("LARP_DSTORAGE_STAGING_MB", "128"),
        ("LARP_DSTORAGE_CACHE_GB", "64"),
    ),
    hdr_env=(("LARP_HDR", "1"),),
    gpu_env=(
        ("nvidia", (
            ("PROTON_FORCE_NVAPI", "1"), ("VKD3D_FILTER_DEVICE_NAME", "NVIDIA"), ("DXVK_FILTER_DEVICE_NAME", "NVIDIA"),
        )),
        ("amd", (("AMD_VULKAN_ICD", "RADV"),)),
    ),
)
# A window mode of the launcher's own: the layer starts windowed and `centered` removes its frame and centres it.
CENTERED = "centered"
# larp makes black bars for a window that is not 16:9 by shrinking the picture inside its frame, which then is stretched
# back up and looks blocky. The centred window is 16:9, or a few pixels off it under Wayland, and needs none.
CENTERED_ENV = {"LARP_STRETCH": "1"}
LARP_COMMON = dict(
    command=LARP_LAUNCH,
    # LARP_DISPLAY_MODE fixes F10's Display mode for the run; left unset, F10 and Alt+Enter choose (and remember).
    display_env="LARP_DISPLAY_MODE",
    display_modes=(("Game's choice", ""), ("Windowed", "windowed"), ("Borderless", "borderless"),
                   ("Centered 16:9", CENTERED)),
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
        needs_dxc=True,
        steps=(Step(("cargo", "build", "--locked", "--release", "--target-dir", "target", "-p", "larp"),
                    "Build larp for Windows"),),
        artifact="target/release/larp.exe",
        runtime="native",
        requirements=(
            "Install Rust with rustup and Visual Studio C++ Build Tools. The launcher downloads Microsoft's current "
            "DirectX Shader Compiler for the replacement shaders (a Windows SDK's own can be too old); set DXC to "
            "use another.",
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


# Gimzzy's larp: a fork of CNF's larp with mouse and keyboard (Darner's), Streamline frame generation and MFG
# Unlocker loading. It has no public repository: its source (GimzzyLarpV<version>-Src.zip, no top folder) and its
# build (GimzzyLarpV<version>.zip, whose top folder has changed name between releases: Gimzzy-Larp, GimzzyLarpV4)
# are imported from their extracted folders. It runs as larp does; what its play.cmd adds is mouse and keyboard,
# from a bindings.ini that F10's Keybinds rewrites, kept here in the data folder so a newer zip does not undo it.
GIMZZY_BINDINGS = "data/bindings.ini"
# Under Proton it starts with what CNF's linux/run.sh sets, as Gimzzy has no Linux script of its own, less the
# DirectStorage worker and staging switches, which its larp does not read.
GIMZZY_LINUX = dict(
    LARP_LINUX,
    launch_note="Gimzzy has no Linux script of its own: under Proton it starts with the settings of CNF's larp "
                "that it reads.",
    launch_env=tuple((key, value) for key, value in LARP_LINUX["launch_env"]
                     if key not in ("LARP_DSTORAGE_WORKERS", "LARP_DSTORAGE_STAGING_MB")),
)
GIMZZY_REQUIREMENTS = ("An NVIDIA card with a current driver, as Gimzzy's notes say.",)
GIMZZY_SOURCE_RECIPES = {
    host: replace(
        recipe,
        launch_files=(("LARP_MNK_BINDINGS", GIMZZY_BINDINGS,
                       "{repo}/crates/larp-hle/src/modules/gameinput/default-bindings.ini"),),
        requirements=(*recipe.requirements[:-1], *GIMZZY_REQUIREMENTS),
        **(GIMZZY_LINUX if host == "linux" else {}),
    )
    for host, recipe in LARP_SOURCE_RECIPES.items()
}
GIMZZY_PACKAGE_RECIPES = {
    host: replace(
        recipe,
        launch_files=(("LARP_MNK_BINDINGS", GIMZZY_BINDINGS, "{repo}/bin/bindings.ini"),),
        requirements=(*recipe.requirements[:-1], *GIMZZY_REQUIREMENTS),
        **(GIMZZY_LINUX if host == "linux" else {}),
    )
    for host, recipe in LARP_PACKAGE_RECIPES.items()
}


# RicerBoy's larp-dilih (DropItLikeItsHot): CNF's larp with the DILIH work ported in. Its repository leaves the
# replacement shaders out, so it is taken as its release zip (Larp-dilih-<version>.zip, one top folder named
# larp-dilih-<build>), which has them compiled in bin\shader-replace and controls.ini in the folder above larp.exe,
# where larp-dilih finds both. Its launch.ps1 sets what CNF's does; under Proton it gets CNF's Linux settings.
DILIH_PACKAGE_RECIPES = {
    host: replace(
        recipe,
        **(dict(launch_note="Linux runs through Proton with the settings of CNF's larp Linux script, as larp-dilih "
                            "has none of its own.") if host == "linux" else {}),
    )
    for host, recipe in LARP_PACKAGE_RECIPES.items()
}

# The GitHub releases the prebuilt layers come from, the zip for the graphics card in use first: larp's team
# publishes one Windows zip for NVIDIA (larp-v<version>-windows-FULL.zip) and one of its AMD line, DILIH one zip.
LARP_RELEASES = ReleaseSource("larpcity/larp", (
    ("nvidia", r"^larp-v[^/]*-windows-FULL\.zip$"), ("amd", r"^larp-v[^/]*-amd-windows-amd-FULL\.zip$"),
))
DILIH_RELEASES = ReleaseSource("RicerBoy/DropItLikeItsHot", (("", r"^Larp-dilih-[^/]*\.zip$"),))
# LarpCity Neo: larp's team's C++ edition, published while it is rewritten, Windows only. Its build needs MSVC and
# its own README puts a built larp.exe into a release zip, so it comes as its release (one zip for NVIDIA and one
# for AMD, top folder LarpNeo). Every Neo release is a test. Its larp.exe takes larp's run arguments and reads
# LARP_DATA_DIR, LARP_CACHE_DIR, LARP_DLSS_PATH and LARP_FSR_PATH; its launch.ps1 adds the switches below.
NEO_RELEASES = ReleaseSource("larpcity/larpcity-neo", (
    ("nvidia", r"-windows-nvidia-FULL\.zip$"), ("amd", r"-windows-amd-FULL\.zip$"),
), prereleases=True)
NEO_ENV = (
    ("LARP_FRAME_RATE", "60"), ("LARP_PRELOAD_THREADS", "high"), ("LARP_ASYNC_PIPELINES", "1"),
    ("LARP_DS_TRIGGERS", "1"), ("LARP_PROMPTS", "auto"), ("LARP_TRAINER", "1"),
)
NEO_PACKAGE_RECIPES = {
    "linux": replace(
        LARP_PACKAGE_RECIPES["linux"],
        hdr_env=(),  # Not known to have HDR output.
        launch_note="LarpCity Neo is Windows only and untested under Proton: it starts with the settings of CNF's larp "
                    "Linux script and Neo's own.",
        launch_env=(*((key, value) for key, value in LARP_LINUX["launch_env"] if key != "LARP_FRAME_RATE"), *NEO_ENV),
    ),
    "windows": replace(LARP_PACKAGE_RECIPES["windows"], launch_env=NEO_ENV),
}

# Androtim's MiniXS: a larp fork for the lowest VRAM and RAM use, on NVIDIA and AMD cards. Its program is
# MiniXS.exe, with its replacement shaders compiled into it; `MiniXS run` takes larp's arguments. Without a D3D12
# folder beside it, it uses Windows' own Direct3D 12 (`MiniXS get-d3d12` fetches the Agility SDK's).
MINIXS_REPOSITORY = "https://github.com/Androtim/MiniXS"
MINIXS_REQUIREMENTS = ("An NVIDIA or AMD card with a current driver.",)
MINIXS_RECIPES = {
    host: replace(
        recipe,
        steps=(Step((*recipe.steps[0].command, "--bin", "MiniXS"), "Build MiniXS" + (" for Windows" if host == "windows" else "")),),
        artifact=recipe.artifact.replace("larp.exe", "MiniXS.exe"),
        hdr_env=(),  # Not known to have HDR output.
        launch_paths=(("LARP_DATA_DIR", "data"),),
        requirements=(
            *recipe.requirements[:1],
            *(("Its replacement shaders are compiled into MiniXS.exe with DXC: put dxc on the PATH or name it in DXC.",)
              if host == "linux" else
              ("`MiniXS.exe get-d3d12` puts Microsoft's Agility SDK beside it; without it, Windows' own Direct3D 12 "
               "is used.",)),
            *MINIXS_REQUIREMENTS,
        ),
    )
    for host, recipe in LARP_SOURCE_RECIPES.items()
}

# skuza's VODKA: a larp fork for higher frame rates and steady VRAM, NVIDIA RTX only, with VI-Ultrawide built in.
# Its workspace builds vodka.exe from package larp, with the replacement shaders compiled by DXC into
# target/shader-replace as larp's are; it takes larp's run arguments and folders. Its DirectStorage has no staging
# switch, so under Proton that one of CNF's settings is left out. Its own launcher (Tauri) is not built.
VODKA_REPOSITORY = "https://github.com/skuza-oss/vodka"
VODKA_REQUIREMENTS = (
    "An NVIDIA GeForce RTX card: VODKA's team builds and tests on NVIDIA only and says AMD cards often crash.",
    "An x86-64-v3 CPU (AVX2).",
)
VODKA_XESS = ("For Intel's XeSS frame generation: in F10's Picture page set Upscaler to DLSS, FSR or XeSS, Frame "
              "generation to 2x and Frame generator to xess, then restart the game.")
# What VODKA's own launcher sets that F10 cannot: the output size, fixed when the game starts (left unset, the
# console's own: 1920x1080 for Series S, 3840x2160 for Series X), and its experimental Rain Fix, off unless set to 1:
# KetcappDev's Universal Rain Fix, which brings back rain in free roam (otherwise it only falls in story moments)
# without changing a mission's weather. Its launcher's other weather switch, Dynamic Weather Fix (LARP_WEATHER_FIX,
# for weather that stops changing), is left to Launch options: one weather choice, the one for missing rain.
VODKA_PICKERS = (
    Picker("resolution", "Resolution", "LARP_RESOLUTION", (("Game's choice", ""), *((size, size) for size in (
        "3840x2400", "3840x2160", "3440x1440", "2560x1600", "2560x1440", "1920x1200", "1920x1080", "1680x1050",
        "1664x936", "1280x800", "1280x720"))),
        "The size the game renders its picture and window at, fixed when it starts. Game's choice is the console's "
        "own: 1920x1080 for Series S, 3840x2160 for Series X. With Centered 16:9, pick the window's size (2560x1440 "
        "on a 1440p-high screen) for the sharpest picture."),
    Picker("rain_fix", "Rain fix", "LARP_RAIN_FIX", (("Off", ""), ("On", "1")),
           "VODKA's experimental Rain Fix: rain falls in free roam again, not only in story moments, and missions "
           "keep their own weather. F10 can override it while playing."),
)
# Built for x86-64-v3 CPUs, as its team's releases are (linux/build.sh and scripts/build-release.ps1).
VODKA_RECIPES = {
    host: replace(
        recipe,
        steps=(Step(recipe.steps[0].command, "Build VODKA" + (" for Windows" if host == "windows" else "")),),
        artifact=recipe.artifact.replace("larp.exe", "vodka.exe"),
        rust_flags="-C target-cpu=x86-64-v3",
        frame_rate_env="LARP_FRAME_RATE",
        frame_rates=(("Game's choice", ""), ("30", "30"), ("40", "40"), ("60", "60")),
        pickers=VODKA_PICKERS,
        xess_env="LARP_XESS_PATH",
        # F10's Ray Reconstruction: nvngx_dlssd.dll, which it looks for in LARP_DLSS_PATH.
        ray_reconstruction=True,
        requirements=(
            *recipe.requirements[:2 if host == "linux" else 1],
            *(() if host == "linux" else
              ("Microsoft's Direct3D 12 Agility SDK 1.620.2 in a D3D12 folder beside vodka.exe: its "
               "scripts\\get-runtimes.ps1 -Components D3D12 fetches it.",)),
            *VODKA_REQUIREMENTS,
        ),
        **(dict(
            # Its Opus build hands the SSE4.1 files to Microsoft's compiler with no flag, as that compiler allows; an
            # AVX2 processor, which VODKA needs, has SSE4.1.
            cross_c_flags=("-msse4.1",),
            launch_note="VODKA's team calls Linux support experimental. Its log goes to last-run.log in the build's "
                        "runtime folder, as Proton can lose its output. " + VODKA_XESS,
            # What its linux/run.sh names too: under Proton a program's own output can get lost.
            launch_paths=(*recipe.launch_paths, ("LARP_LOG_FILE", "last-run.log")),
            launch_env=tuple((key, value) for key, value in recipe.launch_env if key != "LARP_DSTORAGE_STAGING_MB"),
        ) if host == "linux" else dict(launch_note=VODKA_XESS)),
    )
    for host, recipe in LARP_SOURCE_RECIPES.items()
}

# larp-more-better: a larp fork with native shader translation, DLSS Ray Reconstruction, and Intel XeSS and Streamline
# frame generation. Its crates build larp.exe as CNF's do. Its repository has no replacement shaders (its release zip
# adds a pack of compiled ones), so nothing is compiled with DXC and the game's own shaders are translated. Its
# DLSS folder holds the Streamline and Ray Reconstruction files too. Frame rate cap, upscaler and frame generator stay
# F10's; XeSS frame generation has no row there, only LARP_XESS_FG. Its own launcher is not built.
# sysinfo.cpu_variant's name for AMD Zen 5.
ZNVER5 = "znver5"
MORE_BETTER_REPOSITORY = "https://git.gtahub.st/larp-more-better/larp-more-better"
MORE_BETTER_NOTE = (
    "Ray Reconstruction: in F10 set Upscaler to dlss-rr, then restart the game. DLSS frame generation: set Frame "
    "generation to 2x or more. For Intel's XeSS frame generation instead, put LARP_XESS_FG=2 in Launch options; if "
    "DLSS's shows no extra frames, try LARP_FG_BACKEND=streamline there."
)
# larp-more-better's community weather fix (sov87's larp-weather-fix, for weather that stops changing or stays on one
# kind) is on unless LARP_WEATHER_FIX is 0; it has no rain fix of its own.
MORE_BETTER_PICKERS = (
    Picker("weather_fix", "Weather fix", "LARP_WEATHER_FIX", (("On", ""), ("Off", "0")),
           "larp-more-better's dynamic weather fix, on unless turned off here: the weather keeps changing through the "
           "seasons instead of getting stuck. Turn it off if the weather misbehaves in a mission."),
)
MORE_BETTER_RECIPES = {
    host: replace(
        recipe,
        steps=(Step(recipe.steps[0].command, "Build larp-more-better" + (" for Windows" if host == "windows" else "")),),
        needs_dxc=False,
        launch_paths=(("LARP_DATA_DIR", "data"), ("LARP_LOG_FILE", "last-run.log")),
        launch_env=tuple((key, value) for key, value in recipe.launch_env if key != "LARP_FRAME_RATE"),
        launch_note=MORE_BETTER_NOTE,
        options_hint="e.g. LARP_XESS_FG=2 · larp-more-better's own options",
        ray_reconstruction=True,
        xess_env="LARP_XESS_PATH",
        # Its team's Zen 5 build (larp-znver5.exe) is compiled for that processor; the output stays larp.exe.
        cpu_rust_flags=((ZNVER5, "-C target-cpu=znver5"),),
        pickers=MORE_BETTER_PICKERS,
        requirements=(
            *(recipe.requirements[:1] if host == "linux" else (
                "Install Rust with rustup and Visual Studio C++ Build Tools.",
                "On Windows 10, Microsoft's Direct3D 12 Agility SDK 1.620.2 may be needed in a D3D12 folder beside larp.exe.",
            )),
            *LARP_REQUIREMENTS,
        ),
    )
    for host, recipe in LARP_SOURCE_RECIPES.items()
}

# larp-more-better as its team builds it: its releases since 0.7.0 are pre-releases, published on its GitHub mirror as
# one zip (LarpMoreBetter-<version>.zip, top folder of the same name; its "-dropin" zips only update an older folder).
# Beside bin\larp.exe (x86-64-v3) it ships bin\larp-znver5.exe for AMD Zen 5, which its own launcher starts on those
# processors, as this one does. Its bin folder holds Streamline's and DLSS's files and FSR's, which larp-more-better
# finds there itself; its settings file lmb.toml (F10 writes it) is kept in the runtime folder, so an update keeps it.
MORE_BETTER_RELEASES = ReleaseSource(
    "larp-more-better/larp-more-better", (("", r"^(?!.*-dropin)LarpMoreBetter-[^/]*\.zip$"),), prereleases=True,
)
MORE_BETTER_PACKAGE_RECIPES = {
    host: replace(
        recipe,
        launch_paths=(("LARP_DATA_DIR", "data"), ("LARP_LOG_FILE", "last-run.log"), ("LARP_CONFIG", "lmb.toml")),
        launch_env=MORE_BETTER_RECIPES[host].launch_env,
        launch_note=MORE_BETTER_NOTE,
        options_hint=MORE_BETTER_RECIPES[host].options_hint,
        xess_env="LARP_XESS_PATH",
        cpu_artifacts=((ZNVER5, "bin/larp-znver5.exe"),),
        pickers=MORE_BETTER_PICKERS,
        requirements=(*recipe.requirements[:-1], *LARP_REQUIREMENTS),
    )
    for host, recipe in LARP_PACKAGE_RECIPES.items()
}

PROJECTS = (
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
        previous_repositories=LARP_PREVIOUS,
        game_input="file",
        accent="#f2c14e",
    ),
    Project(
        key="cnf_package",
        name="CNF (larp, prebuilt)",
        description="CNF's larp as its team built it, downloaded from its GitHub releases: nothing to compile.",
        repository="",
        setup_url="",
        release=LARP_RELEASES,
        recipes=LARP_PACKAGE_RECIPES,
        game_input="file",
        accent="#d9a62e",
        bundle="larp",
        bundle_name="larp",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="gimzzy",
        name="Gimzzy (larp)",
        description="Gimzzy's larp, a CNF larp fork with mouse and keyboard, built from its source zip.",
        repository="",
        setup_url="",
        recipes=GIMZZY_SOURCE_RECIPES,
        game_input="file",
        accent="#c77dff",
        bundle="GimzzyLarp-Src",
        bundle_name="Gimzzy source",
        bundle_marker="apps/larp/Cargo.toml",
    ),
    Project(
        key="gimzzy_package",
        name="Gimzzy (larp, prebuilt)",
        description="Gimzzy's larp as Gimzzy built it, imported from its release zip: nothing to compile.",
        repository="",
        setup_url="",
        recipes=GIMZZY_PACKAGE_RECIPES,
        game_input="file",
        accent="#9d4edd",
        bundle="GimzzyLarpV4",
        bundle_name="Gimzzy",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="dilih_package",
        name="larp-dilih (prebuilt)",
        description="RicerBoy's larp-dilih (DropItLikeItsHot), CNF's larp with DILIH's fixes, downloaded from its releases.",
        repository="",
        setup_url="",
        release=DILIH_RELEASES,
        recipes=DILIH_PACKAGE_RECIPES,
        game_input="file",
        accent="#ff7b39",
        bundle="larp-dilih",
        bundle_name="larp-dilih",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="neo_package",
        name="LarpCity Neo (prebuilt)",
        description="larp's team's experimental C++ edition of larp, downloaded from its test releases.",
        repository="",
        setup_url="",
        release=NEO_RELEASES,
        recipes=NEO_PACKAGE_RECIPES,
        game_input="file",
        accent="#7bd389",
        bundle="LarpNeo",
        bundle_name="LarpCity Neo",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="minixs",
        name="MiniXS",
        description="larp fork tuned for the lowest VRAM and RAM use on 8–16 GB NVIDIA and AMD cards.",
        repository=MINIXS_REPOSITORY,
        setup_url=f"{MINIXS_REPOSITORY}#building-from-source",
        recipes=MINIXS_RECIPES,
        game_input="file",
        accent="#4cc9f0",
    ),
    Project(
        key="vodka",
        name="VODKA",
        description="skuza's larp fork for higher frame rates and steady VRAM on NVIDIA RTX cards, with ultrawide built in.",
        repository=VODKA_REPOSITORY,
        setup_url=VODKA_REPOSITORY,
        recipes=VODKA_RECIPES,
        game_input="file",
        accent="#e0e7ff",
    ),
    Project(
        key="more_better",
        name="larp-more-better",
        description="larp fork with DLSS Ray Reconstruction, DLSS and Intel XeSS frame generation, and native shader translation.",
        repository=MORE_BETTER_REPOSITORY,
        setup_url=f"{MORE_BETTER_REPOSITORY}#readme",
        recipes=MORE_BETTER_RECIPES,
        game_input="file",
        accent="#7ee787",
    ),
    Project(
        key="more_better_package",
        name="larp-more-better (prebuilt)",
        description="larp-more-better as its team built it, downloaded from its test releases, with its AMD Zen 5 build.",
        repository="",
        setup_url="",
        release=MORE_BETTER_RELEASES,
        recipes=MORE_BETTER_PACKAGE_RECIPES,
        game_input="file",
        accent="#56c271",
        bundle="LarpMoreBetter",
        bundle_name="larp-more-better",
        bundle_marker="bin/larp.exe",
    ),
    Project(
        key="mythical",
        name="mythical - larp",
        description="cnf's larp with Linux tooling of its own: Proton launcher, patched vkd3d-proton, HDR, DualSense.",
        repository=MYTHICAL_REPOSITORY,
        setup_url=MYTHICAL_PAGE,
        recipes=MYTHICAL_RECIPES,
        game_input="either",
        accent="#b388ff",
    ),
    Project(
        key="nativ64",
        name="nativ64 (Linux native)",
        description="Panzanella's native Linux port: the title runs as a Linux process, without Wine or Proton.",
        repository=NATIV64_REPOSITORY,
        setup_url=f"{NATIV64_REPOSITORY}#build-from-source",
        recipes=NATIV64_RECIPES,
        game_input="either",
        accent="#ffd166",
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
