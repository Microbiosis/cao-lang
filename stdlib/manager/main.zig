const std = @import("std");
const IO = std.Io;
const Dir = IO.Dir;
const A = std.mem.Allocator;
pub const Bytes = []const u8;
const Sha = std.crypto.hash.sha2.Sha256;
const fmt = std.fmt.allocPrint;
const eq = struct {
    fn f(a: Bytes, b: Bytes) bool {
        return std.mem.eql(u8, a, b);
    }
}.f;
pub const manifest_limit = 64 * 1024;
const source_limit = 256 * 1024;
pub const output_limit = 4 * 1024 * 1024;
const row_limit = 128;
const usage =
    \\caolib 0.9.0 - offline Cao library manager
    \\  caolib list   <library-dir>
    \\  caolib verify <library-dir>
    \\  caolib pack   <library-dir> <index> <new-manifest>
    \\  caolib install <library-dir> <new-library-dir>
    \\  caolib lock   <library-dir> <project-dir> <recipe> <new-lock>
    \\  caolib build  <library-dir> <project-dir> <lock>   <new-output.cao>
    \\  caolib expand  <input.cao|input.caox> <new-output.cao>
    \\  caolib compact <input.cao|input.caox> <new-output.cao>
    \\  caolib format <input.cao|input.caox> <new-output.cao>
    \\  caolib deps-tree   <registry-dir> <workspace>
    \\  caolib deps-lock   <registry-dir> <workspace> <new-lock>
    \\  caolib deps-check  <registry-dir> <workspace> <lock>
    \\  caolib deps-build  <registry-dir> <workspace> <lock> <new-output.cao>
    \\  caolib deps-vendor <registry-dir> <workspace> <lock> <new-vendor-dir>
    \\  caolib set-union      <left-dir> <right-dir>
    \\  caolib set-intersect  <left-dir> <right-dir>
    \\  caolib set-diff       <left-dir> <right-dir>
    \\  caolib set-complement <universe-dir> <subset-dir>
    \\  caolib set-pack       <union|intersect|diff|complement> <left-dir> <right-dir> <new-name> <version> <new-library-dir>
    \\  caolib registry-audit <registry-dir>
    \\  caolib registry-dedup <registry-dir> <new-registry-dir>
    \\
;
pub const Kind = enum { fragment, tool, example };
pub const Entry = struct { kind: Kind, name: Bytes, hash: Bytes };
pub const Package = struct { name: Bytes, version: Bytes, raw: Bytes = "", license_hash: Bytes, rows: std.ArrayList(Entry) = .empty };
pub const Context = struct {
    io: IO,
    a: A,
    where: Bytes = "",
    pub fn read(c: *Context, path: Bytes, limit: usize) !Bytes {
        c.where = path;
        return Dir.cwd().readFileAlloc(c.io, path, c.a, .limited(limit + 1));
    }
    pub fn print(c: Context, out: Bytes) !void {
        try IO.File.stdout().writeStreamingAll(c.io, out);
    }
    pub fn save(c: *Context, path: Bytes, data: Bytes) !void {
        c.where = path;
        var tmp = try Dir.cwd().createFileAtomic(c.io, path, .{});
        defer tmp.deinit(c.io);
        try tmp.file.writeStreamingAll(c.io, data);
        try tmp.link(c.io);
    }
};

