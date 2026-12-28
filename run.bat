@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" call :install || goto :fail
if not exist "models\ner_transformer\config.json" ".venv\Scripts\python.exe" -m veilindex.cli setup || goto :fail
echo VeilIndex is starting at http://localhost:8501  (press Ctrl+C to stop)
start "" /b cmd /c "timeout /t 6 /nobreak >nul & start http://localhost:8501"
".venv\Scripts\python.exe" -m streamlit run app.py --server.port 8501
exit /b %errorlevel%

:install
echo First run: creating an isolated Python environment. This downloads about 1.5 GB of packages.
py -3.12 -m venv .venv || (echo Python 3.12 is required: https://www.python.org/downloads/ & exit /b 1)
".venv\Scripts\python.exe" -m pip install --upgrade pip || exit /b 1
".venv\Scripts\python.exe" -m pip install -r requirements.txt || exit /b 1
exit /b 0

:fail
echo Setup did not finish. The message above says why.
pause
exit /b 1
