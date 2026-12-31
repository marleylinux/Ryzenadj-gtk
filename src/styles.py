"""CSS styles for ryzenadj-gtk UI (GTK 4.16+ / Libadwaita 1.6+ custom properties)."""

CSS = """
:root {
    --semantic-green: #30d158;
    --semantic-yellow: #ffd60a;
    --semantic-red: #ed1c24;
    --warning-red: #ed1c24;
    --ryzen-sidebar-bg: color-mix(in srgb, var(--window-bg-color) 98%, var(--window-fg-color));
    --cpu-badge-fg: #4cc9f0;
    --cpu-badge-bg: rgba(76, 201, 240, 0.14);
    --gpu-badge-fg: #c77dff;
    --gpu-badge-bg: rgba(199, 125, 255, 0.14);
    --thermal-badge-fg: #ff9f0a;
    --thermal-badge-bg: rgba(255, 159, 10, 0.14);
    --voltage-badge-fg: #ffd60a;
    --voltage-badge-bg: rgba(255, 214, 10, 0.14);
    --live-badge-fg: #30d158;
    --live-badge-bg: rgba(48, 209, 88, 0.14);
    --memory-badge-fg: #5ac8fa;
    --memory-badge-bg: rgba(90, 200, 250, 0.14);
}

/* ─── Window & Background ─────────────────────────────────── */
window.ryzenadj-win {
    background-color: var(--window-bg-color);
}

/* ─── Header Bar ──────────────────────────────────────────── */
.main-header,
.sidebar-header {
    background-color: transparent;
    box-shadow: none;
    border-bottom: none;
}

.net-action-btn {
    padding: 4px 14px;
    font-size: 12px;
    font-weight: 700;
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 10%, transparent);
    transition: all 0.2s ease;
}

.net-action-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 16%, transparent);
    border-color: color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
    color: var(--accent-color);
}

/* ─── Dashboard Flat Group Containers ─────────────────────── */
.dashboard-group list,
.dashboard-group listbox,
.dashboard-group .boxed-list {
    background-color: transparent;
    border: none;
    box-shadow: none;
}

.dashboard-group row,
.dashboard-group listboxrow {
    background-color: transparent;
    border: none;
    box-shadow: none;
    padding: 0;
}

/* ─── Hero Banner ─────────────────────────────────────────── */
.hero-box {
    padding: 24px;
    margin-bottom: 16px;
    background: radial-gradient(
        circle at top center,
        color-mix(in srgb, var(--accent-bg-color) 18%, transparent) 0%,
        color-mix(in srgb, var(--accent-bg-color) 5%, transparent) 40%,
        transparent 100%
    );
    border-radius: 24px;
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 15%, transparent);
}

.hero-icon {
    color: var(--accent-color);
    -gtk-icon-shadow: 0 0 20px color-mix(in srgb, var(--accent-bg-color) 50%, transparent);
}

.hero-title {
    font-size: 30px;
    font-weight: 1000;
    letter-spacing: -1.2px;
    color: var(--window-fg-color);
    text-shadow: 0 2px 4px rgba(0, 0, 0, 0.15);
}

.hero-subtitle {
    font-size: 13px;
    font-weight: 700;
    color: color-mix(in srgb, var(--window-fg-color) 45%, transparent);
}

.hero-cpu-badge {
    background-color: color-mix(in srgb, var(--accent-bg-color) 10%, transparent);
    color: var(--accent-color);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 25%, transparent);
    border-radius: 8px;
    padding: 2px 10px;
    font-weight: 900;
    font-size: 11px;
    margin-left: 8px;
}

@keyframes bottleneck-pulse {
    0% {
        background-color: color-mix(in srgb, var(--semantic-red) 18%, transparent);
        border-color: color-mix(in srgb, var(--semantic-red) 45%, transparent);
    }
    50% {
        background-color: color-mix(in srgb, var(--semantic-red) 34%, transparent);
        border-color: color-mix(in srgb, var(--semantic-red) 80%, transparent);
    }
    100% {
        background-color: color-mix(in srgb, var(--semantic-red) 18%, transparent);
        border-color: color-mix(in srgb, var(--semantic-red) 45%, transparent);
    }
}

.live-status-pill {
    background-color: color-mix(in srgb, var(--semantic-green) 20%, transparent);
    color: var(--semantic-green);
    border: 1px solid color-mix(in srgb, var(--semantic-green) 40%, transparent);
    border-radius: 14px;
    padding: 4px 12px;
    font-size: 11px;
    font-weight: bold;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

.live-status-pill.off {
    background-color: color-mix(in srgb, var(--window-fg-color) 8%, transparent);
    color: color-mix(in srgb, var(--window-fg-color) 55%, transparent);
    border-color: color-mix(in srgb, var(--window-fg-color) 16%, transparent);
}

/* ─── Category Section Headers ────────────────────────────── */
.section-title-box {
    margin-top: 24px;
    margin-bottom: 12px;
    padding: 0 4px;
}

.section-title-label {
    font-size: 15px;
    font-weight: bold;
    color: var(--window-fg-color);
}

.category-icon {
    color: var(--accent-color);
    margin-right: 8px;
    -gtk-icon-size: 18px;
}

/* ─── Glassmorphic Monitor Cards ──────────────────────────── */
.monitor-card {
    background-color: color-mix(in srgb, var(--window-fg-color) 3%, transparent);
    background-image: linear-gradient(
        145deg,
        color-mix(in srgb, var(--window-fg-color) 2%, transparent),
        transparent
    );
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 8%, transparent);
    border-radius: 20px;
    padding: 16px;
    transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.03);
}

.monitor-card:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 6%, transparent);
    border-color: color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
    transform: translateY(-4px);
    box-shadow: 0 8px 16px rgba(0, 0, 0, 0.08);
}

.monitor-name-label {
    font-size: 11px;
    font-weight: 800;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    color: color-mix(in srgb, var(--window-fg-color) 45%, transparent);
}

.monitor-limit-badge {
    font-size: 9.5px;
    font-weight: bold;
    color: var(--voltage-badge-fg);
    background-color: var(--voltage-badge-bg);
    border: 1px solid color-mix(in srgb, var(--voltage-badge-fg) 38%, transparent);
    border-radius: 8px;
    padding: 2px 6px;
}

.monitor-limit-badge.bottleneck {
    background-color: color-mix(in srgb, var(--semantic-red) 20%, transparent);
    color: var(--semantic-red);
    border-color: color-mix(in srgb, var(--semantic-red) 50%, transparent);
    animation: bottleneck-pulse 2s infinite cubic-bezier(0.4, 0, 0.2, 1);
}

.monitor-value-label {
    font-size: 24px;
    font-weight: 900;
    color: var(--accent-color);
    font-variant-numeric: tabular-nums;
}

.monitor-unit-label {
    font-size: 12px;
    font-weight: bold;
    color: color-mix(in srgb, var(--window-fg-color) 40%, transparent);
    margin-bottom: 3px;
}

.monitor-icon {
    color: color-mix(in srgb, var(--window-fg-color) 40%, transparent);
    margin-right: 6px;
    -gtk-icon-size: 16px;
}

/* ─── Usage Level Bars ────────────────────────────────────── */
progressbar.usage-bar {
    min-height: 8px;
    margin-top: 8px;
    margin-bottom: 4px;
}

progressbar.usage-bar trough {
    border-radius: 4px;
    background-color: color-mix(in srgb, var(--window-fg-color) 6%, transparent);
    min-height: 8px;
    border: none;
}

progressbar.usage-bar progress {
    border-radius: 4px;
    min-height: 8px;
    border: none;
    transition: background-color 0.4s ease;
}

progressbar.usage-bar.low progress {
    background-color: var(--semantic-green);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-green) 30%, transparent);
}

progressbar.usage-bar.medium progress {
    background-color: var(--semantic-yellow);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-yellow) 30%, transparent);
}

progressbar.usage-bar.high progress {
    background-color: var(--semantic-red);
    box-shadow: 0 0 12px color-mix(in srgb, var(--semantic-red) 30%, transparent);
}

progressbar.usage-bar.bottleneck progress {
    background-color: var(--semantic-red);
    box-shadow: 0 0 20px color-mix(in srgb, var(--semantic-red) 70%, transparent);
}

/* ─── Slider Rows ─────────────────────────────────────────── */
.slider-row-item {
    border-radius: 16px;
    margin: 4px 0;
    padding: 4px;
    transition: background-color 0.2s ease;
}

.slider-row-item:hover {
    background-color: color-mix(in srgb, var(--window-fg-color) 3%, transparent);
}

.slider-row-flag {
    padding-bottom: 2px;
}

.slider-row-desc {
    opacity: 0.72;
}

.live-badge {
    background-color: color-mix(in srgb, var(--semantic-green) 15%, transparent);
    color: var(--semantic-green);
    border: 1px solid color-mix(in srgb, var(--semantic-green) 30%, transparent);
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
}

.target-badge {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    color: var(--accent-color);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 30%, transparent);
    border-radius: 16px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 900;
    font-variant-numeric: tabular-nums;
}

.cpu-badge {
    background-color: var(--cpu-badge-bg);
    color: var(--cpu-badge-fg);
    border: 1px solid color-mix(in srgb, var(--cpu-badge-fg) 40%, transparent);
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 900;
}

.gpu-badge {
    background-color: var(--gpu-badge-bg);
    color: var(--gpu-badge-fg);
    border: 1px solid color-mix(in srgb, var(--gpu-badge-fg) 40%, transparent);
    border-radius: 10px;
    padding: 4px 10px;
    font-size: 11px;
    font-weight: 900;
}

/* ─── Bottom Action Buttons (Floating Pill Feel) ─────────── */
.preset-row {
    padding: 16px 24px;
    background-color: transparent;
    border: none;
}

.preset-btn {
    border-radius: 28px;
    padding: 10px 28px;
    font-weight: 900;
    font-size: 15px;
    transition: all 0.25s cubic-bezier(0.16, 1, 0.3, 1);
    min-height: 48px;
    border: 1px solid transparent;
}

.preset-btn:hover {
    transform: translateY(-4px);
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}

.btn-power-saving {
    background-color: color-mix(in srgb, var(--semantic-green) 18%, transparent);
    color: var(--semantic-green);
    border-color: color-mix(in srgb, var(--semantic-green) 40%, transparent);
}

.preset-btn.btn-power-saving:hover {
    background-color: color-mix(in srgb, var(--semantic-green) 30%, transparent);
    border-color: var(--semantic-green);
}

.btn-max-performance {
    background-color: color-mix(in srgb, var(--semantic-red) 18%, transparent);
    color: var(--semantic-red);
    border-color: color-mix(in srgb, var(--semantic-red) 40%, transparent);
}

.preset-btn.btn-max-performance:hover {
    background-color: color-mix(in srgb, var(--semantic-red) 30%, transparent);
    border-color: var(--semantic-red);
}

.preset-btn.active-profile {
    border-width: 2px;
    box-shadow: 0 0 20px color-mix(in srgb, var(--accent-bg-color) 32%, transparent);
}

.apply-btn {
    background-color: var(--accent-bg-color);
    color: var(--accent-fg-color);
    border-radius: 28px;
    padding: 10px 32px;
    font-weight: 900;
    font-size: 15px;
    min-height: 48px;
    transition: all 0.3s cubic-bezier(0.16, 1, 0.3, 1);
    box-shadow: 0 6px 16px color-mix(in srgb, var(--accent-bg-color) 35%, transparent);
}

.apply-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 85%, white);
    transform: translateY(-4px);
    box-shadow: 0 12px 28px color-mix(in srgb, var(--accent-bg-color) 50%, transparent);
}

/* ─── Navigation & Sidebar (arch-gtk Style) ──────────────── */
.sidebar-pane {
    background-color: var(--ryzen-sidebar-bg);
    border-right: 1px solid color-mix(in srgb, var(--window-fg-color) 5%, transparent);
}

.sidebar-search-wrap {
    padding: 4px 10px 8px 10px;
}

.sidebar-search-wrap entry {
    min-height: 32px;
    border-radius: 10px;
    font-size: 13px;
}

.sidebar-nav-list {
    padding: 2px 8px 8px 8px;
}

.sidebar-section-sep {
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    margin: 6px 6px;
}

.sidebar-nav-btn,
.sidebar-cat-btn {
    border-radius: 10px;
    padding: 8px 10px;
    font-size: 13.5px;
    font-weight: 700;
    transition: all 0.2s ease;
}

.sidebar-nav-btn:hover,
.sidebar-cat-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 9%, transparent);
    color: var(--accent-color);
}

.sidebar-nav-btn:hover .sidebar-row-icon,
.sidebar-cat-btn:hover .sidebar-cat-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-nav-btn.active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 14%, transparent);
    color: var(--accent-color);
}

.sidebar-nav-btn.active .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-row-icon {
    -gtk-icon-size: 18px;
    opacity: 0.78;
}

.sidebar-cat-btn {
    margin-top: 2px;
    color: color-mix(in srgb, var(--window-fg-color) 88%, transparent);
}

.sidebar-cat-btn.has-active {
    color: var(--accent-color);
}

.sidebar-cat-icon {
    -gtk-icon-size: 18px;
    color: var(--accent-color);
    opacity: 0.85;
}

.sidebar-cat-label {
    font-size: 13.5px;
    font-weight: 800;
}

.sidebar-cat-dot {
    min-width: 6px;
    min-height: 6px;
    border-radius: 50%;
    background-color: var(--accent-bg-color);
}

.sidebar-chevron {
    -gtk-icon-size: 14px;
    opacity: 0.55;
}

.sidebar-children-box {
    margin-left: 14px;
    padding-left: 8px;
    margin-top: 2px;
    margin-bottom: 4px;
    border-left: 1px solid color-mix(in srgb, var(--window-fg-color) 9%, transparent);
}

.sidebar-child-btn {
    padding: 6px 10px;
    font-size: 13px;
    font-weight: 600;
}

.sidebar-footer-sep {
    background-color: color-mix(in srgb, var(--window-fg-color) 7%, transparent);
    margin: 4px 12px;
}

.sidebar-pinned-btn {
    border-radius: 10px;
    margin: 4px 8px 10px 8px;
    padding: 8px 10px;
    font-size: 13.5px;
    font-weight: 700;
    transition: all 0.2s ease;
}

.sidebar-pinned-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 9%, transparent);
    color: var(--accent-color);
}

.sidebar-pinned-btn:hover .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-pinned-btn.active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 14%, transparent);
    color: var(--accent-color);
}

.sidebar-pinned-btn.active .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

.sidebar-pinned-btn.search-match {
    background-color: color-mix(in srgb, var(--accent-bg-color) 16%, transparent);
    border: 1px solid color-mix(in srgb, var(--accent-bg-color) 42%, transparent);
    color: var(--accent-color);
}

.sidebar-pinned-btn.search-match .sidebar-row-icon {
    color: var(--accent-color);
    opacity: 1.0;
}

/* ─── Diagnostics Warning Banner ─────────────────────────── */
.diagnostic-warning-row {
    background-color: color-mix(in srgb, var(--warning-red) 12%, transparent);
    border: 1px solid color-mix(in srgb, var(--warning-red) 35%, transparent);
    border-radius: 12px;
    padding: 16px;
    margin: 8px 0;
    transition: all 0.3s ease;
}

.diagnostic-warning-row label.title {
    color: var(--warning-red);
    font-weight: 800;
    font-size: 16px;
}

.diagnostic-warning-row label.subtitle {
    color: color-mix(in srgb, var(--window-fg-color) 80%, transparent);
    font-size: 13px;
    margin-top: 4px;
}

.diagnostic-warning-row image {
    color: var(--warning-red);
}

/* ─── Adjustment Buttons (+/- 1) ─────────────────────────── */
.adj-btn {
    min-width: 32px;
    min-height: 32px;
    padding: 0;
    transition: all 0.2s ease;
    opacity: 0.7;
}

.adj-btn:hover {
    opacity: 1.0;
    background-color: color-mix(in srgb, var(--window-fg-color) 8%, transparent);
}

/* ─── Step Jump Buttons (±10, ±100) ──────────────────────── */
.step-btn {
    font-size: 10px;
    font-weight: 900;
    letter-spacing: 0.2px;
    min-width: 34px;
    min-height: 26px;
    padding: 0 6px;
    border-radius: 13px;
    background-color: color-mix(in srgb, var(--window-fg-color) 5%, transparent);
    color: color-mix(in srgb, var(--window-fg-color) 45%, transparent);
    border: 1px solid color-mix(in srgb, var(--window-fg-color) 8%, transparent);
    transition: all 0.2s ease;
}

.step-btn:hover {
    background-color: color-mix(in srgb, var(--accent-bg-color) 12%, transparent);
    color: var(--accent-color);
    border-color: color-mix(in srgb, var(--accent-bg-color) 30%, transparent);
    opacity: 1.0;
}

.step-btn:active {
    background-color: color-mix(in srgb, var(--accent-bg-color) 20%, transparent);
}
"""
