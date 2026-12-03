"""Windows UI Automation helpers for genuine Tableau authoring/qualification.

This is Desktop UI automation, not a supported Tableau visual-authoring API.
Uses the existing authenticated Windows session; no credentials in command text.
"""
import argparse
import json
from pathlib import Path
import subprocess
from windows_bridge import powershell

INIT=r'''Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;public class DpiBridge{[DllImport("user32.dll")]public static extern bool SetProcessDPIAware();}';[DpiBridge]::SetProcessDPIAware()|Out-Null;Add-Type -AssemblyName UIAutomationClient; $p=Get-Process tableau|Sort-Object StartTime -Descending|Select-Object -First 1; if(!$p){throw 'Tableau not running'}; $e=[System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle);'''


def winpath(path):
    return subprocess.check_output(['wslpath','-w',str(Path(path).resolve())],text=True).strip()


def quote(value):return "'"+str(value).replace("'","''")+"'"


def inspect():
    return powershell(INIT+r'''$condition=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ProcessIdProperty,$p.Id);$windows=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Children,$condition);@($windows | ForEach-Object { @{name=$_.Current.Name;children=@($_.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition)|Where-Object {$_.Current.Name -ne ''}|Select-Object -Last 140|ForEach-Object {@{name=$_.Current.Name;id=$_.Current.AutomationId;type=$_.Current.ControlType.ProgrammaticName;enabled=$_.Current.IsEnabled}})}})|ConvertTo-Json -Compress -Depth 5''')


def capture(path):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    return powershell(INIT+r'''Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;public class CaptureForeground{[DllImport("user32.dll")]public static extern bool SetForegroundWindow(IntPtr h);[DllImport("user32.dll")]public static extern IntPtr GetForegroundWindow();[DllImport("user32.dll")]public static extern uint GetWindowThreadProcessId(IntPtr h,out uint p);[DllImport("user32.dll")]public static extern bool ShowWindow(IntPtr h,int mode);}';[CaptureForeground]::ShowWindow($p.MainWindowHandle,9)|Out-Null;$shell=New-Object -ComObject WScript.Shell;$shell.AppActivate($p.Id)|Out-Null;[CaptureForeground]::SetForegroundWindow($p.MainWindowHandle)|Out-Null;Start-Sleep -Milliseconds 200;[uint32]$foregroundPid=0;[CaptureForeground]::GetWindowThreadProcessId([CaptureForeground]::GetForegroundWindow(),[ref]$foregroundPid)|Out-Null;if($foregroundPid -ne $p.Id){throw 'Tableau foreground verification failed; no screenshot written'};Add-Type -AssemblyName System.Drawing; $r=$e.Current.BoundingRectangle;$b=New-Object System.Drawing.Bitmap([int]$r.Width,[int]$r.Height);$g=[System.Drawing.Graphics]::FromImage($b);$g.CopyFromScreen([int]$r.X,[int]$r.Y,0,0,$b.Size);$b.Save('''+quote(winpath(path))+r''',[System.Drawing.Imaging.ImageFormat]::Png);$g.Dispose();$b.Dispose();'Captured verified foreground Tableau window' ''')


def keys(value):
    return powershell(INIT+r'''Add-Type -AssemblyName System.Windows.Forms;Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;public class ForegroundBridge{[DllImport("user32.dll")]public static extern bool SetForegroundWindow(IntPtr h);}';[ForegroundBridge]::SetForegroundWindow($p.MainWindowHandle)|Out-Null;[System.Windows.Forms.SendKeys]::SendWait('''+quote(value)+');')


def open_workbook(path):
    path=Path(path).resolve()
    if not path.exists() or path.suffix.lower() not in ('.twb','.twbx'):raise ValueError('Existing workbook required')
    return powershell(r'''Add-Type -AssemblyName UIAutomationClient;$p=Get-Process tableau -ErrorAction SilentlyContinue|Sort-Object StartTime -Descending|Select-Object -First 1;if($p -and $p.MainWindowHandle){$e=[System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle);$c=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty,'QApplication.UnifiedDetailedErrorDialog');$w=$e.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$c);if($w){$w.GetCurrentPattern([System.Windows.Automation.WindowPattern]::Pattern).Close()}};Start-Process -FilePath 'C:\Program Files\Tableau\Tableau 2026.3\bin\tableau.exe' -ArgumentList '''+quote('"'+winpath(path)+'"')+";'Open requested'")


