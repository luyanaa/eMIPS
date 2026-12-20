#include "print.h"
#include <mips\ml40x.h>

void main(char *StackPointer)
{
    UINT32 psr = GetPsr();

    /* Wait fro go
     */
    Delay(20 * 0x10000); // NB: about 1 sec

    /* Say what we'll do
     */
    Puts("Initiating a system RESET..\n");
    psr |= (1 << 7);

    /* Before we do that, to make the script engine happy say that we are ok
     */
    Puts("TEST PASSED SUCCESSFULLY\n");
    SetPsr(psr);

    /* Of course if we are still here something's wrotten in Denmark...
     */
    Puts("TEST FAILED!\n");
    Stop(); /* make sure the test script fails */
    return;
}