pub fn ident(s: Bytes) bool {
    if (s.len == 0 or s.len > 64 or !std.ascii.isLower(s[0])) return false;
    for (s) |ch| {
        if (!std.ascii.isLower(ch) and !std.ascii.isDigit(ch) and ch != '-') return false;
    }
    return true;
}
fn localName(s: Bytes) bool {
    if (s.len > 192 or !std.mem.endsWith(u8, s, ".cao")) return false;
    var parts = std.mem.splitScalar(u8, s[0 .. s.len - 4], '/');
    while (parts.next()) |p| {
        if (!ident(p)) return false;
        // Avoid Windows device paths, including NUL.cao and COM1.cao.
        if (eq(p, "con") or eq(p, "prn") or eq(p, "aux") or eq(p, "nul") or
            (p.len == 4 and (eq(p[0..3], "com") or eq(p[0..3], "lpt")) and std.ascii.isDigit(p[3]))) return false;
    }
    return true;
}
pub fn isHash(s: Bytes) bool {
    if (s.len != 64) return false;
    for (s) |ch| {
        if (!std.ascii.isDigit(ch) and !(ch >= 'a' and ch <= 'f')) return false;
    }
    return true;
}
pub fn hash(src: Bytes) [64]u8 {
    var bytes: [32]u8 = undefined;
    Sha.hash(src, &bytes, .{});
    return std.fmt.bytesToHex(bytes, .lower);
}
pub fn columns(comptime n: usize, line: Bytes) ![n]Bytes {
    var it = std.mem.splitScalar(u8, line, '\t');
    var row: [n]Bytes = undefined;
    for (&row) |*value| value.* = it.next() orelse return error.BadRecord;
    if (it.next() != null) return error.BadRecord;
    return row;
}
pub fn records(data: Bytes, magic: Bytes) !std.mem.SplitIterator(u8, .scalar) {
    if (data.len < 2 or data[data.len - 1] != '\n') return error.ExpectedLfTerminator;
    var lines = std.mem.splitScalar(u8, data[0 .. data.len - 1], '\n');
    if (!eq(lines.next() orelse "", magic)) return error.UnknownFormat;
    return lines;
}
pub fn find(pkg: Package, kind: Kind, name: Bytes) ?Entry {
    for (pkg.rows.items) |row| if (row.kind == kind and eq(row.name, name)) return row;
    return null;
}
pub fn package(c: *Context, root: Bytes) !Package {
    const path = try std.fs.path.join(c.a, &.{ root, "cao.package" });
    const raw = try c.read(path, manifest_limit);
    var lines = try records(raw, "CAO-PACKAGE\t1");
    const head = try columns(3, lines.next() orelse return error.BadPackage);
    if (!eq(head[0], "package") or !ident(head[1])) return error.BadPackage;
    if (head[2].len > 64) return error.BadVersion;
    _ = std.SemanticVersion.parse(head[2]) catch return error.BadVersion;
    const license = try columns(2, lines.next() orelse return error.BadLicense);
    if (!eq(license[0], "license") or !isHash(license[1])) return error.BadLicense;
    var pkg = Package{ .name = head[1], .version = head[2], .raw = raw, .license_hash = license[1] };
    while (lines.next()) |line| {
        if (pkg.rows.items.len >= row_limit) return error.TooManyRows;
        const row = try columns(4, line);
        const kind = std.meta.stringToEnum(Kind, row[1]) orelse return error.UnknownKind;
        if (!eq(row[0], "file") or !ident(row[2]) or !isHash(row[3])) return error.BadEntry;
        if (find(pkg, kind, row[2]) != null) return error.DuplicateEntry;
        try pkg.rows.append(c.a, .{ .kind = kind, .name = row[2], .hash = row[3] });
    }
    if (pkg.rows.items.len == 0) return error.EmptyPackage;
    return pkg;
}
pub fn entryPath(c: Context, root: Bytes, e: Entry) !Bytes {
    const dir = switch (e.kind) {
        .fragment => "fragments",
        .tool => "tools",
        .example => "examples",
    };
    return std.fs.path.join(c.a, &.{ root, dir, try fmt(c.a, "{s}.cao", .{e.name}) });
}
const tokens = [_]Bytes{ "草·", "草艹", "艹草", "艹艹", "？草", "？？", "·草", "·艹", "？艹", "··" };

fn layout(ch: u8) bool {
    return switch (ch) {
        ' ', '\t', '\n', '\r' => true,
        else => false,
    };
}
fn skipLayout(src: Bytes, from: usize) usize {
    var i = from;
    while (i < src.len and layout(src[i])) i += 1;
    return i;
}

