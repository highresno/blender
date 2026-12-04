# fork: launcher and update swap helper for Magnus's Blender (see FORK.md).
#
# setup.ps1 copies this file into the update home (%LOCALAPPDATA%\BlenderBrew), and the update
# button refreshes it after every successful build. It runs from there, never from the checkout.
#
#   hr.ps1 launch [files...]      Starts the installed build (app\current) with the channel's
#                                 settings folder. The "Blender Brew <version>" shortcut runs this.
#   hr.ps1 swap -WaitPid <pid>    Started by Blender after it staged a new build (app\staged).
#              [-Open <file>]     Waits for Blender to close, swaps the builds (one previous build
#                                 is kept), starts the new one and waits for its health marker.
#                                 Without one in time it puts the previous build back, flags the
#                                 commit and starts the previous build again.
# Works in Windows PowerShell 5.1.

param(
  [Parameter(Position = 0)][string]$Mode = 'launch',
  [int]$WaitPid = 0,
  [string]$Open = '',
  [Parameter(ValueFromRemainingArguments = $true)][string[]]$Rest
)

$ErrorActionPreference = 'Stop'
$HrHome = $PSScriptRoot
$Apps = Join-Path $HrHome 'app'
$Current = Join-Path $Apps 'current'
$Previous = Join-Path $Apps 'previous'
$Staged = Join-Path $Apps 'staged'
$StatePath = Join-Path $HrHome 'state.json'
$Logs = Join-Path $HrHome 'logs'
$HealthSeconds = 45

New-Item -ItemType Directory -Force -Path $Logs | Out-Null

function Write-Log([string]$Line) {
  $stamp = Get-Date -Format 'yyyy-MM-dd HH:mm:ss'
  Add-Content -Path (Join-Path $Logs 'hr.log') -Value "[$stamp] $Line" -Encoding UTF8
}

function Read-State {
  if (-not (Test-Path $StatePath)) { throw 'state.json is missing; run the setup again' }
  return (Get-Content $StatePath -Raw -Encoding UTF8 | ConvertFrom-Json)
}

function Write-State($State) {
  $json = $State | ConvertTo-Json -Depth 10
  $tmp = "$StatePath.tmp"
  [System.IO.File]::WriteAllText($tmp, $json, (New-Object System.Text.UTF8Encoding $false))
  Move-Item -LiteralPath $tmp -Destination $StatePath -Force
}

function Set-Field($Object, [string]$Name, $Value) {
  if ($Object.PSObject.Properties[$Name]) { $Object.$Name = $Value }
  else { $Object | Add-Member -NotePropertyName $Name -NotePropertyValue $Value }
}

# Windows keeps an exited program's files locked for a moment: retry for about ten seconds.
function Invoke-Retry([scriptblock]$Op) {
  for ($i = 0; $i -lt 40; $i++) {
    try { & $Op; return } catch { $last = $_; Start-Sleep -Milliseconds 250 }
  }
  throw $last
}

function Remove-Dir([string]$Path) {
  if (Test-Path -LiteralPath $Path) { Invoke-Retry { Remove-Item -LiteralPath $Path -Recurse -Force } }
}

function Move-Dir([string]$From, [string]$To) {
  Invoke-Retry { [System.IO.Directory]::Move($From, $To) }
}

function Get-BlenderVersion {
  $dir = Get-ChildItem -LiteralPath $Current -Directory -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -match '^\d+\.\d+$' } | Select-Object -First 1
  if ($dir) { return $dir.Name } else { return '' }
}

# "Blender Brew 5.3": the name follows the Blender release the build is based on.
function App-Name {
  $version = Get-BlenderVersion
  if ($version) { return "Blender Brew $version" } else { return 'Blender Brew' }
}

