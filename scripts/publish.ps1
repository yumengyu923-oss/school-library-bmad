param([string]$Repository = 'https://github.com/huy059916-lab/bmad-library-agile-project.git', [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$gitCommand = Get-Command git -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
$gitExe = if ($gitCommand) { $gitCommand.Source } else { $null }
if (-not $gitExe) {
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Git\cmd\git.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd\git.exe'),
        (Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\native\git\cmd\git.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) { $gitExe = $candidate; break }
    }
}
if (-not $gitExe) { throw 'Git was not found. Install Git for Windows and reopen this terminal.' }
Write-Host "Using Git: $gitExe"
if ($CheckOnly) {
    & $gitExe --version
    if ($LASTEXITCODE -ne 0) { throw 'Git failed to start.' }
    return
}
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $dirty = & $gitExe -c "safe.directory=$PWD" status --porcelain
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Git working tree.' }
    if ($dirty) { throw 'Uncommitted changes found. Review and commit your changes first.' }
    $branch = & $gitExe -c "safe.directory=$PWD" branch --show-current
    if ($LASTEXITCODE -ne 0 -or -not $branch) { throw 'Cannot publish: no current Git branch.' }
    $refs = & $gitExe -c "safe.directory=$PWD" ls-remote --heads $Repository
    if ($LASTEXITCODE -ne 0) { throw 'Cannot access repository. Check the URL, Git login and permissions.' }
    if ($refs) { throw 'Remote branches already exist. Fetch and review first. This script does not overwrite them.' }
    & $gitExe -c "safe.directory=$PWD" push $Repository "${branch}:main"
    if ($LASTEXITCODE -ne 0) { throw 'Push failed. Check the Git authentication or network error above.' }
    Write-Host 'Push completed. Verify files and commit history on GitHub.'
} finally {
    Pop-Location
}
