// SPDX-License-Identifier: MIT
#include "inline-unwind.h"
extern "C" unsigned left(unsigned a) { return shared_frame(a); }
