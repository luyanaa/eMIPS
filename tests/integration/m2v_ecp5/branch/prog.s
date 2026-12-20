        .set noreorder
        .set noat
        .text
        .globl _start
_start:
        lui   $sp, 0x8000
        addiu $sp, $sp, 0x700
        li    $t0, 0x83
        mtc0  $t0, $16
        li    $a0, 100
        li    $a1, 23
        jal   testfunc
        nop
        li    $t1, 123
        bne   $v0, $t1, fail
        nop
        lui   $a0, %hi(passmsg)
        jal   putstr
        addiu $a0, $a0, %lo(passmsg)
        b     .
        nop

testfunc:
        addu  $v0, $a0, $a1
        jr    $ra
        nop

putstr:
        lbu   $t2, 0($a0)
        beq   $t2, $zero, putdone
        addiu $a0, $a0, 1
wait_tx:
        lui   $t0, 0xfff9
        lw    $t3, 0x14($t0)
        andi  $t3, $t3, 2
        beq   $t3, $zero, wait_tx
        nop
        sw    $t2, 0x1c($t0)
        b     putstr
        nop
putdone:
        jr    $ra
        nop

fail:
        lui   $a0, %hi(failmsg)
        jal   putstr
        addiu $a0, $a0, %lo(failmsg)
fail_loop:
        b     fail_loop
        nop

        .data
passmsg:
        .asciz "TEST PASSED SUCCESSFULLY\n"
failmsg:
        .asciz "TEST FAILED\n"
