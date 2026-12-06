<#
.SYNOPSIS
  Checks the installed Fallout 4 co-op mods (see AGENTS.md) against the newest files on Nexus Mods.

.DESCRIPTION
  Read-only for the game: downloads and changes nothing there. It asks Nexus Mods' public API (no login, no API
  key) for each mod's current main file, reads the installed version from the files in the game folder, and
  prints what is out of date. It also checks the game itself: version, pending Steam update, matching F4SE and
  Address Library files, and the launcher swap.

  The first run asks a few questions (the game folder, found through Steam, and the versions of two mods whose
  files carry no exact version) and saves the answers in settings.json at the repo root. That file describes
  this PC and is never committed. When the scripts are updated with new settings, the next run asks only those.

  Exit code: 0 = everything up to date, 1 = updates available or a problem found, 2 = the check itself failed
  (offline, or settings missing in a -NonInteractive run).

.PARAMETER Setup
  Ask every settings question again (current values are the defaults), then check.

.PARAMETER NonInteractive
  Never ask anything (for scheduled runs). Fails with exit code 2 if settings are missing or need confirming.

.PARAMETER GameDir
  Check this Fallout 4 folder for this run instead of the saved one (not saved).

.PARAMETER SettingsPath
  Use another settings file (default: settings.json in the repo root).

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\scripts\check-mod-updates.ps1
#>
[CmdletBinding()]
param(
    [switch]$Setup,
    [switch]$NonInteractive,
    [string]$GameDir,
    [string]$SettingsPath
)

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'Common.ps1')
if (-not $SettingsPath) { $SettingsPath = $DefaultSettingsPath }
if ($Setup -and $NonInteractive) { Write-Host '-Setup asks questions; it can''t be combined with -NonInteractive.' -ForegroundColor Red; exit 2 }

$NexusApi  = 'https://api.nexusmods.com/v2/graphql'
$UserAgent = "F4Multiplayer-Setup/$F4MSetupVersion"

# --- the mod list (same as AGENTS.md) ------------------------------------------------------------------
# File: regex matched against the names of the mod's MAIN files on Nexus; the newest match counts.
# Installed: returns the installed version, or $null if the mod isn't installed. Runs after $Game is known.

$Mods = @(
    @{ Name = 'Fallout 4 Script Extender (F4SE)'; Nexus = 42147; File = '^Fallout 4 Script Extender'
       Installed = {
           # F4SE stores 0.7.9 as file version 0,0,7,9
           $p = Join-Path $Game 'f4se_loader.exe'
           if (-not (Test-Path -LiteralPath $p)) { return $null }
           $v = (Get-Item -LiteralPath $p).VersionInfo
           '{0}.{1}.{2}' -f $v.FileMinorPart, $v.FileBuildPart, $v.FilePrivatePart } }
    @{ Name = 'Address Library'; Nexus = 47327; File = 'All In One'
       Installed = {
           # Its version is the game version it has a file for; report the game's one if present.
           $bins = @(Get-ChildItem -LiteralPath $Plugins -Filter 'version-*.bin' -ErrorAction SilentlyContinue |
                     ForEach-Object { ($_.BaseName -replace '^version-', '' -replace '-', '.') -replace '\.0$', '' })
           if ($bins.Count -eq 0) { return $null }
           if ($bins -contains $GameVersion) { return $GameVersion }
           $best = $bins[0]; foreach ($b in $bins) { if ((Compare-Version $b $best) -gt 0) { $best = $b } }; $best } }
    @{ Name = 'F4Multiplayer'; Nexus = 109812; File = '^F4Multiplayer'
       Installed = { Get-DllVersion (Join-Path $Plugins 'F4Multiplayer.dll') } }
    @{ Name = 'Unofficial Fallout 4 Patch'; Nexus = 4598; File = '^Unofficial Fallout 4 Patch$'
       Installed = {
           $inFile = Get-Ufo4pPluginVersion $Game
           if (-not $inFile) { return $null }
           $rec = $Settings.installed['Unofficial Fallout 4 Patch']
           if ($rec -and ($inFile -eq 'unknown' -or (Compare-Version (Get-VersionBase $rec) $inFile) -eq 0)) { return $rec }
           'unknown' } }
    @{ Name = 'Addictol'; Nexus = 84214; File = '^Addictol \d'
       Installed = { Get-DllVersion (Join-Path $Plugins 'Addictol.dll') } }
    @{ Name = 'Addictol Crash Logger'; Nexus = 84214; File = '^Addictol Crash Logger'
       Installed = { Get-DllVersion (Join-Path $Plugins 'AddictolCrashLogger.dll') } }
    @{ Name = 'High FPS Physics Fix'; Nexus = 44798; File = '^High FPS Physics Fix'
       Installed = { Get-DllVersion (Join-Path $Plugins 'HighFPSPhysicsFix.dll') } }
    @{ Name = 'Mod Configuration Menu'; Nexus = 21497; File = '^Mod Configuration Menu'
       Installed = {
           if (-not (Test-Path -LiteralPath (Join-Path $Plugins 'mcm.dll'))) { return $null }
           $rec = $Settings.installed['Mod Configuration Menu']
           if ($rec) { $rec } else { 'unknown' } } }
)

