# Install Titrate Second Brain on Windows, then start the guided setup.
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/invincible2511/titrate-second-brain/main/install.ps1 | iex"
# Uses uv (https://docs.astral.sh/uv/), installing it first with Astral's official installer if it is missing.
$ErrorActionPreference = "Stop"

function Refresh-Path {
    # Read PATH the way a new terminal would, so tools installed just now are found.
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
}

$originalPath = $env:Path
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "Installing uv, the Python tool manager it uses..."
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    if ($LASTEXITCODE -ne 0) { throw "The uv installer failed" }
    Refresh-Path
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw "uv was installed but cannot be found; open a new terminal and run this again" }
}

Write-Host "Installing Titrate Second Brain..."
uv tool install --upgrade titrate-second-brain
if ($LASTEXITCODE -ne 0) { throw "uv could not install titrate-second-brain" }

# uv writes UTF-8, and a user name may hold letters the console's own code page does not have.
$encoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
    $bin = (uv tool dir --bin).Trim()
} finally {
    [Console]::OutputEncoding = $encoding
}
if (-not ($originalPath -split ";" | Where-Object { $_.TrimEnd("\") -eq $bin.TrimEnd("\") })) {
    Write-Host "Tip: run 'uv tool update-shell' and open a new terminal so the second-brain command is found."
}
# Ask questions only when someone can answer them (not in CI or another script).
if ([Console]::IsInputRedirected -or [Console]::IsOutputRedirected) {
    Write-Host "Done. Run 'second-brain setup' to connect your AI tools."
} else {
    & (Join-Path $bin "second-brain.exe") setup
}
