@echo off
rem Cierra el servidor local de la web premium (puerto 8763).
for /f "tokens=5" %%P in ('netstat -ano ^| findstr "127.0.0.1:8763" ^| findstr LISTENING') do taskkill /PID %%P /F >nul
