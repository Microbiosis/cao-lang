#ifndef CAO_ARM_RV_OBJECT_LIMITS_H
#define CAO_ARM_RV_OBJECT_LIMITS_H
// SPDX-License-Identifier: MIT
// CBL3 payload length and CMR1 member lengths are U32. The CMR1 aggregate
// must itself fit the CBL3 length field, including all member headers.
// This fixed count is for workspace discovery/CMS1 role production only.
// The native trio linker allocates its selected-object vector dynamically.
enum { CAO_ARM_RV_MAX_OBJECTS=16 };
#define CAO_ARM_RV_PAYLOAD_MAX 0xffffffffu
#endif
