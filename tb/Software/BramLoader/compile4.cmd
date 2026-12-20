@echo Compiling %1.s ...
@setlocal

@set CC_DIR=%MMLITE_SDK%\tools\emips
@set path=%CC_DIR%\bin;%path%
@set GCC_EXEC_PREFIX=%CC_DIR%\bin
@set AS=%CC_DIR%\bin\as.exe
@set CPRE=%CC_DIR%\bin\gcc.exe
@set LD=%CC_DIR%\bin\ld.exe
@set LINKSCRIPT=%CC_DIR%\bin\emips.x
@set OCP=%CC_DIR%\bin\objcopy.exe
@set DUMP=%CC_DIR%\bin\objdump.exe
@set NM=%CC_DIR%\bin\nm.exe

@set INCLUDE=%MMLITE_SDK%\include

@del %1.bin
%CPRE% -I %INCLUDE% -E -x c %1.s > %1.ss
%AS% -mips2 -g -G 0 --trap -o %1.o %1.ss
%LD% -T %LINKSCRIPT% -estart -d -O -S -o %1 %1.o
@rem This also chops off the crud in the .data section
%OCP% -O binary --remove-section=.data %1 %1.bin

%DUMP% -EB -b binary -m mips --disassemble-all %1.bin
%NM% -n %1
bin2coe %1.bin %1.coe swap
@endlocal
