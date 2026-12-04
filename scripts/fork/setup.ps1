# One-time setup of Magnus's Blender with its update button (fork tooling, see FORK.md).
#
#   irm https://raw.githubusercontent.com/highresno/blender/experimental/scripts/fork/setup.ps1 | iex
#
# Puts everything in %LOCALAPPDATA%\BlenderBrew (C:\BlenderBrew if that path has a space, which
# Blender's build does not allow): a checkout of the repository, the build folder (ninja +
# sccache, so later builds only compile what changed), the installed build and the launcher.
# Installs missing build tools (CMake, Ninja and sccache as portable zips in the app folder; Visual
# Studio 2022 Build Tools with C++ from Microsoft's installer). The first build takes 30-90
# minutes; then it adds "Blender Brew <version>" to the Start menu and the desktop. Safe to run again: it rebuilds incrementally and refreshes the
# launcher, and keeps your channel and settings. Works in Windows PowerShell 5.1.

$ErrorActionPreference = 'Stop'
$SetupVersion = '2026-12-04.4'
Write-Host "Blender Brew setup $SetupVersion" -ForegroundColor DarkGray
$Repo = 'https://github.com/highresno/blender'

$HrHome = Join-Path $env:LOCALAPPDATA 'BlenderBrew'
if ($HrHome -match ' ') { $HrHome = 'C:\BlenderBrew' }
# Earlier names of this app's folder: move it over once (the build cache is kept).
foreach ($old in @((Join-Path $env:LOCALAPPDATA 'BlenderM'), 'C:\BlenderM')) {
  if ((Test-Path $old) -and -not (Test-Path $HrHome)) { Move-Item -LiteralPath $old -Destination $HrHome }
}
$Src = Join-Path $HrHome 'src'
$Build = Join-Path $HrHome 'build'
$StatePath = Join-Path $HrHome 'state.json'
New-Item -ItemType Directory -Force -Path $HrHome | Out-Null

function Step([string]$Text) { Write-Host "==> $Text" -ForegroundColor Cyan }

function Refresh-Path {
  $env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' +
    [Environment]::GetEnvironmentVariable('Path', 'User')
}

function Have([string]$Tool) { [bool](Get-Command $Tool -ErrorAction SilentlyContinue) }

# The make.bat argument for the Visual Studio with C++ tools on this PC: "2022", or "2022b" for
# the Build Tools (make.bat only finds those when told). $null when there is none.
# Printed when a make.bat step fails, so the error says what this PC has.
function Show-Diagnostics {
  Write-Host '---- diagnostics (send this to the AI) ----' -ForegroundColor Yellow
  Write-Host "setup $SetupVersion, VS argument: '$vs'"
  $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
  if (Test-Path $vswhere) {
    & $vswhere -all -prerelease -products * -format text |
      Select-String -Pattern '^(instanceId|installationPath|installationVersion|productId|isComplete|catalog_productLineVersion):'
    Write-Host '-- with C++ tools (VC.Tools.x86.x64):'
    & $vswhere -all -prerelease -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
  } else { Write-Host "vswhere not found: $vswhere" }
  foreach ($t in @('git', 'cmake', 'ninja', 'sccache')) {
    $c = Get-Command $t -ErrorAction SilentlyContinue
    Write-Host ("{0}: {1}" -f $t, $(if ($c) { $c.Source } else { 'missing' }))
  }
  Write-Host '-------------------------------------------' -ForegroundColor Yellow
}

function Find-VS {
  $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
  if (-not (Test-Path $vswhere)) { return $null }
  $json = (& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -format json) -join "`n"
  $info = $json | ConvertFrom-Json | Select-Object -First 1
  if (-not $info) { return $null }
  $major = ([string]$info.installationVersion).Split('.')[0]
  $year = @{ '16' = '2019'; '17' = '2022'; '18' = '2026' }[$major]
  if (-not $year) { return $null }
  if ($info.productId -like '*BuildTools') { $year += 'b' }
  return $year
}

