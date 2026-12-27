"""Backend logic for interacting with ryzenadj and system settings."""
import json
import logging
import os
import re
import shutil
import time

# Re-export symbols for the ryzen.* facade used by the rest of the app
from params import (  # noqa: F401
    SETTINGS_PARAMS,
    _get_cpuinfo,
    get_physical_core_topology,
    is_parameter_supported,
)
from settings import (  # noqa: F401
    CONFIG_FILE,
    POWER_LIMIT_PARAMS,
    PROFILES_FILE,
    SUDOERS_DROP_IN,
    SYSTEM_CONFIG_DIR,
    SYSTEM_CONFIG_FILE,
    _atomic_write_json,
    _hardware_lock,
    _run_elevated,
    _validate_param_dict,
    build_preset_persist_settings,
    factory_reset,
    is_persistence_timer_enabled,
    is_persistence_timer_installed,
    is_service_enabled,
    load_profiles,
    load_settings,
    remove_setting_from_startup,
    remove_settings_from_startup,
    save_profiles,
    save_settings,
    set_persistence_timer_enabled,
    set_persistence_timer_interval,
    set_service_enabled,
    sync_system_settings,
)
from system import (  # noqa: F401
    apply_gfx_clk_sysfs,
    check_system_lockdown_status,
    get_live_cpu_clock,
    get_live_gpu_clock,
    get_sysfs_gfx_clk_hardware_range,
    get_sysfs_gfx_clk_limits,
    is_on_ac_power,
    is_sysfs_gfx_clk_available,
)

log = logging.getLogger(__name__)


def is_ryzenadj_installed() -> bool:
    """Check if ryzenadj command is installed on the system."""
    return shutil.which("ryzenadj") is not None


def _enrich_metrics(metrics: dict, supported: set[str]) -> dict:
    """Augment ryzenadj telemetry with live GPU/CPU clocks and AMDGPU sysfs limits."""
    gpu_clk = get_live_gpu_clock()
    if gpu_clk is not None:
        metrics["GFX FORCED CLK"] = gpu_clk

    sysfs_min, sysfs_max = get_sysfs_gfx_clk_limits()
    if "GFX CLK LIMIT (MAX)" not in metrics and sysfs_max is not None:
        metrics["GFX CLK LIMIT (MAX)"] = sysfs_max
    if "GFX CLK LIMIT (MIN)" not in metrics and sysfs_min is not None:
        metrics["GFX CLK LIMIT (MIN)"] = sysfs_min

    if supported and "oc-clk" in supported:
        cpu_clk = get_live_cpu_clock()
        if cpu_clk is not None:
            metrics["CPU OC CLK"] = cpu_clk

    return metrics


