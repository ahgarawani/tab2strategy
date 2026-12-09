# Set up on Windows

The tool runs in Linux. On Windows you use **WSL** (Windows Subsystem for Linux), which runs Ubuntu alongside Windows, plus **Docker Desktop** for the warehouse. Allow about an hour the first time. You need administrator rights for steps 1 and 2.

## Quick setup: the bootstrap script

`bootstrap\windows.ps1` does steps 1 to 6 for you. Get it from GitHub (the repository's **Code > Download ZIP**, or the `bootstrap` folder alone: it needs `windows.ps1` and `linux-macos.sh` side by side), then in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1 -CheckOnly   # see what is missing; changes nothing
powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1              # set everything up
```

It installs WSL with Ubuntu (run PowerShell **as Administrator** for this, then restart), installs Docker Desktop with `winget`, then inside Ubuntu installs git, Python and the GitHub CLI, signs you in to GitHub, clones the project into `~/projects` and runs [`./init`](#6-run-the-setup-script). When a step needs a restart or a sign-in, it says so and stops: run it again afterwards, and it carries on where it stopped. One step stays manual: in Docker Desktop, **Settings > Resources > WSL integration**, turn on your Ubuntu.

It also adds four Windows commands, so you can work from any terminal:

| Command | Does |
| --- | --- |
| `migrate` | `./migrate` in the project, inside Ubuntu: `migrate`, `migrate status`, and so on |
| `t2s-dev` | `./dev` in the project: `t2s-dev test`, `t2s-dev env` |
| `t2s-shell` | An Ubuntu terminal in the project folder |
| `t2s-code` | Opens the project in VS Code through its WSL extension ([step 5](#5-install-vs-code-recommended)) |

Options: `-Yes` installs without asking, `-Distro` picks another WSL distribution, `-InitArgs --live` adds the live parts ([step 7](#7-connect-to-strategy-only-when-you-need-live-runs)). Run `Get-Help bootstrap\windows.ps1 -Detailed` for the list.

To understand or repeat a step yourself, follow the steps below.

## 1. Install WSL and Ubuntu

Open **PowerShell as Administrator** and run:

```powershell
wsl --install -d Ubuntu-24.04
```

Restart when asked. Ubuntu then opens and asks you to create a Linux username and password. These are separate from your Windows login. Remember the password, because `sudo` asks for it.

From now on, "the Ubuntu terminal" means the **Ubuntu** app in the Start menu. Every `./migrate` and `./dev` command runs there, not in PowerShell.

## 2. Install Docker Desktop

1. Install [Docker Desktop for Windows](https://docs.docker.com/desktop/setup/install/windows-install/).
2. In Docker Desktop, open **Settings → General** and confirm **Use the WSL 2 based engine** is on.
3. Open **Settings → Resources → WSL integration**, turn on **Ubuntu-24.04**, then click **Apply & restart**.
4. In the Ubuntu terminal, check that it works:

   ```bash
   docker version
   docker compose version
   ```

   If you see "permission denied", close and reopen the Ubuntu terminal. If it persists, see [Troubleshooting](troubleshooting.md#docker-permission-denied).

## 3. Install the tools Ubuntu needs

```bash
sudo apt update
sudo apt install -y git python3 python3-venv python3-pip
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

## 4. Get the code

Clone the repository **inside Ubuntu's own file system**, for example under your home folder. Do not clone it under `/mnt/c/...`, which is your Windows drive. Files there are slow to read, lose their executable permission and can get Windows line endings, which breaks the scripts.

```bash
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/ahgarawani/stc-tableau-strategy-migration.git
cd stc-tableau-strategy-migration
```

The repository is private: ask the project owner to add your GitHub account as a collaborator first. The first clone asks you to sign in to GitHub; the simplest way is to install the GitHub CLI (`sudo apt install gh`) and run `gh auth login`.

## 5. Install VS Code (recommended)

1. Install [Visual Studio Code](https://code.visualstudio.com/) on Windows.
2. Install its **WSL** extension.
3. In the Ubuntu terminal, inside the project folder, run `code .`. VS Code opens the project from Ubuntu: the bottom-left corner shows **WSL: Ubuntu-24.04**.
4. Accept **Install recommended extensions** (Python, Ruff, Docker). The project settings are already prepared: code is formatted when you save, and the **Testing** panel lists the tests.

You can browse the project files from Windows Explorer at `\\wsl$\Ubuntu-24.04\home\<you>\projects\`. Edit them through VS Code rather than Windows programs.

## 6. Run the setup script

```bash
./init
```

`./init` does the rest of the setup in six steps and explains each one as it goes:

1. Checks this machine: Linux, Python 3.10 or newer, where the project is, and Docker.
2. Installs the Python packages into a private environment in `.venv/`. The first run takes a few minutes and may print a long `setuptools` warning, which is harmless.
3. Creates `.env`, the file of local settings and passwords. It generates the warehouse passwords for you, then asks whether you also need Strategy or Tableau Server details. Answer **n** for now; you can add them later with `./dev env`.
4. Starts the local warehouse in Docker and creates three read-only users: one for Tableau, one for Strategy and one for this tool. The first start downloads PostgreSQL and loads the demo tables, including the example data in `warehouse/03_example_requests.sql`.
5. Checks that the tool can read the example data.
6. Runs the test suite. Some tests are reported as `skipped`: they need optional parts, such as the Strategy SDK, and that is expected.

It ends with **All set**, or with a short list of what still needs attention. Fix that and run `./init` again: it keeps what is already done, so it is safe to repeat. `./init --help` lists its options.

The warehouse listens on `127.0.0.1:54329`. Docker Desktop makes that address work from Windows too. To look at the data yourself, open a SQL prompt inside the container:

```bash
docker compose exec warehouse psql -U poc_owner -d tab2strategy \
  -c "SELECT agency, COUNT(unique_key) FROM migration_contract.nyc311_100 GROUP BY agency ORDER BY agency;"
```

The user and database names come from `PGADMIN_USER` and `PGDATABASE` in `.env`.

### Change settings and passwords: `./dev env`

Run `./dev env` whenever you need to add or change a setting. It explains each setting, keeps your current value when you press Enter, hides passwords as you type, and saves only after showing a summary and asking you to confirm. The previous file is kept as `.env.backup-<date>`.

| Command | What it does |
| --- | --- |
| `./dev env` | Walk through every part you say you need. |
| `./dev env --only strategy` | Go straight to one part: `warehouse`, `strategy`, `sds` or `tableau`. |
| `./dev env --check` | Show which parts are ready, without changing anything. |
| `./dev env --review` | Also show the warehouse settings, for example to change the port. |

Later, change a setting on the Settings tab of `./migrate`, or run `./dev env` again: see [Change settings](operations.md#change-settings).

Leave `PGADMIN_PASSWORD` alone once the warehouse has started. The warehouse keeps the admin password it was first started with ([troubleshooting](troubleshooting.md#login-failures-after-changing-passwords-in-env)).

### Connect Tableau Desktop (optional)

The example workbooks connect to PostgreSQL at `127.0.0.1`, port `54329`, database `tab2strategy`, user `poc_tableau_ro`. The password is your `TABLEAU_READER_PASSWORD`: open `.env` in VS Code to copy it. With the warehouse running, Tableau Desktop on Windows can open them directly. This is how you make your own Tableau exports.

`./migrate tableau-readings` reads Tableau Desktop's logs straight from your Windows `Documents\My Tableau Repository\Logs`, so there is nothing to copy ([Capture Tableau's numbers](operations.md#capture-tableaus-numbers)).

## 7. Connect to Strategy (only when you need live runs)

Offline work needs none of this. For live runs, enter the details the project owner gives you, then run the setup again with the live parts:

```bash
./dev env --only strategy   # Strategy address, project, sign-in and datasource
./init --live               # adds the Strategy SDK and browser automation, then signs in once to check
```

The sign-in check is read-only and creates nothing. Repeat it any time with `./migrate doctor --live`.

## Join a team that is already set up

To start on a Strategy project of your own instead, follow [Set up your own Strategy instance](own-instance.md).

When your team already migrates into a Strategy project, the project owner gives you three things besides the Strategy settings above:

1. **The Strategy IDs:** project, warehouse datasource and blank dashboard template. Set them with `./dev env --only strategy`, or one at a time with `./migrate settings` (see [Change settings](operations.md#change-settings)). You don't need the SDS settings: one maintainer runs the SDS agent for everyone ([SDS setup](sds-setup.md)).
2. **The Mosaic model records:** the `outputs/mosaic/` folder of whoever created and checked the Mosaic models. Copy it into your `outputs/mosaic/`. Without it, every metric shows as not yet in Mosaic, and the Checks tab says so.
3. **The Tableau workbooks** to migrate. Copy them into `inputs/`, then press **R** on the Workbooks tab, or run `./migrate sync`.

Your own warehouse is enough for checking numbers: it is loaded from the same files, so it holds exactly the same data as the team's.

Run records are not shared. Every clone starts with its own empty `outputs/`, so dashboards a teammate has already migrated show as **Not started** on your screen. Agree with the team who migrates which dashboard before you start a run, or you will create a second copy in Strategy.

### Two copies on one machine

Each copy of the project runs its own warehouse under its own Docker project name (`WAREHOUSE_DOCKER_PROJECT` in `.env`) and port. A new `.env` gets a name of its own and a free port, so a second copy never touches the first copy's warehouse. If a copy would take over another's warehouse, `./dev warehouse` stops and says so.

To share one warehouse between two copies on the same machine instead, copy the warehouse settings of the copy that started it, including `WAREHOUSE_DOCKER_PROJECT`, into the other copy's `.env` with `./dev env --review`. Then set up the other copy with `./init --no-warehouse`.

Next: work through the [tutorial](tutorial.md).
