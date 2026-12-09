# Set up on macOS or Linux

The tool runs natively on macOS and Linux. It needs git, Python 3.10 or newer and Docker for the local warehouse. On Windows, follow [Set up on Windows](setup-windows.md) instead.

## Quick setup: the bootstrap script

From a copy of the project:

```bash
sh bootstrap/linux-macos.sh --check   # see what is missing; changes nothing
sh bootstrap/linux-macos.sh           # set everything up
```

Or on its own, on a machine without the code yet: download `bootstrap/linux-macos.sh` from GitHub and run `sh linux-macos.sh`. It clones the project into `~/projects` (`--dir` picks another folder).

It does four things and explains each as it goes:

1. Installs git, Python and the GitHub CLI if missing: with `apt` or `dnf` on Linux (asks for your password through `sudo`), with [Homebrew](https://brew.sh) on macOS. On macOS, install Homebrew first.
2. Checks Docker. Installing Docker is left to you, because it needs a sign-in or a restart:
   - **macOS:** `brew install --cask docker`, then open Docker Desktop once.
   - **Linux:** install [Docker Engine](https://docs.docker.com/engine/install/), then `sudo usermod -aG docker $USER` and sign out and in again.

   Without Docker, setup carries on and skips the warehouse; run the script again once Docker works.
3. Gets the code: signs you in to GitHub (the repository is private) and clones it.
4. Runs [`./init`](setup-windows.md#6-run-the-setup-script), which installs the Python packages, writes `.env`, starts the warehouse and runs the tests.

It is safe to run again: whatever is already in place is kept. Options: `--yes` installs without asking; anything after `--` goes to `./init`, for example `sh bootstrap/linux-macos.sh -- --live` for the [live parts](setup-windows.md#7-connect-to-strategy-only-when-you-need-live-runs).

## Step by step

```bash
# macOS
brew install git python@3.12 gh
brew install --cask docker          # then open Docker Desktop once
# Ubuntu or Debian
sudo apt install -y git python3 python3-venv python3-pip gh

gh auth login
mkdir -p ~/projects && cd ~/projects
git clone https://github.com/ahgarawani/stc-tableau-strategy-migration.git
cd stc-tableau-strategy-migration
./init
```

From here on, everything in [Set up on Windows](setup-windows.md) from step 6 applies unchanged: `./dev env`, the warehouse, Tableau Desktop and the live parts. Run the commands in your own terminal instead of the Ubuntu terminal.

## Differences from Windows

- **Tableau Desktop logs** are read from `~/Documents/My Tableau Repository/Logs` without copying ([Capture Tableau's numbers](operations.md#capture-tableaus-numbers)).
- **The SDS agent** (only for the maintainer who connects Strategy Cloud to the warehouse, [SDS setup](sds-setup.md)) has so far been run on Linux on x86-64 only.
