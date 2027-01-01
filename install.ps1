# Install Titrate Second Brain on Windows, then start the guided setup.
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.ps1 | iex"
# Uses uv (https://docs.astral.sh/uv/), installing it first with Astral's official installer if it is missing.
$ErrorActionPreference = "Stop"

function Refresh-Path {
    # Read PATH the way a new terminal would, so tools installed just now are found.
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
}

$originalPath = $env:Path
$newUv = ""
$newTerminal = $false
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv, the Python tool manager it uses..."
    # A terminal opened by a program that PowerShell 7 started inherits its modules, which Windows PowerShell cannot load.
    $modules = $env:PSModulePath
    $env:PSModulePath = [Environment]::GetEnvironmentVariable("PSModulePath", "Machine")
    powershell -ExecutionPolicy ByPass -c "`$ProgressPreference = 'SilentlyContinue'; irm https://astral.sh/uv/install.ps1 | iex" | Out-Null
    $env:PSModulePath = $modules
    if ($LASTEXITCODE -ne 0) { throw "The uv installer failed" }
    Refresh-Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv was installed but cannot be found; open a new terminal and run this again" }
    $newUv = Split-Path (Get-Command uv).Source
}

Write-Host "Installing Titrate Second Brain. This can take a minute..."
# SECOND_BRAIN_FROM names another package to install, such as a wheel; the tests of a clean computer use it.
$package = if ($env:SECOND_BRAIN_FROM) { $env:SECOND_BRAIN_FROM } else { "titrate-second-brain" }
uv tool install --quiet --upgrade $package
if ($LASTEXITCODE -ne 0) { throw "uv could not install titrate-second-brain" }

# uv writes UTF-8, and a user name may hold letters the console's own code page does not have.
$encoding = $null
try {
    $encoding = [Console]::OutputEncoding
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
} catch { }   # there is no console, as in a remote session
$bin = (uv tool dir --bin).Trim()
if ($encoding) { try { [Console]::OutputEncoding = $encoding } catch { } }
if (-not ($originalPath -split ";" | Where-Object { $_.TrimEnd("\") -eq $bin.TrimEnd("\") })) {
    # The installer of uv already added this folder, unless it put uv elsewhere. uv says "up-to-date" when an earlier
    # run added it and this is still the same terminal.
    if ($env:UV_NO_MODIFY_PATH -or $env:UV_UNMANAGED_INSTALL) {
        $newTerminal = $false
    } elseif ($newUv.TrimEnd("\") -eq $bin.TrimEnd("\")) {
        $newTerminal = $true
    } else {
        $uv, $extended = (Get-Command uv).Source, $env:Path
        $env:Path = $originalPath
        $ErrorActionPreference = "Continue"   # Windows PowerShell makes an error of its own of each line on stderr
        $said = & $uv tool update-shell 2>&1 | Out-String
        $newTerminal = $LASTEXITCODE -eq 0 -or $said -match "up-to-date"
        $ErrorActionPreference = "Stop"
        $env:Path = $extended
    }
    if (-not $newTerminal) { Write-Host "Add $bin to your PATH, so that the second-brain command is found." }
}
# Ask questions only when someone can answer them (not in CI or another script).
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
    Write-Host "Installed. Run 'second-brain setup' to connect your AI tools."
} else {
    $env:Path = "$bin;$env:Path"
    try { & (Join-Path $bin "second-brain.exe") setup } finally {   # also after Ctrl+C
        if ($newTerminal) { Write-Host "Open a new terminal first: this one does not know the second-brain command yet." }
        $newTerminal = $false
    }
}
if ($newTerminal) { Write-Host "Open a new terminal first: this one does not know the second-brain command yet." }