# ---- Build tools
# CMake, Ninja and sccache are downloaded as portable zips into the app folder (no admin, no
# winget). Visual Studio Build Tools come from Microsoft's installer. winget is only used, when it
# works, for Git and the GitHub CLI.
Step 'Checking build tools'
Refresh-Path
$Tools = Join-Path $HrHome 'tools'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Portable = @(
  @{ Tool = 'cmake'; Url = 'https://github.com/Kitware/CMake/releases/download/v3.31.6/cmake-3.31.6-windows-x86_64.zip'; Bin = 'cmake\cmake-3.31.6-windows-x86_64\bin'; Dir = 'cmake' },
  @{ Tool = 'ninja'; Url = 'https://github.com/ninja-build/ninja/releases/download/v1.12.1/ninja-win.zip'; Bin = 'ninja'; Dir = 'ninja' },
  @{ Tool = 'sccache'; Url = 'https://github.com/mozilla/sccache/releases/download/v0.10.0/sccache-v0.10.0-x86_64-pc-windows-msvc.zip'; Bin = 'sccache\sccache-v0.10.0-x86_64-pc-windows-msvc'; Dir = 'sccache' }
)
$ToolPaths = @()
foreach ($p in $Portable) {
  $bin = Join-Path $Tools $p.Bin
  $ToolPaths += $bin
  if (Have $p.Tool) { continue }
  if (-not (Test-Path (Join-Path $bin ($p.Tool + '.exe')))) {
    Step "Downloading $($p.Tool)"
    $zip = Join-Path $env:TEMP ($p.Tool + '-blenderbrew.zip')
    Invoke-WebRequest -Uri $p.Url -OutFile $zip -UseBasicParsing
    $dest = Join-Path $Tools $p.Dir
    if (Test-Path $dest) { Remove-Item -LiteralPath $dest -Recurse -Force }
    Expand-Archive -LiteralPath $zip -DestinationPath $dest -Force
    Remove-Item -LiteralPath $zip -Force
  }
}
# On PATH for this window and, for the update button, for programs started later.
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$parts = @(); if ($userPath) { $parts = $userPath -split ';' | Where-Object { $_ } }
$changed = $false
foreach ($bin in $ToolPaths) {
  if ((Test-Path $bin) -and ($parts -notcontains $bin)) { $parts += $bin; $changed = $true }
}
if ($changed) { [Environment]::SetEnvironmentVariable('Path', ($parts -join ';'), 'User') }
Refresh-Path

