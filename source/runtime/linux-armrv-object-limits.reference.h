#ifndef CAO_ARM_RV_OBJECT_LIMITS_H
#define CAO_ARM_RV_OBJECT_LIMITS_H
// SPDX-License-Identifier: MIT
// Shared CMR1 limit: app + stdlib + up to 14 provider objects.
enum { CAO_ARM_RV_MAX_OBJECTS=16, CAO_ARM_RV_OBJECT_MAX=65536,
       CAO_ARM_RV_BUNDLE_MAX=8+(CAO_ARM_RV_MAX_OBJECTS-2)*(4+CAO_ARM_RV_OBJECT_MAX) };
#endif
