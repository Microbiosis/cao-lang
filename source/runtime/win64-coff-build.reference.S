/* SPDX-License-Identifier: MIT
 * Optional development reference. Direct Windows COFF to provider-call PE,
 * running the native validation, relocation and emission in one process.
 */
#define WIN64
#define DIRECT_COFF_PE
#include "win64-coff-provider.reference.S"
#include "win64-coff-pe-link.reference.S"
