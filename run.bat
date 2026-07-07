@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Creating virtual environment...
    python -m venv .venv
    if errorlevel 1 goto :fail
    .venv\Scripts\python.exe -m pip install -r requirements.txt
    if errorlevel 1 goto :fail
)
rem Anaconda based venvs need the base OpenSSL DLLs on PATH, or streamlit cannot import ssl.
for /f "delims=" %%i in ('.venv\Scripts\python.exe -c "import sys,os;print(os.path.join(sys.base_prefix,'Library','bin'))"') do set "SSLBIN=%%i"
if exist "%SSLBIN%" set "PATH=%SSLBIN%;%PATH%"
echo Starting Risk Radar at http://localhost:8501
.venv\Scripts\streamlit.exe run app.py --server.port 8501
if errorlevel 1 goto :fail
goto :eof

:fail
echo.
echo Startup failed. Try:
echo   .venv\Scripts\activate
echo   pip install -r requirements.txt
echo   streamlit run app.py
pause
