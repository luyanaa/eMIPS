@echo Compiling %1.s ...
@setlocal

@rem Can override this
if X%mips_version% == X set mips_version=mips2

@set CC_DIR=%MMLITE_SDK%\tools\emips
@set path=%CC_DIR%\bin;%path%
@set GCC_EXEC_PREFIX=%CC_DIR%\bin
@set AS=%CC_DIR%\bin\as.exe
@set CPRE=%CC_DIR%\bin\gcc.exe
@set LD=%CC_DIR%\bin\ld.exe
@set LINKSCRIPT=%CC_DIR%\bin\emips.x
@set OCP=%CC_DIR%\bin\objcopy.exe
@set DUMP=%CC_DIR%\bin\objdump.exe

@set INCLUDE=%MMLITE_SDK%\include

%CPRE% -I %INCLUDE% -E -x c %1.s > %1.ss
%AS% -%mips_version% -g -G 0 --trap -o %1.o %1.ss
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
@del %1
%LD% -T %LINKSCRIPT% -Ttext 80000000 -estart -d -O -S -o %1 %1.o
%DUMP% --disassemble-all %1
@del %1.bin
%OCP% -O binary %1 %1.bin
@rem %DUMP% -EB -b binary -m mips --disassemble-all %1.bin

