# Windows: import every tool and agent in this folder into your active
# watsonx Orchestrate environment, with your initials appended to each name.
#
#   powershell -ExecutionPolicy Bypass -File import.ps1             # asks for your initials, then imports
#   powershell -ExecutionPolicy Bypass -File import.ps1 --dry-run   # shows what would be imported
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
$initials = Read-Host "Your initials (2-4 letters)"
& $py import_assets.py --initials $initials @args
exit $LASTEXITCODE
