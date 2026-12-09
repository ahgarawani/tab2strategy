<#
.SYNOPSIS
Prepare a Windows PC for the migration tool, which runs inside Ubuntu (WSL).

.DESCRIPTION
  1. Checks Windows and installs WSL with Ubuntu (needs Administrator, then a restart).
  2. Installs Docker Desktop with winget and checks that Ubuntu can reach it.
  3. Runs bootstrap/linux-macos.sh inside Ubuntu: installs git, Python and the GitHub
     CLI there, clones the project into Ubuntu's own file system and runs ./init.
  4. Adds Windows commands that run the tool in Ubuntu: migrate, stc-dev, stc-shell
     and stc-code.

Safe to run again: whatever is already in place is kept. When a step needs a restart
or a sign-in, the script says so and stops; run it again afterwards.

.PARAMETER CheckOnly
Report what is missing and change nothing.

.PARAMETER Yes
Install without asking.

.PARAMETER Distro
The WSL distribution to use (default Ubuntu-24.04).

.PARAMETER Folder
Where the code goes inside Ubuntu (default ~/projects).

.PARAMETER InitArgs
Options passed to ./init, for example -InitArgs --live

.EXAMPLE
powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1

.EXAMPLE
powershell -ExecutionPolicy Bypass -File bootstrap\windows.ps1 -CheckOnly
#>
[CmdletBinding()]
param(
    [switch]$CheckOnly,
    [switch]$Yes,
    [switch]$NoHelpers,
    [string]$Distro = 'Ubuntu-24.04',
    [string]$Folder = '~/projects',
    [string]$RepoUrl = 'https://github.com/ahgarawani/stc-tableau-strategy-migration.git',
    [string[]]$InitArgs = @()
)

$ErrorActionPreference = 'Stop'
$env:WSL_UTF8 = '1'   # wsl.exe prints UTF-16 otherwise

