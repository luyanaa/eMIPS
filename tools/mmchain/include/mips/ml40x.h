/* Clean-room compatibility register/peripheral map for the eMIPS ML401-style
 * peripheral set, reconstructed from the RTL address/bit parameters and the
 * test sources.  Values match the hardware windows used by the Phase A/B RTL.
 *
 * This header is included by both C and preprocessed assembly sources.
 */
#ifndef ML40X_H
#define ML40X_H

/* Peripheral default configuration addresses (see memory_controller.v). */
#define SRAM_0_DEFAULT_ADDRESS                0xfffd0000
#define DDRAM_DEFAULT_ADDRESS                 0xfffc0000
#define FLASH_0_DEFAULT_ADDRESS               0xfffb0000
#define INTERRUPT_CONTROLLER_DEFAULT_ADDRESS  0xfffa0000
#define USART_DEFAULT_ADDRESS                 0xfff90000
#define TIMER_DEFAULT_ADDRESS                 0xfff80000
#define WATCHDOG_DEFAULT_ADDRESS              0xfff70000
#define GPIO_DEFAULT_ADDRESS                  0xfff60000
#define IDE_DEFAULT_ADDRESS                   0xfff50000
#define LCD_DEFAULT_ADDRESS                   0xfff40000
#define PS2_DEFAULT_ADDRESS                   0xfff30000
#define VGA_DEFAULT_ADDRESS                   0xfff20000
#define ETHERNET_DEFAULT_ADDRESS              0xfff10000
#define POWER_MGR_DEFAULT_ADDRESS             0xfff00000
#define AC97_DEFAULT_ADDRESS                  0xffef0000
/* BRAM memory window (bootloader entry after a test completes).  The BRAM
 * controller configuration block itself is at 0xffdf0000. */
#define BRAM_DEFAULT_ADDRESS                  0xffff0000
#define BRAM_CONTROLLER_DEFAULT_ADDRESS       0xffdf0000
#define EXTENSION_CONTROLLER_DEFAULT_ADDRESS  0xffee0000

/* Peripheral Mapping Table tags. */
#define PMTTAG_BRAM                   0
#define PMTTAG_PMT                    1
#define PMTTAG_SRAM                   2
#define PMTTAG_DDRAM                  3
#define PMTTAG_FLASH                  4
#define PMTTAG_INTERRUPT_CONTROLLER   5
#define PMTTAG_USART                  6
#define PMTTAG_TIMER                  7
#define PMTTAG_WATCHDOG               8
#define PMTTAG_GPIO                   9
#define PMTTAG_SYSTEM_ACE             10
#define PMTTAG_LCD                    11
#define PMTTAG_PS2                    12
#define PMTTAG_VGA                    13
#define PMTTAG_ETHERNET               14
#define PMTTAG_AC97                   15
#define PMTTAG_POWER_MGR              16
#define PMTTAG_EXTENSION_CONTROLLER   17
#define PMTTAG_LAST_TAG_DEFINED       17
#define PMTTAG_END_OF_TABLE          0xffff

/* Interrupt controller (AIC) relative offsets and bits. */
#define AICT      0x0000
#define AICS      0x0004
#define AICRS     0x0008
#define AICEN     0x000c
#define AICEC     0x0010
#define AICSOFT   0x0014
#define AIC_TIMER                   0
#define AIC_TIMER_BIT               (1u << 0)
#define AIC_GPIO_BIT                (1u << 2)
#define AIC_WATCHDOG_BIT            (1u << 3)
#define AIC_SYSTEM_ACE_BIT          (1u << 4)
#define AIC_ETHERNET_BIT            (1u << 5)
#define AIC_PS2_BIT                 (1u << 6)
#define AIC_AC97_BIT                (1u << 7)
#define AIC_SRAM_BIT                (1u << 8)
#define AIC_USART                   9
#define AIC_USART_BIT               (1u << 9)
#define AIC_EXTENSION_CONTROLLER_BIT (1u << 10)

/* USART relative offsets and register fields. */
#define USARTT     0x0000
#define USARTST    0x0014
#define USARTRX    0x0018
#define USARTTX    0x001c
#define USARTC     0x0004
#define USARTIE    0x0008
#define USARTID    0x000c
#define USARTIM    0x0010
#define USARTBD    0x0020
#define USARTTO    0x0024

#define USI_RXRDY    (1u << 0)
#define USI_TXRDY    (1u << 1)
#define USI_RXBRK    (1u << 2)
#define USI_ENDRX    (1u << 3)
#define USI_ENDTX    (1u << 4)
#define USI_OVRE     (1u << 5)
#define USI_FRAME    (1u << 6)
#define USI_PARE     (1u << 7)
#define USI_TIMEOUT  (1u << 8)
#define USI_TXEMPTY  (1u << 9)