# --- ask Nexus (one request for all mods) --------------------------------------------------------------

$ids = $Mods | ForEach-Object { $_.Nexus } | Sort-Object -Unique
$fields = 'name version category date fileId'
$query = '{ ' + (($ids | ForEach-Object { "m$($_): modFiles(modId: $_, gameId: $NexusGameId) { $fields }" }) -join ' ') + ' }'
try {
    $resp = Invoke-RestMethod -Uri $NexusApi -Method Post -ContentType 'application/json' -UserAgent $UserAgent `
                -Body (@{ query = $query } | ConvertTo-Json -Compress) -TimeoutSec 30
} catch {
    Write-Host "Couldn't reach Nexus Mods: $($_.Exception.Message)" -ForegroundColor Red
    exit 2
}
if ($resp.errors) {
    Write-Host "Nexus Mods returned an error: $(($resp.errors | ForEach-Object { $_.message }) -join '; ')" -ForegroundColor Red
    exit 2
}

$NexusFiles = @{}
foreach ($m in $Mods) {
    $files = @($resp.data."m$($m.Nexus)" | Where-Object { $_.category -eq 'MAIN' -and $_.name -match $m.File } |
               Sort-Object date -Descending)
    if ($files.Count) { $NexusFiles[$m.Name] = $files[0] }
}
$latestVersions = @{}
foreach ($k in $NexusFiles.Keys) { $latestVersions[$k] = $NexusFiles[$k].version }

# --- settings (asks on the first run, or when the scripts have new settings) ----------------------------

try {
    $init = Initialize-Settings -Path $SettingsPath -Setup:$Setup -NonInteractive:$NonInteractive -NexusLatest $latestVersions
} catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 2
}
$Settings = $init.Settings
if ($NonInteractive -and @($init.Missing | Where-Object { $_ -match '^(settings need confirming|gameDir)' }).Count) {
    Write-Host 'Settings are missing or need confirming:' -ForegroundColor Red
    foreach ($m in $init.Missing) { Write-Host "  $m" -ForegroundColor Red }
    exit 2
}

$Game = if ($GameDir) { $GameDir } else { $Settings.gameDir }
if (-not (Test-GameDir $Game)) {
    Write-Host ''
    Write-Host 'No Fallout 4 folder to check.' -ForegroundColor Red
    foreach ($m in $init.Missing) { Write-Host "  missing: $m" -ForegroundColor Red }
    if ($NonInteractive) { Write-Host '  Run the script once without -NonInteractive to set it up.' }
    exit 2
}
if ($GameDir -and $GameDir -ne $Settings.gameDir) { Write-Host "Checking $GameDir for this run (the saved folder is $($Settings.gameDir))." }

$Data        = Join-Path $Game 'Data'
$Plugins     = Join-Path $Data 'F4SE\Plugins'
$GameVersion = (Get-DllVersion (Join-Path $Game 'Fallout4.exe')) -replace '\.0$', ''   # e.g. 1.11.240
$GameTag     = $GameVersion -replace '\.', '_'                                         # e.g. 1_11_240

# --- compare -------------------------------------------------------------------------------------------

$problems = 0
$rows = foreach ($m in $Mods) {
    $latest = $NexusFiles[$m.Name]
    $inst = & $m.Installed
    $instShown = if ($inst) { $inst -replace '^(\d+\.\d+\.\d+)\.0$', '$1' } else { '-' }   # 0.29.0.0 -> 0.29.0

    if (-not $latest)            { $status = 'NOT FOUND ON NEXUS'; $problems++ }
    elseif (-not $inst)          { $status = 'NOT INSTALLED'; $problems++ }
    elseif ($inst -eq 'unknown') { $status = 'installed version unknown (run with -Setup)'; $problems++ }
    else {
        switch (Compare-Version $inst $latest.version) {
            -1 { $status = 'UPDATE AVAILABLE'; $problems++ }
            0  { $status = 'up to date' }
            1  { $status = 'newer than Nexus' }
        }
    }
    [pscustomobject]@{
        Mod       = $m.Name
        Installed = $instShown
        Latest    = if ($latest) { $latest.version } else { '-' }
        Released  = if ($latest) { [DateTimeOffset]::FromUnixTimeSeconds([int64]$latest.date).ToLocalTime().ToString('yyyy-MM-dd') } else { '-' }
        Status    = $status
        Link      = "https://www.nexusmods.com/fallout4/mods/$($m.Nexus)?tab=files"
    }
}

Write-Host ''
Write-Host "Fallout 4 mods: installed vs. newest on Nexus Mods ($(Get-Date -Format 'yyyy-MM-dd HH:mm'), F4Multiplayer-Setup $F4MSetupVersion)"
Write-Host ''
foreach ($r in $rows) {
    $color = switch -Wildcard ($r.Status) { 'up to date' { 'Green' } 'UPDATE*' { 'Yellow' } 'newer*' { 'Cyan' } default { 'Red' } }
    Write-Host ('  {0,-34} {1,-11} {2,-11} {3,-11} ' -f $r.Mod, $r.Installed, $r.Latest, $r.Released) -NoNewline
    Write-Host $r.Status -ForegroundColor $color
}
Write-Host ('  {0,-34} {1,-11} {2,-11} {3,-11} {4}' -f '', 'installed', 'latest', 'released', '')

$updates = @($rows | Where-Object { $_.Status -ne 'up to date' -and $_.Status -ne 'newer than Nexus' })
if ($updates.Count) {
    Write-Host ''
    foreach ($u in $updates) { Write-Host "  $($u.Mod): $($u.Link)" }
    if ($updates.Mod -contains 'F4Multiplayer') {
        Write-Host '  F4Multiplayer release notes: https://github.com/Jolley71717/F4Multiplayer/releases'
        Write-Host '  Everyone in a co-op session needs the same F4Multiplayer version.' -ForegroundColor Yellow
    }
    if (@($updates | Where-Object { $_.Mod -in 'Unofficial Fallout 4 Patch', 'Mod Configuration Menu' -and $_.Status -eq 'UPDATE AVAILABLE' }).Count) {
        Write-Host '  After installing a new UFO4P or MCM, run this script with -Setup to record its version.'
    }
}
foreach ($m in $init.Missing) { Write-Host "  ! settings: $m" -ForegroundColor Yellow; $problems++ }

# --- game checks ---------------------------------------------------------------------------------------

Write-Host ''
Write-Host "Game: Fallout4.exe $GameVersion ($Game)"
$warn = @()

$manifest = Join-Path (Split-Path (Split-Path $Game)) "appmanifest_$Fo4AppId.acf"
if (Test-Path -LiteralPath $manifest) {
    $acf = Get-Content -LiteralPath $manifest -Raw
    $build  = if ($acf -match '"buildid"\s+"(\d+)"') { $Matches[1] } else { $null }
    $target = if ($acf -match '"TargetBuildID"\s+"(\d+)"') { $Matches[1] } else { $null }
    $flags  = if ($acf -match '"StateFlags"\s+"(\d+)"') { $Matches[1] } else { $null }
    if ($flags -ne '4' -or ($target -and $target -ne '0' -and $build -ne $target)) {
        $warn += "Steam has a game update pending or unfinished (StateFlags $flags, build $build, target $target). F4SE plugins may stop working after it."
    }
} else {
    $warn += "Steam manifest not found at $manifest (game update state not checked)."
}

if (-not (Test-Path -LiteralPath (Join-Path $Game "f4se_$GameTag.dll"))) {
    $warn += "No f4se_$GameTag.dll for this game version: F4SE won't start. Get the F4SE build for $GameVersion."
}
if (-not (Test-Path -LiteralPath (Join-Path $Plugins "version-$($GameTag -replace '_','-')-0.bin"))) {
    $warn += "No Address Library file for $GameVersion (version-$($GameTag -replace '_','-')-0.bin): F4SE plugins won't load."
}

$launcher = Join-Path $Game 'Fallout4Launcher.exe'
$loader   = Join-Path $Game 'f4se_loader.exe'
$swapped  = $false
if ((Test-Path -LiteralPath (Join-Path $Game 'Fallout4Launcher.original.exe')) -and (Test-Path -LiteralPath $launcher) -and (Test-Path -LiteralPath $loader)) {
    if ((Get-FileHash -LiteralPath $launcher).Hash -ne (Get-FileHash -LiteralPath $loader).Hash) {
        $warn += 'Fallout4Launcher.exe is no longer the F4SE loader copy (a Steam update or verify put the original back?). Redo the launcher swap (AGENTS.md).'
    } else { $swapped = $true }
}

if ($warn.Count) {
    foreach ($w in $warn) { Write-Host "  ! $w" -ForegroundColor Yellow }
    $problems += $warn.Count
} else {
    $msg = '  Steam: no pending update. F4SE and Address Library match this version.'
    if ($swapped) { $msg += ' Launcher swap in place.' }
    Write-Host $msg -ForegroundColor Green
}
Write-Host ''

if ($problems) { exit 1 } else { exit 0 }
