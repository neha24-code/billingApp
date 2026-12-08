@echo off
rem Puts a BillBook shortcut (with its icon) on your desktop and in the Start menu.
rem Uses dist\BillBook.exe if you have built it, otherwise starts the app with Python.
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d = (Get-Location).Path; $ico = Join-Path $d 'billbook\assets\billbook.ico';" ^
  "$exe = Join-Path $d 'dist\BillBook.exe';" ^
  "if (Test-Path $exe) { $target = $exe; $args = '' } else { $target = (Get-Command pythonw.exe -ErrorAction Stop).Source; $args = '\"' + (Join-Path $d 'main.py') + '\"' };" ^
  "$sh = New-Object -ComObject WScript.Shell;" ^
  "foreach ($dir in @([Environment]::GetFolderPath('Desktop'), [Environment]::GetFolderPath('Programs'))) {" ^
  "  $l = $sh.CreateShortcut((Join-Path $dir 'BillBook.lnk')); $l.TargetPath = $target; $l.Arguments = $args;" ^
  "  $l.WorkingDirectory = $d; $l.IconLocation = $ico; $l.Description = 'BillBook - GST billing'; $l.Save() };" ^
  "Write-Host 'Shortcut added to your desktop and Start menu.'" || goto :error
goto :eof
:error
echo Could not create the shortcut.
exit /b 1
