@echo off
cd /d "%~dp0"
set TEMP=D:\temp
set TMP=D:\temp
echo ============================================
echo   AI Recruiter - Starting Streamlit App
echo ============================================
echo.
echo IMPORTANT: Use HTTP not HTTPS in your browser:
echo   http://localhost:8501
echo   http://127.0.0.1:8501
echo.
echo Do NOT close this window while using the app.
echo Press Ctrl+C here to stop the server.
echo.
pip install -r requirements.txt -q 2>nul
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
pause
