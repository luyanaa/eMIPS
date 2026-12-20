/* Copyright (c) Microsoft Corporation. All rights reserved.			*/

/*********************************************************************/
/* Company:		Microsoft Research (MSR)										*/
/*					Microsoft Corporation											*/
/* Group:		Embedded Systems Group											*/
/* Engineer: 	Richard Neil Pittman												*/
/*																							*/
/* Project Name:	eMIPS Dynamically Extensible Processor					*/
/* Design Name:	eMIPSv1															*/
/* Library Name:	equals															*/
/* Module Names:	equals2_5														*/
/*						equals2_32														*/
/* Target Devices:	Xilinx Virtex 4 FPGA (xc4vlx25-10ff668)			*/
/* Tool versions:		8.2i sp 3 and 8.2i sp1 PR								*/
/* Description:																		*/
/*																							*/
/* Dependencies:																		*/
/*																							*/
/* Revision:																			*/
/* Revision	0.0	-	Pre Release													*/
/* Revision	1.0	-	First General Release									*/
/* Revision	1.1	-	Bug Fixes, see Manual									*/
/* Additional Comments:																*/
/*																							*/
/*********************************************************************/

`timescale 1ns / 1ps

module equals2_5(
/*****Ports****************************************************************/
	/* INPUT PORTS */
	input [4:0]	IN1,	/* Input 1 */
	input [4:0]	IN2,	/* Input 2 */
	/* OUTPUT PORTS */
	output		EQ		/* Result */
	);

/*********************************************************************/

	assign EQ	=	(IN1 == IN2); 

endmodule

module equals2_32(
/*****Ports****************************************************************/
	/* INPUT PORTS */	
	input [31:0]	IN1,	/* Input 1 */
	input [31:0]	IN2,	/* Input 2 */
	/* OUTPUT PORTS */
	output			EQ		/* Result */
	);

/*********************************************************************/
	
	assign EQ	=	(IN1 == IN2); 

endmodule
