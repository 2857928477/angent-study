$ErrorActionPreference = "Stop"

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Command,
        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    & $Command @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code ${LASTEXITCODE}: $Command $($Arguments -join ' ')"
    }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
Push-Location $projectRoot
try {
    Invoke-Checked -Command "python" -Arguments @("-m", "ruff", "check", "backend")
    Invoke-Checked -Command "python" -Arguments @("-m", "pytest", "backend", "-q")

    Push-Location "frontend"
    try {
        Invoke-Checked -Command "npm.cmd" -Arguments @("test", "--", "--run")
        Invoke-Checked -Command "npm.cmd" -Arguments @("run", "build")
    }
    finally {
        Pop-Location
    }
}
finally {
    Pop-Location
}
