// SPDX-License-Identifier: MIT
const std = @import("std");
const M = @import("main.zig");
const B = M.Bytes;
const names = [_]B{ "read", "write", "spawn" };
pub const Mask = u8;
pub const Rule = struct { kind: M.Kind, entry: B, mask: Mask };

pub fn parse(s: B) !Mask {
    if (std.mem.eql(u8, s, "pure")) return 0;
    var bits: Mask = 0;
    var parts = std.mem.splitScalar(u8, s, ',');
    while (parts.next()) |part| {
        const pos = for (names, 0..) |name, i| {
            if (std.mem.eql(u8, part, name)) break i;
        } else return error.UnknownEffect;
        const bit = @as(Mask, 1) << @as(u3, @intCast(pos));
        if (bits & bit != 0) return error.DuplicateEffect;
        bits |= bit;
    }
    return bits;
}

pub fn missing(needed: Mask, allowed: Mask) ?B {
    for (names, 0..) |name, i| {
        const bit = @as(Mask, 1) << @as(u3, @intCast(i));
        if (needed & bit != 0 and allowed & bit == 0) return name;
    }
    return null;
}