def get_current_info() -> dict:
    """Get active telemetry values from ryzenadj and sysfs."""
    metrics: dict = {}
    supported: set[str] = set()
    try:
        res = _run_elevated(["ryzenadj", "-i"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            metrics = _parse_info_output(res.stdout)
            supported = _parse_supported_params(res.stdout)
        else:
            log.debug("ryzenadj -i (refresh) failed: %s", res.stderr)
    except Exception as e:
        log.debug("Error running ryzenadj -i (refresh): %s", e)

    return _enrich_metrics(metrics, supported)


def _parse_cpu_family(stdout: str) -> str:
    """Get CPU Family name from ryzenadj output."""
    for line in stdout.splitlines():
        if line.startswith("CPU Family:"):
            return line.split(":", 1)[1].strip()
    return "Unknown"


def _parse_supported_params(stdout: str) -> set[str]:
    """Parse supported parameters from ryzenadj -i table output."""
    supported = set()
    pattern = re.compile(r"\|\s*(.+?)\s*\|\s*([\d.\-]+)\s*\|\s*(.*?)\s*\|")
    for line in stdout.splitlines():
        m = pattern.match(line.strip())
        if m:
            try:
                float(m.group(2).strip())
            except ValueError:
                continue
            param = m.group(3).strip()
            if param:
                for p in re.split(r"\s*/\s*|\s+", param):
                    supported.add(p)
    return supported


def _parse_info_output(output: str) -> dict:
    """Extract numeric metrics from the ryzenadj -i table."""
    metrics = {}
    pattern = re.compile(r"\|\s*(.+?)\s*\|\s*([\d.\-]+)\s*\|\s*(.*?)\s*\|")
    for line in output.splitlines():
        m = pattern.match(line.strip())
        if m:
            name = m.group(1).strip()
            try:
                value = float(m.group(2).strip())
            except ValueError:
                continue
            metrics[name] = value
    return metrics


def get_cpu_family() -> str:
    """Get CPU family string from ryzenadj."""
    try:
        res = _run_elevated(["ryzenadj", "-i"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            return _parse_cpu_family(res.stdout)
    except Exception:
        pass
    return "Unknown"


def get_supported_parameters() -> set[str]:
    """Get set of parameters ryzenadj reports as supported."""
    try:
        res = _run_elevated(["ryzenadj", "-i"], capture_output=True, text=True, timeout=10)
        if res.returncode == 0:
            return _parse_supported_params(res.stdout)
    except Exception as e:
        log.error("Error getting supported parameters: %s", e)
    return set()


def get_initial_data() -> tuple[str, dict, set, bool]:
    """Fetch CPU family, initial telemetry, supported params, and auth status on startup."""
    try:
        res = _run_elevated(["ryzenadj", "-i"], capture_output=True, text=True, timeout=15)

        stderr_lower = (res.stderr or "").lower()
        if res.returncode != 0 and ("password is required" in stderr_lower or "sudo:" in stderr_lower):
            log.error("Authentication failed: ryzenadj requires root access.")
            return "Unknown", {}, set(), False

        cpu_family = _parse_cpu_family(res.stdout)
        info_dict = _parse_info_output(res.stdout)
        supported = _parse_supported_params(res.stdout)
        _enrich_metrics(info_dict, supported)
        return cpu_family, info_dict, supported, True
    except Exception as e:
        log.error("Error getting initial data: %s", e)
        return "Unknown", {}, set(), False


def _encode_coper(
    core_idx: int,
    value: int,
    topology: list[dict] | None = None,
    cpu_family_num: int | None = None,
) -> int:
    """Encode per-core Curve Optimizer value clamped to the safe [-30, +30] range.

    AMD SMU SetDldoPsmMargin bit layout (matching ZenStates-Core MakeCoreMask):
      - bits [31..28]: CCD / complex index (<< 28)
      - bits [27..24]: CCX index (<< 24; used on Zen 2 multi-CCX, 0 on Zen 3/4/5)
      - bits [23..20]: Core index within CCD/CCX (<< 20)
      - bits [19..16]: 0 (reserved)
      - bits [15..0]:  signed 16-bit offset (val & 0xFFFF)
    """
    if core_idx < 0:
        raise ValueError(f"Invalid core index: {core_idx}")
    val_int = max(-30, min(30, int(value)))

    topo = topology if topology is not None else get_physical_core_topology()
    if cpu_family_num is None:
        _, cpu_family_num = _get_cpuinfo()

    if core_idx < len(topo):
        entry = topo[core_idx]
        core_id = int(entry["core_id"])
        l3_rank = int(entry["l3_rank"])
    else:
        core_id = core_idx
        l3_rank = core_idx // 8

    if cpu_family_num is not None and cpu_family_num < 25:
        # Zen 2 (Family 17h / 23): 1 CCD, up to 2 CCXs x 4 cores
        ccd = 0
        ccx = l3_rank & 0xF
        core_slot = (core_id % 4) & 0xF
    else:
        # Zen 3 / 4 / 5 (Family >= 25): 1 CCX per CCD/complex, up to 8 cores each
        ccd = l3_rank & 0xF
        ccx = 0
        core_slot = (core_id % 8) & 0xF

    return (ccd << 28) | (ccx << 24) | (core_slot << 20) | (val_int & 0xFFFF)


def _build_ryzenadj_args(settings: dict) -> tuple[list[str], list[str]]:
    """Build ryzenadj CLI args.

    Returns (main_args, coper_args). Because ryzenadj parses --set-coper into a single
    scalar u32 and applies it once per process, each core offset must be executed in its
    own ryzenadj invocation when multiple cores are configured.
    """
    main_args: list[str] = []
    coper_items: list[tuple[int, str]] = []

    if any(p in ("oc-clk", "oc-volt") for p in settings):
        main_args.append("--enable-oc")

    for param, value in settings.items():
        val_int = int(round(float(value)))
        if param == "set-coall":
            val_int = max(-30, min(30, val_int))
            encoded = (0x100000 - abs(val_int)) if val_int < 0 else val_int
            main_args.append(f"--set-coall={encoded}")
        elif param == "set-cogfx":
            val_int = max(-30, min(30, val_int))
            encoded = (0x100000 - abs(val_int)) if val_int < 0 else val_int
            main_args.append(f"--set-cogfx={encoded}")
        elif param.startswith("set-coper-"):
            core_idx = int(param.split("-")[-1])
            encoded = _encode_coper(core_idx, val_int)
            coper_items.append((core_idx, f"--set-coper={encoded}"))
        elif param == "oc-volt":
            volts = val_int / 1000.0
            vid = max(0, min(127, int(round((1.55 - volts) / 0.00625))))
            main_args.append(f"--oc-volt={vid}")
        else:
            main_args.append(f"--{param}={val_int}")

    coper_items.sort(key=lambda item: item[0])
    coper_args = [flag for _, flag in coper_items]
    return main_args, coper_args


def _clean_ryzenadj_error(stdout: str, stderr: str) -> str:
    err = (stderr or "") + "\n" + (stdout or "")
    lines = [
        line for line in err.splitlines()
        if "ryzen_smu" not in line
        and "Ryzen SMU" not in line
        and "Executing" not in line
        and "PrepareForSleep" not in line
    ]
    return "\n".join(lines).strip() or "ryzenadj returned error"


def apply_settings(
    settings: dict,
    supported_params: set[str] | None = None,
    cpu_family: str | None = None,
    save: bool = True,
) -> tuple[bool, str]:
    """Apply settings to hardware using ryzenadj and AMDGPU sysfs fallback."""
    if not settings:
        return False, "No settings to apply."

    valid_param_names = {m["param"] for m in SETTINGS_PARAMS}
    unknown = [p for p in settings if p not in valid_param_names]
    if unknown:
        log.warning("apply_settings: ignoring unknown params: %s", unknown)
        settings = {k: v for k, v in settings.items() if k in valid_param_names}

    if supported_params is None:
        supported_params = get_supported_parameters()

    if cpu_family is None:
        cpu_family = get_cpu_family()

    unsupported = [p for p in settings if not is_parameter_supported(p, cpu_family, supported_params)]
    if unsupported:
        log.info("apply_settings: filtering out unsupported params: %s", unsupported)
        settings = {k: v for k, v in settings.items() if is_parameter_supported(k, cpu_family, supported_params)}

    if not settings:
        return False, "No valid settings to apply after filtering unsupported params."

    # Enforce Curve Optimizer mutual exclusion at the backend layer too
    has_coall = "set-coall" in settings
    has_coper = any(p.startswith("set-coper-") for p in settings)
    if has_coall and has_coper:
        return False, "Cannot apply All-Core (set-coall) and Per-Core (set-coper) Curve Optimizer together."

    # Clamp Curve Optimizer offsets before both hardware write and config persistence
    sanitized_settings = {}
    for k, v in settings.items():
        if k == "set-coall" or k == "set-cogfx" or k.startswith("set-coper-"):
            sanitized_settings[k] = max(-30, min(30, int(round(float(v)))))
        else:
            sanitized_settings[k] = v
    settings = sanitized_settings

    gfx_clk_params = ("min-gfxclk", "max-gfxclk")
    ryzenadj_native = {"min-gfxclk", "max-gfxclk"} & set(supported_params or [])
    sysfs_clk_settings = {
        p: v for p, v in settings.items()
        if p in gfx_clk_params and p not in ryzenadj_native
    }
    ryzenadj_settings = {k: v for k, v in settings.items() if k not in sysfs_clk_settings}

    sysfs_ok = True
    sysfs_msg = ""
    if sysfs_clk_settings:
        min_val = sysfs_clk_settings.get("min-gfxclk")
        max_val = sysfs_clk_settings.get("max-gfxclk")
        sysfs_ok, sysfs_msg = apply_gfx_clk_sysfs(
            int(min_val) if min_val is not None else None,
            int(max_val) if max_val is not None else None,
        )
        if sysfs_ok:
            log.info("sysfs GFX clk fallback applied: %s", sysfs_clk_settings)
        else:
            log.error("sysfs GFX clk fallback failed: %s", sysfs_msg)

    ryzenadj_ok = True
    ryzenadj_errors: list[str] = []
    if ryzenadj_settings:
        main_args, coper_args = _build_ryzenadj_args(ryzenadj_settings)
        commands: list[list[str]] = []
        if main_args:
            if len(coper_args) == 1:
                commands.append(["ryzenadj"] + main_args + coper_args)
                coper_args = []
            else:
                commands.append(["ryzenadj"] + main_args)
        for coper_flag in coper_args:
            commands.append(["ryzenadj", coper_flag])

        for cmd in commands:
            log.info("Executing hardware write command: %s", " ".join(cmd))
            try:
                res = _run_elevated(cmd, capture_output=True, text=True, timeout=15)
                if res.returncode != 0:
                    ryzenadj_ok = False
                    ryzenadj_errors.append(_clean_ryzenadj_error(res.stdout, res.stderr))
                    break
            except Exception as e:
                ryzenadj_ok = False
                ryzenadj_errors.append(str(e))
                break

    overall_ok = (ryzenadj_ok or not ryzenadj_settings) and (sysfs_ok or not sysfs_clk_settings)
    if overall_ok:
        if save:
            current_saved = load_settings()
            # Clear any previously active built-in preset when custom limits are saved
            current_saved.pop("_preset", None)
            valid_applied = {
                k: v for k, v in settings.items()
                if is_parameter_supported(k, cpu_family, supported_params)
            }
            current_saved.update(valid_applied)
            save_settings(current_saved)
            if (is_service_enabled() or is_persistence_timer_enabled()) and not sync_system_settings(current_saved):
                return True, "Settings applied, but failed to update system configuration (/etc/ryzenadj-gtk/settings.json)."
        return True, "Settings applied."

    msgs = [m for m in (ryzenadj_errors + ([sysfs_msg] if sysfs_msg else [])) if m]
    return False, "\n".join(msgs)


def apply_preset(preset_name: str, save: bool = True) -> tuple[bool, str]:
    """Apply one of the built-in ryzenadj power presets."""
    if preset_name == "power-saving":
        cmd = ["ryzenadj", "--power-saving"]
    elif preset_name == "max-performance":
        cmd = ["ryzenadj", "--max-performance"]
    else:
        return False, f"Unknown preset: {preset_name}"
    log.info("Executing preset command: %s", " ".join(cmd))
    try:
        res = _run_elevated(cmd, capture_output=True, text=True, timeout=15)
        if res.returncode != 0:
            return False, _clean_ryzenadj_error(res.stdout, res.stderr)
        if save:
            current_saved = load_settings()
            current_saved["_preset"] = preset_name
            save_settings(current_saved)
            if is_service_enabled() or is_persistence_timer_enabled():
                sync_system_settings(current_saved)
        return True, f"Preset '{preset_name}' applied."
    except Exception as e:
        return False, str(e)


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and "--apply-saved" in sys.argv[1:]:
        once_mode = "--once" in sys.argv[1:]
        if os.path.exists(SYSTEM_CONFIG_FILE):
            try:
                with open(SYSTEM_CONFIG_FILE, "r") as f:
                    saved_settings = _validate_param_dict(json.load(f), allow_preset=True)
                if saved_settings:
                    max_retries = 1 if once_mode else 5
                    for attempt in range(1, max_retries + 1):
                        cpu_family, _info, supported_params, auth_ok = get_initial_data()
                        if auth_ok:
                            numeric_settings = {k: v for k, v in saved_settings.items() if k != "_preset"}
                            saved_preset = saved_settings.get("_preset")
                            ok, msg = True, ""
                            # Apply built-in preset first so explicit numeric limits take precedence
                            if saved_preset in ("power-saving", "max-performance"):
                                ok, msg = apply_preset(saved_preset, save=False)
                            if ok and numeric_settings:
                                ok, msg = apply_settings(numeric_settings, supported_params, cpu_family, save=False)
                            if ok:
                                print(f"Applied ryzenadj and AMDGPU sysfs settings (attempt {attempt}).")
                                sys.exit(0)
                            print(f"Attempt {attempt} failed to apply settings: {msg}")
                        else:
                            print(f"Attempt {attempt} failed: ryzenadj requires root/sudoers rules.")

                        if attempt < max_retries:
                            time.sleep(3)
                        else:
                            print("All apply attempts failed.")
                            sys.exit(1)
                else:
                    sys.exit(0)
            except Exception as e:
                print(f"Failed to apply system settings: {e}")
                sys.exit(1)
        else:
            print("No system settings file found at " + SYSTEM_CONFIG_FILE)
            sys.exit(0)
