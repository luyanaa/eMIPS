#include "print.h"
#include <mips\ml40x.h>

#define FLASH 0xf0000000

void main(char *StackPointer)
{
    void (*Reset)(void) = (void (*)(void)) FLASH;

    /* Wait fro go
     */
    Delay(20 * 0x10000); // NB: about 1 sec

    Puts("Jumping to FLASH at "); PutWord(FLASH); Puts("...\n");

    Reset();

    /* Should not come back */
    Puts("TEST FAILED!\n");
    return;
}
