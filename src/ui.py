"""Main application window layout matching arch-gtk style."""
import init_gi  # noqa: F401
import ryzen

from gi.repository import Adw, Gio, GObject, Gtk

from constants import APP_NAME
from pages import (
    _build_dashboard_page,
    _build_profiles_page,
    _build_settings_page,
    _build_slider_page,
    build_auth_required_page,
    build_dependency_missing_page,
)
from widgets import get_cpu_name

TOP_NAV_ITEMS: list[tuple[str, str, str, str]] = [
    ("dashboard", "Dashboard", "view-grid-symbolic", "dashboard overview live telemetry wattage temp clock monitor"),
    ("profiles", "Profiles", "user-bookmarks-symbolic", "profiles presets save load auto switch ac battery"),
]

SIDEBAR_CATEGORIES: list[tuple[str, str, list[tuple[str, str, str, str]]]] = [
    (
        "Power & Thermal",
        "power-profile-balanced-symbolic",
        [
            ("power-limits", "Power Limits", "battery-symbolic", "power watt watts stapm ppt fast slow apu limit tdp"),
            ("power-timing", "Time Constants", "preferences-system-time-symbolic", "time constant stapm slow ppt prochot ramp seconds ms"),
            ("thermal", "Thermal Limits", "weather-clear-symbolic", "thermal temp temperature tctl skin stt apu dgpu celsius ceiling"),
        ],
    ),
    (
        "Clocks",
        "system-run-symbolic",
        [
            ("clocks-cpu", "CPU", "power-profile-performance-symbolic", "cpu clock frequency mhz oc soc socclk fclk lclk fabric"),
            ("clocks-gpu", "iGPU", "video-display-symbolic", "igpu gpu gfx gfxclk vcn video media clock frequency mhz"),
        ],
    ),
    (
        "Current & VRM",
        "thunderbolt-symbolic",
        [
            ("current-cpu", "CPU & SoC VRM", "ac-adapter-symbolic", "current amps tdc edc vrm vdd soc cvip psi0 psi3 oc volt voltage"),
            ("current-gpu", "iGPU VRM", "ac-adapter-symbolic", "igpu gpu gfx current amps tdc edc vrm psi3"),
        ],
    ),
    (
        "Undervolt",
        "weather-storm-symbolic",
        [
            ("undervolt-global", "Global Offset", "preferences-other-symbolic", "undervolt curve optimizer co coall cogfx all core igpu offset mv"),
            ("undervolt-cores", "Per Core Offset", "view-list-symbolic", "undervolt curve optimizer co coper per core individual offset mv"),
        ],
    ),
]

PAGE_TITLES: dict[str, str] = {
    "dashboard": "Dashboard",
    "profiles": "Profiles",
    "power-limits": "Power Limits",
    "power-timing": "Time Constants",
    "thermal": "Thermal Limits",
    "clocks-cpu": "CPU Clocks",
    "clocks-gpu": "iGPU Clocks",
    "current-cpu": "CPU & SoC VRM Current",
    "current-gpu": "iGPU VRM Current",
    "undervolt-global": "Global Curve Optimizer",
    "undervolt-cores": "Per Core Curve Optimizer",
    "settings": "Settings",
}


