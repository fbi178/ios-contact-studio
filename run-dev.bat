@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo [1/2] 启动后端服务...
start "" /min python -m backend.app.server
timeout /t 3 >nul
echo [2/2] 打开界面...
start http://127.0.0.1:8731
echo 完成。关闭窗口不会停止服务。
pause
