@echo off
setlocal EnableExtensions DisableDelayedExpansion

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..") do set "COMFY_ROOT=%%~fI"
set "MODELS_ROOT=%COMFY_ROOT%\models"
set "PYTHON_EXE="
set "PYTHON_ARGS="
set "INSTALL_DEPS=1"
set "MODEL_ACTION=check"
set "MODEL_PROFILE=h3-all"
set "PAUSE_AT_END=1"
set "SHOW_HELP=0"
set "DEPS_SKIPPED_BUSY=0"

call :parse_args %*
if errorlevel 1 goto :fail
if "%SHOW_HELP%"=="1" goto :help

for %%I in ("%COMFY_ROOT%") do set "COMFY_ROOT=%%~fI"
for %%I in ("%MODELS_ROOT%") do set "MODELS_ROOT=%%~fI"

echo.
echo ============================================================================
echo   Geekatplay Video Editor Suite v2 - Idempotent Installer / Updater
echo   MiniMax H3, 8GB Low-VRAM, LTX-2.5 ^& Master Workflow Catalog
echo ============================================================================
echo   ComfyUI root : %COMFY_ROOT%
echo   Models root  : %MODELS_ROOT%
echo   Model mode   : %MODEL_ACTION% (%MODEL_PROFILE%)
echo ============================================================================

call :find_python
if errorlevel 1 goto :fail
echo.
echo Using Python:
call echo   %%PYTHON_EXE%% %%PYTHON_ARGS%%

if "%INSTALL_DEPS%"=="1" (
    call :install_lightweight_deps
    if errorlevel 1 goto :fail
)

if "%MODEL_ACTION%"=="none" goto :finish
echo.
echo Running setup_models.py...
if "%MODEL_ACTION%"=="download" (
    call :run_python "%SCRIPT_DIR%setup_models.py" --models-root "%MODELS_ROOT%" --profile "%MODEL_PROFILE%" --download
) else (
    call :run_python "%SCRIPT_DIR%setup_models.py" --models-root "%MODELS_ROOT%" --profile "%MODEL_PROFILE%"
)
if errorlevel 1 goto :fail

:finish

echo.
if "%DEPS_SKIPPED_BUSY%"=="1" (
    echo Finished with warning: Python was busy (ComfyUI running), so pip installs were skipped.
    echo Close ComfyUI and run: install_or_update.bat --deps-only
) else (
    echo Done! Restart ComfyUI and click "Templates" in the top action bar.
)
goto :done

:help
echo.
echo Usage: install_or_update.bat [options]
echo.
echo Default behavior:
echo   1. Detects ComfyUI embedded Python / .venv (never downgrades PyTorch/CUDA).
echo   2. Installs lightweight deps (requirements.txt, huggingface_hub, psutil).
echo   3. Audits installed MiniMax H3 / LTX-2.5 models and SageAttention status (no downloads).
echo.
echo Options:
echo   --deps-only          Install lightweight Python deps only.
echo   --check-only         Check all models and environment; no pip installs, no downloads.
echo   --download-h3        Download missing MiniMax H3 24GB + 8GB models.
echo   --download-h3-8gb    Download missing MiniMax H3 8GB Low-VRAM models only.
echo   --download-ltx25     Download missing LTX-2.5 models (requires HF gated auth).
echo   --download-all       Download all missing H3 + LTX-2.5 models.
echo   --models-root PATH   Override ComfyUI models directory.
echo   --python PATH        Use a specific Python executable.
echo   --no-pause           Exit immediately without pause prompt.
echo   --help               Show this help text.
goto :done

:fail
echo.
echo install_or_update.bat did not complete successfully.
if "%PAUSE_AT_END%"=="1" pause
exit /b 1

:done
if "%PAUSE_AT_END%"=="1" pause
exit /b 0

:parse_args
if "%~1"=="" exit /b 0
if /I "%~1"=="--help" ( set "SHOW_HELP=1" & shift & goto :parse_args )
if /I "%~1"=="--no-pause" ( set "PAUSE_AT_END=0" & shift & goto :parse_args )
if /I "%~1"=="--deps-only" ( set "MODEL_ACTION=none" & shift & goto :parse_args )
if /I "%~1"=="--check-only" ( set "INSTALL_DEPS=0" & set "MODEL_ACTION=check" & set "MODEL_PROFILE=all" & shift & goto :parse_args )
if /I "%~1"=="--download-h3" ( set "MODEL_ACTION=download" & set "MODEL_PROFILE=h3-all" & shift & goto :parse_args )
if /I "%~1"=="--download-h3-8gb" ( set "MODEL_ACTION=download" & set "MODEL_PROFILE=h3-8gb" & shift & goto :parse_args )
if /I "%~1"=="--download-ltx25" ( set "MODEL_ACTION=download" & set "MODEL_PROFILE=ltx25" & shift & goto :parse_args )
if /I "%~1"=="--download-all" ( set "MODEL_ACTION=download" & set "MODEL_PROFILE=all" & shift & goto :parse_args )
if /I "%~1"=="--models-root" (
    if "%~2"=="" ( echo ERROR: --models-root requires a path. & exit /b 1 )
    set "MODELS_ROOT=%~2" & shift & shift & goto :parse_args
)
if /I "%~1"=="--python" (
    if "%~2"=="" ( echo ERROR: --python requires a path. & exit /b 1 )
    set "PYTHON_EXE=%~2" & set "PYTHON_ARGS=" & shift & shift & goto :parse_args
)
echo ERROR: Unknown option %~1
exit /b 1

:find_python
if defined PYTHON_EXE (
    if exist "%PYTHON_EXE%" exit /b 0
    where "%PYTHON_EXE%" >nul 2>nul
    if not errorlevel 1 exit /b 0
    echo ERROR: Python executable not found: %PYTHON_EXE%
    exit /b 1
)
for %%I in ("%COMFY_ROOT%\python_embeded\python.exe") do if exist "%%~fI" set "PYTHON_EXE=%%~fI"
if defined PYTHON_EXE exit /b 0
for %%I in ("%COMFY_ROOT%\..\python_embeded\python.exe") do if exist "%%~fI" set "PYTHON_EXE=%%~fI"
if defined PYTHON_EXE exit /b 0
for %%I in ("%COMFY_ROOT%\.venv\Scripts\python.exe") do if exist "%%~fI" set "PYTHON_EXE=%%~fI"
if defined PYTHON_EXE exit /b 0
where python >nul 2>nul
if not errorlevel 1 ( set "PYTHON_EXE=python" & exit /b 0 )
echo ERROR: No Python executable found.
exit /b 1

:run_python
"%PYTHON_EXE%" %PYTHON_ARGS% %*
exit /b %errorlevel%

:install_lightweight_deps
echo.
echo Checking lightweight Python dependencies (PyTorch/CUDA will NOT be modified)...
if exist "%PYTHON_EXE%" (
    powershell -NoProfile -Command "$ErrorActionPreference='SilentlyContinue'; $p=[System.IO.Path]::GetFullPath('%PYTHON_EXE%'); $n=@(Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -eq $p }).Count; if ($n -gt 0) { exit 2 } else { exit 0 }"
    if errorlevel 2 (
        echo WARNING: Selected Python is currently in use (ComfyUI running). Skipping pip installs.
        set "DEPS_SKIPPED_BUSY=1"
        exit /b 0
    )
)

call :run_python -m pip install --upgrade-strategy only-if-needed -r "%SCRIPT_DIR%requirements.txt" huggingface_hub psutil
if errorlevel 1 (
    echo ERROR: Failed to install lightweight Python packages.
    exit /b 1
)
exit /b 0
