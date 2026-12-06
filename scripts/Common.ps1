# Shared code for the F4Multiplayer-Setup scripts: version numbers, finding the game, and the settings file.
# Dot-source it from a script in this folder:  . (Join-Path $PSScriptRoot 'Common.ps1')
#
# Versioning
#   $F4MSetupVersion       Version of the scripts (semantic versioning). Bump it with every change to the scripts.
#   $SettingsSchemaVersion Version of the settings file's layout. Bump it (by 1) whenever a setting is added,
#                          removed, renamed or changes meaning, and give the new setting's question a
#                          "since schema N" check in Initialize-Settings, so existing users are asked about it once.
#   settings.json records the schema it was written for (schemaVersion) and the scripts that wrote it (writtenBy).
#   Older schema -> the scripts ask only what's new, then save. Newer schema -> the scripts are out of date: stop.

$F4MSetupVersion       = '1.0.0'
$SettingsSchemaVersion = 1

$Fo4AppId    = '377160'
$NexusGameId = 1151   # Fallout 4 on Nexus Mods

$RepoRoot            = Split-Path -Parent $PSScriptRoot
$DefaultSettingsPath = Join-Path $RepoRoot 'settings.json'

# --- small helpers --------------------------------------------------------------------------------------

# Splits "0.29.3", "2.2.2a", "1.11.240.0" into comparable parts. Trailing ".0" parts don't count.
function ConvertTo-VersionParts([string]$Version) {
    $parts = @()
    foreach ($seg in ($Version.Trim() -replace '^[vV]', '' -split '[.\-]')) {
        if ($seg -match '^(\d+)(.*)$') { $parts += , @([int64]$Matches[1], $Matches[2].ToLower()) }
        elseif ($seg) { $parts += , @([int64]-1, $seg.ToLower()) }
    }
    while ($parts.Count -gt 1 -and $parts[-1][0] -eq 0 -and $parts[-1][1] -eq '') {
        $parts = $parts[0..($parts.Count - 2)]
    }
    return , $parts
}

# -1 if A is older than B, 0 if the same, 1 if newer.
function Compare-Version([string]$A, [string]$B) {
    $pa = ConvertTo-VersionParts $A
    $pb = ConvertTo-VersionParts $B
    $n = [Math]::Max($pa.Count, $pb.Count)
    for ($i = 0; $i -lt $n; $i++) {
        $x = if ($i -lt $pa.Count) { $pa[$i] } else { @([int64]0, '') }
        $y = if ($i -lt $pb.Count) { $pb[$i] } else { @([int64]0, '') }
        if ($x[0] -ne $y[0]) { return [Math]::Sign($x[0] - $y[0]) }
        $c = [string]::CompareOrdinal($x[1], $y[1])
        if ($c -ne 0) { return [Math]::Sign($c) }
    }
    return 0
}

# "2.2.2a" -> "2.2.2" (drops a hotfix letter suffix)
function Get-VersionBase([string]$Version) { return ($Version -replace '[A-Za-z]+$', '') }

