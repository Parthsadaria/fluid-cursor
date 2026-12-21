import queue
import threading

from . import __version__
from .config import THEMES
from .states import list_states

NUMERIC_CMDS: dict[str, tuple[str, float, float]] = {
    "stretch": ("stretch", 0.2, 2.5),
    "s": ("stretch", 0.2, 2.5),
    "snap": ("snap", 0.3, 2.5),
    "sp": ("snap", 0.3, 2.5),
    "thresh": ("thresh", 50.0, 700.0),
    "t": ("thresh", 50.0, 700.0),
    "size": ("size", 0.7, 2.0),
    "sz": ("size", 0.7, 2.0),
    "opacity": ("opacity", 0.25, 1.0),
    "op": ("opacity", 0.25, 1.0),
    "blur": ("blur", 0.0, 2.0),
    "b": ("blur", 0.0, 2.0),
    "halorad": ("halorad", 10.0, 64.0),
    "haloalpha": ("haloalpha", 0.05, 0.75),
}

BOOL_CMDS = {"autostate", "autohide", "smartcustom", "squish", "ripple", "present"}
PRESETS = ("snappy", "liquid", "subtle")


def _parse_bool(token: str) -> bool | None:
    if token in ("1", "on", "true", "yes"):
        return True
    if token in ("0", "off", "false", "no"):
        return False
    return None


def _drain_replies(reply_queue: queue.SimpleQueue, timeout: float = 0.35) -> list[tuple[str, object]]:
    out: list[tuple[str, object]] = []
    try:
        out.append(reply_queue.get(timeout=timeout))
    except queue.Empty:
        return out
    while True:
        try:
            out.append(reply_queue.get_nowait())
        except queue.Empty:
            break
    return out


