@echo off
setlocal

if /I "%~1"=="backend" goto backend
if /I "%~1"=="frontend" goto frontend
if /I "%~1"=="openui" goto openui

echo ============================================
echo Starting Backend + Frontend
echo ============================================

start "Backend API" cmd /k ""%~f0" backend"
start "Frontend UI" cmd /k ""%~f0" frontend"

echo.
echo Backend:  http://127.0.0.1:8000
echo Frontend: http://localhost:5173
echo.
exit

:backend
cd /d "%~dp0backend_apis" || goto fail
if not exist "venv\Scripts\python.exe" (
  echo [BACKEND] Creating venv...
  python -m venv venv || goto fail
)
call "venv\Scripts\activate.bat" || goto fail
if not exist ".deps_installed" (
  echo [BACKEND] Installing requirements...
  pip install -r requirements.txt || goto fail
  type nul > ".deps_installed"
)
if not exist ".env" (
  echo [BACKEND] Creating .env from example.env...
  copy /Y "example.env" ".env" >nul || goto fail
)
echo [BACKEND] Starting uvicorn...
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
goto end

:frontend
cd /d "%~dp0frontend" || goto fail
if not exist "node_modules" (
  echo [FRONTEND] Installing npm packages...
  npm install || goto fail
)
start "" cmd /c ""%~f0" openui"
echo [FRONTEND] Starting Vite...
npm run dev
goto end

:openui
timeout /t 12 /nobreak >nul
set "UI_URL=http://localhost:5173"
set "CHROME_64=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
set "CHROME_32=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
set "CHROME_USER=%LocalAppData%\Google\Chrome\Application\chrome.exe"
if exist "%CHROME_64%" (
  start "" "%CHROME_64%" --new-window "%UI_URL%"
  goto end
)
if exist "%CHROME_32%" (
  start "" "%CHROME_32%" --new-window "%UI_URL%"
  goto end
)
if exist "%CHROME_USER%" (
  start "" "%CHROME_USER%" --new-window "%UI_URL%"
  goto end
)
start "" explorer "%UI_URL%"
goto end

:fail
echo.
echo [ERROR] Startup command failed in %cd%
echo [ERROR] Check that Python/Node are installed and in PATH.
pause

:end
