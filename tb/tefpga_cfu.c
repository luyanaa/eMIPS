/* tefpga_cfu.c -- end-to-end M3 test on the eMIPS ASIC core:
 *
 *   1. Program the 8x8 FABulous fabric with the efpga_cfu_alu bitstream
 *      through the EXT_CONFIG MMIO peripheral at 0xFFEE1000 (the loader
 *      instantiated inside memory_controller).
 *   2. Enable and load extension0 (ext0_efpga_bridge), then execute the
 *      custom opcode 0x1E CFU instructions (add/xor/and/or) and compare the
 *      results written back to $v0 against software-computed values.
 *
 * The bitstream is embedded as a byte array from cfu_bitstream.h, which the
 * simulation driver generates from rtl/asic/fabulous/user_design/efpga_cfu_alu.bin
 * into the mmchain staging directory before building this test.
 */
#include "print.h"
#include <mips\ml40x.h>
#include "cfu_bitstream.h"

#define EFPGA_CFG_BASE   0xFFEE1000u
#define EFPGA_CFG_CTRL   ((volatile UINT32 *)(EFPGA_CFG_BASE + 0x00))
#define EFPGA_CFG_STATUS ((volatile UINT32 *)(EFPGA_CFG_BASE + 0x04))
#define EFPGA_CFG_FADDR  ((volatile UINT32 *)(EFPGA_CFG_BASE + 0x08))
#define EFPGA_CFG_DATA   ((volatile UINT32 *)(EFPGA_CFG_BASE + 0x0c))
#define EFPGA_CFG_COMMIT ((volatile UINT32 *)(EFPGA_CFG_BASE + 0x10))

#define EFPGA_ROWS 6

extern void loadext0(void);
extern void unloadext0(void);
extern void enableext0(void);
extern void disableext0(void);
extern void enableclkext0(void);
extern void disableclkext0(void);
extern UINT32 efpga_add(UINT32 a0, UINT32 a1);
extern UINT32 efpga_xor(UINT32 a0, UINT32 a1);
extern UINT32 efpga_and(UINT32 a0, UINT32 a1);
extern UINT32 efpga_or(UINT32 a0, UINT32 a1);

static UINT32 bs_word(UINT32 widx)
{
    UINT32 i = 4 * widx;
    return ((UINT32)cfu_bitstream[i] << 24) |
           ((UINT32)cfu_bitstream[i + 1] << 16) |
           ((UINT32)cfu_bitstream[i + 2] << 8) |
           ((UINT32)cfu_bitstream[i + 3]);
}

static void report_cfu(char *name, UINT32 got, UINT32 exp, int *errors)
{
    Puts("  cfu ");
    Puts(name);
    Puts(" got=0x");
    PutWord(got);
    Puts(" exp=0x");
    PutWord(exp);
    if (got != exp) {
        Puts(" MISMATCH\n");
        (*errors)++;
    } else {
        Puts(" ok\n");
    }
}

void main(char *StackPointer)
{
    UINT32 nwords, nframes, word_idx, status, expect_words;
    UINT32 frame_idx, row_idx;
    UINT32 a, b, got;
    int errors = 0;

    Puts("tefpga_cfu: eFPGA EXT_CONFIG + extension0 CFU end-to-end test\n");

    nwords = (CFU_BITSTREAM_LEN + 3) / 4;
    nframes = (nwords - 6) / (EFPGA_ROWS + 1);

    Puts("programming fabric: ");
    PutWord(nframes);
    Puts(" frames\n");

    /* EXT_CONFIG: enable + fabric_resetn + auto_sync (0xD), then frames. */
    *EFPGA_CFG_CTRL = 0x0000000Du;
    word_idx = 5;
    for (frame_idx = 0; frame_idx < nframes; frame_idx++) {
        *EFPGA_CFG_FADDR = bs_word(word_idx);
        word_idx++;
        for (row_idx = 0; row_idx < EFPGA_ROWS; row_idx++) {
            *EFPGA_CFG_DATA = bs_word(word_idx);
            word_idx++;
        }
    }
    *EFPGA_CFG_COMMIT = 0;

    status = *EFPGA_CFG_STATUS;
    expect_words = 1 + nframes * (EFPGA_ROWS + 1) + 1;
    Puts("loader status=0x");
    PutWord(status);
    Puts("\n");
    if ((status & 1u) != 0 || (status & 4u) == 0 || (status & 8u) == 0 ||
        (status & 16u) != 0 || (status >> 16) != expect_words) {
        Puts("ERROR: loader final STATUS mismatch\n");
        errors++;
    } else {
        Puts("fabric configured\n");
    }

    /* Enable + load extension0 (releases the fabric CFU reset through LDEXT). */
    enableclkext0();
    loadext0();
    enableext0();
    Puts("extension0 loaded, running CFU ops\n");

    a = 0x12345678u;
    b = 0x9ABCDEF0u;

    got = efpga_add(a, b);
    report_cfu("add", got, a + b, &errors);

    got = efpga_xor(a, b);
    report_cfu("xor", got, a ^ b, &errors);

    got = efpga_and(a, b);
    report_cfu("and", got, a & b, &errors);

    got = efpga_or(a, b);
    report_cfu("or", got, a | b, &errors);

    /* Second round with operand values produced by the first round. */
    a = 0x00000001u;
    b = 0xFFFFFFFFu;
    got = efpga_add(a, b);
    report_cfu("add2", got, a + b, &errors);
    got = efpga_or(0xDEADBEEFu, 0x01020304u);
    report_cfu("or2", got, 0xDEADBEEFu | 0x01020304u, &errors);

    disableext0();
    unloadext0();
    disableclkext0();

    if (errors == 0) {
        Puts("TEST PASSED SUCCESSFULLY\n");
    } else {
        Puts("TEST FAILED\n");
    }

    for (;;) {
        ;
    }
}
