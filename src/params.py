"""Parameter definitions and CPU family capability checks."""
import os
import re

from system import is_sysfs_gfx_clk_available

# Settings parameters list
SETTINGS_PARAMS = [
    # Power limits (values from ryzenadj -i are in W; CLI takes mW)
    {
        "param": "stapm-limit",
        "label": "STAPM Limit",
        "desc": "Sustained Power Limit (STAPM)",
        "min": 5000, "max": 130000, "step": 1000,
        "unit": "mW", "display_divisor": 1000, "display_unit": "W",
        "category": "power",
        "value_key": "STAPM LIMIT",
    },
    {
        "param": "fast-limit",
        "label": "PPT Fast Limit",
        "desc": "Actual Power Limit (PPT FAST)",
        "min": 5000, "max": 130000, "step": 1000,
        "unit": "mW", "display_divisor": 1000, "display_unit": "W",
        "category": "power",
        "value_key": "PPT LIMIT FAST",
    },
    {
        "param": "slow-limit",
        "label": "PPT Slow Limit",
        "desc": "Average Power Limit (PPT SLOW)",
        "min": 5000, "max": 130000, "step": 1000,
        "unit": "mW", "display_divisor": 1000, "display_unit": "W",
        "category": "power",
        "value_key": "PPT LIMIT SLOW",
    },
    {
        "param": "apu-slow-limit",
        "label": "APU PPT Slow Limit",
        "desc": "APU PPT Slow limit (A+A dGPU platforms)",
        "min": 5000, "max": 130000, "step": 1000,
        "unit": "mW", "display_divisor": 1000, "display_unit": "W",
        "category": "power",
        "value_key": "PPT LIMIT APU",
    },
    # Current limits (values from ryzenadj -i are in A; CLI takes mA)
    {
        "param": "vrm-current",
        "label": "VRM VDD Current (TDC)",
        "desc": "TDC Limit VDD - VRM Current",
        "min": 10000, "max": 300000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "TDC LIMIT VDD",
    },
    {
        "param": "vrmsoc-current",
        "label": "VRM SoC Current (TDC)",
        "desc": "TDC Limit SoC - VRM SoC Current",
        "min": 10000, "max": 100000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "TDC LIMIT SOC",
    },
    {
        "param": "vrmmax-current",
        "label": "VRM VDD Max Current (EDC)",
        "desc": "EDC Limit VDD - VRM Maximum Current",
        "min": 10000, "max": 300000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "EDC LIMIT VDD",
    },
    {
        "param": "vrmsocmax-current",
        "label": "VRM SoC Max Current (EDC)",
        "desc": "EDC Limit SoC - VRM SoC Maximum Current",
        "min": 10000, "max": 100000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "EDC LIMIT SOC",
    },
    {
        "param": "psi0-current",
        "label": "PSI0 VDD Current",
        "desc": "PSI0 VDD Current Limit",
        "min": 1000, "max": 50000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "PSI0 CURRENT VDD",
    },
    {
        "param": "psi3cpu_current",
        "label": "PSI3 CPU Current",
        "desc": "PSI3 CPU Current Limit",
        "min": 1000, "max": 50000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "PSI3 CURRENT CPU",
    },
    {
        "param": "psi0soc-current",
        "label": "PSI0 SoC Current",
        "desc": "PSI0 SoC Current Limit",
        "min": 1000, "max": 50000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "PSI0 CURRENT SOC",
    },
    {
        "param": "psi3gfx_current",
        "label": "PSI3 GFX Current",
        "desc": "PSI3 GFX Current Limit",
        "min": 1000, "max": 50000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "PSI3 CURRENT GFX",
        "is_gpu": True,
    },
    # Thermal limits
    {
        "param": "tctl-temp",
        "label": "Tctl Temperature Limit",
        "desc": "CPU die temperature ceiling",
        "min": 40, "max": 105, "step": 1,
        "unit": "°C", "display_divisor": 1, "display_unit": "°C",
        "category": "thermal",
        "value_key": "THM LIMIT CORE",
    },
    {
        "param": "apu-skin-temp",
        "label": "APU Skin Temp Limit",
        "desc": "STT Limit APU - skin temperature",
        "min": 20, "max": 100, "step": 1,
        "unit": "°C", "display_divisor": 1, "display_unit": "°C",
        "category": "thermal",
        "value_key": "STT LIMIT APU",
    },
    {
        "param": "dgpu-skin-temp",
        "label": "dGPU Skin Temp Limit",
        "desc": "STT Limit dGPU - discrete GPU skin temperature",
        "min": 0, "max": 100, "step": 1,
        "unit": "°C", "display_divisor": 1, "display_unit": "°C",
        "category": "thermal",
        "value_key": "STT LIMIT dGPU",
    },
    {
        "param": "skin-temp-limit",
        "label": "Skin Temp Power Limit",
        "desc": "Skin Temperature Power Limit (controls power envelope when skin threshold reached)",
        "min": 5000, "max": 130000, "step": 1000,
        "unit": "mW", "display_divisor": 1000, "display_unit": "W",
        "category": "thermal",
        "value_key": "SkinTempLimit",
    },
    # Timing
    {
        "param": "stapm-time",
        "label": "STAPM Constant Time",
        "desc": "STAPM time constant (seconds)",
        "min": 0, "max": 1000, "step": 10,
        "unit": "s", "display_divisor": 1, "display_unit": "s",
        "category": "timing",
        "value_key": "StapmTimeConst",
    },
    {
        "param": "slow-time",
        "label": "Slow PPT Time Constant",
        "desc": "Slow PPT time constant (seconds)",
        "min": 0, "max": 1000, "step": 10,
        "unit": "s", "display_divisor": 1, "display_unit": "s",
        "category": "timing",
        "value_key": "SlowPPTTimeConst",
    },
    # GPU Options
    {
        "param": "max-gfxclk",
        "label": "Max iGPU Clock",
        "desc": "Maximum graphics core clock frequency ceiling",
        "min": 400, "max": 3500, "step": 50,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "GFX CLK LIMIT (MAX)",
        "is_gpu": True,
    },
    {
        "param": "min-gfxclk",
        "label": "Min iGPU Clock",
        "desc": "Minimum graphics core clock frequency floor",
        "min": 400, "max": 3500, "step": 50,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "GFX CLK LIMIT (MIN)",
        "is_gpu": True,
    },
    {
        "param": "vrmgfx-current",
        "label": "VRM iGPU Current (TDC)",
        "desc": "TDC Limit GFX - graphics VRM current limit",
        "min": 10000, "max": 150000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "TDC LIMIT GFX",
        "is_gpu": True,
    },
    {
        "param": "vrmgfxmax_current",
        "label": "VRM iGPU Max Current (EDC)",
        "desc": "EDC Limit GFX - graphics VRM maximum peak current",
        "min": 10000, "max": 180000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "EDC LIMIT GFX",
        "is_gpu": True,
    },
    # CPU Options
    {
        "param": "oc-clk",
        "label": "CPU Manual Overclock Clock",
        "desc": "Forced manual CPU core frequency (Enables OC mode)",
        "min": 1000, "max": 6000, "step": 25,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "CPU OC CLK",
        "is_cpu": True,
    },
    {
        "param": "oc-volt",
        "label": "CPU Manual Overclock Voltage",
        "desc": "Forced manual CPU core voltage (Enables OC mode)",
        "min": 700, "max": 1500, "step": 5,
        "unit": "mV", "display_divisor": 1, "display_unit": "mV",
        "category": "current",
        "value_key": "CPU OC VOLT",
        "is_cpu": True,
    },
    # GFX Forced Clock
    {
        "param": "gfx-clk",
        "label": "Forced iGPU Clock",
        "desc": "Force graphics core clock speed (Renoir Only)",
        "min": 400, "max": 3000, "step": 25,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "GFX FORCED CLK",
        "is_gpu": True,
    },
    # SoC Clock Limits
    {
        "param": "max-socclk-frequency",
        "label": "Max SoC Clock",
        "desc": "Maximum System-on-Chip (SoC) clock speed",
        "min": 400, "max": 2000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "SOCCLK LIMIT (MAX)",
        "is_cpu": True,
    },
    {
        "param": "min-socclk-frequency",
        "label": "Min SoC Clock",
        "desc": "Minimum System-on-Chip (SoC) clock speed",
        "min": 400, "max": 2000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "SOCCLK LIMIT (MIN)",
        "is_cpu": True,
    },
    # FCLK Limits
    {
        "param": "max-fclk-frequency",
        "label": "Max FCLK",
        "desc": "Maximum Transmission (CPU-GPU) Frequency",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "FCLK LIMIT (MAX)",
        "is_cpu": True,
    },
    {
        "param": "min-fclk-frequency",
        "label": "Min FCLK",
        "desc": "Minimum Transmission (CPU-GPU) Frequency",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "FCLK LIMIT (MIN)",
        "is_cpu": True,
    },
    # VCN Limits
    {
        "param": "max-vcn",
        "label": "Max VCN",
        "desc": "Maximum Video Core Next Frequency",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "VCN LIMIT (MAX)",
        "is_gpu": True,
    },
    {
        "param": "min-vcn",
        "label": "Min VCN",
        "desc": "Minimum Video Core Next Frequency",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "VCN LIMIT (MIN)",
        "is_gpu": True,
    },
    # LCLK Limits
    {
        "param": "max-lclk",
        "label": "Max LCLK",
        "desc": "Maximum Data Launch Clock",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "LCLK LIMIT (MAX)",
        "is_cpu": True,
    },
    {
        "param": "min-lclk",
        "label": "Min LCLK",
        "desc": "Minimum Data Launch Clock",
        "min": 400, "max": 3000, "step": 33,
        "unit": "MHz", "display_divisor": 1, "display_unit": "MHz",
        "category": "clocks",
        "value_key": "LCLK LIMIT (MIN)",
        "is_cpu": True,
    },
    # VRM CVIP Current Limit
    {
        "param": "vrmcvip-current",
        "label": "VRM CVIP Current (TDC)",
        "desc": "TDC Limit CVIP - processor fabric current limit",
        "min": 5000, "max": 100000, "step": 1000,
        "unit": "mA", "display_divisor": 1000, "display_unit": "A",
        "category": "current",
        "value_key": "TDC LIMIT CVIP",
        "is_cpu": True,
    },
    # PROCHOT Ramp Time
    {
        "param": "prochot-deassertion-ramp",
        "label": "PROCHOT Deassertion Ramp",
        "desc": "Ramp time after processor hot signal is deasserted",
        "min": 0, "max": 5000, "step": 100,
        "unit": "ms", "display_divisor": 1, "display_unit": "ms",
        "category": "timing",
        "value_key": "PROCHOT Ramp",
    },
]


