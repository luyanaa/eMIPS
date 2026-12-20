        .set noreorder
        .set noat
        .text
        .globl _start
_start:
        lui   $sp, 0x8000
        addiu $sp, $sp, 0x700
        li    $t0, 0x83
        mtc0  $t0, $16
        lui   $a0, %hi(dat)
        addiu $a0, $a0, %lo(dat)
        beq   $zero, $zero, testblock
        nop
testblock:
        lw    $v0, 0($a0)
        addiu $v0, $v0, 12
        sw    $v0, 4($a0)
        bne   $zero, $zero, fail
        nop
afterblock:
        lw    $t2, 4($a0)
        li    $t1, 17
        bne   $v0, $t1, fail
        nop
        bne   $t2, $t1, fail
        nop
        lui   $a0, %hi(passmsg)
        jal   putstr
        addiu $a0, $a0, %lo(passmsg)
        b     .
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
dat:
        .word 5
        .word 0
passmsg:
        .asciz "TEST PASSED SUCCESSFULLY\n"
failmsg:
        .asciz "TEST FAILED\n"