fn validate(src: Bytes) !void {
    if (src.len == 0) return error.EmptySource;
    var i = skipLayout(src, 0);
    if (i == src.len) return error.EmptySource;
    var depth: usize = 0;
    while (i < src.len) {
        var found = false;
        for (tokens, 0..) |token, index| {
            if (!std.mem.startsWith(u8, src[i..], token)) continue;
            found = true;
            if (index == 4) depth += 1;
            if (index == 5) {
                if (depth == 0) return error.UnbalancedLoop;
                depth -= 1;
            }
            i += token.len;
            break;
        }
        if (!found) {
            for (extensions) |op| {
                if (!std.mem.startsWith(u8, src[i..], op.key)) continue;
                found = true;
                i += op.key.len;
                break;
            }
        }
        if (!found) return error.BadCaoToken;
        i = skipLayout(src, i);
    }
    if (depth != 0) return error.UnbalancedLoop;
}
pub fn load(c: *Context, path: Bytes, expected: ?Bytes) !Bytes {
    const src = try c.read(path, source_limit);
    if (expected) |want| {
        const actual = hash(src);
        if (!eq(want, &actual)) return error.HashMismatch;
    }
    try validate(src);
    return src;
}
pub fn licenseBytes(c: *Context, root: Bytes, expected: ?Bytes) !Bytes {
    const path = try std.fs.path.join(c.a, &.{ root, "LICENSE" });
    const data = try c.read(path, manifest_limit);
    if (data.len == 0) return error.EmptyLicense;
    if (expected) |want| {
        const actual = hash(data);
        if (!eq(want, &actual)) return error.HashMismatch;
    }
    return data;
}
pub fn pack(c: *Context, root: Bytes, index: Bytes, dest: Bytes) !void {
    var lines = try records(try c.read(index, manifest_limit), "CAO-INDEX\t1");
    const head = try columns(3, lines.next() orelse return error.BadPackage);
    if (!eq(head[0], "package") or !ident(head[1])) return error.BadPackage;
    if (head[2].len > 64) return error.BadVersion;
    _ = std.SemanticVersion.parse(head[2]) catch return error.BadVersion;
    const license = hash(try licenseBytes(c, root, null));
    var pkg = Package{ .name = head[1], .version = head[2], .license_hash = &license };
    var result: std.ArrayList(u8) = .empty;
    try result.appendSlice(c.a, try fmt(c.a, "CAO-PACKAGE\t1\npackage\t{s}\t{s}\nlicense\t{s}\n", .{ pkg.name, pkg.version, pkg.license_hash }));
    while (lines.next()) |line| {
        c.where = index;
        if (pkg.rows.items.len >= row_limit) return error.TooManyRows;
        const row = try columns(3, line);
        const kind = std.meta.stringToEnum(Kind, row[1]) orelse return error.UnknownKind;
        if (!eq(row[0], "file") or !ident(row[2])) return error.BadEntry;
        if (find(pkg, kind, row[2]) != null) return error.DuplicateEntry;
        const e = Entry{ .kind = kind, .name = row[2], .hash = "" };
        const checksum = hash(try load(c, try entryPath(c.*, root, e), null));
        try result.appendSlice(c.a, try fmt(c.a, "file\t{s}\t{s}\t{s}\n", .{ @tagName(kind), e.name, &checksum }));
        try pkg.rows.append(c.a, e);
    }
    if (pkg.rows.items.len == 0) return error.EmptyPackage;
    if (result.items.len > manifest_limit) return error.ManifestTooLarge;
    try c.save(dest, result.items);
}
pub fn install(c: *Context, root: Bytes, dest: Bytes) !void {
    const pkg = try package(c, root);
    const license = try licenseBytes(c, root, pkg.license_hash);
    var copies: std.ArrayList(Bytes) = .empty;
    for (pkg.rows.items) |e| try copies.append(c.a, try load(c, try entryPath(c.*, root, e), e.hash));

    c.where = dest;
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const tmp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-{s}.tmp", .{&rand}) });
    const cwd = Dir.cwd();
    try cwd.createDir(c.io, tmp, .default_dir);
    errdefer cwd.deleteTree(c.io, tmp) catch {};
    for ([_]Bytes{ "fragments", "tools", "examples" }) |dir| {
        try cwd.createDir(c.io, try std.fs.path.join(c.a, &.{ tmp, dir }), .default_dir);
    }
    try cwd.writeFile(c.io, .{ .sub_path = try std.fs.path.join(c.a, &.{ tmp, "LICENSE" }), .data = license, .flags = .{ .exclusive = true } });
    try cwd.writeFile(c.io, .{ .sub_path = try std.fs.path.join(c.a, &.{ tmp, "cao.package" }), .data = pkg.raw, .flags = .{ .exclusive = true } });
    for (pkg.rows.items, copies.items) |e, data| {
        try cwd.writeFile(c.io, .{ .sub_path = try entryPath(c.*, tmp, e), .data = data, .flags = .{ .exclusive = true } });
    }
    try cwd.renamePreserve(tmp, cwd, dest, c.io);
}
fn compose(c: *Context, root: Bytes, project: Bytes, spec: Bytes, dest: Bytes, comptime is_lock: bool) !void {
    const pkg = try package(c, root);
    var lines = try records(try c.read(spec, manifest_limit), if (is_lock) "CAO-RECIPE\t1" else "CAO-LOCK\t1");
    var result: std.ArrayList(u8) = .empty;
    const pkg_hash = hash(pkg.raw);
    if (is_lock) {
        try result.appendSlice(c.a, try fmt(c.a, "CAO-LOCK\t1\npackage\t{s}\t{s}\t{s}\n", .{ pkg.name, pkg.version, &pkg_hash }));
    } else {
        const row = try columns(4, lines.next() orelse return error.BadPackage);
        if (!eq(row[0], "package") or !eq(row[1], pkg.name) or !eq(row[2], pkg.version)) return error.LockedPackageMismatch;
        if (!eq(row[3], &pkg_hash)) return error.LockedManifestMismatch;
    }
    var count: usize = 0;
    while (lines.next()) |line| {
        c.where = spec;
        count += 1;
        if (count > row_limit) return error.TooManyRows;
        const src: Bytes = if (std.mem.startsWith(u8, line, "local\t")) blk: {
            const row = try columns(if (is_lock) 2 else 3, line);
            if (!localName(row[1])) return error.BadLocalName;
            const path = try std.fs.path.join(c.a, &.{ project, row[1] });
            const bytes = try load(c, path, if (is_lock) null else row[2]);
            if (is_lock) {
                const checksum = hash(bytes);
                try result.appendSlice(c.a, try fmt(c.a, "local\t{s}\t{s}\n", .{ row[1], &checksum }));
            }
            break :blk bytes;
        } else if (std.mem.startsWith(u8, line, "use\t")) blk: {
            const row = try columns(if (is_lock) 3 else 6, line);
            if (!is_lock and (!eq(row[1], pkg.name) or !eq(row[2], pkg.version))) return error.LockedPackageMismatch;
            const kind = std.meta.stringToEnum(Kind, row[if (is_lock) 1 else 3]) orelse return error.UnknownKind;
            const e = find(pkg, kind, row[if (is_lock) 2 else 4]) orelse return error.MissingEntry;
            if (!is_lock and !eq(row[5], e.hash)) return error.LockedHashMismatch;
            const bytes = try load(c, try entryPath(c.*, root, e), e.hash);
            if (is_lock) try result.appendSlice(c.a, try fmt(c.a, "use\t{s}\t{s}\t{s}\t{s}\t{s}\n", .{ pkg.name, pkg.version, @tagName(kind), e.name, e.hash }));
            break :blk bytes;
        } else return error.BadRecord;
        if (!is_lock) {
            if (result.items.len + src.len > output_limit) return error.OutputTooLarge;
            try result.appendSlice(c.a, src);
        }
    }
    if (count == 0) return error.EmptyPlan;
    if (is_lock and result.items.len > manifest_limit) return error.ManifestTooLarge;
    if (!is_lock and !std.mem.endsWith(u8, dest, ".cao")) return error.OutputMustBeCao;
    try c.save(dest, result.items);
}
fn lower(comptime raw: Bytes) Bytes {
    comptime {
        @setEvalBranchQuota(10000);
        const symbols = "+-><[],.NZ";
        var dst: Bytes = "";
        for (raw) |ch| {
            const index = std.mem.indexOfScalar(u8, symbols, ch) orelse @compileError("bad CAOX lowering");
            dst = dst ++ tokens[index];
        }
        return dst;
    }
}

