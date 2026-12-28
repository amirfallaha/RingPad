# Builds the add-on (bin\RingPad.Addon.dll) and its starter (bin\RingPad.exe) against YOUR OWN copy of the
# 8BitDo app. The app itself is only read, never changed.
#
#   .\build.ps1 -App "C:\full\path\8BitDo Ultimate Software V2.exe" [-Python python]
param(
    [Parameter(Mandatory = $true)][string]$App,
    [string]$Python = 'python'
)

$csc = "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$out = Join-Path $PSScriptRoot 'bin'
$lib = Join-Path $PSScriptRoot 'app-files'

if (-not (Test-Path -LiteralPath $App)) { "The app was not found: $App"; exit 1 }
$App = (Resolve-Path -LiteralPath $App).Path

# The app is one file that holds the .NET files it was made with. The add-on is compiled against them.
if (-not (Test-Path -LiteralPath "$lib\System.Runtime.dll")) {
    'Unpacking the .NET files of the app (once)...'
    New-Item -ItemType Directory -Force $lib | Out-Null
    & $Python "$PSScriptRoot\unbundle.py" $App $lib | Out-Null
    if ($LASTEXITCODE) { exit 1 }
}

$wanted = '^(System\.|Presentation|WindowsBase|UIAutomation|netstandard|Microsoft\.Win32\.Primitives)'
$old = 'resources|VisualBasic|^System\.dll$|' +
    '^System\.(Core|Data|Drawing|Net|Web|Xml|Configuration|Transactions|Windows\.Forms|Design)\.dll$'
$list = Join-Path $lib 'references.rsp'
Get-ChildItem -LiteralPath $lib -Filter *.dll |
    Where-Object { $_.Name -match $wanted -and $_.Name -notmatch $old } |
    ForEach-Object { "/r:`"$($_.FullName)`"" } |
    Set-Content -Encoding utf8 -LiteralPath $list

New-Item -ItemType Directory -Force $out | Out-Null
$sources = (Get-ChildItem -LiteralPath "$PSScriptRoot\src" -Filter *.cs).FullName
& $csc /nologo /noconfig /nostdlib /nowarn:1701,1702,1685,0436 /target:library /optimize `
    "/out:$out\RingPad.Addon.dll" "@$list" $sources
if ($LASTEXITCODE) { exit 1 }

& $csc /nologo /target:winexe /optimize "/out:$out\RingPad.exe" /r:System.Windows.Forms.dll "$PSScriptRoot\Launcher.cs"
if ($LASTEXITCODE) { exit 1 }

# So the starter does not have to ask where the app is.
[IO.File]::WriteAllText("$out\app-path.txt", $App)

"Done. Open the app with $out\RingPad.exe"
