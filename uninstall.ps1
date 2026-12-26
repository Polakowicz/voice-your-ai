# Removes VoiceYourAI and only what it added. Asks before deleting voices and settings.
param(
    [switch]$Quiet,       # ask nothing and keep voices and settings
    [switch]$DeleteData   # also delete voices and settings
)
$ErrorActionPreference = "Stop"
$Folder = $PSScriptRoot.TrimEnd("\")
$Python = Join-Path $Folder ".venv\Scripts\python.exe"

function Ask($question) {
    if ($Quiet) { return $false }
    while ($true) {
        $answer = (Read-Host "$question [Y/N]").Trim()
        if ($answer -match '^(y|yes)$') { return $true }
        if ($answer -match '^(n|no)$') { return $false }
    }
}
function Remove-Ours($name) {
    $path = Join-Path $Folder $name
    if (-not (Test-Path -LiteralPath $path)) { return }
    $item = Get-Item -LiteralPath $path -Force
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { $item.Delete() }  # a link: leave what it points to
    elseif ($item.PSIsContainer) {
        # Links inside must go first, on their own, or Windows refuses to delete the folder
        Get-ChildItem -LiteralPath $path -Recurse -Force -Directory -Attributes ReparsePoint | ForEach-Object { $_.Delete() }
        [IO.Directory]::Delete($path, $true)
    }
    else { [IO.File]::Delete($path) }
}

try {
    Set-Location $env:TEMP  # a folder in use can't be deleted
    if (-not (Test-Path -LiteralPath (Join-Path $Folder "voiceyourai.installed"))) {
        Write-Host "VoiceYourAI isn't installed in this folder, so nothing was removed: $Folder"
        exit 1
    }
    if (Test-Path -LiteralPath (Join-Path $Folder ".git")) {
        Write-Host "This is a copy of the source code, so nothing was removed: $Folder"
        exit 1
    }
    if (-not $Quiet -and -not (Ask "Remove VoiceYourAI from $Folder ?")) { exit 2 }

    $marker = Join-Path $Folder "voiceyourai.installed"
    if ((Get-Content -LiteralPath $marker) -eq "removing") { }  # an earlier try got past this part
    elseif (Test-Path -LiteralPath $Python) {
        & $Python (Join-Path $Folder "app\main.py") --quit
        $inside = "$Folder\".ToLower()
        $running = $true
        for ($i = 0; $running -and $i -lt 40; $i++) {
            $running = @(Get-Process | Where-Object { $_.Path -and $_.Path.ToLower().StartsWith($inside) })
            if ($running) { Start-Sleep -Milliseconds 500 }
        }
        if ($running) { throw "VoiceYourAI is still running. Right-click its icon beside the clock, choose Quit, then try again." }
        & $Python (Join-Path $Folder "app\setup_steps.py") remove
        if ($LASTEXITCODE -ne 0) { throw "Claude Code's settings still mention VoiceYourAI. Correct that file, then run this again." }
        Set-Content -LiteralPath $marker -Value "removing" -Encoding ASCII
    }
    else { Write-Host "Python is missing here, so the Claude Code connection and shortcuts couldn't be removed. Run install.cmd again to repair it, then uninstall." ; exit 1 }

    $data = Join-Path $Folder "data"
    $delete = [bool]$DeleteData
    if (-not $delete -and (Test-Path -LiteralPath $data)) {
        $delete = Ask "Also delete your voices and settings? This can't be undone."
    }
    Write-Host "Removing files..."
    foreach ($name in "models", "runtime", ".venv", "app.new", "app") { Remove-Ours $name }
    if ($delete) { Remove-Ours "data" }
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\VoiceYourAI"
    if ((Test-Path $key) -and (Get-ItemProperty $key).InstallLocation -eq $Folder) { Remove-Item $key }
    foreach ($name in "VoiceYourAI.lnk", "VoiceYourAI.ico", "pyproject.toml", "uv.lock", "README.md", "LICENSE", "THIRD_PARTY.md",
        "update.cmd", "update.ps1", "uninstall.cmd", "uninstall.ps1") { Remove-Ours $name }
    # The marker stays with kept voices, so installing again finds them
    if (Test-Path -LiteralPath $data) { Set-Content -LiteralPath $marker -Value "voices kept" -Encoding ASCII }
    else { Remove-Ours "voiceyourai.installed" }
    if (-not (Get-ChildItem -LiteralPath $Folder -Force)) { [IO.Directory]::Delete($Folder) }
    elseif (Test-Path -LiteralPath $data) { Write-Host "Your voices and settings were kept in $data" }
    Write-Host "VoiceYourAI was removed."
    exit 0
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
