"""Shared terminal editors and low-capability fallback; workspace lives separately."""

import os
import textwrap

from stc_migration.interfaces.interface_catalog import catalog, PAGES


def put(screen, y, x, text, style=0):
    import curses

    h, w = screen.getmaxyx()
    if y < 0 or y >= h or x >= w:
        return
    try:
        screen.addnstr(y, x, str(text), max(0, w - x - 1), style)
    except curses.error:
        pass


def read_key(screen, terminal):
    """Accept CSI arrows too, even when terminfo advertises application keys."""
    key = screen.getch()
    if key != 27 or not hasattr(terminal, "ungetch") or not hasattr(screen, "timeout"):
        return key
    delay = screen.getdelay() if hasattr(screen, "getdelay") else -1
    screen.timeout(25)
    try:
        follow = screen.getch()
        if follow == -1:
            return 27
        if follow not in (ord("["), ord("O")):
            terminal.ungetch(follow)
            return 27
        sequence = chr(follow)
        for _ in range(8):
            part = screen.getch()
            if part < 0 or part > 255:
                return -1
            sequence += chr(part)
            if chr(part).isalpha() or part == ord("~"):
                break
        arrows = {
            "A": terminal.KEY_UP,
            "B": terminal.KEY_DOWN,
            "C": terminal.KEY_RIGHT,
            "D": terminal.KEY_LEFT,
            "H": terminal.KEY_HOME,
            "F": terminal.KEY_END,
        }
        if sequence in ("[" + k for k in arrows) or sequence in ("O" + k for k in arrows):
            return arrows[sequence[-1]]
        keys = {
            "[1~": "KEY_HOME",
            "[4~": "KEY_END",
            "[5~": "KEY_PPAGE",
            "[6~": "KEY_NPAGE",
            "[Z": "KEY_BTAB",
            "OP": "KEY_F1",
            "OQ": "KEY_F2",
            "OR": "KEY_F3",
            "OS": "KEY_F4",
            "[15~": "KEY_F5",
            "[17~": "KEY_F6",
        }
        return getattr(terminal, keys.get(sequence, ""), -1)
    finally:
        screen.timeout(delay)


def edit_text(screen, terminal, label, value, secret=False, note=""):
    """Edit one line of text. A secret is shown as dots while typing."""
    value = str(value or "")
    cursor = len(value)
    try:
        terminal.curs_set(1)
    except terminal.error:
        pass
    try:
        while True:
            h, w = screen.getmaxyx()
            screen.erase()
            put(screen, 1, 2, label, terminal.A_BOLD)
            put(screen, 3, 2, "Enter: accept   Esc: cancel   Ctrl+U: clear")
            for i, line in enumerate(textwrap.wrap(note, max(20, w - 6))[:4]):
                put(screen, 8 + i, 2, line)
            offset = max(0, cursor - max(10, w - 8))
            shown = "•" * len(value) if secret else value
            visible = shown[offset : offset + max(1, w - 5)]
            put(screen, 5, 2, visible)
            try:
                screen.move(5, min(w - 2, 2 + cursor - offset))
            except terminal.error:
                pass
            screen.refresh()
            key = screen.get_wch()
            if key in ("\n", "\r", terminal.KEY_ENTER):
                return value.strip()
            if key in ("\x1b",):
                return None
            if key == "\x15":
                value, cursor = "", 0
                continue
            if key in (terminal.KEY_BACKSPACE, "\b", "\x7f"):
                if cursor:
                    value = value[: cursor - 1] + value[cursor:]
                    cursor -= 1
            elif key == terminal.KEY_DC:
                value = value[:cursor] + value[cursor + 1 :]
            elif key == terminal.KEY_LEFT:
                cursor = max(0, cursor - 1)
            elif key == terminal.KEY_RIGHT:
                cursor = min(len(value), cursor + 1)
            elif key == terminal.KEY_HOME:
                cursor = 0
            elif key == terminal.KEY_END:
                cursor = len(value)
            elif key == "\x15":
                value = ""
                cursor = 0
            elif key == "\x03":
                raise KeyboardInterrupt
            elif isinstance(key, str) and key.isprintable():
                value = value[:cursor] + key + value[cursor:]
                cursor += len(key)
    finally:
        try:
            terminal.curs_set(0)
        except terminal.error:
            pass