const Extension = struct { key: Bytes, lowered: Bytes };
const extensions = [_]Extension{
    .{ .key = "曹·", .lowered = lower("++++++++++") },
    .{ .key = "操·", .lowered = lower("----------") },
    .{ .key = "曹草", .lowered = lower("++++++++++++++++") },
    .{ .key = "操草", .lowered = lower("----------------") },
    .{ .key = "曹？", .lowered = lower("Z-") },
    .{ .key = "操？", .lowered = lower("Z+") },
    .{ .key = "曹曹", .lowered = lower(">>>>>>>>") },
    .{ .key = "操操", .lowered = lower("<<<<<<<<") },
    .{ .key = "草曹", .lowered = lower(">Z>Z<<[->+>+<<]>>[-<<+>>]<<") },
    .{ .key = "草操", .lowered = lower(">>Z<<[->>+<<]>[-<+>]>[-<+>]<<") },
    .{ .key = "艹曹", .lowered = lower("[->+<]") },
    .{ .key = "艹操", .lowered = lower(">[-<+>]<") },
    .{ .key = "·曹", .lowered = lower("Z,") },
    .{ .key = "·操", .lowered = lower(".>") },
    .{ .key = "？曹", .lowered = lower("NZ") },
    .{ .key = "？操", .lowered = lower("N>") },
    .{ .key = "屮·", .lowered = lower(">Z<[->++<]>[-<+>]<") },
    .{ .key = "槽·", .lowered = lower(">>Z<[-<+>>+<]>[-<+>]<<") },
    .{ .key = "䒑·", .lowered = lower(">>Z<[-<->>+<]>[-<+>]<<") },
    .{ .key = "糙·", .lowered = lower(">Z<[->-<]>[-<+>]<") },
    .{ .key = "嘈·", .lowered = lower(".Z") },
    .{ .key = "襙·", .lowered = lower("[-<+>]") },
    .{ .key = "曺·", .lowered = lower("<<<<<<<<<<<<<<<<") },
    .{ .key = "漕·", .lowered = lower(">>>>>>>>>>>>>>>>") },
    .{ .key = "艚·", .lowered = lower("Z>>Z<[-<+>>+<]>[-<+>]<<") },
    .{ .key = "螬·", .lowered = lower("Z>Z>Z<<") },
};

