<#
.SYNOPSIS
    Creates Start Menu / Desktop launcher shortcuts or builds standalone Windows executable via PyInstaller.
#>
param(
    [switch]$CreateDesktopShortcut,
    [switch]$BuildExe
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$PythonExe = (Get-Command python).Source
$PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
if (-not (Test-Path $PythonW)) { $PythonW = $PythonExe }

if ($CreateDesktopShortcut) {
    $WshShell = New-Object -ComObject WScript.Shell
    $Desktop = [Environment]::GetFolderPath("Desktop")
    $Shortcut = $WshShell.CreateShortcut((Join-Path $Desktop "LifeOS.lnk"))
    $Shortcut.TargetPath = $PythonW
    $Shortcut.Arguments = "`"$(Join-Path $ProjectRoot 'companion\app.py')`""
    $Shortcut.WorkingDirectory = $ProjectRoot
    $Shortcut.Description = "LifeOS Personal Life Management System"
    $Shortcut.Save()
    Write-Output "Created Desktop shortcut for LifeOS Companion."
}

if ($BuildExe) {
    if (-not (Get-Command pyinstaller -ErrorAction SilentlyContinue)) {
        Write-Error "PyInstaller is not installed. Run: pip install pyinstaller"
    }
    Push-Location $ProjectRoot
    try {
        pyinstaller --noconfirm --onedir --windowed --name LifeOS `
            --add-data "frontend;frontend" `
            --add-data "backend/migrations;backend/migrations" `
            companion/app.py
    } finally {
        Pop-Location
    }
}
