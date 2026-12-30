#ifndef CAO_ARM_RV_OBJECT_LIMITS_H
#define CAO_ARM_RV_OBJECT_LIMITS_H
// SPDX-License-Identifier: MIT
// CBL3 payload length and CMR1 member lengths are U32. The CMR1 aggregate
// must itself fit the CBL3 length field, including all member headers.
// The private source plan and cache use three decimal digits (000..999).
// This is a filename representation bound, not a selected-object quota.
// Dependency-lock bytes follow the grammar; package-graph bounds remain independent.
enum { CAO_ARM_RV_PLAN_NAMES=1000 };
#define CAO_ARM_RV_PAYLOAD_MAX 0xffffffffu
#endif
