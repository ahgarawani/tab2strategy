# Set up on Windows

The tool runs in Linux. On Windows you use **WSL** (Windows Subsystem for Linux), which runs Ubuntu alongside Windows, plus **Docker Desktop** for the warehouse. Allow about an hour the first time. You need administrator rights for steps 1 and 2.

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
git clone <repository URL> stc-tableau-strategy-migration
cd stc-tableau-strategy-migration
```

Ask the project owner for the repository URL and access.

## 5. Install VS Code (recommended)

1. Install [Visual Studio Code](https://code.visualstudio.com/) on Windows.
2. Install its **WSL** extension.
3. In the Ubuntu terminal, inside the project folder, run `code .`. VS Code opens the project from Ubuntu: the bottom-left corner shows **WSL: Ubuntu-24.04**.
4. Accept **Install recommended extensions** (Python, Ruff, Docker). The project settings are already prepared: code is formatted when you save, and the **Testing** panel lists the tests.

You can browse the project files from Windows Explorer at `\\wsl$\Ubuntu-24.04\home\<you>\projects\`. Edit them through VS Code rather than Windows programs.

## 6. Create the Python environment

```bash
./dev setup
./dev test
```

`./dev setup` creates a private Python environment in `.venv/`, installs the project and creates `.env` from `.env.example`. `./dev test` should end with a summary of `passed` and `skipped` tests and no `failed`. Skipped tests need optional parts, such as the Strategy SDK, and are expected.

## 7. Start the local warehouse

Open `.env` in VS Code. Replace every `REPLACE_WITH_RANDOM_STRONG_PASSWORD` with a different password of your own. Do this **before** the first start: the warehouse stores the admin password on first start, and changing it later means resetting the warehouse ([troubleshooting](troubleshooting.md#login-failures-after-changing-passwords-in-env)). `./dev warehouse` refuses to start while placeholders remain. Then:

```bash
./dev warehouse
```

This starts PostgreSQL in Docker and creates three read-only users: one for Tableau, one for Strategy and one for this tool. The first start loads the demo tables, including the example data in `warehouse/03_example_requests.sql`. The warehouse listens on `127.0.0.1:54329`. Docker Desktop makes that address work from Windows too.

To check it, open a SQL prompt inside the container:

```bash
docker compose exec warehouse psql -U poc_owner -d stc_poc \
  -c "SELECT agency, COUNT(unique_key) FROM migration_contract.nyc311_100 GROUP BY agency ORDER BY agency;"
```

The user and database names come from `PGADMIN_USER` and `PGDATABASE` in `.env`.

### Connect Tableau Desktop (optional)

The example workbooks connect to PostgreSQL at `127.0.0.1`, port `54329`, database `stc_poc`, user `poc_tableau_ro`. The password is your `TABLEAU_READER_PASSWORD`. With the warehouse running, Tableau Desktop on Windows can open them directly. This is how you make your own Tableau exports.

## 8. Connect to Strategy (only when you need live runs)

Offline work needs none of this. For live runs:

```bash
./dev setup --live          # adds the Strategy SDK and browser automation
```

Then fill in the `STRATEGY_*` settings in `.env`, using the details the project owner gives you, and run:

```bash
./migrate doctor            # local checks
./migrate doctor --live     # also signs in to Strategy, read-only
```

Next: work through the [tutorial](tutorial.md).