function Get-DllVersion([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    $v = (Get-Item -LiteralPath $Path).VersionInfo
    if ($null -eq $v.FileVersion) { return $null }
    return '{0}.{1}.{2}.{3}' -f $v.FileMajorPart, $v.FileMinorPart, $v.FileBuildPart, $v.FilePrivatePart
}

# Reads a line of input. Uses stdin when it is redirected (so answers can be piped in), the console otherwise.
function Read-Answer([string]$Prompt, [string]$Default) {
    $shown = if ($Default) { "$Prompt [$Default]" } else { $Prompt }
    if ([Console]::IsInputRedirected) {
        Write-Host "${shown}: " -NoNewline
        $a = [Console]::In.ReadLine()
        if ($null -eq $a) { $a = '' }
        Write-Host $a
    } else {
        $a = Read-Host $shown
    }
    $a = $a.Trim().Trim('"')
    if ($a) { return $a } else { return $Default }
}

function Read-YesNo([string]$Prompt, [bool]$Default = $true) {
    $hint = if ($Default) { 'Y/n' } else { 'y/N' }
    while ($true) {
        $a = Read-Answer "$Prompt ($hint)" ''
        if (-not $a) { return $Default }
        if ($a -match '^(y|yes)$') { return $true }
        if ($a -match '^(n|no)$')  { return $false }
        Write-Host '  Please answer y or n.'
    }
}

# --- the game -------------------------------------------------------------------------------------------

function Test-GameDir([string]$Path) {
    return ($Path -and (Test-Path -LiteralPath (Join-Path $Path 'Fallout4.exe')))
}

# Finds the Fallout 4 folder from Steam's library list. Returns $null if Steam or the game isn't found.
function Find-SteamGameDir {
    $steam = $null
    foreach ($key in 'HKCU:\Software\Valve\Steam', 'HKLM:\SOFTWARE\WOW6432Node\Valve\Steam', 'HKLM:\SOFTWARE\Valve\Steam') {
        $p = Get-ItemProperty -Path $key -ErrorAction SilentlyContinue
        if ($p.SteamPath)   { $steam = $p.SteamPath; break }
        if ($p.InstallPath) { $steam = $p.InstallPath; break }
    }
    if (-not $steam) { return $null }
    $steam = $steam -replace '/', '\'
    $vdf = Join-Path $steam 'steamapps\libraryfolders.vdf'
    $libs = @()
    if (Test-Path -LiteralPath $vdf) {
        $text = Get-Content -LiteralPath $vdf -Raw
        $ms = [regex]::Matches($text, '"path"\s+"([^"]+)"')
        for ($i = 0; $i -lt $ms.Count; $i++) {
            $end = if ($i + 1 -lt $ms.Count) { $ms[$i + 1].Index } else { $text.Length }
            $block = $text.Substring($ms[$i].Index, $end - $ms[$i].Index)
            $lib = $ms[$i].Groups[1].Value -replace '\\\\', '\'
            # Libraries that list the game first, then the rest (the list can be stale).
            if ($block -match "`"$Fo4AppId`"") { $libs = @($lib) + $libs } else { $libs += $lib }
        }
    }
    if ($libs -notcontains $steam) { $libs += $steam }
    foreach ($lib in $libs) {
        $acf = Join-Path $lib "steamapps\appmanifest_$Fo4AppId.acf"
        if (-not (Test-Path -LiteralPath $acf)) { continue }
        $installdir = if ((Get-Content -LiteralPath $acf -Raw) -match '"installdir"\s+"([^"]+)"') { $Matches[1] } else { 'Fallout 4' }
        $dir = Join-Path $lib "steamapps\common\$installdir"
        if (Test-GameDir $dir) { return $dir }
    }
    return $null
}

# The "Version: x.y.z" line in UFO4P's plugin header (it carries no hotfix letter), or $null.
function Get-Ufo4pPluginVersion([string]$GameDir) {
    $esp = Join-Path $GameDir 'Data\unofficial fallout 4 patch.esp'
    if (-not (Test-Path -LiteralPath $esp)) { return $null }
    $fs = [IO.File]::OpenRead($esp)
    try { $buf = New-Object byte[] 8192; $n = $fs.Read($buf, 0, $buf.Length) } finally { $fs.Close() }
    $head = [Text.Encoding]::GetEncoding(28591).GetString($buf, 0, $n)
    if ($head -match 'Version:\s*([0-9][0-9A-Za-z.]*)') { return $Matches[1] }
    return 'unknown'
}

# --- settings -------------------------------------------------------------------------------------------
# settings.json (repo root, listed in .gitignore: it describes this PC and is never committed):
#   schemaVersion  layout version (see top of file)
#   writtenBy      $F4MSetupVersion of the scripts that last saved it
#   updated        when it was last saved
#   gameDir        the Fallout 4 folder
#   installed      versions of mods whose files carry no exact version: { "<mod name>": "<version>" }

function Read-Settings([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    try { $s = Get-Content -LiteralPath $Path -Raw | ConvertFrom-Json }
    catch { throw "The settings file '$Path' isn't valid JSON ($($_.Exception.Message)). Fix it, or delete it to run the setup again." }
    $h = @{ schemaVersion = 0; writtenBy = $null; gameDir = $null; installed = @{} }
    foreach ($p in $s.PSObject.Properties) {
        if ($p.Name -eq 'installed' -and $p.Value) {
            foreach ($q in $p.Value.PSObject.Properties) { $h.installed[$q.Name] = [string]$q.Value }
        } else { $h[$p.Name] = $p.Value }
    }
    $h.schemaVersion = [int]$h.schemaVersion
    return $h
}

function Save-Settings([hashtable]$Settings, [string]$Path) {
    $installed = [ordered]@{}
    foreach ($k in ($Settings.installed.Keys | Sort-Object)) { $installed[$k] = $Settings.installed[$k] }
    $out = [ordered]@{
        '_note'       = 'Settings for this PC, written by the F4Multiplayer-Setup scripts. Not committed (see .gitignore). Run check-mod-updates.ps1 -Setup to change them.'
        schemaVersion = $SettingsSchemaVersion
        writtenBy     = $F4MSetupVersion
        updated       = (Get-Date).ToString('yyyy-MM-ddTHH:mm:ssK')
        gameDir       = $Settings.gameDir
        installed     = $installed
    }
    $json = $out | ConvertTo-Json -Depth 5
    [IO.File]::WriteAllText($Path, $json + [Environment]::NewLine, (New-Object Text.UTF8Encoding($false)))
}

# Loads settings.json and asks for whatever is missing, new since the file's schema, or no longer true.
#   -Setup           ask every question again (current values are the defaults)
#   -NonInteractive  never ask: return what's there and list what's missing in .Missing
#   -NexusLatest     @{ '<mod name>' = '<newest version on Nexus>' }, used to suggest answers
# Returns @{ Settings = <hashtable>; Missing = @(<descriptions>); Changed = <bool> }.
# Throws when the file was written by newer scripts (schema newer than these scripts know).
function Initialize-Settings {
    param(
        [string]$Path = $DefaultSettingsPath,
        [switch]$Setup,
        [switch]$NonInteractive,
        [hashtable]$NexusLatest = @{}
    )
    $s = Read-Settings $Path
    $isNew = ($null -eq $s)
    if ($isNew) { $s = @{ schemaVersion = 0; writtenBy = $null; gameDir = $null; installed = @{} } }

    if ($s.schemaVersion -gt $SettingsSchemaVersion) {
        throw ("The settings file '$Path' was written by newer scripts (version $($s.writtenBy), settings schema " +
               "$($s.schemaVersion)); these are version $F4MSetupVersion (schema $SettingsSchemaVersion). " +
               "Update the scripts (git pull) before running them.")
    }

    $from = $s.schemaVersion           # questions added after this schema get asked
    $ask = -not $NonInteractive
    $missing = @()
    $changed = $false
    $say = {
        param($why)
        if (-not $script:introShown) {
            Write-Host ''
            if ($isNew)                               { Write-Host "First run: a few questions to set up settings.json for this PC." -ForegroundColor Cyan }
            elseif ($Setup)                           { Write-Host "Setup: press Enter to keep the value in [brackets]." -ForegroundColor Cyan }
            elseif ($from -lt $SettingsSchemaVersion) { Write-Host "These scripts (version $F4MSetupVersion) have new settings to confirm." -ForegroundColor Cyan }
            else                                      { Write-Host "Some settings need checking." -ForegroundColor Cyan }
            Write-Host "Settings file: $Path"
            $script:introShown = $true
        }
        if ($why) { Write-Host ''; Write-Host $why }
    }
    $script:introShown = $false

    # --- since schema 1: game folder
    $gameOk = Test-GameDir $s.gameDir
    if ($Setup -or $from -lt 1 -or -not $gameOk) {
        $found = Find-SteamGameDir
        $default = if ($gameOk) { $s.gameDir } elseif ($found) { $found } else { $null }
        if (-not $ask) {
            if (-not $gameOk) {
                if ($found) { $s.gameDir = $found; $changed = $true }
                else { $missing += 'gameDir: the Fallout 4 folder (not found through Steam)' }
            }
        } else {
            $why = if ($s.gameDir -and -not $gameOk) { "The saved Fallout 4 folder no longer has Fallout4.exe: $($s.gameDir)" }
                   elseif ($found -and -not $gameOk) { "Found Fallout 4 through Steam: $found" }
                   elseif (-not $found -and -not $gameOk) { "Couldn't find Fallout 4 through Steam." }
                   else { $null }
            & $say $why
            for ($try = 1; $try -le 3; $try++) {
                $a = Read-Answer 'Fallout 4 folder (the one with Fallout4.exe)' $default
                if (Test-GameDir $a) { break }
                Write-Host "  No Fallout4.exe in '$a'." -ForegroundColor Yellow
                $a = $null
            }
            if ($a) { if ($a -ne $s.gameDir) { $s.gameDir = $a; $changed = $true } }
            elseif (-not $gameOk) { $missing += 'gameDir: the Fallout 4 folder' }
        }
    }
    $game = $s.gameDir
    $haveGame = Test-GameDir $game

    # --- since schema 1: UFO4P's exact version (its plugin has no hotfix letter)
    $name = 'Unofficial Fallout 4 Patch'
    $inFile = if ($haveGame) { Get-Ufo4pPluginVersion $game } else { $null }
    $rec = $s.installed[$name]
    if ($haveGame -and -not $inFile) {
        if ($rec) { $s.installed.Remove($name); $changed = $true }          # not installed (any more)
    } elseif ($haveGame) {
        $stale = $rec -and $inFile -ne 'unknown' -and (Compare-Version (Get-VersionBase $rec) $inFile) -ne 0
        if ($Setup -or $from -lt 1 -or -not $rec -or $stale) {
            $latest = $NexusLatest[$name]
            $default = if ($rec -and -not $stale) { $rec }
                       elseif ($latest -and $inFile -ne 'unknown' -and (Compare-Version (Get-VersionBase $latest) $inFile) -eq 0) { $latest }
                       elseif ($inFile -ne 'unknown') { $inFile } else { $null }
            if (-not $ask) {
                $missing += "installed.$($name): the installed version (plugin says $inFile)"
            } else {
                $why = "Unofficial Fallout 4 Patch: its plugin says version $inFile, but hotfix letters (like the 'a' in 2.2.2a) aren't in the file."
                if ($stale) { $why += " Saved: $rec, which doesn't match any more." }
                if ($latest) { $why += " Newest on Nexus: $latest." }
                & $say $why
                $a = Read-Answer 'Installed UFO4P version (the version of the file you downloaded)' $default
                if ($a) { if ($a -ne $rec) { $s.installed[$name] = $a; $changed = $true } }
                else { $missing += "installed.$($name): the installed version" }
            }
        }
    }

    # --- since schema 1: MCM's version (its DLL carries none; the AE build is named after the game version)
    $name = 'Mod Configuration Menu'
    $hasMcm = $haveGame -and (Test-Path -LiteralPath (Join-Path $game 'Data\F4SE\Plugins\mcm.dll'))
    $rec = $s.installed[$name]
    if ($haveGame -and -not $hasMcm) {
        if ($rec) { $s.installed.Remove($name); $changed = $true }
    } elseif ($hasMcm -and ($Setup -or $from -lt 1 -or -not $rec)) {
        $gameVer = (Get-DllVersion (Join-Path $game 'Fallout4.exe')) -replace '\.0$', ''
        $default = if ($rec) { $rec } else { $gameVer }
        if (-not $ask) {
            $missing += "installed.$($name): the installed version"
        } else {
            $why = "Mod Configuration Menu: its files carry no version. Its file for this game is named after the game version ($gameVer)."
            if ($NexusLatest[$name]) { $why += " Newest on Nexus: $($NexusLatest[$name])." }
            & $say $why
            $a = Read-Answer 'Installed MCM version' $default
            if ($a) { if ($a -ne $rec) { $s.installed[$name] = $a; $changed = $true } }
            else { $missing += "installed.$($name): the installed version" }
        }
    }

    # --- (new settings go here, each asked when $from is below the schema that added it)

    $schemaBehind = ($s.schemaVersion -lt $SettingsSchemaVersion)
    if (-not $ask -and ($isNew -or $schemaBehind)) {
        # Never write a new or upgraded file without the user having confirmed it.
        return @{ Settings = $s; Missing = @("settings need confirming: run the script once without -NonInteractive") + $missing; Changed = $false }
    }
    if (($changed -or $schemaBehind -or $isNew) -and $missing.Count -eq 0) {
        if ($ask -and $script:introShown) {
            Write-Host ''
            Write-Host 'Settings:'
            Write-Host "  Fallout 4 folder: $($s.gameDir)"
            foreach ($k in ($s.installed.Keys | Sort-Object)) { Write-Host "  ${k}: $($s.installed[$k])" }
            if (-not (Read-YesNo 'Save these settings?' $true)) {
                return @{ Settings = $s; Missing = @('settings not saved'); Changed = $false }
            }
        }
        Save-Settings $s $Path
        $s.schemaVersion = $SettingsSchemaVersion
        $s.writtenBy = $F4MSetupVersion
        if ($script:introShown) { Write-Host "Saved $Path" -ForegroundColor Green }
        $changed = $true
    }
    return @{ Settings = $s; Missing = $missing; Changed = $changed }
}
