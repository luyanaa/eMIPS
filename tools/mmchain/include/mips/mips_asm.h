/* Clean-room minimal MIPS assembler helper macros for GNU as.
 *
 * Reconstructed from the eMIPS test/assembly sources and the documented
 * Win32 SDK macro usage.  Kept intentionally small and portable to modern
 * binutils (which removed several legacy MIPS assembler register aliases).
 */
#ifndef MIPS_ASM_H
#define MIPS_ASM_H

#define _EXPORT(name) .globl name
#define _IMPORT(name) .extern name

#define ENTRY(name) \
    .globl name;    \
    .type name,@function; \
    name:

#define END(name) .size name, . - name

#define _LABEL(name) name:
#define _L(name) name

#define _DCD .word

/* Debug-frame annotation was only metadata in the original SDK. */
#define FRAMESIZE(n)

#endif /* MIPS_ASM_H */