def main():
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='command',required=True)
    s.add_parser('inspect');a=s.add_parser('capture');a.add_argument('path');a=s.add_parser('open');a.add_argument('path');a=s.add_parser('keys');a.add_argument('sequence');args=p.parse_args()
    if args.command=='inspect':print(inspect())
    elif args.command=='capture':print(capture(args.path))
    elif args.command=='open':print(open_workbook(args.path))
    else:print(keys(args.sequence))


if __name__=='__main__':main()


def authenticate_reader():
    envpath=quote(winpath(Path(__file__).resolve().parents[2]/'.env'))
    return powershell(INIT+r'''$nodes=$e.FindAll([System.Windows.Automation.TreeScope]::Descendants,[System.Windows.Automation.Condition]::TrueCondition);$pass=$nodes|Where-Object {$_.Current.IsPassword}|Select-Object -First 1;if(!$pass){'No sign-in prompt';exit 0};$secret=((Get-Content '''+envpath+r'''|Where-Object {$_.StartsWith('TABLEAU_READER_PASSWORD=')}|Select-Object -First 1).Substring(24));$user=$nodes|Where-Object {$_.Current.AutomationId.EndsWith('ReconnectBasicAuthWidget.usernameInput')}|Select-Object -First 1;$user.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue('poc_tableau_ro');$pass.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern).SetValue($secret);($nodes|Where-Object {$_.Current.Name -eq 'Sign In'}|Select-Object -First 1).GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke();'Reader sign-in submitted' ''')


def click_name(name):
    command=INIT+r'''Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;public class DesktopMouse{[DllImport("user32.dll")]public static extern bool SetForegroundWindow(IntPtr h);[DllImport("user32.dll")]public static extern bool SetCursorPos(int x,int y);[DllImport("user32.dll")]public static extern void mouse_event(uint f,uint x,uint y,uint d,UIntPtr e);}';$c=New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty,'''+quote(name)+r''');$n=[System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Descendants,$c)|Where-Object {$_.Current.ProcessId -eq $p.Id -and !$_.Current.IsOffscreen}|Select-Object -First 1;if(!$n){throw 'Named control absent'};$r=$n.Current.BoundingRectangle;$shell=New-Object -ComObject WScript.Shell;$shell.AppActivate($p.Id)|Out-Null;[DesktopMouse]::SetForegroundWindow($p.MainWindowHandle)|Out-Null;[DesktopMouse]::SetCursorPos([int]($r.X+$r.Width/2),[int]($r.Y+$r.Height/2))|Out-Null;[DesktopMouse]::mouse_event(2,0,0,0,[UIntPtr]::Zero);[DesktopMouse]::mouse_event(4,0,0,0,[UIntPtr]::Zero);'Clicked named control' '''
    return powershell(command,timeout=30)


def crosstab(path):
    target=Path(path);target.parent.mkdir(parents=True,exist_ok=True)
    return powershell(INIT+r'''$shell=New-Object -ComObject WScript.Shell;$shell.AppActivate($p.Id)|Out-Null;Set-Clipboard -Value 'MIGRATION_EXPORT_PENDING';$shell.SendKeys('{ESC}{ESC}%wcc');Start-Sleep -Milliseconds 600;$data=Get-Clipboard -Raw;if(!$data -or $data -eq 'MIGRATION_EXPORT_PENDING' -or !$data.Contains("`t")){throw 'No complete crosstab was copied'};[IO.File]::WriteAllText('''+quote(winpath(target))+r''',$data,[System.Text.Encoding]::UTF8);'Exported native crosstab' ''',timeout=45)
