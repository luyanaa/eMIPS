@rem Assembly sources
@rem
@rem dont use "for" else it wont stop
@rem
call compile4 t1
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t2
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t3
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t4
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%

set mips_version=mips4
call compile4 t5
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
set mips_version=mips2

call compile4 t6
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t7
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t8
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 t9
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 ta
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 tb
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 techo
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call compile4 tint
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%

@rem C sources
@rem
call c_compile4 ctimer
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 ctint
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 neg1
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 jf
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 pload
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 pload_noint
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 pmt
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 snake
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tdiv
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tdiv2
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tdown
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tflash
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tgpio
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 thfs
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 thfs1
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 thfs2
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tprintf
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 treset
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tsb
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tsysace
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tthreads
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tth1
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tusart
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 tusart1
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%

@rem Mixed C/assembly tests
call c_compile4 ext_test ext_test_s
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 mmldiv64_test2 mmldiv64_test_s
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
call c_compile4 treturn treturn_s
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%

@rem Windows sources
@rem
cl win_thfs.c
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%
cl win_testit.c
@if %ERRORLEVEL% GTR 0 exit /b %ERRORLEVEL%

@echo ""
@echo All tests recompiled ok
@echo ""

