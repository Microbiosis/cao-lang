// SPDX-License-Identifier: MIT
const std = @import("std");
export fn cao_link_sha256(bytes: [*]const u8, len: usize, output: *[32]u8) void {
    std.crypto.hash.sha2.Sha256.hash(bytes[0..len], output, .{});
}