fn expandedSource(c: *Context, input: Bytes) !Bytes {
    c.where = input;
    if (!std.mem.endsWith(u8, input, ".cao") and !std.mem.endsWith(u8, input, ".caox")) return error.ExpectedCaoSource;
    const src = try c.read(input, output_limit);
    var result: std.ArrayList(u8) = .empty;
    var i: usize = 0;
    while (i < src.len) {
        i = skipLayout(src, i);
        if (i == src.len) break;
        const rest = src[i..];
        for (extensions) |op| {
            if (!std.mem.startsWith(u8, rest, op.key)) continue;
            if (result.items.len + op.lowered.len > output_limit) return error.OutputTooLarge;
            try result.appendSlice(c.a, op.lowered);
            i += op.key.len;
            break;
        } else {
            for (tokens) |token| {
                if (!std.mem.startsWith(u8, rest, token)) continue;
                if (result.items.len + token.len > output_limit) return error.OutputTooLarge;
                try result.appendSlice(c.a, token);
                i += token.len;
                break;
            } else {
                c.where = try fmt(c.a, "{s} (byte {d})", .{ input, i + 1 });
                return error.BadCaoxToken;
            }
        }
    }
    try validate(result.items);
    return result.items;
}

const Score = struct {
    bytes: u32 = 0,
    instructions: u32 = 0,

    fn prepend(tail: Score, count: usize) Score {
        return .{ .bytes = tail.bytes + @as(u32, @intCast(count)), .instructions = tail.instructions + 1 };
    }

    fn less(choice: Score, best: Score) bool {
        return choice.bytes < best.bytes or
            (choice.bytes == best.bytes and choice.instructions < best.instructions);
    }
};

