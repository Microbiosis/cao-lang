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
        if (std.mem.eql(u8, token, "/") or std.mem.eql(u8, token, "/SYM64/") or
            (format == .elf and bsdTag(token))) continue;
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

// Explicit GNU/BSD archive symbol selection, not recursive link-editor extraction.
// Offsets address member headers; re-check the selected object's own export.
pub fn elfSymbol(archive: []const u8, symbol: []const u8) ![]const u8 {
    if (symbol.len == 0 or symbol.len > 255) return error.InvalidArchiveSymbol;
    for (symbol) |ch| {
        if (!std.ascii.isAlphanumeric(ch) and std.mem.indexOfScalar(u8, "_.$@", ch) == null)
            return error.InvalidArchiveSymbol;
    }
    if (archive.len < 72 or archive.len > limit or !std.mem.startsWith(u8, archive, "!<arch>\n"))
        return error.InvalidStaticArchive;
    const header = archive[8..68];
    const tag = std.mem.trimEnd(u8, header[0..16], " ");
    if (!std.mem.eql(u8, header[58..60], "`\n")) return error.InvalidElfArchiveIndex;
    const size = try decimal(std.mem.trimEnd(u8, header[48..58], " "));
    if (size > archive.len - 68) return error.InvalidElfArchiveIndex;
    const body = archive[68..][0..size];
    if (bsdTag(tag) or std.mem.startsWith(u8, tag, "#1/")) {
        const offset = try bsdSymbolOffset(tag, body, archive.len, symbol);
        const object = try scan(archive, "", offset, .elf);
        try verifyElfExport(object, symbol);
        return object;
    }
    const width: usize = if (std.mem.eql(u8, tag, "/")) 4 else if (std.mem.eql(u8, tag, "/SYM64/")) 8 else return error.InvalidElfArchiveIndex;
    if (size < width) return error.InvalidElfArchiveIndex;
    const count = archiveWord(body, width);
    if (count > 65536 or count > (size - width) / (width + 1)) return error.InvalidElfArchiveIndex;
    var names = body[width * (1 + @as(usize, @intCast(count))) ..];
    var wanted: ?usize = null;
    for (0..@as(usize, @intCast(count))) |i| {
        const offset = archiveWord(body[width * (1 + i) ..], width);
        if (offset < 68 + size + size % 2 or offset > archive.len - 60 or offset % 2 != 0)
            return error.InvalidElfArchiveIndex;
        const n = std.mem.indexOfScalar(u8, names, 0) orelse return error.InvalidElfArchiveIndex;
        if (n == 0) return error.InvalidElfArchiveIndex;
        if (std.mem.eql(u8, names[0..n], symbol)) {
            if (wanted != null) return error.DuplicateArchiveSymbol;
            wanted = @intCast(offset);
        }
        names = names[n + 1 ..];
    }
    for (names) |pad| if (pad != 0) return error.InvalidElfArchiveIndex;
    const object = try scan(archive, "", wanted orelse return error.ArchiveSymbolNotFound, .elf);
    try verifyElfExport(object, symbol);
    return object;
}

fn bsdTag(name: []const u8) bool {
    const tag = if (std.mem.endsWith(u8, name, "/")) name[0 .. name.len - 1] else name;
    return std.mem.eql(u8, tag, "__.SYMDEF") or std.mem.eql(u8, tag, "__.SYMDEF SORTED");
}

