@echo off
setlocal

cd /d "%~dp0"

if "%~1"=="" goto usage
if /I "%~1"=="install" goto install
if /I "%~1"=="start" goto start
if /I "%~1"=="restart" goto restart
if /I "%~1"=="stop" goto stop
if /I "%~1"=="delete" goto delete
if /I "%~1"=="logs" goto logs
if /I "%~1"=="status" goto status
if /I "%~1"=="save" goto save
goto usage

:install
echo [PM2] Installing PM2 globally...
call npm install -g pm2
if errorlevel 1 goto fail
echo [PM2] Installation complete.
goto end

:start
echo [PM2] Starting apps from ecosystem.config.cjs...
call pm2 start ecosystem.config.cjs
if errorlevel 1 goto fail
call pm2 save
echo [PM2] Started and saved.
goto end

:restart
call pm2 restart ecosystem.config.cjs
if errorlevel 1 goto fail
goto end

:stop
call pm2 stop ecosystem.config.cjs
if errorlevel 1 goto fail
goto end

:delete
call pm2 delete ecosystem.config.cjs
if errorlevel 1 goto fail
goto end

:logs
call pm2 logs
goto end

:status
call pm2 status
goto end

:save
call pm2 save
if errorlevel 1 goto fail
goto end

:usage
echo.
echo Usage:
echo   pm2_control.bat install
echo   pm2_control.bat start
echo   pm2_control.bat restart
echo   pm2_control.bat stop
echo   pm2_control.bat delete
echo   pm2_control.bat status
echo   pm2_control.bat logs
echo   pm2_control.bat save
echo.
goto end

:fail
echo.
echo [ERROR] PM2 command failed.
exit /b 1

:end