function Write-Step([string]$Text) { Write-Host ''; Write-Host $Text -ForegroundColor White }
function Write-Ok([string]$Text) { Write-Host "  OK    $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "  NOTE  $Text" -ForegroundColor Yellow }
function Write-Needs([string]$Text) { Write-Host "  NEEDS $Text" -ForegroundColor Red }
function Stop-Setup([string]$Text, [int]$Code = 1) {
    Write-Host ''
    if ($Code -eq 0) { Write-Host $Text -ForegroundColor Yellow } else { Write-Host "Stopped. $Text" -ForegroundColor Red }
    exit $Code
}
function Confirm-Change([string]$Question) {
    if ($Yes) { return $true }
    $answer = Read-Host "$Question [Y/n]"
    return -not ($answer -match '^[nN]')
}
function Test-Administrator {
    $identity = [Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()
    return $identity.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}
function Invoke-Quietly([scriptblock]$Command) {
    # Windows PowerShell turns a native command's stderr into an error under 'Stop'.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & $Command 2>$null } finally { $ErrorActionPreference = $previous }
}
function Get-Distros {
    $names = Invoke-Quietly { wsl.exe --list --quiet }
    if ($LASTEXITCODE -ne 0) { return @() }
    return @($names | ForEach-Object { ($_ -replace "`0", '').Trim() } | Where-Object { $_ })
}
function Invoke-Ubuntu([string[]]$Arguments) {
    # Output of a command run in the distribution, or $null when it fails.
    $output = Invoke-Quietly { wsl.exe -d $Distro -- @Arguments }
    if ($LASTEXITCODE -ne 0) { return $null }
    return (($output | ForEach-Object { $_ -replace "`0", '' }) -join "`n").Trim()
}

# ---------------------------------------------------------------------------------------
Write-Step '1. Windows and WSL'
$build = [Environment]::OSVersion.Version.Build
if ($build -lt 19041) { Stop-Setup "WSL 2 needs Windows 10 version 2004 (build 19041) or newer; this PC has build $build." }
Write-Ok "Windows build $build"

if (-not (Get-Command wsl.exe -ErrorAction SilentlyContinue)) { $distros = @() } else { $distros = Get-Distros }
if ($distros -notcontains $Distro) {
    $other = @($distros | Where-Object { $_ -like 'Ubuntu*' })
    if ($other.Count -gt 0 -and -not $PSBoundParameters.ContainsKey('Distro')) {
        $Distro = $other[0]
        Write-Ok "Using the Ubuntu already installed: $Distro"
    } else {
        Write-Needs "WSL with $Distro"
        if ($CheckOnly) {
            Write-Note "Would run: wsl --install -d $Distro (as Administrator; then restart Windows)"
        } else {
            if (-not (Test-Administrator)) {
                Stop-Setup "Installing WSL needs Administrator rights. Right-click PowerShell, choose 'Run as administrator', and run this script again."
            }
            if (-not (Confirm-Change "Install WSL and $Distro now?")) { Stop-Setup "Install WSL, then run this script again." }
            & wsl.exe --install -d $Distro
            Stop-Setup ("WSL is installing. Restart Windows if asked, then open '$Distro' from the Start menu " +
                "and create your Linux user and password. Then run this script again.") 0
        }
    }
} else {
    Write-Ok "WSL with $Distro"
}

if (-not $CheckOnly -or $distros -contains $Distro) {
    $user = Invoke-Ubuntu @('whoami')
    if (-not $user) {
        Stop-Setup "$Distro does not start. Open it from the Start menu once to finish its setup, then run this script again."
    }
    if ($user -eq 'root') {
        Write-Note "$Distro signs in as root. Open it from the Start menu once to create your own Linux user."
    } else {
        Write-Ok "Linux user: $user"
    }
    $versions = (Invoke-Quietly { wsl.exe --list --verbose } | ForEach-Object { $_ -replace "`0", '' }) -join "`n"
    if ($versions -match "(?m)^\*?\s*$([regex]::Escape($Distro))\s+\S+\s+1\s*$") {
        Write-Needs "$Distro runs on WSL 1; Docker needs WSL 2"
        if (-not $CheckOnly -and (Confirm-Change "Convert $Distro to WSL 2 now? (takes a few minutes)")) {
            & wsl.exe --set-version $Distro 2
        }
    }
}

# ---------------------------------------------------------------------------------------
Write-Step '2. Docker Desktop (runs the local warehouse)'
$dockerExe = Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'
if (-not (Test-Path $dockerExe)) {
    Write-Needs 'Docker Desktop'
    if ($CheckOnly) {
        Write-Note 'Would run: winget install Docker.DockerDesktop'
    } elseif (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) {
        Write-Note 'Install it from https://docs.docker.com/desktop/setup/install/windows-install/ and run this script again.'
        Write-Note 'Setup carries on; the warehouse step is skipped until Docker works.'
    } elseif (Confirm-Change 'Install Docker Desktop now?') {
        & winget.exe install --exact --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
        Stop-Setup ("Docker Desktop is installed. Open it, accept its terms, then in Settings > Resources > " +
            "WSL integration turn on $Distro and click Apply & restart. Then run this script again.") 0
    }
} elseif ($distros -contains $Distro) {
    $docker = Invoke-Ubuntu @('docker', 'version', '--format', '{{.Server.Version}}')
    if ($docker) {
        Write-Ok "Docker $docker, reachable from $Distro"
    } else {
        $running = Get-Process -Name 'Docker Desktop' -ErrorAction SilentlyContinue
        if (-not $running) {
            Write-Note 'Docker Desktop is not running.'
            if (-not $CheckOnly) { Start-Process $dockerExe; Write-Note 'Started it; it takes a minute.' }
        }
        Write-Needs "Docker in ${Distro}: in Docker Desktop, Settings > Resources > WSL integration, turn on $Distro."
        Write-Note 'Setup carries on; the warehouse step is skipped until Docker works. Run this script again then.'
    }
} else {
    Write-Ok 'Docker Desktop installed'
}

if ($CheckOnly -and $distros -notcontains $Distro) {
    Write-Host ''
    Write-Host 'Nothing was changed (-CheckOnly). Install WSL first; the rest is checked after that.'
    exit 0
}

# ---------------------------------------------------------------------------------------
Write-Step "3. Tools and code inside $Distro"
$unixScript = Join-Path $PSScriptRoot 'linux-macos.sh'
if (-not (Test-Path $unixScript)) { Stop-Setup "Keep linux-macos.sh next to this script; both are in the project's bootstrap folder." }
# Hand the script to Ubuntu with Linux line endings, whatever this copy has.
$text = [IO.File]::ReadAllText($unixScript) -replace "`r`n", "`n"
$linuxTemp = Invoke-Ubuntu @('mktemp', '/tmp/stc-bootstrap.XXXXXX')
if (-not $linuxTemp) { Stop-Setup "Could not write a temporary file in $Distro." }
$uncTemp = "\\wsl.localhost\$Distro" + ($linuxTemp -replace '/', '\')
if (-not (Test-Path (Split-Path $uncTemp))) { $uncTemp = "\\wsl$\$Distro" + ($linuxTemp -replace '/', '\') }
[IO.File]::WriteAllText($uncTemp, $text, (New-Object Text.UTF8Encoding $false))

$linuxHome = Invoke-Ubuntu @('sh', '-c', 'echo $HOME')
$linuxFolder = if ($Folder.StartsWith('~')) { $linuxHome + $Folder.Substring(1) } else { $Folder }
$arguments = @('--dir', $linuxFolder, '--repo', $RepoUrl)
if ($CheckOnly) { $arguments += '--check' }
if ($Yes) { $arguments += '--yes' }
if ($InitArgs.Count -gt 0) { $arguments += '--'; $arguments += $InitArgs }
& wsl.exe -d $Distro --cd '~' -- sh $linuxTemp @arguments
$status = $LASTEXITCODE
$null = Invoke-Ubuntu @('rm', '-f', $linuxTemp)

# ---------------------------------------------------------------------------------------
Write-Step '4. Windows commands'
$project = "$linuxFolder/" + [IO.Path]::GetFileNameWithoutExtension($RepoUrl)
$bin = Join-Path $env:LOCALAPPDATA 'stc-migration\bin'
$commands = [ordered]@{
    'migrate.cmd'   = "wsl.exe -d $Distro --cd `"$project`" -- ./migrate %*"
    'stc-dev.cmd'   = "wsl.exe -d $Distro --cd `"$project`" -- ./dev %*"
    'stc-shell.cmd' = "wsl.exe -d $Distro --cd `"$project`""
    'stc-code.cmd'  = "wsl.exe -d $Distro --cd `"$project`" -- code ."
}
if ($CheckOnly -or $NoHelpers) {
    Write-Note "Would add migrate, stc-dev, stc-shell and stc-code to $bin"
} elseif ($null -eq (Invoke-Ubuntu @('test', '-x', "$project/migrate"))) {
    Write-Note "The project is not at $project yet, so the Windows commands were not added."
} else {
    New-Item -ItemType Directory -Force -Path $bin | Out-Null
    foreach ($name in $commands.Keys) {
        $body = "@echo off`r`nrem Runs the migration tool inside $Distro. Made by bootstrap\windows.ps1.`r`n" + $commands[$name] + "`r`n"
        [IO.File]::WriteAllText((Join-Path $bin $name), $body, (New-Object Text.ASCIIEncoding))
    }
    Write-Ok "Added migrate, stc-dev, stc-shell and stc-code in $bin"
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (($userPath -split ';') -notcontains $bin) {
        if (Confirm-Change 'Add them to your PATH, so they work in any new terminal?') {
            [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $bin), 'User')
            Write-Ok 'Added to PATH; open a new terminal to use them.'
        } else {
            Write-Note "Run them as $bin\migrate.cmd and so on."
        }
    } else {
        Write-Ok 'Already on your PATH'
    }
}

Write-Host ''
if ($CheckOnly) { Write-Host 'Nothing was changed (-CheckOnly).'; exit 0 }
if ($status -ne 0) { Stop-Setup "Setup inside $Distro did not finish; see the messages above, fix them and run this script again." }
Write-Host 'Ready. In a new terminal:' -ForegroundColor Green
Write-Host '  migrate        open the migration console (runs in Ubuntu)'
Write-Host '  stc-code       open the project in VS Code (install its WSL extension)'
Write-Host '  stc-shell      an Ubuntu terminal in the project folder'
Write-Host 'Tableau Desktop logs are read straight from your Documents folder: no copying needed.'