function Get-Winget {
  if (Have 'winget') { return $true }
  try {
    Add-AppxPackage -RegisterByFamilyName -MainPackage Microsoft.DesktopAppInstaller_8wekyb3d8bbwe -ErrorAction Stop
    Refresh-Path
    $env:Path += ';' + (Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps')
  } catch { }
  return (Have 'winget')
}

$vs = Find-VS
if (-not $vs) {
  Step 'Installing Visual Studio 2022 Build Tools with C++ (about 3 GB, a Microsoft window may ask for permission)'
  $installer = Join-Path $env:TEMP 'vs_BuildTools.exe'
  Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vs_BuildTools.exe' -OutFile $installer -UseBasicParsing
  $proc = Start-Process -FilePath $installer -Wait -PassThru -ArgumentList @(
    '--wait', '--passive', '--norestart', '--add', 'Microsoft.VisualStudio.Workload.VCTools', '--includeRecommended')
  if ($proc.ExitCode -notin @(0, 3010)) { throw "Visual Studio Build Tools did not install (code $($proc.ExitCode))" }
  $vs = Find-VS
}

foreach ($pair in @(@('git', 'Git.Git'), @('gh', 'GitHub.cli'))) {
  if (-not (Have $pair[0])) {
    if (Get-Winget) {
      Step "Installing $($pair[1])"
      winget install --id $pair[1] -e --source winget --accept-source-agreements --accept-package-agreements
      Refresh-Path
    } elseif ($pair[0] -eq 'git') {
      throw 'Git is missing. Install it from https://git-scm.com/download/win and run the setup again.'
    }
  }
}
foreach ($tool in @('git', 'cmake', 'ninja', 'sccache')) {
  if (-not (Have $tool)) { throw "$tool is still missing. Open a new PowerShell window and run the setup again." }
}
if (-not $vs) { throw 'Visual Studio C++ build tools are still missing. Restart the PC and run the setup again.' }
git lfs install --skip-repo | Out-Null
$ghOk = $false
if (Have 'gh') { cmd /c "gh auth status >nul 2>&1"; $ghOk = ($LASTEXITCODE -eq 0) }
if (-not $ghOk) {
  Write-Host 'GitHub CLI is not logged in: build errors cannot be reported. Run: gh auth login' -ForegroundColor Yellow
}

# ---- The channel to build: the installed one when set up before, else Experimental.
$Channel = 'experimental'
if (Test-Path $StatePath) {
  $old = Get-Content $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
  if ($old.installed.channel) { $Channel = $old.installed.channel }
}
$Branch = if ($Channel -eq 'stable') { 'main' } else { 'experimental' }

Step "Getting the code ($Branch)"
$env:GIT_LFS_SKIP_SMUDGE = '1'  # LFS files come in one go with "make update" below
try {
  if (-not (Test-Path (Join-Path $Src '.git'))) {
    git clone --quiet --no-checkout $Repo $Src
    if ($LASTEXITCODE -ne 0) { throw 'git clone failed' }
  }
  git -C $Src fetch --quiet origin "+refs/heads/${Branch}:refs/remotes/origin/$Branch"
  if ($LASTEXITCODE -ne 0) { throw 'git fetch failed' }
  git -C $Src checkout --quiet --force "origin/$Branch"
  if ($LASTEXITCODE -ne 0) { throw 'git checkout failed' }
} finally { Remove-Item Env:GIT_LFS_SKIP_SMUDGE -ErrorAction SilentlyContinue }
$Sha = (git -C $Src rev-parse HEAD).Trim()

Step 'Getting Blender libraries and data files (several GB the first time)'
Push-Location $Src
try {
  # "y": Blender asks once whether to download the libraries.
  'y' | cmd /c make.bat update $vs
  if ($LASTEXITCODE -ne 0) { Show-Diagnostics; 'y' | cmd /c make.bat update $vs verbose; throw 'make update failed' }

  Step "Building $($Sha.Substring(0,7)) (the first build takes 30-90 minutes; later ones only build what changed)"
  cmd /c make.bat ninja sccache $vs builddir $Build
  if ($LASTEXITCODE -ne 0) { Show-Diagnostics; throw "the build failed (see the output above)" }
} finally { Pop-Location }

Step 'Installing'
$Bin = Join-Path $Build 'bin'
if (-not (Test-Path (Join-Path $Bin 'blender.exe'))) { $Bin = Join-Path $Build 'bin\Release' }
if (-not (Test-Path (Join-Path $Bin 'blender.exe'))) { throw "blender.exe was not found in $Build\bin" }
$Current = Join-Path $HrHome 'app\current'
robocopy $Bin $Current /MIR /NFL /NDL /NJH /NJS /NP /R:2 /W:1 | Out-Null
if ($LASTEXITCODE -ge 8) { throw 'could not copy the build' }
Copy-Item (Join-Path $Src 'scripts\fork\hr.ps1') (Join-Path $HrHome 'hr.ps1') -Force

if (Test-Path $StatePath) {
  $state = Get-Content $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json
  $state.installed = [pscustomobject]@{ channel = $Channel; commit = $Sha }
} else {
  $state = [pscustomobject]@{
    installed = [pscustomobject]@{ channel = $Channel; commit = $Sha }
    previous = $null
    selected = $Channel
    auto_update = $false
    flagged = @()
    event = $null
    history = @()
  }
}
$json = $state | ConvertTo-Json -Depth 10
[System.IO.File]::WriteAllText($StatePath, $json, (New-Object System.Text.UTF8Encoding $false))

Step 'Adding shortcuts'
$shell = New-Object -ComObject WScript.Shell
# "Blender Brew 5.3" (follows the Blender release), so it never replaces the official Blender's
# shortcuts. File associations are left alone: .blend files keep opening in the official Blender.
$version = (Get-ChildItem -LiteralPath $Current -Directory | Where-Object { $_.Name -match '^\d+\.\d+$' } |
  Select-Object -First 1).Name
$AppName = if ($version) { "Blender Brew $version" } else { 'Blender Brew' }
foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
  foreach ($old in @(Get-ChildItem -LiteralPath $dir -Filter '*.lnk' -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -eq 'BlenderM.lnk' -or ($_.Name -like 'Blender Brew*.lnk' -and $_.Name -ne "$AppName.lnk") })) {
    Remove-Item -LiteralPath $old.FullName -Force
  }
  $lnk = $shell.CreateShortcut((Join-Path $dir "$AppName.lnk"))
  $lnk.TargetPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
  $lnk.Arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$HrHome\hr.ps1`" launch"
  $lnk.WorkingDirectory = $HrHome
  $lnk.IconLocation = (Join-Path $Current 'blender.exe') + ',0'
  $lnk.WindowStyle = 7
  $lnk.Description = 'Magnus''s Blender, with its own update channels and settings'
  $lnk.Save()
}

Write-Host ''
Write-Host "Ferdig. Start '$AppName' fra startmenyen eller skrivebordet." -ForegroundColor Green
