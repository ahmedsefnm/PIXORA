@echo off
setlocal
cd /d "%~dp0"
if not defined QTDIR (
  echo Set QTDIR to your Qt 6 MSVC 2022 x64 installation directory first.
  echo Example: set QTDIR=C:\Qt\6.8.3\msvc2022_64
  exit /b 1
)
where cmake >nul 2>&1 || (echo CMake is required.& exit /b 1)
set "PYTHON="
if exist "%LOCALAPPDATA%\Python\pythoncore-3.13-64\python.exe" set "PYTHON=%LOCALAPPDATA%\Python\pythoncore-3.13-64\python.exe"
if not defined PYTHON if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PYTHON=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PYTHON set "PYTHON=py -3.13"
%PYTHON% -c "import sys; raise SystemExit(0 if sys.version_info[:2] == (3, 13) else 1)" >nul 2>&1 || (echo Python 3.13 is required.& exit /b 1)
where cl >nul 2>&1 || (echo Run this from a Visual Studio 2022 x64 developer prompt.& exit /b 1)
%PYTHON% -m pip install --upgrade pyinstaller python-vlc || exit /b 1
if exist "native-ui\build-runtime" rmdir /s /q "native-ui\build-runtime"
if not exist "native-ui\build-runtime" mkdir "native-ui\build-runtime"
if not exist "build-pyinstaller" mkdir "build-pyinstaller"
if not exist "build-setup" mkdir "build-setup"
%PYTHON% -m PyInstaller --noconfirm --clean --onefile --noconsole --hidden-import=vlc --name PIXORARuntime --distpath "native-ui\build-runtime" --workpath "build-pyinstaller" --specpath "build-pyinstaller" LinkToVLC.py || exit /b 1
cmake -S native-ui -B build-native -G "NMake Makefiles" -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH="%QTDIR%" || exit /b 1
cmake --build build-native --config Release || exit /b 1
if exist native rmdir /s /q native
"%QTDIR%\bin\windeployqt.exe" --release --no-translations --compiler-runtime --dir native "build-native\PIXORA.exe" || exit /b 1
copy /y "build-native\PIXORA.exe" "native\PIXORA.exe" >nul || exit /b 1
set "VC_CRT="
for /d %%V in ("%VCINSTALLDIR%Redist\MSVC\14.*") do if exist "%%V\x64\Microsoft.VC143.CRT\msvcp140.dll" set "VC_CRT=%%V\x64\Microsoft.VC143.CRT"
if not defined VC_CRT (echo Visual C++ runtime files were not found.& exit /b 1)
for %%F in ("%VC_CRT%\*.dll") do copy /y "%%~fF" "native\" >nul || exit /b 1
%PYTHON% -m PyInstaller --noconfirm --clean --onefile --noconsole --name PIXORA_Setup --icon "%CD%\native-ui\app.ico" --add-data "..\native;native" --add-data "..\extension;extension" --add-data "..\native-ui\app.ico;assets" --add-data "..\native-ui\build-runtime\PIXORARuntime.exe;runtime" --workpath "build-setup" --specpath "build-setup" Setup.py || exit /b 1
if exist "native-ui\build-runtime" rmdir /s /q "native-ui\build-runtime"
if exist "dist\PIXORA_Backend.exe" del /f /q "dist\PIXORA_Backend.exe"
if exist "dist\PIXORA.exe" del /f /q "dist\PIXORA.exe"
if exist "PIXORA_Backend.spec" del /f /q "PIXORA_Backend.spec"
echo Installer ready: dist\PIXORA_Setup.exe