# Renames the Start menu and desktop shortcuts when the Blender release changed (5.3 -> 5.4).
function Sync-Shortcuts {
  $want = (App-Name) + '.lnk'
  foreach ($dir in @([Environment]::GetFolderPath('Programs'), [Environment]::GetFolderPath('Desktop'))) {
    Get-ChildItem -LiteralPath $dir -Filter 'Blender Brew*.lnk' -ErrorAction SilentlyContinue |
      Where-Object { $_.Name -ne $want } | ForEach-Object {
        $target = Join-Path $dir $want
        if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $_.FullName -Force }
        else { Rename-Item -LiteralPath $_.FullName -NewName $want }
      }
  }
}

function Short([string]$Commit) { if ($Commit.Length -ge 7) { $Commit.Substring(0, 7) } else { $Commit } }

# Starts app\current for a channel. Returns the process (cmd.exe, which lives as long as Blender
# and writes its output to logs\launch-<hash>.log).
function Start-Blender([string]$Channel, [string]$Commit, [string[]]$Files) {
  $exe = Join-Path $Current 'blender.exe'
  if (-not (Test-Path $exe)) { throw "Blender is not built yet ($exe). Run the setup again." }

  $psi = New-Object System.Diagnostics.ProcessStartInfo
  $psi.FileName = Join-Path $env:SystemRoot 'System32\cmd.exe'
  $quoted = @('"' + $exe + '"')
  foreach ($f in $Files) { if ($f) { $quoted += '"' + $f + '"' } }
  $log = Join-Path $Logs ("launch-{0}.log" -f (Short $Commit))
  $psi.Arguments = '/d /s /c "' + ($quoted -join ' ') + ' > "' + $log + '" 2>&1"'
  $psi.UseShellExecute = $false
  $psi.CreateNoWindow = $true
  $psi.WorkingDirectory = $Current
  $psi.EnvironmentVariables['BLENDER_HR_HOME'] = $HrHome
  # The build tools setup.ps1 downloaded (CMake, Ninja, sccache), for the update button's builds.
  foreach ($bin in @(Get-ChildItem -Path (Join-Path $HrHome 'tools') -Recurse -Filter '*.exe' -ErrorAction SilentlyContinue |
      ForEach-Object { $_.DirectoryName } | Sort-Object -Unique)) {
    if (($psi.EnvironmentVariables['PATH'] -split ';') -notcontains $bin) {
      $psi.EnvironmentVariables['PATH'] = $psi.EnvironmentVariables['PATH'] + ';' + $bin
    }
  }
  $psi.EnvironmentVariables['BLENDER_HR_COMMIT'] = $Commit
  $psi.EnvironmentVariables['BLENDER_HR_CHANNEL'] = $Channel
  $psi.EnvironmentVariables['BLENDER_HR_APP_NAME'] = App-Name

  # Each channel has its own settings folder, so the official Blender on this PC is never
  # touched: Stable starts as a copy of the official Blender's settings (read only, once),
  # Experimental as a copy of Stable's, both at their first start.
  $name = if ($Channel -eq 'experimental') { 'experimental' } else { 'stable' }
  $data = Join-Path $HrHome "data\$name"
  if (-not (Test-Path $data)) {
    $version = Get-BlenderVersion
    $source = Join-Path $env:APPDATA "Blender Foundation\Blender\$version"
    if ($name -eq 'experimental') { $source = Join-Path $HrHome 'data\stable' }
    New-Item -ItemType Directory -Force -Path $data | Out-Null
    if ($version -and (Test-Path $source)) {
      robocopy $source $data /E /NFL /NDL /NJH /NJS /NP /R:1 /W:1 /XD cache | Out-Null
      Write-Log "copied settings from $source to $data"
    }
  }
  $psi.EnvironmentVariables['BLENDER_USER_RESOURCES'] = $data
  return [System.Diagnostics.Process]::Start($psi)
}

function Stop-Tree($Process) {
  if ($Process -and -not $Process.HasExited) {
    & taskkill.exe /T /F /PID $Process.Id 2>&1 | Out-Null
    $Process.WaitForExit(10000) | Out-Null
  }
}

