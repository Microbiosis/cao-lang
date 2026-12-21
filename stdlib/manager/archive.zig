// SPDX-License-Identifier: MIT
const std = @import("std");

pub const limit = 8 * 1024 * 1024;
pub const Format = enum { elf, coff };
pub const Selection = struct { path: []const u8, name: []const u8 };

pub fn selector(spec: []const u8) !?Selection {
    if (!std.mem.startsWith(u8, spec, "ar:")) return null;
    const rest = spec[3..];
    const split = std.mem.lastIndexOfScalar(u8, rest, ':') orelse return error.InvalidArchiveSelector;
    if (split == 0) return error.InvalidArchiveSelector;
    return .{ .path = rest[0..split], .name = rest[split + 1 ..] };
}

fn decimal(s: []const u8) !usize {
    if (s.len == 0) return error.InvalidStaticArchive;
    var n: usize = 0;
    for (s) |digit| {
        if (!std.ascii.isDigit(digit)) return error.InvalidStaticArchive;
        n = std.math.mul(usize, n, 10) catch return error.InvalidStaticArchive;
        n = std.math.add(usize, n, digit - '0') catch return error.InvalidStaticArchive;
    }
    return n;
}

fn goodName(name: []const u8, format: Format) bool {
    if (name.len == 0 or name.len > 255) return false;
    if (format == .elf and !std.mem.endsWith(u8, name, ".o")) return false;
    if (format == .coff and !std.ascii.endsWithIgnoreCase(name, ".obj") and
        !std.ascii.endsWithIgnoreCase(name, ".o")) return false;
    for (name) |ch| {
        if (!std.ascii.isAlphanumeric(ch) and std.mem.indexOfScalar(u8, "_.+-", ch) == null) return false;
    }
    return true;
}

// GNU/System V, BSD ELF, and COFF full archives. Linker index members are not used:
// audited workspaces name and independently lock each selected object.
pub fn member(archive: []const u8, wanted: []const u8, format: Format) ![]const u8 {
    if (!goodName(wanted, format)) return error.InvalidArchiveMember;
    if (archive.len > limit or !std.mem.startsWith(u8, archive, "!<arch>\n")) return error.InvalidStaticArchive;
    var names: ?[]const u8 = null;
    var nul_names = false;
    var found: ?[]const u8 = null;
    var i: usize = 8;
    var count: usize = 0;
    while (i < archive.len) {
        if (archive.len - i < 60 or count == 4096) return error.InvalidStaticArchive;
        count += 1;
        const header = archive[i..][0..60];
        if (!std.mem.eql(u8, header[58..60], "`\n")) return error.InvalidStaticArchive;
        const n = try decimal(std.mem.trimEnd(u8, header[48..58], " "));
        i += 60;
        if (n > archive.len - i) return error.InvalidStaticArchive;
        const value = archive[i..][0..n];
        i += n;
        if (n % 2 != 0) {
            if (i == archive.len or (archive[i] != '\n' and !(format == .coff and archive[i] == 0))) return error.InvalidStaticArchive;
            i += 1;
        }
        const token = std.mem.trimEnd(u8, header[0..16], " ");
        if (std.mem.eql(u8, token, "/") or std.mem.eql(u8, token, "/SYM64/")) continue;
        if (std.mem.eql(u8, token, "//")) {
            if (names != null) return error.InvalidStaticArchive;
            names = value;
            nul_names = format == .coff and std.mem.indexOfScalar(u8, value, 0) != null;
            continue;
        }
        if (token.len == 0) return error.InvalidStaticArchive;
        var object = value;
        const name = if (format == .elf and std.mem.startsWith(u8, token, "#1/")) blk: {
            const n_bytes = try decimal(token[3..]);
            if (n_bytes == 0 or n_bytes > value.len) return error.InvalidStaticArchive;
            const inline_name = value[0..n_bytes];
            const name_end = std.mem.indexOfScalar(u8, inline_name, 0) orelse n_bytes;
            for (inline_name[name_end..]) |c| {
                if (c != 0) return error.InvalidStaticArchive;
            }
            if (name_end == 0) return error.InvalidStaticArchive;
            object = value[n_bytes..];
            break :blk inline_name[0..name_end];
        } else if (token[0] == '/') blk: {
            const table = names orelse return error.InvalidStaticArchive;
            const off = try decimal(token[1..]);
            if (off >= table.len) return error.InvalidStaticArchive;
            // COFF long-name offsets address complete NUL-terminated names.
            // GNU long-name entries end with slash and LF instead.
            if (nul_names) {
                if (off != 0 and table[off - 1] != 0) return error.InvalidStaticArchive;
                const end = std.mem.indexOfScalar(u8, table[off..], 0) orelse return error.InvalidStaticArchive;
                if (end == 0) return error.InvalidStaticArchive;
                break :blk table[off..][0..end];
            }
            if (off != 0 and (off < 2 or !std.mem.eql(u8, table[off - 2 .. off], "/\n")))
                return error.InvalidStaticArchive;
            const tail = table[off..];
            const end = std.mem.indexOf(u8, tail, "/\n") orelse return error.InvalidStaticArchive;
            break :blk tail[0..end];
        } else if (std.mem.endsWith(u8, token, "/")) token[0 .. token.len - 1] else return error.InvalidStaticArchive;
        if (!std.mem.eql(u8, name, wanted)) continue;
        if (found != null) return error.DuplicateArchiveMember;
        found = object;
    }
    return found orelse error.ArchiveMemberNotFound;
}
