param([string]$Repository = 'https://github.com/huy059916-lab/bmad-library-agile-project.git')
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot -Parent)
try {
    $dirty = git -c "safe.directory=$PWD" status --porcelain
    if ($dirty) { throw '工作区还有未提交内容，请先核对并提交自己的改动。' }
    $branch = git -c "safe.directory=$PWD" branch --show-current
    if (-not $branch) { throw '当前处于 detached HEAD，不能直接发布。' }
    $refs = git -c "safe.directory=$PWD" ls-remote --heads $Repository
    if ($LASTEXITCODE -ne 0) { throw '无法访问仓库。请确认仓库存在且当前 Git 已登录并获授权。' }
    if ($refs) { throw '远端已有分支。请先 fetch 并核对内容，脚本不会覆盖或强推。' }
    git -c "safe.directory=$PWD" push $Repository "${branch}:main"
    if ($LASTEXITCODE -ne 0) { throw '推送未成功，请根据 Git 错误处理认证或网络问题。' }
    Write-Host '推送完成。请在 GitHub 核对文件和提交历史。'
} finally {
    Pop-Location
}
