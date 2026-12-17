# TwinCAT MCP test-bench bootstrap for a fresh Windows VPS.
# Run in an elevated PowerShell. Installs tooling, clones the standalone
# package from the fork, and runs the test suite. TwinCAT itself is
# installed manually via the TwinCAT Package Manager (myBeckhoff account).
$ErrorActionPreference = "Stop"

function Install-IfMissing($name, $wingetId) {
    if (-not (Get-Command $name -ErrorAction SilentlyContinue)) {
        Write-Host "Installing $wingetId..."
        winget install --id $wingetId --silent --accept-source-agreements --accept-package-agreements
    } else {
        Write-Host "$name already present"
    }
}

Install-IfMissing git Git.Git
Install-IfMissing python Python.Python.3.12
Install-IfMissing cursor Anysphere.Cursor
Install-IfMissing tailscale Tailscale.Tailscale

$env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
            [System.Environment]::GetEnvironmentVariable("Path", "User")

$work = "C:\TwinCAT-MCP"
if (-not (Test-Path $work)) { New-Item -ItemType Directory $work | Out-Null }
Set-Location $work
if (-not (Test-Path "$work\twincat-mcp")) {
    git clone https://github.com/anoop6543/twincat-mcp.git
}

Write-Host "Next manual steps:"
Write-Host "1. tailscale up   (then close public RDP in the provider firewall)"
Write-Host "2. Install TwinCAT Package Manager from beckhoff.com (myBeckhoff account)"
Write-Host "3. tcpkg install TwinCAT.Standard.XAE ; set xarMode UM ; 7-day trial license"
Write-Host "4. Copy the standalone package here and run: python -m unittest discover -s tests"
