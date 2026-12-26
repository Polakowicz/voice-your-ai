# Installs, updates or repairs VoiceYourAI. Needs no administrator rights.
param(
    [string]$Folder = (Join-Path $env:USERPROFILE "VoiceYourAI"),
    [switch]$Quiet,               # ask nothing, change nothing outside the folder except the Start menu, start nothing
    [switch]$AcceptModelLicense,  # needed with -Quiet
    [switch]$Update,              # used by update.ps1: keep all earlier choices and ask nothing
    [string]$ModelFrom            # a folder that already holds the voice model, to save the download
)
$ErrorActionPreference = "Stop"
# When started from PowerShell 7, its modules would hide the ones that belong to this PowerShell
$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
$ProgressPreference = "SilentlyContinue"  # the progress bar makes downloads very slow
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

$Version = "0.1.0"
$UvUrl = "https://github.com/astral-sh/uv/releases/download/0.14.0/uv-x86_64-pc-windows-msvc.zip"
$UvHash = "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f"
$Marker = "voiceyourai.installed"
$NeedGB = 16

class Problem : Exception { Problem([string]$text) : base($text) {} }
function Step($text) { Write-Host ""; Write-Host $text -ForegroundColor Cyan }
function Ask($question) {
    if ($Quiet) { return $false }
    while ($true) {
        $answer = (Read-Host "$question [Y/N]").Trim()
        if ($answer -match '^(y|yes)$') { return $true }
        if ($answer -match '^(n|no)$') { return $false }
    }
}
function Test-Pc {
    if (-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne "AMD64") {
        throw [Problem]::new("VoiceYourAI needs 64-bit Windows on an Intel or AMD processor.")
    }
    if ([Environment]::OSVersion.Version.Build -lt 17763) {
        throw [Problem]::new("VoiceYourAI needs Windows 10 (version 1809) or Windows 11.")
    }
    $cards = @(Get-CimInstance Win32_VideoController | Where-Object { $_.Name -match "NVIDIA" } | ForEach-Object { $_.Name })
    if (-not $cards) {
        throw [Problem]::new("No NVIDIA graphics card was found. VoiceYourAI can't run without one. If you have one, install its driver from nvidia.com first.")
    }
    Write-Host "  Graphics card: $($cards -join ', ')"
    $tool = Join-Path $env:SystemRoot "System32\nvidia-smi.exe"
    if (Test-Path -LiteralPath $tool) {
        $sizes = @(& $tool "--query-gpu=memory.total" "--format=csv,noheader,nounits" | Where-Object { $_ -match '^\s*\d+\s*$' } | ForEach-Object { [int]$_ })
        if ($sizes -and $sizes[0] -lt 5500) {
            throw [Problem]::new("This graphics card has $([math]::Round($sizes[0] / 1024, 1)) GB of memory. VoiceYourAI needs at least 6 GB.")
        }
    }
}
function Test-Folder {
    if ($Update -and -not (Test-Path -LiteralPath (Join-Path $Folder $Marker))) {
        throw [Problem]::new("VoiceYourAI isn't installed in this folder, so nothing was changed: $Folder")
    }
    if ($Folder.Length -gt 100) { throw [Problem]::new("Choose a folder with a shorter path than this: $Folder") }
    if ($InPlace) { return }
    if ((Test-Path -LiteralPath $Folder) -and (Get-ChildItem -LiteralPath $Folder -Force | Select-Object -First 1) -and
        -not (Test-Path -LiteralPath (Join-Path $Folder $Marker))) {
        throw [Problem]::new("This folder already holds other files, so nothing was changed: $Folder")
    }
}
function Test-Disk {
    # An existing installation already takes up most of the space
    $need = if (Test-Path -LiteralPath (Join-Path $Folder ".venv\Lib\site-packages\torch")) { 4 } else { $NeedGB }
    $free = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($Folder)).AvailableFreeSpace / 1GB
    if ($free -lt $need) {
        throw [Problem]::new("Not enough disk space: $([math]::Round($free, 1)) GB free, $need GB needed on $([IO.Path]::GetPathRoot($Folder))")
    }
}
function Stop-App {
    $python = Join-Path $Folder ".venv\Scripts\python.exe"
    $main = Join-Path $Folder "app\main.py"
    if ((Test-Path -LiteralPath $python) -and (Test-Path -LiteralPath $main)) {
        try { & $python $main --quit } catch { }  # fails when a damaged copy is being repaired
    }
    $inside = "$Folder\".ToLower()
    for ($i = 0; $i -lt 40; $i++) {
        $running = @(Get-Process | Where-Object { $_.Path -and $_.Path.ToLower().StartsWith($inside) })
        if (-not $running) { return }
        Start-Sleep -Milliseconds 500
    }
    throw [Problem]::new("VoiceYourAI is still running. Right-click its icon beside the clock, choose Quit, then try again.")
}
function Copy-App {
    New-Item -ItemType Directory -Force -Path $Folder | Out-Null
    # The version is written at the very end, so an interrupted update is not mistaken for a finished one
    Set-Content -LiteralPath (Join-Path $Folder $Marker) -Value "unfinished" -Encoding ASCII
    if ($InPlace) { return }
    $new = Join-Path $Folder "app.new"
    $app = Join-Path $Folder "app"
    if (Test-Path -LiteralPath $new) { [IO.Directory]::Delete($new, $true) }
    Copy-Item -LiteralPath (Join-Path $Source "app") -Destination $new -Recurse
    Get-ChildItem -LiteralPath $new -Recurse -Directory -Filter "__pycache__" | ForEach-Object { [IO.Directory]::Delete($_.FullName, $true) }
    if (Test-Path -LiteralPath $app) { [IO.Directory]::Delete($app, $true) }
    [IO.Directory]::Move($new, $app)
    foreach ($name in "pyproject.toml", "uv.lock", "README.md", "LICENSE", "THIRD_PARTY.md", "update.cmd", "update.ps1",
        "uninstall.cmd", "uninstall.ps1") {
        $file = Join-Path $Source $name
        if (Test-Path -LiteralPath $file) { Copy-Item -LiteralPath $file -Destination $Folder -Force }
    }
}
function Get-Uv {
    $uv = Join-Path $Runtime "uv.exe"
    $stamp = Join-Path $Runtime "uv.version"
    if ((Test-Path -LiteralPath $uv) -and (Test-Path -LiteralPath $stamp) -and (Get-Content -LiteralPath $stamp) -eq $UvHash) { return $uv }
    New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
    $zip = Join-Path $Runtime "uv.zip"
    try { Invoke-WebRequest -Uri $UvUrl -OutFile $zip -UseBasicParsing }
    catch { throw [Problem]::new("The setup tool couldn't be downloaded. Check your internet connection and try again. ($($_.Exception.Message))") }
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $UvHash) {
        Remove-Item -LiteralPath $zip
        throw [Problem]::new("The setup tool's checksum was wrong, so it was not used. Try again later.")
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $Runtime -Force
    Remove-Item -LiteralPath $zip
    Set-Content -LiteralPath $stamp -Value $UvHash -Encoding ASCII
    return $uv
}
function Install-Packages($uv) {
    # Settings meant for other Python projects must not reach this one
    Get-ChildItem Env: | Where-Object { $_.Name -match '^(UV_|PYTHON|VIRTUAL_ENV|CONDA_|VOICEYOURAI_)' } | ForEach-Object { Remove-Item "Env:$($_.Name)" }
    $env:UV_NO_CONFIG = "1"
    $env:UV_CACHE_DIR = Join-Path $Runtime "cache"
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $Runtime "python"
    $env:UV_PYTHON_PREFERENCE = "only-managed"
    $env:UV_PYTHON_INSTALL_REGISTRY = "0"
    $env:UV_PYTHON_INSTALL_BIN = "0"
    $env:UV_PROJECT_ENVIRONMENT = Join-Path $Folder ".venv"
    $env:UV_HTTP_TIMEOUT = "120"
    & $uv sync --project $Folder --frozen --extra engine --no-dev
    if ($LASTEXITCODE -ne 0) { throw [Problem]::new("Some packages couldn't be installed. Check your internet connection, then run the installer again.") }
    if (Test-Path -LiteralPath $env:UV_CACHE_DIR) { [IO.Directory]::Delete($env:UV_CACHE_DIR, $true) }
}
function Invoke-Step([string]$file, [string[]]$more = @()) {
    & $Python (Join-Path $Folder "app\$file") @more | Out-Host
    return $LASTEXITCODE
}
function Get-Model {
    if ($ModelFrom) {
        Write-Host "  Copying from $ModelFrom"
        $models = Join-Path $Folder "models\OmniVoice"
        New-Item -ItemType Directory -Force -Path $models | Out-Null
        Copy-Item -Path (Join-Path $ModelFrom "*") -Destination $models -Recurse -Force
    }
    if ((Invoke-Step "get_model.py") -ne 0) { throw [Problem]::new("The voice model isn't complete yet.") }
}
function Add-ToInstalledApps {
    $key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\VoiceYourAI"
    New-Item -Path $key -Force | Out-Null
    $values = @{ DisplayName = "VoiceYourAI"; DisplayVersion = $Version; Publisher = "VoiceYourAI"; InstallLocation = $Folder
        DisplayIcon = (Join-Path $Folder "VoiceYourAI.ico"); UninstallString = "`"$(Join-Path $Folder 'uninstall.cmd')`"" }
    foreach ($name in $values.Keys) { Set-ItemProperty -LiteralPath $key -Name $name -Value $values[$name] }
    foreach ($name in "NoModify", "NoRepair") { Set-ItemProperty -LiteralPath $key -Name $name -Value 1 -Type DWord }
}

try {
    $Source = $PSScriptRoot
    $Folder = [IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Folder)).TrimEnd("\")
    $InPlace = $Folder -eq $Source.TrimEnd("\")
    $Runtime = Join-Path $Folder "runtime"
    $Python = Join-Path $Folder ".venv\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath (Join-Path $Source "app\main.py"))) {
        throw [Problem]::new("Some files are missing. Extract the whole ZIP first, then run install.cmd from the extracted folder.")
    }
    Write-Host "VoiceYourAI $Version"
    Write-Host "Installs to $Folder"
    Step "1 of 6  Checking this PC"
    Test-Pc
    Test-Folder
    Test-Disk
    Write-Host ""
    if ($Update) { Write-Host "Your voices, settings, the voice model and unchanged packages are kept." }
    else {
        Write-Host "This downloads about 7 GB and uses about 11 GB of disk space."
        Write-Host "The voice model, OmniVoice, is licensed for NON-COMMERCIAL use only (CC BY-NC 4.0)."
        Write-Host "It includes Higgs Audio v2 Tokenizer, under the Boson Higgs Audio 2 Community License."
        Write-Host "Details: THIRD_PARTY.md in this folder and https://huggingface.co/k2-fsa/OmniVoice"
        if (-not $AcceptModelLicense -and -not (Ask "Do you accept these licenses and want to install?")) {
            Write-Host "Nothing was installed."
            exit 2
        }
    }
    Step "2 of 6  Copying the app"
    # A new version may need to change the Claude Code connection
    $wasConnected = $Update -and (Test-Path -LiteralPath $Python) -and (Invoke-Step "setup_steps.py" "connected") -eq 0
    Stop-App
    Copy-App
    Step "3 of 6  Installing Python and packages (the longest step)"
    Install-Packages (Get-Uv)
    Step $(if ($Update) { "4 of 6  Checking the voice model" } else { "4 of 6  Getting the voice model" })
    Get-Model
    Step "5 of 6  Testing speech (up to a minute)"
    if ((Invoke-Step "setup_steps.py" $(if ($Quiet -or $Update) { "check", "--silent" } else { "check" })) -ne 0) {
        throw [Problem]::new("Speech didn't work. Update your graphics driver from nvidia.com, restart the PC, then run the installer again.")
    }
    Step "6 of 6  Finishing"
    if ((Invoke-Step "setup_steps.py" "shortcuts") -ne 0) { throw [Problem]::new("The shortcuts couldn't be created.") }
    Add-ToInstalledApps
    $claude = Invoke-Step "setup_steps.py" "connected"
    if ($claude -eq 0) { Write-Host "  Claude Code is connected." }
    elseif ($wasConnected) { [void](Invoke-Step "setup_steps.py" "connect") }
    elseif ($claude -eq 3 -and -not $Update) {
        Write-Host "To read Claude Code replies, VoiceYourAI adds hooks to Claude Code's settings file. A backup is made first."
        if (Ask "Connect Claude Code now?") { [void](Invoke-Step "setup_steps.py" "connect") }
        else { Write-Host "  You can connect it later under Apps and chats." }
    }
    if (-not $Update -and (Ask "Start VoiceYourAI when you sign in to Windows?")) { [void](Invoke-Step "setup_steps.py" "autostart") }
    Write-Host ""
    Set-Content -LiteralPath (Join-Path $Folder $Marker) -Value $Version -Encoding ASCII
    if ($Update) { Write-Host "VoiceYourAI was updated to version $Version." -ForegroundColor Green }
    else { Write-Host "VoiceYourAI is installed. Open it from the Start menu." -ForegroundColor Green }
    # Explorer starts it, so it doesn't close together with this window
    if (-not $Quiet) { & "$env:SystemRoot\explorer.exe" (Join-Path $Folder "VoiceYourAI.lnk") }
    exit 0
}
catch {
    Write-Host ""
    Write-Host $_.Exception.Message -ForegroundColor Red
    if ($_.Exception -isnot [Problem]) { Write-Host "Line $($_.InvocationInfo.ScriptLineNumber) of install.ps1" }
    if ($Update) { Write-Host "The update is not finished. You can safely run update.cmd again." }
    else { Write-Host "The installation is not finished. You can safely run install.cmd again." }
    exit 1
}