def start_cmd_loop(
    cmd_queue: queue.SimpleQueue,
    reply_queue: queue.SimpleQueue,
    uiaccess_active: bool = False,
    tray_active: bool = True,
) -> None:
    """Starts an interactive Rich CLI thread (lazy-imports rich so background mode stays tiny)."""

    def _worker() -> None:
        try:
            from rich import box
            from rich.console import Console
            from rich.panel import Panel
            from rich.table import Table

            console = Console()
            has_rich = True
        except ImportError:
            console = None
            has_rich = False

        def render_banner() -> None:
            mode_txt = (
                "[bold green]UIAccess ON[/] (above Alt+Tab & Start Menu)"
                if uiaccess_active
                else "[yellow]Standard Mode[/] (type [bold]uiaccess[/] for above Alt+Tab)"
            )
            tray_txt = "[cyan]Tray Icon Active[/]" if tray_active else "[dim]Tray Disabled[/]"
            if has_rich:
                console.print(
                    Panel.fit(
                        f"[bold white]Fluid Cursor[/] [dim]v{__version__}[/]  •  {mode_txt}  •  {tray_txt}\n"
                        "[dim]Smart Custom-Cursor Yield ON  |  Emergency Panic Hotkey: [/]"
                        "[bold red]Ctrl + Alt + Q[/]\n"
                        "[dim]Type [bold white]help[/] for commands, [bold white]status[/] for live dashboard, "
                        "or [bold white]quit[/] to exit.[/]",
                        border_style="bright_blue",
                        box=box.ROUNDED,
                    )
                )
            else:
                print(
                    "Fluid Cursor Running (install 'rich' for styled UI) | Panic: Ctrl+Alt+Q\n"
                    "Type 'help' for commands, 'status' for info, 'quit' to exit.",
                    flush=True,
                )

        def render_help() -> None:
            if not has_rich:
                print(
                    "Commands: settings, stretch(s), snap(sp), thresh(t), size(sz), blur(b), theme(th),\n"
                    "preset <snappy|liquid|subtle>, state(st), states, smartcustom <on|off>,\n"
                    "present(pr_mode) <on|off>, halorad <10-64>, haloalpha <0.05-0.75>,\n"
                    "learn <grab|grabbing|list|clear>, dpiscale <on|off|effective|raw>,\n"
                    "ignore <add|remove|list|clear> [name], autostate, squish, ripple, autohide,\n"
                    "uiaccess, startup <on|off|status>, status, save, reset, pause/resume/p, quit",
                    flush=True,
                )
                return

            tbl = Table(
                title="Fluid Cursor Commands",
                box=box.ROUNDED,
                border_style="bright_black",
                header_style="bold cyan",
                show_lines=False,
            )
            tbl.add_column("Command", style="bold white", no_wrap=True)
            tbl.add_column("Alias", style="dim", no_wrap=True)
            tbl.add_column("Description", style="white")

            rows = [
                ("settings", "ui, gui", "Open modern dark glassmorphic Settings Window"),
                ("stretch <0.2-2.5>", "s", "Curved liquid tail stretchiness"),
                ("snap <0.3-2.5>", "sp", "State & blob morph speed"),
                ("thresh <50-700>", "t", "Melt trigger speed (px/s)"),
                ("size <0.7-2.0>", "sz", "Cursor scale"),
                ("opacity <0.25-1.0>", "op", "Cursor opacity"),
                ("blur <0.0-2.0>", "b", "Directional motion blur"),
                ("theme <name>", "th", f"Palette: {', '.join([*THEMES.keys(), 'custom'])}"),
                ("preset <name>", "pr", "Quick feel: snappy | liquid | subtle"),
                ("state <name>", "st", "Lock state or 'auto' (see 'states')"),
                ("present <on|off>", "pr_mode", "Presentation Mode (halo + L/R click ripples)"),
                ("halorad / haloalpha", "", "Halo size (10-64 px) / opacity (0.05-0.75)"),
                ("learn <grab|grabbing|list|clear>", "", "Capture browser CSS grab/grabbing cursors"),
                ("dpiscale <on|off|effective|raw>", "", "Multi-monitor DPI scaling & mode"),
                ("smartcustom <on|off>", "sc", "Auto-yield to custom website/app cursors"),
                ("ignore <add|remove|list|clear>", "ig", "Native cursor on specific sites/apps"),
                ("autostate <on|off>", "", "Auto-detect pointer/text/grab/resize/wait"),
                ("squish / ripple <on|off>", "", "Click squish physics / expanding click ring"),
                ("autohide <on|off>", "", "Hide on fullscreen videos & games"),
                ("uiaccess", "", "Relaunch above Alt+Tab, Start Menu & Taskbar"),
                ("startup <on|off|status>", "", "Toggle silent Windows logon startup"),
                ("update", "", "Check GitHub for a newer release"),
                ("status / states / save / reset", "", "Inspect live state or persist config"),
                ("pause / resume / p / quit", "q", "Toggle or exit cleanly (restores OS cursor)"),
            ]
            for cmd_s, alias_s, desc_s in rows:
                tbl.add_row(cmd_s, alias_s, desc_s)
            console.print(tbl)

        def render_status(d: dict) -> None:
            if not has_rich:
                print(d, flush=True)
                return

            def yn(v: bool) -> str:
                return "[bold green]ON[/]" if v else "[dim red]OFF[/]"

            tbl = Table(
                title="Live Fluid Cursor Status",
                box=box.ROUNDED,
                border_style="cyan",
                show_header=False,
            )
            tbl.add_column("Key", style="bold cyan", no_wrap=True)
            tbl.add_column("Value", style="white")
            tbl.add_column("Key2", style="bold cyan", no_wrap=True)
            tbl.add_column("Value2", style="white")

            run_badge = "[bold yellow]PAUSED[/]" if d["paused"] else "[bold green]ACTIVE[/]"
            ui_badge = (
                f"[bold green]ON[/] (band {d['band']})"
                if d["uiaccess"]
                else f"[yellow]OFF[/] (band {d['band']})"
            )
            tbl.add_row("Status", run_badge, "UIAccess", ui_badge)
            tbl.add_row(
                "State",
                f"[bold]{d['active_state']}[/] [dim](mode={d['forced_state']})[/]",
                "Theme",
                f"[magenta]{d['theme']}[/]",
            )
            tbl.add_row(
                "Stretch / Snap",
                f"{d['stretchiness']:.2f}x  /  {d['morph_speed']:.2f}x",
                "Threshold",
                f"{d['threshold_speed']:.0f} px/s",
            )
            tbl.add_row(
                "Size / Blur",
                f"{d['cursor_scale']:.2f}x  /  {d['blur_strength']:.2f}",
                "Opacity / Yield",
                f"{int(round(d['cursor_opacity'] * 100))}%  /  {yn(d['smart_custom_cursor'])}",
            )
            tbl.add_row(
                "Auto-State",
                yn(d["auto_state"]),
                "Auto-Hide",
                yn(d["auto_hide"]),
            )
            tbl.add_row(
                "Click Squish",
                yn(d["click_squish"]),
                "Click Ripple",
                yn(d["click_ripple"]),
            )
            tbl.add_row(
                "Presentation",
                f"{yn(d['presentation_mode'])} [dim]({d['halo_radius']:.0f}px @ {int(round(d['halo_opacity'] * 100))}%)[/]",
                "Learned Grab",
                f"{yn(d['learn_browser_grab'])} [dim]({d['learned_grab_count']} grab, {d['learned_grabbing_count']} grabbing)[/]",
            )
            tbl.add_row(
                "DPI Scaling",
                f"{yn(d['dpi_scaling'])} [dim]({d['dpi_mode']}, {d['dpi_factor']:.2f}x)[/]",
                "Monitor",
                f"{d['monitor_dpi']} DPI  •  Qt {d['qt_dpr']:.2f}x  •  {d['refresh_hz']:.0f} Hz",
            )
            tbl.add_row("Startup", d["startup"], "Ignored", ", ".join(d["ignore_apps"]) or "[dim]none[/]")
            console.print(tbl)

        def show_replies(replies: list[tuple[str, object]]) -> None:
            for kind, payload in replies:
                if kind == "status":
                    render_status(payload)
                elif kind == "states":
                    if has_rich:
                        console.print(
                            "[bold cyan]States:[/] auto, " + ", ".join(payload)
                        )
                    else:
                        print("States: auto, " + ", ".join(payload), flush=True)
                elif kind == "ok":
                    if has_rich:
                        console.print(f"[bold green]✓[/] {payload}")
                    else:
                        print(f"[OK] {payload}", flush=True)
                elif kind == "warn":
                    if has_rich:
                        console.print(f"[bold yellow]![/] {payload}")
                    else:
                        print(f"[!] {payload}", flush=True)
                else:
                    if has_rich:
                        console.print(f"[cyan]•[/] {payload}")
                    else:
                        print(payload, flush=True)

        def send_and_show(cmd: str, val=None) -> None:
            cmd_queue.put((cmd, val))
            show_replies(_drain_replies(reply_queue))

        render_banner()

        while True:
            try:
                if has_rich:
                    line = console.input("[bold bright_cyan]cursor>[/] ").strip()
                else:
                    line = input("cursor> ").strip()
            except (EOFError, KeyboardInterrupt):
                cmd_queue.put(("quit", None))
                break

            if not line:
                continue

            raw_parts = line.split()
            key = raw_parts[0].lower()
            arg1 = raw_parts[1].lower() if len(raw_parts) > 1 else ""

            if key in ("q", "quit", "exit"):
                cmd_queue.put(("quit", None))
                break
            elif key in ("h", "help", "?"):
                render_help()
            elif key in ("settings", "ui", "gui"):
                send_and_show("settings")
            elif key == "status":
                send_and_show("status")
            elif key == "states":
                send_and_show("states")
            elif key == "save":
                send_and_show("save")
            elif key in ("r", "reset"):
                send_and_show("reset")
            elif key in ("pause", "resume"):
                send_and_show(key)
            elif key == "p":
                send_and_show("toggle")
            elif key == "uiaccess":
                cmd_queue.put(("uiaccess", None))
                show_replies(_drain_replies(reply_queue, timeout=0.6))
            elif key == "startup":
                mode = arg1 or "status"
                if mode not in ("on", "off", "status"):
                    show_replies([("warn", "Usage: startup <on|off|status>")])
                else:
                    cmd_queue.put(("startup", mode))
                    show_replies(_drain_replies(reply_queue, timeout=2.5))
            elif key in ("ig", "ignore"):
                action = arg1 or "list"
                if action not in ("add", "remove", "list", "clear"):
                    show_replies([("warn", "Usage: ignore <add|remove|list|clear> [site-or-app]")])
                else:
                    pattern = " ".join(raw_parts[2:]) if len(raw_parts) > 2 else ""
                    send_and_show("ignore", (action, pattern))
            elif key in ("pr", "preset"):
                if arg1 not in PRESETS:
                    show_replies([("warn", f"Presets: {', '.join(PRESETS)}")])
                else:
                    send_and_show("preset", arg1)
            elif key in ("th", "theme"):
                valid_themes = [*THEMES.keys(), "custom"]
                if arg1 not in valid_themes:
                    show_replies([("warn", f"Themes: {', '.join(valid_themes)}")])
                else:
                    send_and_show("theme", arg1)
            elif key == "update":
                cmd_queue.put(("check_update", None))
                show_replies(_drain_replies(reply_queue, timeout=0.5))
                show_replies(_drain_replies(reply_queue, timeout=6.0))
            elif key in ("st", "state"):
                valid = {"auto", *list_states()}
                if arg1 not in valid:
                    show_replies([("warn", "States: auto, " + ", ".join(list_states()))])
                else:
                    send_and_show("state", arg1)
            elif key == "learn":
                if arg1 not in ("grab", "grabbing", "list", "clear"):
                    show_replies([("warn", "Usage: learn <grab|grabbing|list|clear>")])
                elif arg1 in ("list", "clear"):
                    send_and_show("learn", arg1)
                else:
                    cmd_queue.put(("learn", arg1))
                    initial = _drain_replies(reply_queue, timeout=0.5)
                    show_replies(initial)
                    if initial and initial[0][0] == "info":
                        wait_s = 4.5 if arg1 == "grab" else 5.5
                        show_replies(_drain_replies(reply_queue, timeout=wait_s))
            elif key == "dpiscale":
                if arg1 in ("effective", "raw"):
                    send_and_show("dpiscale", arg1)
                else:
                    val = _parse_bool(arg1) if arg1 else None
                    if val is None:
                        show_replies([("warn", "Usage: dpiscale <on|off|effective|raw>")])
                    else:
                        send_and_show("dpiscale", val)
            elif key in ("sc", "pr_mode") or key in BOOL_CMDS:
                if key == "sc":
                    canonical = "smartcustom"
                elif key == "pr_mode":
                    canonical = "present"
                else:
                    canonical = key
                val = _parse_bool(arg1) if arg1 else None
                if val is None:
                    show_replies([("warn", f"Usage: {canonical} <on|off>")])
                else:
                    send_and_show(canonical, val)
            elif key in NUMERIC_CMDS:
                canonical, lo, hi = NUMERIC_CMDS[key]
                if not arg1:
                    show_replies([("warn", f"Usage: {canonical} <{lo}-{hi}>")])
                    continue
                try:
                    num = float(arg1)
                except ValueError:
                    show_replies([("warn", "Enter a valid number.")])
                    continue
                send_and_show(canonical, max(lo, min(hi, num)))
            else:
                show_replies([("warn", f"Unknown command '{key}'. Type 'help'.")])

    threading.Thread(target=_worker, daemon=True).start()