#define USC_CLKDIV_4 (2u << 24)
#define USC_CLKDIV_1 (0u << 24)
#define USC_BPC_8    (3u << 22)
#define USC_BPC_7    (2u << 22)
#define USC_NONE     (4u << 19)
#define USC_EVEN     (0u << 19)
#define USC_ODD      (1u << 19)
#define USC_1STOP    (0u << 28)
#define USC_15STOP   (1u << 28)
#define USC_2STOP    (2u << 28)
#define USC_RXEN     (1u << 4)
#define USC_TXEN     (1u << 6)
#define USC_RSTSTA   (1u << 8)
#define USC_STPBRK   (1u << 10)

/* Timer counter relative offsets and bits. */
#define TCCT_ENABLE       (1u << 0)
#define TCCT_INT_ENABLE   (1u << 1)
#define TCCT_RESET        (1u << 4)
#define TCCT_INTERRUPT    (1u << 8)

/* GPIO relative offsets. */
#define PIOT       0x0000
#define PIOEN      0x0004
#define PIOOD      0x0010
#define PIOPS      0x001c
#define GPIO_OFFSET_BASETAG       0x0000
#define GPIO_OFFSET_ENABLE        0x0004
#define GPIO_OFFSET_DISABLE       0x0008
#define GPIO_OFFSET_DIRECTION     0x000c
#define GPIO_OFFSET_OUTDISABLE    0x0010
#define GPIO_OFFSET_PINDATA       0x0014
#define GPIO_OFFSET_CLEARDATA     0x0018
#define GPIO_OFFSET_PINSTATUS     0x001c
#define GPIO_OFFSET_INTRSTATUS    0x0020
#define GPIO_OFFSET_INTRENABLE    0x0024
#define GPIO_OFFSET_INTRDISABLE   0x0028
#define GPIO_OFFSET_INTRTRIGGER   0x002c
#define GPIO_OFFSET_INTRNOTLEVEL  0x0030

/* SRAM/Flash/System ACE controller register offsets and fields. */
#define SRAMBT           0x0000
#define SRAMST           0x0004
#define FLASHBT          0x0000
#define FLASHST          0x0004
#define SRAMBT_TAG       0x0000ffff
#define SRAMST_BUS_32    (1u << 15)
#define SRAMST_BUS_16    (1u << 14)
#define SRAMST_BUS_8     (1u << 13)
#define SRAMST_RESET     (1u << 12)
#define SRAMST_SLEEP     (1u << 7)
#define SRAMST_CLOCK_MASK (1u << 6)
#define SRAMST_BURST_MODE (1u << 5)
#define SRAMST_BURST_ORDER (1u << 4)

#define FLASHBT_TAG      0x0000ffff
#define FLASHST_BUS_32   (1u << 15)
#define FLASHST_BUS_16   (1u << 14)
#define FLASHST_BUS_8    (1u << 13)
#define FLASHST_RESET_CONTROLLER (1u << 12)
#define FLASHST_RESET_PIN (1u << 4)

#define SAC_TAG          0x0000ffff

/* Power management controller relative offsets / bits. */
#define PMCPE       0x000c
#define PMCPC_USART (1u << 0)

/* GPIO DIP switch / LED board helpers (ULX3S Phase B switches are GPIO[3:0]). */
#define PIO_SW1_1_BIT (1u << 0)
#define PIO_SW1_2_BIT (1u << 1)
#define PIO_SW1_3_BIT (1u << 2)
#define PIO_SW1_4_BIT (1u << 3)
#define PIO_SW1_5_BIT (1u << 4)
#define PIO_SW1_6_BIT (1u << 5)
#define PIO_SW1_7_BIT (1u << 6)
#define PIO_SW1_8_BIT (1u << 7)
#define SW1_BOOT_FROM_FLASH (1u << 0)
#define SW1_BOOT_FROM_SRAM  (1u << 2)
#define LED_SHIFT 8
#define LED_MASK  0x1ff00u

