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

NAV_ITEMS: list[tuple[str, str, str]] = [
    ("dashboard", "Dashboard", "view-grid-symbolic"),
    ("profiles", "Profiles", "user-bookmarks-symbolic"),
    ("power", "Power", "battery-symbolic"),
    ("clocks", "Clocks", "system-run-symbolic"),
    ("current", "Current", "thunderbolt-symbolic"),
    ("thermal", "Thermal", "sensors-temperature-symbolic"),
    ("undervolt", "Undervolt", "computer-symbolic"),
]

PAGE_TITLES: dict[str, str] = {
    "dashboard": "Dashboard",
    "profiles": "Profiles",
    "power": "Power",
    "clocks": "Clocks",
    "current": "Current",
    "thermal": "Thermal",
    "undervolt": "Undervolt",
    "settings": "Settings",
}


def build_main_window(app) -> Adw.ApplicationWindow:
    """Build the main app window, collapsible sidebar, and pages."""
    win = Adw.ApplicationWindow(application=app)
    win.set_default_size(1050, 780)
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
    view_stack.add_named(
        _build_slider_page(
            app, "Power", "battery-symbolic", "power",
            [
                ("Power Limits", "STAPM and PPT power envelope (values in mW, shown in W)", power_params),
                ("Time Constants", "STAPM and Slow PPT averaging windows (seconds)", timing_params),
            ],
        ),
        "power",
    )

    clocks_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "clocks"]
    view_stack.add_named(
        _build_slider_page(
            app, "Clocks", "system-run-symbolic", "clocks",
            [("Clockspeed Limits", "Manual overclock limits and engine frequency boundaries (MHz)", clocks_params)],
        ),
        "clocks",
    )

    current_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "current"]
    view_stack.add_named(
        _build_slider_page(
            app, "Current", "thunderbolt-symbolic", "current",
            [("Current Limits", "TDC and EDC current envelope (values in mA, shown in A)", current_params)],
        ),
        "current",
    )

    thermal_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "thermal"]
    view_stack.add_named(
        _build_slider_page(
            app, "Thermal", "sensors-temperature-symbolic", "thermal",
            [("Temperature Limits", "CPU and skin temperature ceilings (°C)", thermal_params)],
        ),
        "thermal",
    )

    undervolt_params = [m for m in ryzen.SETTINGS_PARAMS if m["category"] == "undervolt"]
    co_global = [m for m in undervolt_params if m["param"] in ("set-coall", "set-cogfx")]
    co_per_core = [m for m in undervolt_params if m["param"].startswith("set-coper-")]
    view_stack.add_named(
        _build_slider_page(
            app, "Undervolt", "computer-symbolic", "undervolt",
            [
                ("Global Curve Optimizer", "All-core and integrated GPU offset (negative for undervolt, positive for overvolt)", co_global),
                ("Per Core Curve Optimizer", "Individual CPU core offsets", co_per_core),
            ],
        ),
        "undervolt",
    )

    view_stack.add_named(_build_settings_page(app), "settings")

    # Collapsible Sidebar Split View
    split_view = Adw.OverlaySplitView()
    split_view.set_sidebar_position(Gtk.PackType.START)
    split_view.set_min_sidebar_width(200)
    split_view.set_max_sidebar_width(250)
    split_view.set_sidebar_width_fraction(0.20)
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

    nav_scroll = Gtk.ScrolledWindow()
    nav_scroll.set_vexpand(True)
    nav_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

    nav_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    nav_container.add_css_class("sidebar-nav-list")
    nav_scroll.set_child(nav_container)
    sidebar_box.append(nav_scroll)

    nav_buttons: dict[str, Gtk.Button] = {}

    def _select_page(page_id: str) -> None:
        view_stack.set_visible_child_name(page_id)
        for pid, btn in nav_buttons.items():
            if pid == page_id:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")

    for page_id, label, icon_name in NAV_ITEMS:
        btn = Gtk.Button()
        btn.add_css_class("flat")
        btn.add_css_class("sidebar-nav-btn")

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
        nav_container.append(btn)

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

    app.select_page = _select_page
    split_view.set_sidebar(sidebar_box)

    # Main Content Area
    content_toolbar_view = Adw.ToolbarView()
    content_header = Adw.HeaderBar()
    content_header.add_css_class("main-header")

    app.btn_sidebar = Gtk.ToggleButton(icon_name="sidebar-show-symbolic")
    app.btn_sidebar.set_tooltip_text("Toggle Sidebar")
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

    action_bar.pack_start(btn_ps)
    action_bar.pack_start(btn_mp)
    action_bar.pack_end(btn_apply)

    content_toolbar_view.add_bottom_bar(action_bar)
    split_view.set_content(content_toolbar_view)

    toast_overlay = Adw.ToastOverlay()
    toast_overlay.set_child(split_view)
    win.set_content(toast_overlay)
    app.toast_overlay = toast_overlay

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