function Invoke-Launch {
  $state = Read-State
  $channel = if ($state.installed.channel) { $state.installed.channel } else { 'stable' }
  Start-Blender $channel ([string]$state.installed.commit) $Rest | Out-Null
}

function Invoke-Swap {
  $stagePath = Join-Path $Staged 'stage.json'
  if (-not (Test-Path $stagePath)) { throw 'nothing is staged' }
  $stage = Get-Content $stagePath -Raw -Encoding UTF8 | ConvertFrom-Json
  $commit = [string]$stage.commit
  $channel = [string]$stage.channel
  $message = [string]$stage.message
  Write-Log "swap to $channel $commit`: waiting for Blender to close"

  if ($WaitPid -gt 0) {
    $p = Get-Process -Id $WaitPid -ErrorAction SilentlyContinue
    if ($p) {
      if (-not $p.WaitForExit(15 * 60 * 1000)) {
        Write-Log 'Blender did not close; the staged build waits for the next update'
        return
      }
    }
  }
  Start-Sleep -Milliseconds 500

  # Swap: one previous build is kept for the rollback.
  Remove-Dir $Previous
  Move-Dir $Current $Previous
  try { Move-Dir $Staged $Current }
  catch { Move-Dir $Previous $Current; throw "could not install the new build: $_" }
  Remove-Item -LiteralPath (Join-Path $Current 'stage.json') -Force -ErrorAction SilentlyContinue

  $state = Read-State
  $before = $state.installed
  Set-Field $state 'previous' $before
  Set-Field $state 'installed' ([pscustomobject]@{ channel = $channel; commit = $commit })
  Write-State $state

  $health = Join-Path $HrHome "health\$commit"
  Remove-Item -LiteralPath $health -Force -ErrorAction SilentlyContinue
  $files = @(); if ($Open) { $files = @($Open) }
  $child = Start-Blender $channel $commit $files
  $deadline = (Get-Date).AddSeconds($HealthSeconds)
  $healthy = $false
  while ((Get-Date) -lt $deadline) {
    if (Test-Path -LiteralPath $health) { $healthy = $true; break }
    if ($child.HasExited) { break }
    Start-Sleep -Milliseconds 250
  }
  if ($healthy) {
    Set-Field $state 'event' ([pscustomobject]@{ kind = 'updated'; commit = $commit; message = $message })
    Write-State $state
    Write-Log "updated to $commit"
    try { Sync-Shortcuts } catch { Write-Log "could not rename the shortcuts: $_" }
    return
  }

  # Crashed on launch: back to the previous build.
  Write-Log "$commit crashed on launch; rolling back"
  Stop-Tree $child
  $failed = Join-Path $Apps 'failed'
  Remove-Dir $failed
  Move-Dir $Current $failed
  Move-Dir $Previous $Current
  $flagged = @()
  if ($state.flagged) { $flagged = @($state.flagged) }
  if ($flagged -notcontains $commit) { $flagged += $commit }
  Set-Field $state 'installed' $before
  Set-Field $state 'previous' $null
  Set-Field $state 'flagged' $flagged
  Set-Field $state 'event' ([pscustomobject]@{ kind = 'crashed'; commit = $commit; back_to = [string]$before.commit })
  Write-State $state
  Start-Blender ([string]$before.channel) ([string]$before.commit) $files | Out-Null
  # The crashed build becomes the base of the next staging copy (only changed files are copied).
  try { Move-Dir $failed $Staged } catch { Remove-Dir $failed }
}

try {
  if ($Mode -eq 'swap') { Invoke-Swap } else { Invoke-Launch }
} catch {
  Write-Log "error: $_"
  if ($Mode -ne 'swap') {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("$_", 'Blender Brew') | Out-Null
  }
  exit 1
}
