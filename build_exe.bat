@echo off
rem Builds dist\BillBook.exe - a single file you can copy to any Windows PC (no Python needed there).
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller || goto :error
python -m PyInstaller --noconfirm --clean --onefile --windowed --name BillBook ^
  --icon billbook\assets\billbook.ico ^
  --add-data "billbook\assets;billbook\assets" ^
  main.py || goto :error
echo.
echo Done. Your app is at: %~dp0dist\BillBook.exe
goto :eof
:error
echo Build failed.
exit /b 1
