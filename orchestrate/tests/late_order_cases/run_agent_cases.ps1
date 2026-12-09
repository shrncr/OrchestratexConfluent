# Windows: run the test payloads through the imported late order agent and validate the final
# JSON block. The work is done by run_agent_cases.py (see it for details).
#
#   powershell -ExecutionPolicy Bypass -File tests\late_order_cases\run_agent_cases.ps1 sj
#   powershell -ExecutionPolicy Bypass -File tests\late_order_cases\run_agent_cases.ps1 sj tc1_expedite tc5_escalate_high
#
# The first argument is the initials you imported with (or set $env:INITIALS and leave it out).
# Env overrides: INITIALS, AGENT (full agent name), ORCHESTRATE (CLI command), OUT_DIR (raw outputs).
# Exit code is the number of failed cases (0 = all passed).
Set-Location $PSScriptRoot

$caseArgs = @($args)
if ($caseArgs.Count -gt 0 -and $caseArgs[0] -match '^[A-Za-z]{2,4}$') {
    $env:INITIALS = $caseArgs[0]
    $caseArgs = @($caseArgs | Select-Object -Skip 1)
}
if (-not $env:INITIALS) {
    $env:INITIALS = Read-Host "Your initials (the same ones you imported with)"
}

$py = if (Get-Command python -ErrorAction SilentlyContinue) { "python" } else { "py" }
& $py run_agent_cases.py @caseArgs
exit $LASTEXITCODE
