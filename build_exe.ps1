# 构建 Windows 单文件 exe：双击 -> 启动本地服务 -> 自动开浏览器
# 用法：在已激活 .venv 的 PowerShell 中运行  .\build_exe.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m PyInstaller --noconfirm --clean --onefile --name yuketang-helper `
  --add-data "frontend;frontend" `
  --collect-submodules uvicorn `
  --collect-submodules websockets `
  --collect-all pptx `
  --collect-all fpdf `
  launcher.py
Write-Host "构建完成：dist\yuketang-helper.exe"
