# build.ps1 - Windows: build one Canary (one bug) as a VST3.
#   powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -Bug 7
#   powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -Bug 7 -Juce C:\src\JUCE   # local JUCE, no download
# Output: build-NN\Canary_artefacts\Release\VST3\Canary NN.vst3. Copy it to your VST3 folder by hand.
param(
    [Parameter(Mandatory = $true)][ValidateRange(0, 14)][int]$Bug,
    [string]$Juce = ""
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$nn = "{0:D2}" -f $Bug

$cmake = (Get-Command cmake -ErrorAction SilentlyContinue).Source
if (-not $cmake) {
    $vsCmake = Get-ChildItem "C:\Program Files*\Microsoft Visual Studio\*\*\Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($vsCmake) { $cmake = $vsCmake.FullName } else { throw "CMake not found. Install it (winget install Kitware.CMake) or Visual Studio (2022 or newer) with the C++ workload." }
}
function Run($exe, [string[]]$a) {
    & $exe @a
    if ($LASTEXITCODE -ne 0) { throw "FAILED ($LASTEXITCODE): $exe $($a -join ' ')" }
}

$dir = "build-$nn"
if (-not (Test-Path "$dir\CMakeCache.txt")) {
    $vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
    if (-not (Test-Path $vswhere)) { throw "vswhere.exe not found. Install Visual Studio (2022 or newer) with the 'Desktop development with C++' workload." }
    $vsVer = & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationVersion
    if (-not $vsVer) { throw "No Visual Studio with C++ tools found." }
    $m = (& $cmake --help) | Select-String -Pattern "Visual Studio $($vsVer.Split('.')[0]) \d{4}" | Select-Object -First 1
    if (-not $m) { throw "This CMake does not know your Visual Studio. Update CMake." }
    $cfg = @("-S", ".", "-B", $dir, "-G", $m.Matches[0].Value, "-A", "x64", "-DCANARY_BUG=$Bug")
    if ($Juce) { $cfg += "-DFETCHCONTENT_SOURCE_DIR_JUCE=$Juce" }
    Run $cmake $cfg
}
Run $cmake @("--build", $dir, "--config", "Release", "--target", "Canary_VST3", "--parallel")
$out = Join-Path $root "$dir\Canary_artefacts\Release\VST3\Canary $nn.vst3"
if (-not (Test-Path $out)) { throw "build finished but $out is missing" }
Write-Host "BUILT $out"
