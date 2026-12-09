# Windows: set or change the credentials of every connection (Slack, for
# notify_sales_rep and escalate_to_human) without re-importing anything. Answer N to switch one off again.
#
#   powershell -ExecutionPolicy Bypass -File set_credentials.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Get-Command orchestrate -ErrorAction SilentlyContinue)) {
    Write-Host "The orchestrate CLI is not on your PATH."
    Write-Host "Install the ADK first: pip install ibm-watsonx-orchestrate"
    exit 1
}

# import_assets.py needs PyYAML (the ADK installs it). Use the first Python that has it; $env:PYTHON overrides.
$py = $env:PYTHON
if (-not $py) {
    foreach ($c in "python", "py", "python3") {
        if (Get-Command $c -ErrorAction SilentlyContinue) {
            & $c -c "import yaml" 2>$null
            if ($LASTEXITCODE -eq 0) { $py = $c; break }
        }
    }
}
if (-not $py) {
    Write-Host "No Python with PyYAML found. Install it into the Python that has the ADK: pip install pyyaml"
    exit 1
}
$initials = Read-Host "Your initials (the same ones you imported with)"
& $py import_assets.py --initials $initials --credentials-only @args
exit $LASTEXITCODE
