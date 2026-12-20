#include "print.h"
#include <mips\ml40x.h>

int LeafFunction(int j)
{
    return j+1;
}

int NonLeafFunction(int k)
{
    return LeafFunction(k);
}

void DumpUint32(char *What, UINT32 Value)
{
    Puts(What);
    PutWord(Value);
    PutChar('\n');
}

void main(char *StackPointer)
{
    int i, k = 0;
	volatile UINT32 x;

    Puts("Enabling the extension ...");
	Puts("\n");
	x = SpecialInstruction_Ext_En(0,0,0,0);
	Puts(" ... done\n");
	//DumpUint32("Result: ", x);
	/* Wait fro go
     */
    //Delay(20 * 0x10000); // NB: about 1 sec

    /* Say what we'll do
     */
    //Puts("We'll call the NonLeafFunction 0x10000 times\n");
	for (i = 0; i < 0x10; i++) {
		k += NonLeafFunction(1);
		Puts("Returned from the function: i = ");
		PutWord(i); Puts("\n");
	}

    Puts("Done, k="); PutWord(k); Puts("\n");

    /* Should not come back */
    Puts("TEST PASSED SUCCESSFULLY\n");
    return;
}
