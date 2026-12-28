# Builds bin\RingPadTray.exe with the compiler that is part of Windows. Nothing has to be installed.
$ErrorActionPreference = 'Stop'

$out = Join-Path $PSScriptRoot 'bin'
$net = "$env:windir\Microsoft.NET\Framework64\v4.0.30319"
$windows = "$env:windir\System32\WinMetadata"

$references = @(
    "$windows\Windows.Devices.winmd"
    "$windows\Windows.Foundation.winmd"
    "$windows\Windows.Storage.winmd"
    "$net\System.Runtime.dll"
    "$net\System.Runtime.InteropServices.WindowsRuntime.dll"
    "$net\System.Runtime.WindowsRuntime.dll"
    'System.Windows.Forms.dll'
    'System.Drawing.dll'
) | ForEach-Object { "/r:$_" }

New-Item -ItemType Directory -Force $out | Out-Null
& "$net\csc.exe" /nologo /target:winexe /optimize "/out:$out\RingPadTray.exe" $references "$PSScriptRoot\RingPadTray.cs"
if ($LASTEXITCODE) { exit 1 }

"Done: $out\RingPadTray.exe"
