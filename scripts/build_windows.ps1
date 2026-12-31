param(
    [switch]$OneFile
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = (Resolve-Path (Join-Path $ScriptDir "..")).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$BuildDir = Join-Path $Root "build"
$DistDir = Join-Path $Root "dist"
$EntryPoint = Join-Path $Root "wallpaper_exporter\pyinstaller_entry.py"
$RePKG = Join-Path $Root "tools\RePKG\RePKG.exe"

function Remove-WorkspacePath {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        return
    }

    $ResolvedRoot = (Resolve-Path -LiteralPath $Root).Path
    $ResolvedPath = (Resolve-Path -LiteralPath $Path).Path
    if (-not $ResolvedPath.StartsWith($ResolvedRoot, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove path outside workspace: $ResolvedPath"
    }

    Remove-Item -LiteralPath $ResolvedPath -Recurse -Force
}

if (-not (Test-Path -LiteralPath $Python)) {
    Write-Host "Creating virtual environment..."
    python -m venv (Join-Path $Root ".venv")
}

if (-not (Test-Path -LiteralPath $RePKG)) {
    throw "RePKG.exe not found: $RePKG"
}

Write-Host "Installing build dependencies..."
& $Python -m pip install -r (Join-Path $Root "requirements.txt") -r (Join-Path $Root "requirements-build.txt")
if ($LASTEXITCODE -ne 0) {
    throw "pip install failed"
}

Remove-WorkspacePath $BuildDir
Remove-WorkspacePath $DistDir

$ModeArgs = @("--onedir")
if ($OneFile) {
    $ModeArgs = @("--onefile")
}

$SpecFile = Join-Path $BuildDir "WallpaperExporter.spec"
$ExcludeModules = @(
    "pytest",
    "_pytest",
    "unittest",
    "pydoc",
    "doctest",
    "tkinter",
    "PIL.AvifImagePlugin",
    "PIL._avif"
)
$ExcludeArgs = @()
foreach ($Module in $ExcludeModules) {
    $ExcludeArgs += @("--exclude-module", $Module)
}

$MakeSpecArgs = @(
    "--windowed",
    "--name",
    "WallpaperExporter",
    "--specpath",
    $BuildDir
) + $ModeArgs + $ExcludeArgs + @(
    "--add-data",
    "$RePKG;tools\RePKG",
    $EntryPoint
)

Write-Host "Generating PyInstaller spec..."
& $Python -m PyInstaller.utils.cliutils.makespec @MakeSpecArgs
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller makespec failed"
}

$FilterSnippet = @'
_UNUSED_BINARY_NAMES = {
    "opengl32sw.dll",
    "qt6virtualkeyboard.dll",
    "qtvirtualkeyboardplugin.dll",
    "qt6quick.dll",
    "qt6qml.dll",
    "qt6qmlmodels.dll",
    "qt6qmlmeta.dll",
    "qt6qmlworkerscript.dll",
    "qt6opengl.dll",
    "qt6pdf.dll",
    "qpdf.dll",
    "qt6svg.dll",
    "qsvg.dll",
    "qsvgicon.dll",
    "qdirect2d.dll",
    "qminimal.dll",
    "qoffscreen.dll",
    "qtiff.dll",
    "qicns.dll",
    "qtga.dll",
    "qwbmp.dll",
}
_UNUSED_PREFIXES = (
    "pyside6/plugins/tls/",
    "pyside6/plugins/networkinformation/",
    "pyside6/plugins/platforminputcontexts/",
    "pyside6/plugins/iconengines/",
)


def _keep_bundle_entry(entry):
    norm = entry[0].replace("\\", "/").lower()
    name = norm.rsplit("/", 1)[-1]
    if name in _UNUSED_BINARY_NAMES or name.startswith("_avif"):
        return False
    if norm.startswith(_UNUSED_PREFIXES):
        return False
    if norm.startswith("pyside6/translations/") and name != "qtbase_zh_cn.qm":
        return False
    return True


a.binaries = [entry for entry in a.binaries if _keep_bundle_entry(entry)]
a.datas = [entry for entry in a.datas if _keep_bundle_entry(entry)]

pyz = PYZ(a.pure)
'@

$SpecText = Get-Content -LiteralPath $SpecFile -Raw -Encoding UTF8
if (-not $SpecText.Contains("pyz = PYZ(a.pure)")) {
    throw "Unexpected PyInstaller spec format: missing 'pyz = PYZ(a.pure)'"
}
$SpecText = $SpecText.Replace("pyz = PYZ(a.pure)", $FilterSnippet)
[System.IO.File]::WriteAllText($SpecFile, $SpecText, (New-Object System.Text.UTF8Encoding $false))

$PyInstallerArgs = @(
    "--noconfirm",
    "--clean",
    "--distpath",
    $DistDir,
    "--workpath",
    $BuildDir,
    $SpecFile
)

Write-Host "Running PyInstaller..."
# Restrict DLL discovery to this Python installation and Windows. Other
# tools on PATH may ship an incompatible ICU library with the same name.
$OriginalPath = $env:Path
$PythonBase = & $Python -c "import sys; print(sys.base_prefix)"
try {
    $env:Path = @((Split-Path -Parent $Python), $PythonBase, "$env:SystemRoot\System32", $env:SystemRoot) -join ";"
    & $Python -m PyInstaller @PyInstallerArgs
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller build failed"
    }
} finally {
    $env:Path = $OriginalPath
}

if ($OneFile) {
    $Exe = Join-Path $DistDir "WallpaperExporter.exe"
} else {
    $Exe = Join-Path $DistDir "WallpaperExporter\WallpaperExporter.exe"
}

Write-Host "Built: $Exe"
