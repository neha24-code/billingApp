# Commits any changes in this project and pushes them to GitHub.
# Run every day by the Windows scheduled task "BillBook daily push" (see README).
# Writes what it did to tools\daily_push.log (not uploaded).

$ErrorActionPreference = "Continue"
$repo = Split-Path -Parent $PSScriptRoot
$log = Join-Path $PSScriptRoot "daily_push.log"
Set-Location $repo

function Write-Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm')  $msg" | Out-File -Append -Encoding utf8 $log }

$changes = git status --porcelain
if ($changes) {
    git add -A
    git commit -q -m "Daily update $(Get-Date -Format 'yyyy-MM-dd')"
    Write-Log "committed $(@($changes).Count) changed file(s)"
}

$ahead = git rev-list --count "@{u}..HEAD" 2>$null
if ($ahead -and [int]$ahead -gt 0) {
    $out = git push 2>&1 | Out-String
    if ($LASTEXITCODE -eq 0) { Write-Log "pushed $ahead commit(s)" } else { Write-Log "PUSH FAILED: $out" }
} else {
    Write-Log "nothing to push"
}