// The LLVM BSD archive mode used for little-endian ELF has a 32-bit
// byte-size prefix, (string index, member header offset) records, and a
// length-prefixed NUL string table. Mach-O objects are never accepted.
fn bsdSymbolOffset(tag: []const u8, raw: []const u8, archive_len: usize, symbol: []const u8) !usize {
    const name_bytes = if (std.mem.startsWith(u8, tag, "#1/")) try decimal(tag[3..]) else 0;
    if (name_bytes > raw.len or (name_bytes == 0 and !bsdTag(tag))) return error.InvalidElfArchiveIndex;
    if (name_bytes != 0) {
        const inline_name = raw[0..name_bytes];
        const n = std.mem.indexOfScalar(u8, inline_name, 0) orelse name_bytes;
        if (!bsdTag(inline_name[0..n])) return error.InvalidElfArchiveIndex;
        for (inline_name[n..]) |ch| if (ch != 0) return error.InvalidElfArchiveIndex;
    }
    const index = raw[name_bytes..];
    if (index.len < 8) return error.InvalidElfArchiveIndex;
    const rows = std.mem.readInt(u32, index[0..4], .little);
    if (rows % 8 != 0 or rows / 8 > 65536 or rows > index.len - 8)
        return error.InvalidElfArchiveIndex;
    const str_size = std.mem.readInt(u32, index[4 + @as(usize, rows) ..][0..4], .little);
    const tail = index[8 + @as(usize, rows) ..];
    if (str_size > tail.len) return error.InvalidElfArchiveIndex;
    const strings = tail[0..str_size];
    for (tail[str_size..]) |ch| if (ch != 0) return error.InvalidElfArchiveIndex;
    var wanted: ?usize = null;
    for (0..rows / 8) |i| {
        const rec = index[4 + i * 8 ..][0..8];
        const start = std.mem.readInt(u32, rec[0..4], .little);
        const off = std.mem.readInt(u32, rec[4..8], .little);
        if (start >= strings.len or (start != 0 and strings[start - 1] != 0) or
            off < 68 + raw.len + raw.len % 2 or off > archive_len - 60 or off % 2 != 0)
            return error.InvalidElfArchiveIndex;
        const name = strings[start..];
        const end = std.mem.indexOfScalar(u8, name, 0) orelse return error.InvalidElfArchiveIndex;
        if (end == 0) return error.InvalidElfArchiveIndex;
        if (std.mem.eql(u8, name[0..end], symbol)) {
            if (wanted != null) return error.DuplicateArchiveSymbol;
            wanted = off;
        }
    }
    return wanted orelse error.ArchiveSymbolNotFound;
}

fn archiveWord(s: []const u8, width: usize) u64 {
    return if (width == 4) std.mem.readInt(u32, s[0..4], .big) else std.mem.readInt(u64, s[0..8], .big);
}

fn elfSlice(object: []const u8, offset: u64, len: u64) ![]const u8 {
    if (offset > object.len or len > object.len - offset) return error.InvalidElfArchiveObject;
    return object[@intCast(offset)..][0..@intCast(len)];
}

fn verifyElfExport(object: []const u8, symbol: []const u8) !void {
    if (object.len < 64 or !std.mem.eql(u8, object[0..7], "\x7fELF\x02\x01\x01") or
        std.mem.readInt(u16, object[16..18], .little) != 1 or
        std.mem.readInt(u16, object[18..20], .little) != 62 or
        std.mem.readInt(u16, object[58..60], .little) != 64)
        return error.InvalidElfArchiveObject;
    const count = std.mem.readInt(u16, object[60..62], .little);
    const headers = try elfSlice(object, std.mem.readInt(u64, object[40..48], .little), @as(u64, count) * 64);
    var found = false;
    for (1..@max(1, count)) |i| {
        const sec = headers[i * 64 ..][0..64];
        if (std.mem.readInt(u32, sec[4..8], .little) != 2) continue; // SHT_SYMTAB
        const link = std.mem.readInt(u32, sec[40..44], .little);
        if (link == 0 or link >= count or std.mem.readInt(u64, sec[56..64], .little) != 24)
            return error.InvalidElfArchiveObject;
        const str = headers[@as(usize, link) * 64 ..][0..64];
        if (std.mem.readInt(u32, str[4..8], .little) != 3) return error.InvalidElfArchiveObject;
        const names = try elfSlice(object, std.mem.readInt(u64, str[24..32], .little), std.mem.readInt(u64, str[32..40], .little));
        const entries = try elfSlice(object, std.mem.readInt(u64, sec[24..32], .little), std.mem.readInt(u64, sec[32..40], .little));
        if (entries.len % 24 != 0) return error.InvalidElfArchiveObject;
        var off: usize = 0;
        while (off < entries.len) : (off += 24) {
            const ent = entries[off..][0..24];
            const b = ent[4] >> 4;
            const ndx = std.mem.readInt(u16, ent[6..8], .little);
            if ((b != 1 and b != 2) or ndx == 0 or ndx >= count) continue;
            const start = std.mem.readInt(u32, ent[0..4], .little);
            if (start >= names.len) return error.InvalidElfArchiveObject;
            const tail = names[start..];
            const end = std.mem.indexOfScalar(u8, tail, 0) orelse return error.InvalidElfArchiveObject;
            if (std.mem.eql(u8, tail[0..end], symbol)) {
                if (found) return error.DuplicateArchiveSymbol;
                found = true;
            }
        }
    }
    if (!found) return error.ArchiveSymbolNotDefined;
}