fn compactSource(c: *Context, src: Bytes) !Bytes {
    // Walk token boundaries backward. Both halves of each base instruction are
    // whole UTF-8 characters and the canonical source has already been validated.
    const best = try c.a.alloc(Score, src.len + 1);
    const chosen = try c.a.alloc(u8, src.len);
    best[src.len] = .{};
    var right = src.len;
    while (right != 0) {
        var start = right;
        for (0..2) |_| {
            start -= 1;
            while ((src[start] & 0xc0) == 0x80) start -= 1;
        }
        const token = src[start..right];
        const index = for (tokens, 0..) |candidate, i| {
            if (eq(token, candidate)) break i;
        } else unreachable;
        var score = best[right].prepend(token.len);
        var pick = index;
        for (extensions, 0..) |ext, i| {
            if (!std.mem.startsWith(u8, src[start..], ext.lowered)) continue;
            const candidate = best[start + ext.lowered.len].prepend(ext.key.len);
            if (candidate.less(score)) {
                score = candidate;
                pick = tokens.len + i;
            }
        }
        best[start] = score;
        chosen[start] = @intCast(pick);
        right = start;
    }
    var out: std.ArrayList(u8) = .empty;
    try out.ensureTotalCapacityPrecise(c.a, best[0].bytes);
    var cursor: usize = 0;
    while (cursor < src.len) {
        const pick = chosen[cursor];
        if (pick < tokens.len) {
            const token = tokens[pick];
            out.appendSliceAssumeCapacity(token);
            cursor += token.len;
        } else {
            const ext = extensions[pick - tokens.len];
            out.appendSliceAssumeCapacity(ext.key);
            cursor += ext.lowered.len;
        }
    }
    return out.items;
}

fn convert(c: *Context, input: Bytes, dest: Bytes, compress: bool) !void {
    c.where = dest;
    if (!std.mem.endsWith(u8, dest, ".cao")) return error.OutputMustBeCao;
    const core = try expandedSource(c, input);
    const converted = if (compress) try compactSource(c, core) else core;
    try c.save(dest, converted);
}

fn outFormat(c: *Context, out: *std.ArrayList(u8), chars: Bytes) !void {
    if (out.items.len + chars.len > output_limit) return error.OutputTooLarge;
    try out.appendSlice(c.a, chars);
}