/* Extension controller fields. */
#define ECC_SLOTNO            0x03000000u
#define ECC_SLOTNO_SHIFT      24
#define ECC_PRIVILEDGED       (1u << 23)
#define ECC_PER_INTR          (1u << 22)
#define ECC_WANTS_INTERRUPT   (1u << 22)
#define ECC_INT_UNLOAD        (1u << 21)
#define ECC_INT_LOAD          (1u << 20)
#define ECC_IRQ_ENABLE        (1u << 18)
#define ECC_IRQ               (1u << 17)
#define ECC_RESET             (1u << 16)
#define ECC_SIZEL             0x0000ffffu
#define ECS_TAG               0x0000ffffu
#define ECS_STATUS            0xff000000u
#define ECS_ABSENT            0x00000000u
#define ECS_CONFIG            0x01000000u
#define ECS_RUN               0x02000000u
#define ECB_BAT_VALID         0x00000001u
#define ECB_BAT               0xfffffffeu
#define EC_MAX_BATS           5

/* System ACE CompactFlash register bit definitions (legacy board test). */
#define SAC_MODE16       (1u << 0)
#define SAC_CFGLOCK      (1u << 1)
#define SAC_MPULOCK      (1u << 2)
#define SAC_CFGERROR     (1u << 3)
#define SAC_CFCERROR     (1u << 4)
#define SAC_CFDETECT     (1u << 5)
#define SAC_DATABUFRDY   (1u << 6)
#define SAC_DATABUFMODE  (1u << 7)
#define SAC_CFGDONE      (1u << 8)
#define SAC_RDYFORCFCMD  (1u << 9)
#define SAC_CFGMODEPIN   (1u << 10)
#define SAC_CFGADDRPINS  0x7u
#define SAC_CFBSY        (1u << 14)
#define SAC_CFRDY        (1u << 15)
#define SAC_CFDWF        (1u << 16)
#define SAC_CFDSC        (1u << 17)
#define SAC_CFDRQ        (1u << 18)
#define SAC_CFCORR       (1u << 19)
#define SAC_CFERR        (1u << 20)
#define SAC_CARDRESETERR (1u << 0)
#define SAC_CARDRDYERR   (1u << 1)
#define SAC_CARDREADERR  (1u << 2)
#define SAC_CARDWRITEERR (1u << 3)
#define SAC_SECTORRDYERR (1u << 4)
#define SAC_CFGADDRERR   (1u << 5)
#define SAC_CFGFAILED    (1u << 6)
#define SAC_CFGREADERR   (1u << 7)
#define SAC_CFGINSTRERR  (1u << 8)
#define SAC_CFGINITERR   (1u << 9)
#define SAC_CFBBK        (1u << 10)
#define SAC_CFUNC        (1u << 11)
#define SAC_CFIDNF       (1u << 12)
#define SAC_CFABORT      (1u << 13)
#define SAC_CFAMNF       (1u << 14)
#define SAC_BUS8         (1u << 17)
#define SAC_BUS16        (1u << 18)
#define SAC_BUS32        (1u << 19)
#define SAC_RST          (1u << 16)
#define SAC_BUFW32       (1u << 30)
#define SAC_BUFW16       (1u << 29)
#define SAC_BUFW8        (1u << 28)
#define SAC_DEBUG        (1u << 31)
#define SAC_LOCKREQ      (1u << 0)
#define SAC_FORCELOCKREQ (1u << 1)
#define SAC_FORCECFGADDR (1u << 2)
#define SAC_FORCECFGMODE (1u << 3)
#define SAC_CFGMODE      (1u << 4)
#define SAC_CFGSTART     (1u << 5)
#define SAC_CFGSEL       (1u << 6)
#define SAC_CFGRESET     (1u << 7)
#define SAC_DATABUFRDYIRQ (1u << 8)
#define SAC_ERRORIRQ     (1u << 9)
#define SAC_CFGDONEIRQ   (1u << 10)
#define SAC_RESETIRQ     (1u << 11)
#define SAC_CFGPROG      (1u << 12)
#define SAC_CFGADDRBIT   0x7u
#define SAC_CFGADDR_0 0
#define SAC_CFGADDR_1 1
#define SAC_CFGADDR_2 2
#define SAC_CFGADDR_3 3
#define SAC_CFGADDR_4 4
#define SAC_CFGADDR_5 5
#define SAC_CFGADDR_6 6
#define SAC_CFGADDR_7 7
#define SAC_SECCCNT      0x0000ffffu
#define SAC_CMD          0xffff0000u
#define SAC_CMD_RESETMEMCARD    0x00000000u
#define SAC_CMD_IDENTIFYMEMCARD 0x00010000u
#define SAC_CMD_READMEMCARDDATA 0x00030000u
#define SAC_CMD_WRITEMEMCARDDATA 0x00040000u
#define SAC_CMD_ABORT           0x00060000u
#define SAC_VERREV       0x000000ffu
#define SAC_VERMINOR     0x0000ff00u
#define SAC_VERMAJOR     0x0000f000u
#define SAC_MBRVALID     (1u << 0)
#define SAC_MBRFAT12     (1u << 1)
#define SAC_MBRFAT16     (1u << 2)
#define SAC_PBRVALID     (1u << 3)
#define SAC_PBRFAT12     (1u << 4)
#define SAC_PBRFAT16     (1u << 5)
#define SAC_CALCFAT12    (1u << 6)
#define SAC_CALCFAT16    (1u << 7)

