#ifndef CAO_ARM_RV_OBJECT_LIMITS_H
#define CAO_ARM_RV_OBJECT_LIMITS_H
// SPDX-License-Identifier: MIT
// CBL3 payload length and CMR1 member lengths are U32. The CMR1 aggregate
// must itself fit the CBL3 length field, including all member headers.
// Both CMR1 (minimum 64-byte ELF and 4-byte length) and CMS1
// (4-byte source length and 64-byte digest) consume at least 68 bytes
// per member plus an 8-byte header. APP and STANDARD are separate.
// Dependency-lock bytes follow the grammar; package-graph bounds remain independent.
#define CAO_ARM_RV_PAYLOAD_MAX 0xffffffffu
enum { CAO_ARM_RV_PLAN_ROLES=2+(CAO_ARM_RV_PAYLOAD_MAX-8u)/68u };
#endif