fn formatSource(c: *Context, input: Bytes, dest: Bytes) !void {
    c.where = input;
    if (!std.mem.endsWith(u8, input, ".cao") and !std.mem.endsWith(u8, input, ".caox")) return error.ExpectedCaoSource;
    const src = try c.read(input, output_limit);
    try validate(src);
    var out: std.ArrayList(u8) = .empty;
    var depth: usize = 0;
    var line_pairs: usize = 0;
    var pos = skipLayout(src, 0);
    while (pos < src.len) : (pos = skipLayout(src, pos)) {
        const tail = src[pos..];
        const token = for (tokens) |t| {
            if (std.mem.startsWith(u8, tail, t)) break t;
        } else for (extensions) |t| {
            if (std.mem.startsWith(u8, tail, t.key)) break t.key;
        } else unreachable;
        const open = eq(token, "？草");
        const close = eq(token, "？？");
        if ((open or close or line_pairs == 16) and line_pairs != 0) {
            try outFormat(c, &out, "\n");
            line_pairs = 0;
        }
        if (close) depth -= 1;
        if (line_pairs == 0) {
            const spaces: [64]u8 = @splat(32);
            try outFormat(c, &out, spaces[0 .. 2 * @min(depth, 32)]);
        } else {
            try outFormat(c, &out, " ");
        }
        try outFormat(c, &out, token);
        pos += token.len;
        if (open) depth += 1;
        if (open or close) {
            try outFormat(c, &out, "\n");
            line_pairs = 0;
        } else {
            line_pairs += 1;
        }
    }
    if (line_pairs != 0) try outFormat(c, &out, "\n");
    c.where = dest;
    if (!std.mem.endsWith(u8, dest, ".cao")) return error.OutputMustBeCao;
    try c.save(dest, out.items);
}

fn run(c: *Context, args: []const [:0]const u8) !void {
    if (args.len == 2 and (eq(args[1], "--help") or eq(args[1], "-h"))) return c.print(usage);
    if (args.len == 2 and eq(args[1], "--version")) return c.print("caolib 0.9.0\n");
    if (args.len == 3 and (eq(args[1], "list") or eq(args[1], "verify"))) {
        const pkg = try package(c, args[2]);
        if (eq(args[1], "list")) {
            try c.print(try fmt(c.a, "{s} {s}\n", .{ pkg.name, pkg.version }));
            for (pkg.rows.items) |e| try c.print(try fmt(c.a, "{s}\t{s}\n", .{ @tagName(e.kind), e.name }));
        } else {
            _ = try licenseBytes(c, args[2], pkg.license_hash);
            for (pkg.rows.items) |e| _ = try load(c, try entryPath(c.*, args[2], e), e.hash);
            try c.print(try fmt(c.a, "OK {s} {s}: {d} entries\n", .{ pkg.name, pkg.version, pkg.rows.items.len }));
        }
        return;
    }
    if (args.len == 4 and eq(args[1], "format")) return formatSource(c, args[2], args[3]);
    if (args.len == 4 and eq(args[1], "expand")) return convert(c, args[2], args[3], false);
    if (args.len == 4 and eq(args[1], "compact")) return convert(c, args[2], args[3], true);
    if (args.len == 5 and eq(args[1], "pack")) return pack(c, args[2], args[3], args[4]);
    if (args.len == 4 and eq(args[1], "install")) return install(c, args[2], args[3]);
    if (args.len == 6 and eq(args[1], "lock")) return compose(c, args[2], args[3], args[4], args[5], true);
    if (args.len == 6 and eq(args[1], "build")) return compose(c, args[2], args[3], args[4], args[5], false);
    if (args.len >= 2 and std.mem.startsWith(u8, args[1], "deps-")) return @import("resolver.zig").run(c, args);
    if (args.len >= 2 and std.mem.startsWith(u8, args[1], "set-")) return @import("sets.zig").run(c, args);
    if (args.len >= 2 and std.mem.startsWith(u8, args[1], "registry-")) return @import("resolver.zig").dedupRun(c, args);
    return error.Usage;
}
pub fn main(init: std.process.Init) u8 {
    var c = Context{ .io = init.io, .a = init.arena.allocator() };
    const args = init.minimal.args.toSlice(c.a) catch return 1;
    run(&c, args) catch |err| {
        const msg = if (err == error.Usage) usage else fmt(c.a, "caolib: {s}: {s}\n", .{ c.where, @errorName(err) }) catch "caolib: out of memory\n";
        IO.File.stderr().writeStreamingAll(c.io, msg) catch {};
        return if (err == error.Usage) 2 else 1;
    };
    return 0;
}
