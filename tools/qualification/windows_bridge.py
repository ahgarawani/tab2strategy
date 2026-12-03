"""Run Windows PowerShell through a workspace-local cmd launcher when WSL masks execute bits.

Does not change permissions on Windows system files. The copied Microsoft cmd.exe
is ignored output, not a bundled dependency. Never put secrets in command text.
"""
import base64
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[2]


def powershell(command,timeout=60):
    original=Path('/mnt/c/Windows/System32/cmd.exe')
    launcher=ROOT/'outputs/windows_bridge/cmd.exe'
    if not launcher.exists():
        launcher.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(original,launcher);launcher.chmod(0o700)
    script="$ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[System.Text.Encoding]::UTF8; "+command
    encoded=base64.b64encode(script.encode('utf-16le')).decode()
    result=subprocess.run([str(launcher),'/d','/c',r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe',
                           '-NoProfile','-NonInteractive','-EncodedCommand',encoded],capture_output=True,timeout=timeout)
    if result.returncode:
        raise RuntimeError('Windows command failed with exit code '+str(result.returncode)+'; command/output suppressed')
    return result.stdout.decode('utf-8-sig',errors='replace').strip()


if __name__=='__main__':
    print(powershell("Get-ChildItem 'C:\\Program Files\\Tableau' -Directory -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Name; Get-Command py,python -ErrorAction SilentlyContinue | Select-Object Name,Source | ConvertTo-Json -Compress; exit 0"))
