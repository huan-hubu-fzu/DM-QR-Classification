@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

if not exist "results" mkdir "results"
set "LATEST=results\latest"

if exist "%LATEST%" (
    dir /a /b "%LATEST%" 2>nul | findstr . >nul
    if not errorlevel 1 (
        for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%i"
        set "ARCHIVE=latest_!TS!"
        if exist "results\!ARCHIVE!" set "ARCHIVE=latest_!TS!_%RANDOM%"
        ren "%LATEST%" "!ARCHIVE!"
        echo Archived previous latest result to results\!ARCHIVE!
    ) else (
        rd "%LATEST%" >nul 2>nul
    )
)

mkdir "%LATEST%"
mkdir "%LATEST%\main"
mkdir "%LATEST%\logs"
mkdir "%LATEST%\optional_compare"
(
    echo result_run=latest
    echo version=pathA_v2_8_stem_vecq30_stage1_v27_stage2_old_w16_stage3_base
    echo created_at=%DATE% %TIME%
    echo project_dir=%CD%
    echo default_TB_STEM_KERNEL=vecq30
    echo default_TB_CONVBITS_KERNEL=w16
    echo default_TB_STAGE2_CONVBITS_KERNEL=old_w16
    echo default_TB_STAGE3_CONVBITS_KERNEL=baseline
    echo default_TB_STAGE1_FIXED_KERNEL=baseline
) > "%LATEST%\logs\run_info.txt"

echo New result dir: %CD%\%LATEST%
echo Main outputs : %CD%\%LATEST%\main
echo Logs         : %CD%\%LATEST%\logs
endlocal
