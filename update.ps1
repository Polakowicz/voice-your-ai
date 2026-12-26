# Updates this copy of VoiceYourAI to the latest release on GitHub. Voices, settings and the voice model stay.
param(
    [switch]$Quiet,  # ask nothing and don't open the app afterwards
    [string]$Latest = "https://api.github.com/repos/Polakowicz/voice-your-ai/releases/latest"
)
$ErrorActionPreference = "Stop"
# When started from PowerShell 7, its modules would hide the ones that belong to this PowerShell
$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
$ProgressPreference = "SilentlyContinue"  # the progress bar makes downloads very slow
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
$Folder = $PSScriptRoot.TrimEnd("\")
$Work = Join-Path ([IO.Path]::GetTempPath()) "VoiceYourAI-update-$([Guid]::NewGuid().ToString('N'))"

function Get-File($url, $file) {
    Invoke-WebRequest -Uri $url -OutFile $file -UseBasicParsing -UserAgent "VoiceYourAI" -TimeoutSec 120
}

try {
    if (Test-Path -LiteralPath (Join-Path $Folder ".git")) {
        throw "This is a copy of the source code. Use Git to update it."
    }
    $marker = Join-Path $Folder "voiceyourai.installed"
    if (-not (Test-Path -LiteralPath $marker)) { throw "VoiceYourAI isn't installed in this folder: $Folder" }
    $text = "$(Get-Content -LiteralPath $marker -TotalCount 1)".Trim()
    $installed = [version]"0.0"  # stays when an earlier update was interrupted
    $finished = [version]::TryParse($text, [ref]$installed)

    Write-Host "Checking for a new version..."
    try { $release = Invoke-RestMethod -Uri $Latest -UseBasicParsing -UserAgent "VoiceYourAI" -TimeoutSec 30 }
    catch { throw "GitHub couldn't be reached. Check your internet connection and try again. ($($_.Exception.Message))" }
    $number = "$($release.tag_name)".TrimStart("v")
    $new = [version]"0.0"
    if (-not [version]::TryParse($number, [ref]$new)) { throw "The latest release has an unexpected version: $($release.tag_name)" }
    Write-Host "Installed version: $(if ($finished) { $installed } else { 'unfinished update' })"
    Write-Host "Latest version:    $new"
    if ($finished -and $new -le $installed) {
        Write-Host "You already have the latest version." -ForegroundColor Green
        exit 0
    }
    if (-not $Quiet) {
        Write-Host ""
        Write-Host "VoiceYourAI will close during the update. Your voices, settings and the voice model are kept."
        do { $answer = (Read-Host "Update now? [Y/N]").Trim() } until ($answer -match '^(y|yes|n|no)$')
        if ($answer -match '^n') { Write-Host "Nothing was changed."; exit 2 }
    }

    $name = "VoiceYourAI-$number.zip"
    $files = @{}
    foreach ($asset in $release.assets) { $files[$asset.name] = $asset.browser_download_url }
    if (-not $files[$name] -or -not $files["$name.sha256"]) { throw "The latest release has no download yet. Try again later." }
    New-Item -ItemType Directory -Path $Work | Out-Null
    $zip = Join-Path $Work $name
    Write-Host "Downloading version $new..."
    try {
        Get-File $files[$name] $zip
        Get-File $files["$name.sha256"] "$zip.sha256"
    }
    catch { throw "The new version couldn't be downloaded. Check your internet connection and try again. ($($_.Exception.Message))" }
    $expected = ("$(Get-Content -LiteralPath "$zip.sha256" -TotalCount 1)".Trim() -split '\s+')[0]
    if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $expected) {
        throw "The download's checksum was wrong, so it was not used. Nothing was changed. Try again later."
    }
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $Work "new")
    $installer = Get-ChildItem -LiteralPath (Join-Path $Work "new") -Recurse -Filter "install.ps1" | Select-Object -First 1
    if (-not $installer) { throw "The download has no installer, so nothing was changed." }

    $options = @("-Folder", $Folder, "-Update")
    if ($Quiet) { $options += "-Quiet" }
    & "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File $installer.FullName @options | Out-Host
    exit $LASTEXITCODE
}
catch {
    Write-Host ""
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
finally {
    if (Test-Path -LiteralPath $Work) { try { [IO.Directory]::Delete($Work, $true) } catch { } }
}
