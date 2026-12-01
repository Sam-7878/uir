$ErrorActionPreference = "Stop"
$mode = if ($args.Count -gt 0) { $args[0] } else { "verify" }
$extra = if ($args.Count -gt 1) { $args[1..($args.Count - 1)] } else { @() }

if ($env:UIR_PYTHON) {
    $repo = (Resolve-Path (Join-Path $PSScriptRoot "../..")).Path
    Push-Location $repo
    try {
        if ($mode -in @("deliveries", "status")) {
            & $env:UIR_PYTHON (Join-Path $repo "projects/uir_security/scripts/verify_project.py") --mode $mode @extra
        } elseif ($mode -eq "full") {
            Write-Error "Full GPU/model campaign execution is manual and guarded; see projects/uir_security/evaluation/scie_v4_4/README.md. No model inference started."
            exit 2
        } elseif ($mode -eq "verify") {
            & $env:UIR_PYTHON (Join-Path $repo "scripts/reproduce_project.py") uir_security verify
            if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
            & $env:UIR_PYTHON (Join-Path $repo "projects/uir_security/scripts/verify_project.py") --mode verify @extra
        } else {
            & $env:UIR_PYTHON (Join-Path $repo "scripts/reproduce_project.py") uir_security $mode @extra
        }
        exit $LASTEXITCODE
    } finally {
        Pop-Location
    }
}

wsl.exe -d Ubuntu --cd /mnt/d/_Work/goat_bank/uir env UIR_PYTHON=/mnt/d/_Work/goat_bank/.venv_cuda/bin/python bash projects/uir_security/reproduce.sh $mode @extra
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
