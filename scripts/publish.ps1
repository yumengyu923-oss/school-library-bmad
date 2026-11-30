param([string]$Repository = 'https://github.com/huy059916-lab/bmad-library-agile-project.git')
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $dirty = git -c "safe.directory=$PWD" status --porcelain
    if ($LASTEXITCODE -ne 0) { throw 'Cannot read Git working tree.' }
    if ($dirty) { throw 'Uncommitted changes found. Review and commit your changes first.' }
    $branch = git -c "safe.directory=$PWD" branch --show-current
    if ($LASTEXITCODE -ne 0 -or -not $branch) { throw 'Cannot publish: no current Git branch.' }
    $refs = git -c "safe.directory=$PWD" ls-remote --heads $Repository
    if ($LASTEXITCODE -ne 0) { throw 'Cannot access repository. Check the URL, Git login and permissions.' }
    if ($refs) { throw 'Remote branches already exist. Fetch and review first. This script does not overwrite them.' }
    git -c "safe.directory=$PWD" push $Repository "${branch}:main"
    if ($LASTEXITCODE -ne 0) { throw 'Push failed. Check the Git authentication or network error above.' }
    Write-Host 'Push completed. Verify files and commit history on GitHub.'
} finally {
    Pop-Location
}
