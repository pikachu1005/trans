# -*- mode: python ; coding: utf-8 -*-
# PyInstaller 打包設定 — 中文翻譯工具（Windows 10）
# 用法：在專案資料夾執行  build.bat  （或  pyinstaller translator.spec ）
# 產出：dist\Translator\Translator.exe  （整個 dist\Translator 資料夾一起複製給對方）

from PyInstaller.utils.hooks import collect_all, collect_submodules, collect_data_files

datas = []
binaries = []
hiddenimports = []

# ── API SDK：把整包（程式碼 + metadata + 資料檔）都收進來，避免漏 import ──
for pkg in ("openai", "google.genai"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# ── SSL 憑證（httpx / requests 走 HTTPS 呼叫 API 時一定要 certifi 的 cacert.pem）──
datas += collect_data_files("certifi")

# ── 文件處理 + Windows COM（叫 Word/WPS 轉 .doc）的隱性 import ──
hiddenimports += [
    "fitz",                 # PyMuPDF
    "docx",                 # python-docx
    "pptx",                 # python-pptx
    "openpyxl",
    "xlrd",
    "win32com",
    "win32com.client",
    "pythoncom",
    "pywintypes",
    "tkinter",
]
hiddenimports += collect_submodules("google")

block_cipher = None

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Translator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,            # GUI 程式，不要黑色命令視窗
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="Translator",
)