_physical_core_topology_cache: list[dict] | None = None


def get_physical_core_topology() -> list[dict]:
    """Read physical CPU cores and their hardware CCD/CCX/core topology from sysfs.

    Each entry corresponds to UI core index 0..N-1 and contains:
      - ui_idx: 0-based index shown in the UI (set-coper-{ui_idx})
      - core_id: hardware core_id from sysfs topology
      - l3_rank: 0-based L3 cache domain (CCD on Zen 3/4/5, CCX on Zen 2)
    """
    global _physical_core_topology_cache
    if _physical_core_topology_cache is not None:
        return _physical_core_topology_cache

    seen_lists: set[str] = set()
    raw_cores: list[tuple[int, int, int | None]] = []
    cpu_total = os.cpu_count() or 1

    try:
        for cpu in range(cpu_total):
            base = f"/sys/devices/system/cpu/cpu{cpu}"
            ccl_path = f"{base}/topology/core_cpus_list"
            if not os.path.exists(ccl_path):
                continue
            with open(ccl_path, "r") as f:
                ccl = f.read().strip()
            if ccl in seen_lists:
                continue
            seen_lists.add(ccl)

            core_id = len(raw_cores)
            cid_path = f"{base}/topology/core_id"
            if os.path.exists(cid_path):
                try:
                    with open(cid_path, "r") as f:
                        core_id = int(f.read().strip())
                except ValueError:
                    pass

            l3_id: int | None = None
            l3_path = f"{base}/cache/index3/id"
            if os.path.exists(l3_path):
                try:
                    with open(l3_path, "r") as f:
                        l3_id = int(f.read().strip())
                except ValueError:
                    pass

            raw_cores.append((cpu, core_id, l3_id))
    except Exception:
        pass

    if not raw_cores:
        count = os.cpu_count() or 8
        _physical_core_topology_cache = [
            {"ui_idx": i, "core_id": i, "l3_rank": i // 8}
            for i in range(count)
        ]
        return _physical_core_topology_cache

    raw_cores.sort(key=lambda item: item[0])
    distinct_l3 = sorted({l3 for _, _, l3 in raw_cores if l3 is not None})
    l3_to_rank = {l3: idx for idx, l3 in enumerate(distinct_l3)}

    topo: list[dict] = []
    for ui_idx, (_cpu, core_id, l3_id) in enumerate(raw_cores):
        l3_rank = l3_to_rank[l3_id] if l3_id is not None else (core_id // 8)
        topo.append({"ui_idx": ui_idx, "core_id": core_id, "l3_rank": l3_rank})

    _physical_core_topology_cache = topo
    return _physical_core_topology_cache


def _get_physical_core_count() -> int:
    """Count physical CPU cores on the system from topology sysfs."""
    return len(get_physical_core_topology())


# Add Curve Optimizer options
SETTINGS_PARAMS.append({
    "param": "set-coall",
    "label": "All Cores Offset",
    "desc": "Curve Optimizer offset applied to all CPU cores",
    "min": -30, "max": 30, "step": 1,
    "unit": "", "display_divisor": 1, "display_unit": "",
    "category": "undervolt",
    "value_key": "COALL",
    "default": 0,
    "is_cpu": True,
})

SETTINGS_PARAMS.append({
    "param": "set-cogfx",
    "label": "iGPU Offset",
    "desc": "Curve Optimizer offset applied to the graphics core",
    "min": -30, "max": 30, "step": 1,
    "unit": "", "display_divisor": 1, "display_unit": "",
    "category": "undervolt",
    "value_key": "COGFX",
    "default": 0,
    "is_gpu": True,
})

for _core_idx in range(_get_physical_core_count()):
    SETTINGS_PARAMS.append({
        "param": f"set-coper-{_core_idx}",
        "label": f"Core {_core_idx} Offset",
        "desc": f"Curve Optimizer offset for Core {_core_idx}",
        "min": -30, "max": 30, "step": 1,
        "unit": "", "display_divisor": 1, "display_unit": "",
        "category": "undervolt",
        "value_key": f"COPER_{_core_idx}",
        "default": 0,
        "is_cpu": True,
    })

_cpuinfo_cache: tuple[str, int | None] | None = None


def _get_cpuinfo() -> tuple[str, int | None]:
    """Read and cache (lowercase model_name, cpu_family) from /proc/cpuinfo."""
    global _cpuinfo_cache
    if _cpuinfo_cache is not None:
        return _cpuinfo_cache

    model_name = ""
    cpu_family: int | None = None
    try:
        with open("/proc/cpuinfo", "r") as f:
            for line in f:
                stripped = line.strip()
                if not model_name and stripped.startswith("model name"):
                    model_name = stripped.split(":", 1)[1].strip().lower()
                elif cpu_family is None and stripped.startswith("cpu family"):
                    try:
                        cpu_family = int(stripped.split(":", 1)[1].strip())
                    except ValueError:
                        pass
                if model_name and cpu_family is not None:
                    break
    except Exception:
        pass

    _cpuinfo_cache = (model_name, cpu_family)
    return _cpuinfo_cache


_STRIX_MODEL_RE = re.compile(r"\b(?:365|370|375)\b")


def _is_strix_phoenix_hawk(cpu_family: str) -> bool:
    fam_lower = cpu_family.lower()
    if any(k in fam_lower for k in ("strix", "phoenix", "hawk")):
        return True
    model_name, _ = _get_cpuinfo()
    return bool(_STRIX_MODEL_RE.search(model_name))


def _is_mobile_or_apu(cpu_family: str) -> bool:
    """Check if CPU is a laptop or APU chip."""
    fam_lower = cpu_family.lower()
    apu_families = {
        "strix", "phoenix", "hawk", "rembrandt", "barcelo", "cezanne",
        "lucienne", "renoir", "picasso", "raven", "mendocino", "sabin",
        "kraken", "krackan", "sonoma", "dragon", "fire", "dali", "pollock",
        "vangogh", "aerith", "sephiroth",
    }
    if any(fam in fam_lower for fam in apu_families):
        return True

    model_name, _ = _get_cpuinfo()
    if "ryzen" in model_name:
        if (
            " ai " in model_name
            or " z1 " in model_name
            or " z1 extreme" in model_name
            or _STRIX_MODEL_RE.search(model_name)
        ):
            return True
        if re.search(r"\b\d{3,4}(u|h|hs|hx|g|ge)\b", model_name):
            return True
    return False


def _is_zen3_or_newer() -> bool:
    """Check if the CPU is Zen 3 or newer (Family 25 or higher)."""
    _, family_val = _get_cpuinfo()
    if family_val is not None:
        return family_val >= 25
    return True


def is_parameter_supported(param: str, cpu_family: str, supported_params: set[str]) -> bool:
    """Check if a parameter is supported on this CPU model."""
    if param.startswith("set-co"):
        if not _is_zen3_or_newer():
            return False
        if param == "set-cogfx":
            fam_lower = cpu_family.lower()
            if _is_strix_phoenix_hawk(cpu_family) or any(
                k in fam_lower for k in ("krackan", "kraken", "dragon", "fire")
            ):
                return False
        return True

    if param in ("skin-temp-limit", "apu-skin-temp"):
        if param == "apu-skin-temp" and _is_strix_phoenix_hawk(cpu_family):
            return False
        if _is_mobile_or_apu(cpu_family):
            return True

    if param == "dgpu-skin-temp":
        fam_lower = cpu_family.lower()
        if any(k in fam_lower for k in ("strix", "phoenix", "hawk")):
            return False

    if supported_params and param in supported_params:
        return True

    if param in ("oc-clk", "oc-volt"):
        model_name, _ = _get_cpuinfo()
        return ("hx" in model_name or "hk" in model_name) and "ai " not in model_name

    if param in ("min-gfxclk", "max-gfxclk"):
        return bool(supported_params and param in supported_params) or is_sysfs_gfx_clk_available()

    if param == "gfx-clk":
        igpu_indicators = {"gfx-clk", "gfx-clock", "max-gfxclk", "min-gfxclk", "vrmgfx-current", "vrmgfxmax_current"}
        if supported_params and any(ind in supported_params for ind in igpu_indicators):
            return True
        if _is_mobile_or_apu(cpu_family):
            return True

    return False
