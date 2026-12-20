typedef   signed char       INT8;
typedef   signed short      INT16;
typedef   signed int        INT32;
typedef   signed long long  INT64;
typedef unsigned char      UINT8;
typedef unsigned short     UINT16;
typedef unsigned int       UINT32;
typedef unsigned long long UINT64;
typedef  INT32  INT;
typedef UINT32 UINT;

typedef UINT BOOL;
#define TRUE 1
#define FALSE 0

#define NULL ((void *)0)

extern int PutWord(UINT32 Word);
extern int Puts(char *String);
extern int GetChar(void);
extern  int PutChar(UINT8 v);
extern void Delay(UINT32 count);
extern UINT32 GetPsr(void);
extern void SetPsr(UINT32 Psr);
extern UINT32 GetCause(void);
extern UINT32 GetEpc(void);
extern volatile void Stop(void);

typedef struct  _CXTINFO {
    /* Structure must match with mips_asm.h etc. */
    UINT32 gpr[32];
    UINT32 pc;
    UINT32 sr;           /* c0_status */
    UINT32 hi;
    UINT32 lo;
} CXTINFO, *PCXTINFO;

typedef PCXTINFO (*USER_EXCEPTION_HANDLER)(PCXTINFO pContext);
extern char ExceptionHandler[];
extern char ExceptionHandlerEnd[];
extern USER_EXCEPTION_HANDLER *UserInterruptHandler;

extern char _end[]; /* and beginning of free memory */
