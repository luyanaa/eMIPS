#include "print.h"
#include <mips\ml40x.h>

//#define TheGPIO ((struct _Pio  *)GPIO_DEFAULT_ADDRESS)
//#define TheTc  ((struct _Tc  *)TIMER_DEFAULT_ADDRESS)


/* Special instructions */
extern void loadext0(void);
extern void unloadext0(void);
extern void enableext0(void);
extern void disableext0(void);
extern void trapext0(void);
extern void notrapext0(void);

extern void maxpriorityext0(void);

extern UINT32 smult(UINT32 a0, UINT32 a1);
extern UINT32 sdiv(UINT32 a0, UINT32 a1);

//#define LED_SHIFT 8
//#define LED_MASK 0x1ff00 /* 9 leds */


int main(void)
{
	
	UINT32 verbose = 1;
	int i=0x0;
	int x=0xffffffff;
	int y=0x1;
	/*TheGPIO->OutDisable = 0xffffffff;
	TheGPIO->Enable = 0xffffffff;
	TheGPIO->ClearData = 0xffffffff;

    TheGPIO->Enable    = LED_MASK; 
    TheGPIO->Direction = LED_MASK; 
	TheGPIO->ClearData = LED_MASK;

  
    TheGPIO->ClearData = LED_MASK;*/


	Puts("\n");

	loadext0();
	if (verbose > 0) 
	{
		Puts("Loading Extension 0\n");
		PutChar('\n');
	}

	notrapext0();
	if (verbose > 0)
	{
		Puts("Turn off Trap Extension 0\n");
		PutChar('\n');
	}
	
	/*trapext0();
	if (verbose > 0)
	{
		Puts("Turn on Trap Extension 0\n");
		PutChar('\n');
	}*/

	
	enableext0();
	if (verbose > 0)
	{
		Puts("Enabling Extension 0\n");
		Puts("\n");
	}
	

	maxpriorityext0();
	if (verbose > 0)
	{
		Puts("Setting Extension priority to 2'b11, Ext Clock enable and Priviledge on. 0\n");
		Puts("\n");
	}
	
	/*disableext0();
	if (verbose > 0)
	{
		Puts("Disabling Extension 0\n");
		Puts("\n");
	}

	Step++;
	notrapext0();
	if (verbose > 0)
	{
		Puts("Turn off Trap Extension 0\n");
		PutChar('\n');
	}

	Step++;
	unloadext0();
	if (verbose > 0)
	{
		Puts("Unloading Extension 0\n");
		PutChar('\n');
	}*/

	
    //TheGPIO->Disable   = LED_MASK;
	while(1){
			i=i+20;
			//y=y*7;
			y = smult(y,7);
			if (y<=0) y=0x1;
			//x=x/7;
			x = sdiv(x,7);
			if (x<=0) x=0x7fffffff;
    		Puts("Ciao!\n");
			PutWord(i);
	}
	
	Puts("TEST PASSED SUCCESSFULLY\n");

	return 0;
}
