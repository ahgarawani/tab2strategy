"""The Help tab: short guides first, then the words a user meets, then developer reference."""

GUIDES = (
    (
        "guide:about",
        "What this tool does",
        "It moves Tableau dashboards to Strategy and checks that the numbers still match.\n\n"
        "It reads a Tableau workbook file, works out which charts and calculations it can "
        "rebuild, builds the dashboard in Strategy on an existing Mosaic model, and compares "
        "every chart with the warehouse database. Anything it cannot rebuild with certainty is "
        "marked for a person. It never guesses.\n\n"
        "Browsing this screen never changes anything in Strategy. Only W (migrate) and G (run) "
        "write to Strategy, and both ask first.",
    ),
    (
        "guide:migrate",
        "Migrate a dashboard",
        "1. Open the Workbooks tab and press Enter on a workbook.\n"
        "2. Select a dashboard. The details pane shows its steps, and marks each metric and "
        "chart ✓, ! or ✗.\n"
        "3. If anything is marked ✗, a person has to deal with it first. The pane says what.\n"
        "4. Press W. The tool makes a plan and shows what will happen. Nothing is written yet.\n"
        "5. Press Enter on the plan to start. The checklist fills in as each step finishes.\n\n"
        "To migrate one chart only, open the dashboard, select the chart and press W. To "
        "migrate every dashboard in a workbook, select the workbook and press W.",
    ),
    (
        "guide:steps",
        "The seven migration steps",
        "Every dashboard goes through the same steps:\n\n"
        "1 Read the Tableau dashboard\n"
        "2 Prepare the data in Mosaic\n"
        "3 Create the Strategy dashboard\n"
        "4 Draw the charts\n"
        "5 Add titles, filters and formats\n"
        "6 Check the numbers (against the warehouse database)\n"
        "7 Check the saved dashboard (reopen it and check chart types and layout)\n\n"
        "A comparison with Tableau itself will be added when a Tableau Server is connected.",
    ),
    (
        "guide:statuses",
        "What the statuses mean",
        "✓ Done: saved in Strategy, and the numbers matched the database.\n"
        "▶ In progress: a run is working on it, or paused between steps.\n"
        "○ Ready to run: planned; nothing written to Strategy yet.\n"
        "! Needs attention: a run stopped, or something needs a person before it can "
        "migrate on its own.\n"
        "· Not started: found in a workbook; nothing has tried it yet.",
    ),
    (
        "guide:marks",
        "What ✓ ! ✗ · mean",
        "✓ (green) automatic, or done.\n"
        "! (yellow) a rule exists, but a developer checks it once in Strategy first.\n"
        "✗ (red) stopped, or needs a person: create the metric in Mosaic by hand, or add a "
        "chart recipe.\n"
        "▶ (blue) running now.\n"
        "· not yet.   – not part of this kind of run.",
    ),
    (
        "guide:settings",
        "Change a setting",
        "Open the Settings tab, select a setting and press Enter. The value is checked before "
        "it is saved, and the previous file is kept as .env.backup. Passwords are never "
        "shown.\n\n"
        "The warehouse settings are read-only there, because the warehouse was created with "
        "them. Change those with ./dev env --review.",
    ),
    (
        "guide:keys",
        "Keys",
        "Left/Right or Tab: change tab\n"
        "Up/Down: choose a row; Enter: open it\n"
        "Esc: back\n"
        "/: search this list\n"
        "W: migrate the selected dashboard, chart or workbook\n"
        "T: on Workbooks, show one status only\n"
        "F3: what the last operation printed\n"
        "?: every key for the current tab\n"
        "Q: leave",
    ),
)

# Glossary terms a person using the screen meets. Everything else is developer reference.
USER_TERMS = (
    "workbook",
    "worksheet",
    "dashboard",
    "twb",
    "twbx",
    "warehouse",
    "sds",
    "mosaic-model",
    "attribute",
    "metric",
    "grain",
    "parameter",
    "filter-context",
    "null",
    "lod",
    "table-calculation",
    "reconciliation",
    "visual-parity",
    "review",
    "decision",
    "run",
    "preview",
    "exception",
)
