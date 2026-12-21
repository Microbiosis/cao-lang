// SPDX-License-Identifier: MIT
const std = @import("std");

pub const limit = 8 * 1024 * 1024;
pub const Format = enum { elf, coff };
pub const Selection = struct { path: []const u8, name: []const u8 };

pub fn selector(spec: []const u8) !?Selection {
    return selection(spec, "ar:");
}

pub fn symbolSelector(spec: []const u8) !?Selection {
    return selection(spec, "ar-symbol:");
}

fn selection(spec: []const u8, prefix: []const u8) !?Selection {
    if (!std.mem.startsWith(u8, spec, prefix)) return null;
    const rest = spec[prefix.len..];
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

// GNU/System V, BSD ELF, and COFF full archives. Explicit member mode
// does not consult linker index records.
pub fn member(archive: []const u8, wanted: []const u8, format: Format) ![]const u8 {
    if (!goodName(wanted, format)) return error.InvalidArchiveMember;
    return scan(archive, wanted, null, format);
}

fn scan(archive: []const u8, wanted: []const u8, offset: ?usize, format: Format) ![]const u8 {
    if (archive.len > limit or !std.mem.startsWith(u8, archive, "!<arch>\n")) return error.InvalidStaticArchive;
    var names: ?[]const u8 = null;
    var nul_names = false;
    var found: ?[]const u8 = null;
    var i: usize = 8;
    var count: usize = 0;
    while (i < archive.len) {
        if (archive.len - i < 60 or count == 4096) return error.InvalidStaticArchive;
        count += 1;
        const member_offset = i;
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
        if (offset) |off| {
            if (member_offset != off) continue;
            if (!goodName(name, format)) return error.InvalidArchiveMember;
        } else if (!std.mem.eql(u8, name, wanted)) continue;
        if (found != null) return error.DuplicateArchiveMember;
        found = object;
    }
    return found orelse error.ArchiveMemberNotFound;
}

// Resolve the first COFF linker member (big endian). The full archive
// scan below requires the indexed offset to be a real object header;
// the object's own symbol table must independently confirm the export.
pub fn coffSymbol(archive: []const u8, symbol: []const u8) ![]const u8 {
    if (symbol.len == 0 or symbol.len > 255) return error.InvalidArchiveSymbol;
    for (symbol) |ch| {
        if (!std.ascii.isAlphanumeric(ch) and std.mem.indexOfScalar(u8, "_.@$?", ch) == null)
            return error.InvalidArchiveSymbol;
    }
    if (archive.len < 72 or archive.len > limit or !std.mem.startsWith(u8, archive, "!<arch>\n"))
        return error.InvalidStaticArchive;
    const header = archive[8..68];
    if (!std.mem.eql(u8, std.mem.trimEnd(u8, header[0..16], " "), "/") or
        !std.mem.eql(u8, header[58..60], "`\n")) return error.InvalidCoffArchiveIndex;
    const size = try decimal(std.mem.trimEnd(u8, header[48..58], " "));
    if (size < 4 or size > archive.len - 68) return error.InvalidCoffArchiveIndex;
    const index = archive[68..][0..size];
    const count = std.mem.readInt(u32, index[0..4], .big);
    if (count > (size - 4) / 5 or count > 65536) return error.InvalidCoffArchiveIndex;
    var names = index[4 + @as(usize, count) * 4 ..];
    var wanted: ?usize = null;
    for (0..count) |i| {
        const n = std.mem.indexOfScalar(u8, names, 0) orelse return error.InvalidCoffArchiveIndex;
        if (n == 0) return error.InvalidCoffArchiveIndex;
        const off = std.mem.readInt(u32, index[4 + i * 4 ..][0..4], .big);
        if (off < 68 + size + size % 2 or off % 2 != 0 or off > archive.len - 60)
            return error.InvalidCoffArchiveIndex;
        if (std.mem.eql(u8, names[0..n], symbol)) {
            if (wanted != null) return error.DuplicateArchiveSymbol;
            wanted = off;
        }
        names = names[n + 1 ..];
    }
    for (names) |pad| {
        if (pad != 0) return error.InvalidCoffArchiveIndex;
    }
    const object = try scan(archive, "", wanted orelse return error.ArchiveSymbolNotFound, .coff);
    try verifyCoffExport(object, symbol);
    return object;
}

fn verifyCoffExport(object: []const u8, symbol: []const u8) !void {
    if (object.len < 20 or object.len > 65536 or !std.mem.eql(u8, object[0..2], "\x64\x86"))
        return error.InvalidCoffArchiveObject;
    const sections = std.mem.readInt(u16, object[2..4], .little);
    if (std.mem.readInt(u16, object[16..18], .little) != 0) return error.InvalidCoffArchiveObject;
    const off = std.mem.readInt(u32, object[8..12], .little);
    const count = std.mem.readInt(u32, object[12..16], .little);
    if (off < 20 + @as(usize, sections) * 40 or off > object.len - 4 or
        count > (object.len - 4 - off) / 18) return error.InvalidCoffArchiveObject;
    const strings = object[off + @as(usize, count) * 18 ..];
    const str_size = std.mem.readInt(u32, strings[0..4], .little);
    if (str_size < 4 or str_size > strings.len) return error.InvalidCoffArchiveObject;
    var i: usize = 0;
    var found = false;
    while (i < count) {
        const s = object[off + i * 18 ..][0..18];
        const section = std.mem.readInt(i16, s[12..14], .little);
        if (section > 0 and @as(u16, @intCast(section)) <= sections and s[16] == 2) {
            const name = if (std.mem.readInt(u32, s[0..4], .little) == 0) blk: {
                const start = std.mem.readInt(u32, s[4..8], .little);
                if (start < 4 or start >= str_size) return error.InvalidCoffArchiveObject;
                const tail = strings[start..str_size];
                break :blk tail[0 .. std.mem.indexOfScalar(u8, tail, 0) orelse return error.InvalidCoffArchiveObject];
            } else s[0 .. std.mem.indexOfScalar(u8, s[0..8], 0) orelse 8];
            if (std.mem.eql(u8, name, symbol)) {
                if (found) return error.DuplicateArchiveSymbol;
                found = true;
            }
        }
        i += 1 + @as(usize, s[17]);
        if (i > count) return error.InvalidCoffArchiveObject;
    }
    if (!found) return error.ArchiveSymbolNotDefined;
}