/* C-only register/context layout (C tests include print.h for UINT types). */
#ifndef __ASSEMBLER__

/* Peripheral Mapping Table entry at 0xfffffffc; Counter-clockwise traversal. */
struct _Pmt {
    UINT16 TopOfPhysicalAddress;
    UINT16 Tag;
};
#define ThePmt ((struct _Pmt *)0xfffffffc)

struct _Sram {
    UINT32 BaseAddressAndTag;
    UINT32 Control;
};

struct _Flash {
    UINT32 BaseAddressAndTag;
    UINT32 Control;
};

struct _Aic {
    UINT32 Tag;
    UINT32 IrqStatus;
    UINT32 IrqRawStatus;
    UINT32 IrqEnable;
    UINT32 IrqEnableClear;
    UINT32 IrqSoft;
};

struct _Usart {
    UINT32 Tag;
    UINT32 Control;
    UINT32 IntrEnable;
    UINT32 IntrDisable;
    UINT32 IntrMask;
    UINT32 ChannelStatus;
    UINT32 RxData;
    UINT32 TxData;
    UINT32 Baud;
    UINT32 Timeout;
    UINT32 reserved[6];
};

struct _Tc {
    UINT32 Tag;
    UINT32 Control;
    UINT64 FreeRunning;
    UINT32 DownCounterHigh;
    UINT32 DownCounter;
    UINT32 reserved[2];
};

struct _Pio {
    UINT32 Tag;
    UINT32 Enable;
    UINT32 Disable;
    UINT32 Direction;
    UINT32 OutDisable;
    UINT32 PinData;
    UINT32 ClearData;
    UINT32 PinStatus;
    UINT32 IntrStatus;
    UINT32 IntrEnable;
    UINT32 IntrDisable;
    UINT32 IntrTrigger;
    UINT32 reserved[3];
};
#define IntrNotLevel reserved[0]

struct _Wd {
    UINT32 Tag;
    UINT32 OvflMode;
    UINT32 ClockMode;
    UINT32 Control;
    UINT32 Status;
    UINT32 reserved[3];
};

struct _Pmc {
    UINT32 Tag;
    UINT32 SystemPowerEnable;
    UINT32 SystemPowerDisable;
    UINT32 PeripheralPowerEnable;
    UINT32 PeripheralPowerDisable;
    UINT32 reserved[3];
};

struct _Ec {
    UINT32 Tag;
    UINT32 Control;
    UINT32 SlotStatusAndTag;
    UINT32 BatOrSize[EC_MAX_BATS];
};

/* System ACE CompactFlash register file (byte-addressable legacy layout). */
struct _Sac {
    UINT32 Tag;
    UINT32 Control;
    UINT32 reserved0[30];
    UINT32 BUSMODEREG;
    UINT32 STATUS;
    UINT32 ERRORREG;
    UINT32 CFGLBAREG;
    UINT32 MPULBAREG;
    UINT16 VERSIONREG;
    UINT16 SECCNTCMDREG;
    UINT32 CONTROLREG;
    UINT16 reserved1;
    UINT16 FATSTATREG;
    UINT16 DATABUFREG[128];
};

#endif /* !__ASSEMBLER__ */

/* Exception context layout shared with print.s and print.h's CXTINFO. */
#define SIZEOF_CXTINFO 144
#define TS_AT   4
#define TS_V0   8
#define TS_V1   12
#define TS_A0   16
#define TS_A1   20
#define TS_A2   24
#define TS_A3   28
#define TS_T0   32
#define TS_T1   36
#define TS_T2   40
#define TS_T3   44
#define TS_T4   48
#define TS_T5   52
#define TS_T6   56
#define TS_T7   60
#define TS_S0   64
#define TS_S1   68
#define TS_S2   72
#define TS_S3   76
#define TS_S4   80
#define TS_S5   84
#define TS_S6   88
#define TS_S7   92
#define TS_T8   96
#define TS_T9   100
#define TS_K0   104
#define TS_K1   108
#define TS_GP   112
#define TS_SP   116
#define TS_FP   120
#define TS_RA   124
#define TS_PC   128
#define TS_SR   132
#define TS_LO   136
#define TS_HI   140

#endif /* ML40X_H */