def form(screen, terminal, action, parser, preferences=None, saved_values=None, advanced=True):
    from stc_migration.domain.errors import PipelineError

    values = saved_values if saved_values is not None else action.defaults()
    if not values:
        values.update(action.defaults())
        values.update(preferences or {})
    elif saved_values is None:
        values.update(preferences or {})
    fields = [f for f in action.fields if advanced or not f.global_option]
    if not fields:
        return action.arguments(values)
    selected = 0
    error = ""
    while True:
        h, w = screen.getmaxyx()
        if h < 12 or w < 45:
            return None
        screen.erase()
        put(screen, 1, 2, action.label, terminal.A_BOLD)
        put(screen, 2, 2, action.effect)
        put(
            screen,
            3,
            2,
            "Up/Down: choose a field | Enter: change it | F5 or Ctrl+G: go | F6: show the command | Esc: cancel",
        )
        size = max(1, h - 11)
        top = max(0, selected - size + 1)
        for i, field in enumerate(fields[top : top + size], top):
            value = values[field.key]
            rendered = (
                ("Yes" if value else "No")
                if field.boolean
                else str(value)
                if value not in ("", None)
                else "(not set)"
            )
            label = field.label
            put(
                screen,
                5 + i - top,
                2,
                ("> " if i == selected else "  ") + label + " = " + rendered,
                terminal.A_REVERSE if i == selected else 0,
            )
        field = fields[selected]
        for n, line in enumerate(textwrap.wrap(field.description, max(20, w - 5))[:2]):
            put(screen, h - 5 + n, 2, line)
        put(screen, h - 3, 2, "F5 / Ctrl+G  Submit     Esc  Cancel", terminal.A_BOLD)
        put(
            screen,
            h - 2,
            2,
            error
            or "* Required. Left/Right changes a choice. F6 shows the matching ./migrate command.",
        )
        screen.refresh()
        key = read_key(screen, terminal)
        if key == 27:
            return None
        if key == getattr(terminal, "KEY_F6", 270):
            definition(
                screen,
                terminal,
                {
                    "title": action.label,
                    "section": "command preview",
                    "description": action.equivalent(values),
                    "command": "F5 or Ctrl+G submits the form.",
                },
            )
            continue
        if key in (7, getattr(terminal, "KEY_F5", 269)):
            try:
                argv = action.arguments(values)
                parser.parse_args(argv)
            except ValueError as ex:
                error = str(ex)
                continue
            return argv
        if key == terminal.KEY_UP:
            selected = (selected - 1) % len(fields)
        elif key in (terminal.KEY_DOWN, 9):
            selected = (selected + 1) % len(fields)
        elif key in (10, 13, terminal.KEY_ENTER, terminal.KEY_LEFT, terminal.KEY_RIGHT, 32):
            field = fields[selected]
            choices = list(field.action.choices or [])
            if choices and not field.required and field.default in ("", None):
                choices.insert(0, "")
            if field.boolean:
                values[field.key] = not values[field.key]
            elif choices:
                old = choices.index(values[field.key]) if values[field.key] in choices else -1
                step = -1 if key == terminal.KEY_LEFT else 1
                values[field.key] = choices[(old + step) % len(choices)]
            elif key in (10, 13, terminal.KEY_ENTER):
                value = edit_text(screen, terminal, field.label, values[field.key])
                if value is not None:
                    values[field.key] = value
            action.clear_exclusive_peers(values, field)
            error = ""


def definition(screen, terminal, entry):
    scroll = 0
    while True:
        h, w = screen.getmaxyx()
        screen.erase()
        lines = [
            entry["title"],
            "",
            *textwrap.wrap(entry["description"], max(20, w - 5)),
            "",
            entry.get("command") or "./migrate glossary " + entry["key"],
        ]
        size = max(1, h - 5)
        scroll = min(scroll, max(0, len(lines) - size))
        put(
            screen,
            1,
            2,
            ("Learn | " if entry["section"] in ("terms", "states") else "") + entry["section"],
            terminal.A_BOLD,
        )
        for i, line in enumerate(lines[scroll : scroll + size]):
            put(screen, 3 + i, 2, line)
        put(screen, h - 1, 2, "Up/Down: scroll   Enter/Esc: back")
        screen.refresh()
        key = read_key(screen, terminal)
        if key in (27, 10, 13, terminal.KEY_ENTER):
            return
        if key == terminal.KEY_UP:
            scroll = max(0, scroll - 1)
        elif key == terminal.KEY_DOWN:
            scroll += 1


