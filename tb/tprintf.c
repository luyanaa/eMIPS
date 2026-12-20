#include "print.h"
#include <mips\ml40x.h>

#define _TCHAR char
#define _EOS 0
#define NULL 0
#define PRIVATE
#define RTLCALLTYPE
typedef void (RTLCALLTYPE  * STRINGER)(void *Where, _TCHAR *String);

char *TestString = "audiquattro\n";
BOOL Pass = TRUE;

void Putter(void *Where, char *String)
{
    char *s, *t, v, v1;

    s = String;
    t = TestString;
    for (;*t;) {
        v = *(t++);
        v1 = *(s++);
        if (v != v1)
            break;
    }
    Pass = (v == v1);

    Puts(String);
}

PRIVATE _TCHAR NextAsciiChar(_TCHAR ** pp)
{
    return (_TCHAR)((char)*((*(char**)pp)++));
}

#define FMT_BUF_SIZE    128             /* Fill this much before flush  */
typedef struct _STRFMTBUF {
    STRINGER How;
    void *   Where;
    _TCHAR *     pBuf;
    _TCHAR *     pEnd;
    _TCHAR   Buffer[FMT_BUF_SIZE+1];    /* Leave room for _EOS */
} STRFMTBUF, *PSTRFMTBUF;

int a = 0, b = 0;
void Log(void)
{
    Puts("a=");PutWord(a);PutChar('\n');
    Puts("b=");PutWord(b);PutChar('\n');
    Puts("Done.\n");
}

/*PRIVATE*/ void FillFmtBuf2(PSTRFMTBUF pFmtBuf, _TCHAR Char)
{
    if (Char == _EOS) {  /* Forcing to flush the buffer */
        a++;
        if (pFmtBuf->pBuf != pFmtBuf->Buffer) {
            *pFmtBuf->pBuf = _EOS;
            (*pFmtBuf->How)(pFmtBuf->Where,pFmtBuf->Buffer);
            pFmtBuf->pBuf = pFmtBuf->Buffer;
        }
        return;
    }

    if (pFmtBuf->pBuf >= pFmtBuf->pEnd) { /* Buffer full, flush */
        b++;
        *pFmtBuf->pBuf = _EOS;
        (*pFmtBuf->How)(pFmtBuf->Where,pFmtBuf->Buffer);
        pFmtBuf->pBuf = pFmtBuf->Buffer;
    }

    *pFmtBuf->pBuf++ = Char;
    Puts("Buffer=");PutWord(*(UINT32*)(pFmtBuf->Buffer));PutChar('\n');
}

void buggo2(char *Format)
{
    _TCHAR Char;
    STRFMTBUF StrFmtBuf;

    StrFmtBuf.How   = Putter;
    StrFmtBuf.Where = NULL;
    StrFmtBuf.pBuf  = StrFmtBuf.Buffer;
    StrFmtBuf.pEnd  = StrFmtBuf.Buffer
                      + sizeof(StrFmtBuf.Buffer)/sizeof(_TCHAR) - 1;

    for (;;) {
        Puts("Format=");PutWord(Format);PutChar('\n');
        
        Char = NextAsciiChar(&Format);
        if (Char == '%')
            break;
        FillFmtBuf2(&StrFmtBuf, Char);       /* Copy normal characters */
        if (Char == 0)
            return;
    }
}

void main(char *StackPointer)
{
    /* Wait fro go
     */
    Delay(20 * 0x10000); // NB: about 1 sec

    buggo2(TestString);

    Log();

    if (Pass)
        Puts("TEST PASSED SUCCESSFULLY\n");
    else
        Puts("TEST FAILED\n");
}



