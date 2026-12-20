#include "print.h"
#include <mips\ml40x.h>

UINT64 Shiftit(UINT64 a, int b)
{
    return (a << b);
}

UINT64 RShiftit(UINT64 a, int b)
{
    return (a >> b);
}

INT64 AShiftit(INT64 a, int b)
{
    return (a >> b);
}

void main(char *StackPointer)
{
    UINT64 c = 0x90abcdef12345678L;

    c = Shiftit(c,0);
    Puts("c="); PutWord((UINT32)(c >> 32));
    Puts(".");  PutWord((UINT32)c);
    Puts("\nDone.\n");
}
