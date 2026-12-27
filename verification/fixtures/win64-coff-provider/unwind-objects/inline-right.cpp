// SPDX-License-Identifier: MIT
#include "inline-unwind.h"
extern "C" unsigned right(unsigned a) { return shared_frame(a); }
