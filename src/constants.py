"""Shared constants, defaults, and theme palettes for ryzenadj-gtk."""

APP_ID = "com.marley.ryzenadj-gtk"
APP_NAME = "Ryzenadj-gtk"
APP_VER = "1.9.1"
REPO_URL = "https://github.com/marleylinux/Ryzenadj-gtk"
ISSUE_URL = f"{REPO_URL}/issues"

THEME_PALETTES = {
    "default": {
        "accent": None,
        "cpu_fg": "#4cc9f0",
        "cpu_bg": "rgba(76, 201, 240, 0.12)",
        "gpu_fg": "#f72585",
        "gpu_bg": "rgba(247, 37, 133, 0.12)",
    },
    "ryzen": {
        "accent": "#ff3b30",
        "cpu_fg": "#ffd60a",
        "cpu_bg": "rgba(255, 214, 10, 0.12)",
        "gpu_fg": "#30d158",
        "gpu_bg": "rgba(48, 209, 88, 0.12)",
    },
    "geforce": {
        "accent": "#76ff03",
        "cpu_fg": "#00e5ff",
        "cpu_bg": "rgba(0, 229, 255, 0.12)",
        "gpu_fg": "#ff4081",
        "gpu_bg": "rgba(255, 64, 129, 0.12)",
    },
    "intel": {
        "accent": "#0071e3",
        "cpu_fg": "#ffea00",
        "cpu_bg": "rgba(255, 234, 0, 0.12)",
        "gpu_fg": "#00ff41",
        "gpu_bg": "rgba(0, 255, 65, 0.12)",
    },
    "arch": {
        "accent": "#1793d1",
        "cpu_fg": "#bf5af2",
        "cpu_bg": "rgba(191, 90, 242, 0.12)",
        "gpu_fg": "#ff9f0a",
        "gpu_bg": "rgba(255, 159, 10, 0.12)",
    },
    "saints": {
        "accent": "#af52de",
        "cpu_fg": "#ff3700",
        "cpu_bg": "rgba(255, 55, 0, 0.12)",
        "gpu_fg": "#5eebff",
        "gpu_bg": "rgba(94, 235, 255, 0.12)",
    },
    "noctua": {
        "accent": "#9c6644",
        "cpu_fg": "#e63946",
        "cpu_bg": "rgba(230, 57, 70, 0.12)",
        "gpu_fg": "#a8dadc",
        "gpu_bg": "rgba(168, 218, 220, 0.12)",
    },
}


def make_default_ui_settings() -> dict:
    return {
        "theme": "default",
        "refresh_interval": 1000,
        "auto_switch": False,
        "ac_profile": "",
        "battery_profile": "",
        "persistence_enabled": False,
        "persistence_interval": 30,
        "enthusiast_mode": False,
        "sidebar_expanded": [],
        "active_preset": "",
    }