def rows_for_page(actions, definitions, page, search=""):
    rows = [("action", a) for a in actions if a.page == page]
    if page == "Learn":
        rows += [
            ("definition", d)
            for d in definitions
            if not search or search.casefold() in (" ".join(str(v) for v in d.values())).casefold()
        ]
    return rows


def numbered(parser, actions, definitions, dispatch, preferences=None):
    """All commands/flags remain reachable when a terminal cannot run curses."""
    from stc_migration.interfaces.terminal_workspace import NAV_PAGES, PAGE_LABELS

    pages = NAV_PAGES
    page = 0
    while True:
        print("\n" + " | ".join(f"{i + 1}:{PAGE_LABELS[name]}" for i, name in enumerate(NAV_PAGES)))
        print("Page: " + PAGE_LABELS[pages[page]])
        rows = rows_for_page(actions, definitions, pages[page])
        if pages[page] == "Pipeline":
            rows += rows_for_page(actions, definitions, "Debug")
        for i, (kind, item) in enumerate(rows, 1):
            print(f"{i}. " + (item.label if kind == "action" else item["title"]))
        value = input("Action number, pN to change page, q to exit > ").strip()
        if value.lower() == "q":
            return 0
        if value.startswith("p") and value[1:].isdigit():
            page = (int(value[1:]) - 1) % len(pages)
            continue
        if not value.isdigit() or not 1 <= int(value) <= len(rows):
            continue
        kind, item = rows[int(value) - 1]
        if kind == "definition":
            dispatch(["glossary", item["key"]])
        else:
            values = item.defaults()
            values.update(preferences or {})
            # Browsing works immediately even in the plain-terminal fallback.
            if item.command in (
                "status",
                "runs",
                "modes",
                "list",
                "inventory",
                "reviews",
                "doctor",
                "help",
                "glossary",
            ):
                dispatch(item.arguments(values))
                input("Enter to return to pages > ")
                continue
            for field in item.fields:
                value = input(
                    f"{field.label} [{values[field.key]}]"
                    + (" (y/n)" if field.boolean else "")
                    + " > "
                ).strip()
                if value:
                    values[field.key] = (
                        value.lower() in ("y", "yes", "1", "true") if field.boolean else value
                    )
                    item.clear_exclusive_peers(values, field)
            from stc_migration.domain.errors import PipelineError

            try:
                argv = item.arguments(values)
                parser.parse_args(argv)
            except ValueError as error:
                print(str(error))
                continue
            print(item.equivalent(values))
            # Entering execution is explicit, like pressing F5 in the tabbed form.
            execute = input("Enter to execute, b to return > ").strip()
            if execute.lower() != "b":
                dispatch(argv)
        input("Enter to return to pages > ")


def launch(parser, states, dispatch, console, root=None):
    from stc_migration.interfaces.glossary import entries

    actions = catalog(parser)
    definitions = entries(states)
    preferences = {"color": "always" if console.color else "never"}
    if os.environ.get("TERM", "dumb") == "dumb":
        return numbered(parser, actions, definitions, dispatch, preferences)
    try:
        import curses
    except ImportError:
        return numbered(parser, actions, definitions, dispatch, preferences)
    from stc_migration.interfaces.terminal_workspace import Workspace, run_workspace

    app = Workspace(root or console.root, parser, states, color=console.color)
    if hasattr(curses, "set_escdelay"):
        curses.set_escdelay(100)
    # Once a workspace is active, never tear it down into a CLI prompt between
    # operations. Unexpected errors must not orphan a running deployment.
    try:
        return curses.wrapper(lambda screen: run_workspace(screen, curses, app))
    finally:
        if app.job and app.job.code is None:
            app.job.interrupt()
            try:
                app.job.process.wait(timeout=15)
            except __import__("subprocess").TimeoutExpired:
                console.say(
                    "Operation is still stopping. Inspect the run journal before resuming.",
                    "warning",
                )
