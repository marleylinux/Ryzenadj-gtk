"""Settings management and systemd boot service configuration."""
import json
import logging
import os
import shutil
import subprocess
import tempfile
import threading

log = logging.getLogger(__name__)

CONFIG_FILE = os.path.expanduser("~/.config/ryzenadj-gtk/settings.json")
PROFILES_FILE = os.path.expanduser("~/.config/ryzenadj-gtk/profiles.json")
SYSTEM_CONFIG_DIR = "/etc/ryzenadj-gtk"
SYSTEM_CONFIG_FILE = "/etc/ryzenadj-gtk/settings.json"
SUDOERS_DROP_IN = "/etc/sudoers.d/ryzenadj-gtk"
PERSIST_TIMER_UNIT = "ryzenadj-gtk-persist.timer"
TIMER_HELPER_PATH = "/usr/share/ryzenadj-gtk/ryzenadj-gtk-timer.sh"

_hardware_lock = threading.Lock()


def _atomic_write_json(path: str, data: dict) -> None:
    """Write JSON atomically using a unique temp file so concurrent writes never collide."""
    parent = os.path.dirname(path) or "."
    os.makedirs(parent, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(
        prefix=f".{os.path.basename(path)}.",
        suffix=".tmp",
        dir=parent,
    )
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


VALID_PRESETS = ("power-saving", "max-performance")
POWER_LIMIT_PARAMS = frozenset({"stapm-limit", "fast-limit", "slow-limit", "apu-slow-limit"})


def _validate_param_dict(raw: object, allow_preset: bool = False) -> dict:
    """Filter a loaded JSON object down to valid hardware parameter entries."""
    if not isinstance(raw, dict):
        return {}
    cleaned: dict = {}
    for k, v in raw.items():
        if not isinstance(k, str):
            continue
        if allow_preset and k == "_preset" and isinstance(v, str) and v in VALID_PRESETS:
            cleaned[k] = v
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            cleaned[k] = int(v) if isinstance(v, int) or float(v).is_integer() else v
    return cleaned


def build_preset_persist_settings(preset_name: str, saved_settings: dict | None = None) -> dict:
    """Build system persistence config for a preset while keeping non power limits intact."""
    base = load_settings() if saved_settings is None else saved_settings
    cleaned = _validate_param_dict(base, allow_preset=False)
    for key in POWER_LIMIT_PARAMS:
        cleaned.pop(key, None)
    if preset_name in VALID_PRESETS:
        cleaned["_preset"] = preset_name
    return cleaned


def _run_elevated(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """Run a command with root privileges under _hardware_lock and C locale."""
    resolved = list(cmd)
    executable = shutil.which(resolved[0])
    if executable:
        resolved[0] = executable

    full_cmd = resolved if os.geteuid() == 0 else ["sudo", "-n"] + resolved

    env = dict(kwargs.pop("env", None) or os.environ)
    env["LC_ALL"] = "C"
    kwargs.setdefault("timeout", 15)

    with _hardware_lock:
        return subprocess.run(full_cmd, env=env, **kwargs)


def load_settings() -> dict:
    """Load and validate hardware settings from settings.json."""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                return _validate_param_dict(json.load(f), allow_preset=True)
        except Exception as e:
            log.error("Failed to load settings: %s", e)
    return {}


def save_settings(settings: dict) -> None:
    """Save settings to settings.json atomically."""
    try:
        _atomic_write_json(CONFIG_FILE, _validate_param_dict(settings, allow_preset=True))
    except Exception as e:
        log.error("Failed to save settings: %s", e)


def remove_settings_from_startup(params: list[str] | str) -> tuple[bool, str]:
    """Remove one or more settings from user and boot startup configuration."""
    if isinstance(params, str):
        params = [params]
    try:
        changed = False

        user_settings = load_settings()
        user_changed = False
        for param in params:
            if param in user_settings:
                del user_settings[param]
                user_changed = True
                changed = True
        if user_changed:
            save_settings(user_settings)

        if os.path.exists(SYSTEM_CONFIG_FILE):
            try:
                with open(SYSTEM_CONFIG_FILE, "r") as f:
                    system_settings = _validate_param_dict(json.load(f), allow_preset=True)

                system_changed = False
                for param in params:
                    if param in system_settings:
                        del system_settings[param]
                        system_changed = True

                if system_changed:
                    _atomic_write_json(SYSTEM_CONFIG_FILE, system_settings)
                    changed = True
            except Exception as e:
                log.warning("Could not update system settings for %s: %s", params, e)

        if changed:
            return True, f"Removed {', '.join(params)} from startup settings."
        return True, "Settings were not saved to startup."
    except Exception as e:
        log.error("Failed to remove settings %s from startup: %s", params, e)
        return False, str(e)


def remove_setting_from_startup(param: str) -> tuple[bool, str]:
    """Remove a single setting from startup configuration."""
    return remove_settings_from_startup([param])


def is_service_enabled() -> bool:
    """Check if systemd boot service is enabled."""
    try:
        res = subprocess.run(
            ["systemctl", "is-enabled", "ryzenadj-gtk-apply.service"],
            capture_output=True, text=True, timeout=5,
        )
        return res.stdout.strip() == "enabled"
    except Exception:
        return False


def is_persistence_timer_installed() -> bool:
    """Check if the persistent systemd timer unit is installed."""
    return (
        os.path.exists(f"/usr/lib/systemd/system/{PERSIST_TIMER_UNIT}")
        or os.path.exists(f"/etc/systemd/system/{PERSIST_TIMER_UNIT}")
    )


def is_persistence_timer_enabled() -> bool:
    """Check if the persistent systemd timer is enabled."""
    try:
        res = subprocess.run(
            ["systemctl", "is-enabled", PERSIST_TIMER_UNIT],
            capture_output=True, text=True, timeout=5,
        )
        return res.stdout.strip() == "enabled"
    except Exception:
        return False


def set_persistence_timer_interval(seconds: int) -> tuple[bool, str]:
    """Update the systemd persistence timer interval via the restricted root helper."""
    if seconds not in (5, 10, 30, 60):
        return False, f"Invalid persistence interval: {seconds}s"
    if not is_persistence_timer_installed() or not os.path.exists(TIMER_HELPER_PATH):
        return False, "not_installed"
    try:
        cmd = [TIMER_HELPER_PATH, str(seconds)]
        log.info("Updating persistence timer interval: %s", " ".join(cmd))
        res = _run_elevated(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            return False, res.stderr.strip() or "Failed to update timer interval."
        return True, f"Persistence timer interval set to {seconds}s."
    except Exception as e:
        return False, str(e)


def set_persistence_timer_enabled(
    enabled: bool,
    interval: int | None = None,
    settings_override: dict | None = None,
) -> tuple[bool, str]:
    """Enable or disable the persistent background systemd timer."""
    if not is_persistence_timer_installed():
        return False, "not_installed"

    action = "enable" if enabled else "disable"
    try:
        if enabled:
            target = settings_override if settings_override else load_settings()
            if target and not sync_system_settings(target):
                return False, "Failed to write /etc/ryzenadj-gtk/settings.json. Check directory permissions."
            if interval in (5, 10, 30, 60) and os.path.exists(TIMER_HELPER_PATH):
                ok_int, msg_int = set_persistence_timer_interval(interval)
                if not ok_int and msg_int != "not_installed":
                    log.warning("Could not update timer interval: %s", msg_int)

        cmd = ["systemctl", action, "--now", PERSIST_TIMER_UNIT]
        log.info("Executing persistence timer command: %s", " ".join(cmd))
        res = _run_elevated(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            return False, res.stderr.strip() or f"Failed to {action} persistence timer"

        if not enabled and not is_service_enabled():
            try:
                if os.path.exists(SYSTEM_CONFIG_FILE):
                    os.remove(SYSTEM_CONFIG_FILE)
            except Exception as e:
                log.warning("Could not delete system config file: %s", e)

        return True, f"Background Persistence Guard {'enabled' if enabled else 'disabled'}."
    except Exception as e:
        return False, str(e)


def sync_system_settings(settings: dict) -> bool:
    """Write validated settings to /etc/ryzenadj-gtk/settings.json."""
    try:
        _atomic_write_json(SYSTEM_CONFIG_FILE, _validate_param_dict(settings, allow_preset=True))
        return True
    except Exception as e:
        log.error("Failed to sync system settings: %s", e)
        return False


def set_service_enabled(enabled: bool) -> tuple[bool, str]:
    """Enable or disable startup systemd service."""
    if not os.path.exists("/usr/lib/systemd/system/ryzenadj-gtk-apply.service") and \
       not os.path.exists("/etc/systemd/system/ryzenadj-gtk-apply.service"):
        return False, "Startup service is not installed. Please install the application first."

    action = "enable" if enabled else "disable"
    try:
        if enabled:
            settings = load_settings()
            if settings and not sync_system_settings(settings):
                return False, "Failed to write system settings to /etc/ryzenadj-gtk/settings.json. Check directory permissions."

        # Enable/disable only (without --now) so boot-time oneshot retries cannot block/timeout the UI
        cmd = ["systemctl", action, "ryzenadj-gtk-apply.service"]
        log.info("Executing service command: %s", " ".join(cmd))
        res = _run_elevated(cmd, capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            return False, res.stderr.strip() or f"Failed to {action} service"

        if not enabled and not is_persistence_timer_enabled():
            try:
                if os.path.exists(SYSTEM_CONFIG_FILE):
                    os.remove(SYSTEM_CONFIG_FILE)
            except Exception as e:
                log.warning("Could not delete system config file: %s", e)

        return True, f"Startup service {'enabled' if enabled else 'disabled'}."
    except Exception as e:
        return False, str(e)


def factory_reset() -> tuple[bool, str]:
    """Reset all saved settings, profiles, and disable boot/persistence services."""
    try:
        for path in (
            CONFIG_FILE,
            PROFILES_FILE,
            os.path.expanduser("~/.config/ryzenadj-gtk/ui.json"),
        ):
            if os.path.exists(path):
                os.remove(path)

        errors: list[str] = []
        if is_persistence_timer_installed():
            ok_persist, msg_persist = set_persistence_timer_enabled(False)
            if not ok_persist and msg_persist != "not_installed":
                errors.append(f"Persistence timer: {msg_persist}")

        if os.path.exists("/usr/lib/systemd/system/ryzenadj-gtk-apply.service") or \
           os.path.exists("/etc/systemd/system/ryzenadj-gtk-apply.service"):
            ok_svc, msg_svc = set_service_enabled(False)
            if not ok_svc:
                errors.append(f"Startup service: {msg_svc}")

        if os.path.exists(SYSTEM_CONFIG_FILE):
            try:
                os.remove(SYSTEM_CONFIG_FILE)
            except Exception as e:
                log.warning("Could not remove system config file during reset: %s", e)
                errors.append(f"System config: {e}")

        if errors:
            return False, "Settings cleared, but failed to disable services:\n" + "\n".join(errors)
        return True, "All settings cleared and background services disabled."
    except Exception as e:
        log.error("Factory reset failed: %s", e)
        return False, str(e)


def load_profiles() -> dict[str, dict]:
    """Load and validate custom profiles from profiles.json."""
    if os.path.exists(PROFILES_FILE):
        try:
            with open(PROFILES_FILE, "r") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                profiles: dict[str, dict] = {}
                for name, cfg in raw.items():
                    if isinstance(name, str) and name.strip() and isinstance(cfg, dict):
                        profiles[name] = _validate_param_dict(cfg)
                return profiles
        except Exception as e:
            log.error("Failed to load profiles: %s", e)
    return {}


def save_profiles(profiles: dict) -> None:
    """Save custom profiles to profiles.json atomically."""
    try:
        cleaned = {
            k: _validate_param_dict(v)
            for k, v in profiles.items()
            if isinstance(k, str) and k.strip() and isinstance(v, dict)
        }
        _atomic_write_json(PROFILES_FILE, cleaned)
    except Exception as e:
        log.error("Failed to save profiles: %s", e)
