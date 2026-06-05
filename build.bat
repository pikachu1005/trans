@echo off
chcp 65001 >nul
echo ============================================
echo  中文翻譯工具 - 打包程式（Windows）
echo ============================================
echo.

:: 檢查 Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [錯誤] 找不到 Python！請先安裝 Python 3.13 並勾選「Add Python to PATH」。
    pause
    exit /b 1
)
echo [OK] 偵測到 Python：
python --version
echo.

:: 升級 pip
echo [1/3] 更新 pip...
python -m pip install --upgrade pip --quiet
echo.

:: 安裝執行所需套件 + 打包工具
echo [2/3] 安裝套件（含 PyInstaller，約需 3-8 分鐘）...
pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [錯誤] 套件安裝失敗，請確認網路後重試。
    pause
    exit /b 1
)
echo.

:: 清掉舊的打包結果，重新打包
echo [3/3] 開始打包...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
pyinstaller --noconfirm --clean translator.spec
if errorlevel 1 (
    echo [錯誤] 打包失敗，請把上面的紅字訊息回報。
    pause
    exit /b 1
)

echo.
echo ============================================
echo  打包完成！
echo  成品在： dist\Translator\
echo  把整個 Translator 資料夾複製給對方，
echo  執行裡面的 Translator.exe 即可（免裝 Python）。
echo ============================================
pause
