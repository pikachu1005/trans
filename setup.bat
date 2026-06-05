@echo off
chcp 65001 >nul
echo ============================================
echo  中文翻譯工具 - 安裝程式
echo ============================================
echo.

:: 檢查 Python 是否已安裝
python --version >nul 2>&1
if errorlevel 1 (
    echo [錯誤] 找不到 Python！
    echo.
    echo 請先安裝 Python 3.13：
    echo   1. 打開瀏覽器前往 https://www.python.org/downloads/
    echo   2. 下載 Python 3.13.x（Windows installer 64-bit）
    echo   3. 安裝時勾選「Add Python to PATH」
    echo   4. 安裝完畢後再次執行此程式
    echo.
    pause
    exit /b 1
)

echo [OK] 偵測到 Python：
python --version
echo.

:: 升級 pip
echo [1/2] 更新 pip...
python -m pip install --upgrade pip --quiet
echo.

:: 安裝所有套件
echo [2/2] 安裝必要套件（約需 2-5 分鐘）...
pip install PyMuPDF>=1.23.0 python-docx>=1.1.0 python-pptx>=0.6.23 openai>=1.0.0 "google-genai>=1.0.0" openpyxl>=3.1.0 xlrd>=2.0.0 pywin32>=305
if errorlevel 1 (
    echo.
    echo [錯誤] 套件安裝失敗，請確認網路連線後重試。
    pause
    exit /b 1
)

echo.
echo ============================================
echo  安裝完成！
echo  請執行 run.bat 啟動程式
echo ============================================
pause