def build_main_window(app) -> Adw.ApplicationWindow:
    """Build the main app window, collapsible sidebar, and pages."""
    win = Adw.ApplicationWindow(application=app)
    win.set_default_size(1120, 800)
    win.set_title(APP_NAME)
    win.add_css_class("ryzenadj-win")

    # Header Refresh pill button (matching arch-gtk)
    app.btn_refresh = Gtk.Button()
    refresh_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    refresh_box.append(Gtk.Image.new_from_icon_name("view-refresh-symbolic"))
    refresh_box.append(Gtk.Label(label="Refresh"))
    app.btn_refresh.set_child(refresh_box)
    app.btn_refresh.add_css_class("net-action-btn")
    app.btn_refresh.add_css_class("pill")
    app.btn_refresh.set_valign(Gtk.Align.CENTER)
    app.btn_refresh.set_tooltip_text("Refresh readings (F5)")
    app.btn_refresh.connect("clicked", app.on_refresh_clicked)

    # Menu button
    app.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
    app.menu_btn.set_tooltip_text("Main Menu")

    # View stack holding all pages
    view_stack = Adw.ViewStack()
    view_stack.set_vexpand(True)
    app.view_stack = view_stack

    view_stack.add_named(_build_dashboard_page(app), "dashboard")
    view_stack.add_named(_build_profiles_page(app), "profiles")

    power_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "power"]
    timing_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "timing"]
    thermal_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "thermal"]

    view_stack.add_named(
        _build_slider_page(
            app, "Power Limits", "battery-symbolic", "power-limits",
            [("Power Limits", "STAPM and PPT power envelope (values in mW, shown in W)", power_params)],
        ),
        "power-limits",
    )
    view_stack.add_named(
        _build_slider_page(
            app, "Time Constants", "preferences-system-time-symbolic", "power-timing",
            [("Time Constants", "STAPM, Slow PPT, and PROCHOT averaging windows", timing_params)],
        ),
        "power-timing",
    )
    view_stack.add_named(
        _build_slider_page(
            app, "Thermal Limits", "weather-clear-symbolic", "thermal",
            [("Temperature Limits", "CPU and skin temperature ceilings (°C)", thermal_params)],
        ),
        "thermal",
    )

    clocks_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "clocks"]
    clocks_cpu = [m for m in clocks_params if not m.get("is_gpu")]
    clocks_gpu = [m for m in clocks_params if m.get("is_gpu")]
    view_stack.add_named(
        _build_slider_page(
            app, "CPU Clocks", "power-profile-performance-symbolic", "clocks-cpu",
            [("CPU Clocks", "Manual CPU OC clock and SoC, FCLK, and LCLK frequency limits (MHz)", clocks_cpu)],
        ),
        "clocks-cpu",
    )
    view_stack.add_named(
        _build_slider_page(
            app, "iGPU Clocks", "video-display-symbolic", "clocks-gpu",
            [("iGPU Clocks", "Integrated graphics and Video Core Next frequency limits (MHz)", clocks_gpu)],
        ),
        "clocks-gpu",
    )

    current_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "current"]
    current_cpu = [m for m in current_params if not m.get("is_gpu")]
    current_gpu = [m for m in current_params if m.get("is_gpu")]
    view_stack.add_named(
        _build_slider_page(
            app, "CPU & SoC VRM Current", "ac-adapter-symbolic", "current-cpu",
            [("CPU & SoC VRM Limits", "VDD, SoC, CVIP, and PSI current limits plus manual OC voltage", current_cpu)],
        ),
        "current-cpu",
    )
    view_stack.add_named(
        _build_slider_page(
            app, "iGPU VRM Current", "ac-adapter-symbolic", "current-gpu",
            [("iGPU VRM Limits", "Graphics TDC, EDC, and PSI3 current limits (values in mA, shown in A)", current_gpu)],
        ),
        "current-gpu",
    )

    undervolt_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "undervolt"]
    co_global = [m for m in undervolt_params if m["param"] in ("set-coall", "set-cogfx")]
    co_per_core = [m for m in undervolt_params if m["param"].startswith("set-coper-")]
    view_stack.add_named(
        _build_slider_page(
            app, "Global Curve Optimizer", "preferences-other-symbolic", "undervolt-global",
            [("Global Curve Optimizer", "All core and integrated GPU offset (negative for undervolt, positive for overvolt)", co_global)],
        ),
        "undervolt-global",
    )
    view_stack.add_named(
        _build_slider_page(
            app, "Per Core Curve Optimizer", "view-list-symbolic", "undervolt-cores",
            [("Per Core Curve Optimizer", "Individual CPU core offsets", co_per_core)],
        ),
        "undervolt-cores",
    )

    view_stack.add_named(_build_settings_page(app), "settings")

    # Collapsible Sidebar Split View
    split_view = Adw.OverlaySplitView()
    split_view.set_sidebar_position(Gtk.PackType.START)
    split_view.set_min_sidebar_width(220)
    split_view.set_max_sidebar_width(275)
    split_view.set_sidebar_width_fraction(0.22)
    split_view.set_show_sidebar(True)
    app.split_view = split_view

    sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
    sidebar_box.add_css_class("sidebar-pane")

    sidebar_header = Adw.HeaderBar()
    sidebar_header.add_css_class("sidebar-header")
    sidebar_header.set_show_end_title_buttons(False)

    sidebar_title = Gtk.Label(label=APP_NAME)
    sidebar_title.add_css_class("title")
    sidebar_title.add_css_class("bold")
    sidebar_header.set_title_widget(sidebar_title)
    sidebar_header.pack_end(app.menu_btn)
    sidebar_box.append(sidebar_header)

    # Compact keyword search bar at top of sidebar (matching arch-gtk)
    search_wrap = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    search_wrap.add_css_class("sidebar-search-wrap")
    sidebar_search = Gtk.SearchEntry()
    sidebar_search.set_hexpand(True)
    sidebar_search.set_placeholder_text("Search settings…")
    sidebar_search.set_tooltip_text("Filter sidebar by name or keyword (Ctrl+F)")
    search_wrap.append(sidebar_search)
    sidebar_box.append(search_wrap)
    app.sidebar_search = sidebar_search

    nav_scroll = Gtk.ScrolledWindow()
    nav_scroll.set_vexpand(True)
    nav_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

    nav_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    nav_container.add_css_class("sidebar-nav-list")
    nav_scroll.set_child(nav_container)
    sidebar_box.append(nav_scroll)

    nav_buttons: dict[str, Gtk.Button] = {}
    nav_keywords: dict[str, str] = {}
    nav_parent_cat: dict[str, str] = {}
    cat_widgets: dict[str, dict] = {}
    saved_expanded = set(app.ui_settings.get("sidebar_expanded") or [])

    def _select_page(page_id: str) -> None:
        view_stack.set_visible_child_name(page_id)
        for pid, btn in nav_buttons.items():
            if pid == page_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

        parent_cat = nav_parent_cat.get(page_id)
        for cname, info in cat_widgets.items():
            is_owner = cname == parent_cat
            info["active_dot"].set_visible(is_owner)
            if is_owner:
                info["header_btn"].add_css_class("has-active")
            else:
                info["header_btn"].remove_css_class("has-active")

        if split_view.get_collapsed():
            split_view.set_show_sidebar(False)

    def _make_nav_button(page_id: str, label: str, icon_name: str, is_child: bool = False) -> Gtk.Button:
        btn = Gtk.Button()
        btn.add_css_class("flat")
        btn.add_css_class("sidebar-nav-btn")
        if is_child:
            btn.add_css_class("sidebar-child-btn")

        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ic = Gtk.Image.new_from_icon_name(icon_name)
        ic.add_css_class("sidebar-row-icon")
        inner.append(ic)

        lbl = Gtk.Label(label=label)
        lbl.set_halign(Gtk.Align.START)
        lbl.set_hexpand(True)
        inner.append(lbl)

        btn.set_child(inner)
        btn.connect("clicked", lambda _b, pid=page_id: _select_page(pid))
        nav_buttons[page_id] = btn
        return btn

    # Top ungrouped items (Dashboard, Profiles) with horizontal separator below (matching arch-gtk)
    for page_id, label, icon_name, keywords in TOP_NAV_ITEMS:
        nav_container.append(_make_nav_button(page_id, label, icon_name, is_child=False))
        nav_keywords[page_id] = f"{label.lower()} {keywords}"

    top_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    top_sep.add_css_class("sidebar-section-sep")
    nav_container.append(top_sep)

    # Collapsible dropdown categories (matching arch-gtk)
    def _set_category_expanded(cat_name: str, expanded: bool, persist: bool = True) -> None:
        info = cat_widgets.get(cat_name)
        if not info:
            return
        info["revealer"].set_reveal_child(expanded)
        info["chevron"].set_from_icon_name("pan-down-symbolic" if expanded else "pan-end-symbolic")
        if expanded:
            info["header_btn"].add_css_class("expanded")
        else:
            info["header_btn"].remove_css_class("expanded")
        if persist:
            info["user_expanded"] = expanded
            app.ui_settings["sidebar_expanded"] = [
                k for k, v in cat_widgets.items() if v["user_expanded"]
            ]
            app._save_ui_settings()

    for cat_title, cat_icon, entries in SIDEBAR_CATEGORIES:
        cat_wrap = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

        hdr_btn = Gtk.Button()
        hdr_btn.add_css_class("flat")
        hdr_btn.add_css_class("sidebar-cat-btn")

        hdr_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        ic = Gtk.Image.new_from_icon_name(cat_icon)
        ic.add_css_class("sidebar-cat-icon")
        hdr_inner.append(ic)

        lbl = Gtk.Label(label=cat_title)
        lbl.add_css_class("sidebar-cat-label")
        lbl.set_halign(Gtk.Align.START)
        lbl.set_hexpand(True)
        hdr_inner.append(lbl)

        active_dot = Gtk.Box()
        active_dot.add_css_class("sidebar-cat-dot")
        active_dot.set_valign(Gtk.Align.CENTER)
        active_dot.set_visible(False)
        hdr_inner.append(active_dot)

        is_open = cat_title in saved_expanded
        chevron = Gtk.Image.new_from_icon_name("pan-down-symbolic" if is_open else "pan-end-symbolic")
        chevron.add_css_class("sidebar-chevron")
        hdr_inner.append(chevron)

        hdr_btn.set_child(hdr_inner)
        cat_wrap.append(hdr_btn)

        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        revealer.set_transition_duration(180)
        revealer.set_reveal_child(is_open)

        children_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        children_box.add_css_class("sidebar-children-box")

        child_ids: list[str] = []
        for page_id, label, icon_name, keywords in entries:
            cbtn = _make_nav_button(page_id, label, icon_name, is_child=True)
            nav_keywords[page_id] = f"{label.lower()} {cat_title.lower()} {keywords}"
            nav_parent_cat[page_id] = cat_title
            children_box.append(cbtn)
            child_ids.append(page_id)

        revealer.set_child(children_box)
        cat_wrap.append(revealer)
        nav_container.append(cat_wrap)

        if is_open:
            hdr_btn.add_css_class("expanded")

        cat_widgets[cat_title] = {
            "wrap": cat_wrap,
            "header_btn": hdr_btn,
            "chevron": chevron,
            "active_dot": active_dot,
            "revealer": revealer,
            "child_ids": child_ids,
            "user_expanded": is_open,
        }

        hdr_btn.connect(
            "clicked",
            lambda _b, cname=cat_title: _set_category_expanded(
                cname, not cat_widgets[cname]["revealer"].get_reveal_child(), persist=True
            ),
        )

    # Empty search placeholder (matching arch-gtk)
    empty_search = Adw.StatusPage()
    empty_search.set_icon_name("edit-find-symbolic")
    empty_search.set_title("No Match")
    empty_search.set_description("Try another keyword")
    empty_search.add_css_class("compact")
    empty_search.set_visible(False)
    nav_container.append(empty_search)

    # Live keyword search across top items + collapsible categories
    settings_kw = "settings preferences boot persistence guard timer enthusiast reset factory refresh rate accent theme color about"

    def _on_search_changed(entry: Gtk.SearchEntry) -> None:
        q = entry.get_text().strip().lower()
        tokens = q.split() if q else []
        any_visible = False

        for page_id, _lbl, _ic, _kw in TOP_NAV_ITEMS:
            match = (not tokens) or all(t in nav_keywords[page_id] for t in tokens)
            nav_buttons[page_id].set_visible(match)
            if match:
                any_visible = True

        top_sep.set_visible(not tokens)

        for cname, info in cat_widgets.items():
            cat_has_match = False
            for pid in info["child_ids"]:
                match = (not tokens) or all(t in nav_keywords[pid] for t in tokens)
                nav_buttons[pid].set_visible(match)
                if match:
                    cat_has_match = True
                    any_visible = True

            if tokens:
                info["wrap"].set_visible(cat_has_match)
                if cat_has_match:
                    _set_category_expanded(cname, True, persist=False)
            else:
                info["wrap"].set_visible(True)
                _set_category_expanded(cname, info["user_expanded"], persist=False)

        if tokens and all(t in settings_kw for t in tokens):
            any_visible = True
            btn_settings.add_css_class("search-match")
        else:
            btn_settings.remove_css_class("search-match")

        empty_search.set_visible(bool(tokens) and not any_visible)

    def _on_search_activate(entry: Gtk.SearchEntry) -> None:
        q = entry.get_text().strip().lower()
        if not q:
            return
        tokens = q.split()
        for page_id, kw in nav_keywords.items():
            if all(t in kw for t in tokens):
                parent = nav_parent_cat.get(page_id)
                if parent:
                    _set_category_expanded(parent, True, persist=True)
                _select_page(page_id)
                return
        if all(t in settings_kw for t in tokens):
            _select_page("settings")

    sidebar_search.connect("search-changed", _on_search_changed)
    sidebar_search.connect("activate", _on_search_activate)

    # Pinned bottom Settings button (matching arch-gtk)
    footer_sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
    footer_sep.add_css_class("sidebar-footer-sep")
    sidebar_box.append(footer_sep)

    btn_settings = Gtk.Button()
    btn_settings.add_css_class("flat")
    btn_settings.add_css_class("sidebar-pinned-btn")
    set_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    set_ic = Gtk.Image.new_from_icon_name("preferences-system-symbolic")
    set_ic.add_css_class("sidebar-row-icon")
    set_inner.append(set_ic)
    set_lbl = Gtk.Label(label="Settings")
    set_lbl.set_halign(Gtk.Align.START)
    set_lbl.set_hexpand(True)
    set_inner.append(set_lbl)
    btn_settings.set_child(set_inner)
    btn_settings.connect("clicked", lambda _b: _select_page("settings"))
    sidebar_box.append(btn_settings)
    nav_buttons["settings"] = btn_settings

    def reset_sidebar_expanded() -> None:
        for cname in cat_widgets:
            _set_category_expanded(cname, False, persist=False)
            cat_widgets[cname]["user_expanded"] = False
        sidebar_search.set_text("")

    app.select_page = _select_page
    app.reset_sidebar_expanded = reset_sidebar_expanded
    split_view.set_sidebar(sidebar_box)

    # Main Content Area
    content_toolbar_view = Adw.ToolbarView()
    content_header = Adw.HeaderBar()
    content_header.add_css_class("main-header")

    app.btn_sidebar = Gtk.ToggleButton(icon_name="sidebar-show-symbolic")
    app.btn_sidebar.set_tooltip_text("Toggle Sidebar (F9)")
    content_header.pack_start(app.btn_sidebar)

    split_view.bind_property(
        "show-sidebar",
        app.btn_sidebar,
        "active",
        GObject.BindingFlags.BIDIRECTIONAL | GObject.BindingFlags.SYNC_CREATE,
    )

    app.window_title = Adw.WindowTitle()
    app.window_title.set_title("Dashboard")
    app.window_title.set_subtitle(get_cpu_name())
    content_header.set_title_widget(app.window_title)

    def update_header_title(stack, _paramspec):
        name = stack.get_visible_child_name() or "dashboard"
        app.window_title.set_title(PAGE_TITLES.get(name, APP_NAME))

    view_stack.connect("notify::visible-child-name", update_header_title)
    _select_page("dashboard")
    update_header_title(view_stack, None)

    content_header.pack_end(app.btn_refresh)
    content_toolbar_view.add_top_bar(content_header)
    content_toolbar_view.set_content(view_stack)

    # Bottom Action Bar with symbolic icons (no emojis)
    action_bar = Gtk.ActionBar()
    action_bar.add_css_class("preset-row")

    btn_ps = Gtk.Button()
    btn_ps.add_css_class("preset-btn")
    btn_ps.add_css_class("btn-power-saving")
    btn_ps.set_tooltip_text("Apply ryzenadj --power-saving preset")
    ps_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    ps_inner.set_halign(Gtk.Align.CENTER)
    ps_inner.append(Gtk.Image.new_from_icon_name("power-profile-power-saver-symbolic"))
    ps_inner.append(Gtk.Label(label="Power Saving"))
    btn_ps.set_child(ps_inner)
    btn_ps.connect("clicked", app.on_power_saving_clicked)

    btn_mp = Gtk.Button()
    btn_mp.add_css_class("preset-btn")
    btn_mp.add_css_class("btn-max-performance")
    btn_mp.set_tooltip_text("Apply ryzenadj --max-performance preset")
    mp_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    mp_inner.set_halign(Gtk.Align.CENTER)
    mp_inner.append(Gtk.Image.new_from_icon_name("power-profile-performance-symbolic"))
    mp_inner.append(Gtk.Label(label="Max Performance"))
    btn_mp.set_child(mp_inner)
    btn_mp.connect("clicked", app.on_max_performance_clicked)

    btn_apply = Gtk.Button()
    btn_apply.add_css_class("apply-btn")
    btn_apply.set_tooltip_text("Write slider values to hardware (Ctrl+S)")
    apply_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    apply_inner.set_halign(Gtk.Align.CENTER)
    apply_inner.append(Gtk.Image.new_from_icon_name("object-select-symbolic"))
    apply_lbl = Gtk.Label(label="Apply Settings")
    apply_inner.append(apply_lbl)
    btn_apply.set_child(apply_inner)
    btn_apply.connect("clicked", app.on_apply_clicked)

    app.btn_apply = btn_apply
    app.btn_apply_label = apply_lbl
    app.btn_ps = btn_ps
    app.btn_mp = btn_mp
    app._update_preset_glow()

    action_bar.pack_start(btn_ps)
    action_bar.pack_start(btn_mp)
    action_bar.pack_end(btn_apply)

    content_toolbar_view.add_bottom_bar(action_bar)
    split_view.set_content(content_toolbar_view)

    toast_overlay = Adw.ToastOverlay()
    toast_overlay.set_child(split_view)
    win.set_content(toast_overlay)
    app.toast_overlay = toast_overlay

    bp = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 780sp"))
    bp.add_setter(split_view, "collapsed", True)
    win.add_breakpoint(bp)

    # Main Application Menu (no redundant refresh entry)
    gmenu = Gio.Menu.new()

    theme_menu = Gio.Menu.new()
    theme_menu.append("Adwaita Default", "app.theme-color::default")
    theme_menu.append("Ryzen Red", "app.theme-color::ryzen")
    theme_menu.append("DLSS Green", "app.theme-color::geforce")
    theme_menu.append("14nm+++ Blue", "app.theme-color::intel")
    theme_menu.append("Archbtw Blue", "app.theme-color::arch")
    theme_menu.append("Saints Purple", "app.theme-color::saints")
    theme_menu.append("Noctua Brown", "app.theme-color::noctua")

    section_theme = Gio.Menu.new()
    section_theme.append_submenu("Accent Color", theme_menu)
    gmenu.append_section(None, section_theme)

    section_about = Gio.Menu.new()
    section_about.append(f"About {APP_NAME}", "app.about")
    gmenu.append_section(None, section_about)

    app.menu_btn.set_menu_model(gmenu)

    return win
