@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
rem SUBST refuses occupied drive letters, including mappings not visible to IF EXIST.
rem Only a mapping successfully created by this invocation may be removed.
set "CAMERA_DRIVE="
for %%L in (R S T U V W X Y Z Q P O N M L K J I H G F E) do call :TRY_MAP %%L
if not defined CAMERA_DRIVE (
  echo [FAIL] No free drive letter could be mapped. Existing drives were preserved.
  pause
  exit /b 1
)
echo [INFO] Temporary hardware drive: %CAMERA_DRIVE%:
pushd "%CAMERA_DRIVE%:\"
if errorlevel 1 goto :MAP_FAILED
call "%CAMERA_DRIVE%:\RUN_ALL_SIM_VIVADO_FPGA.bat"
set "RESULT=%ERRORLEVEL%"
popd
subst %CAMERA_DRIVE%: /d
if not "%RESULT%"=="0" exit /b %RESULT%
call "%~dp0RUN_CAMERA.bat"
exit /b %ERRORLEVEL%

:MAP_FAILED
subst %CAMERA_DRIVE%: /d
echo [FAIL] Could not enter the temporary drive.
pause
exit /b 1

:TRY_MAP
if defined CAMERA_DRIVE exit /b 0
if exist %1:\ exit /b 0
subst %1: "%~dp0hardware" >nul 2>&1
if errorlevel 1 exit /b 0
set "CAMERA_DRIVE=%1"
exit /b 0
