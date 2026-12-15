const std = @import("std");
const M = @import("main.zig");
const Ctx = M.Context;
const B = M.Bytes;
const E = M.Entry;
const Dir = std.Io.Dir;
const fmt = std.fmt.allocPrint;
const eq = struct {
    fn f(a: B, b: B) bool {
        return std.mem.eql(u8, a, b);
    }
}.f;
const Mode = enum { union_, intersect, diff, complement };
const Row = struct { item: E, root: B, origin: enum { left, right, both } };

fn mode(s: B) !Mode {
    if (eq(s, "union")) return .union_;
    if (eq(s, "intersect")) return .intersect;
    if (eq(s, "diff")) return .diff;
    if (eq(s, "complement")) return .complement;
    return error.Usage;
}
fn label(op: Mode) B {
    return if (op == .union_) "union" else @tagName(op);
}
fn rowOrder(_: void, a: Row, b: Row) bool {
    for ([_][2]B{
        .{ @tagName(a.item.kind), @tagName(b.item.kind) },
        .{ a.item.name, b.item.name },
        .{ a.item.hash, b.item.hash },
    }) |ab| {
        const order = std.mem.order(u8, ab[0], ab[1]);
        if (order != .eq) return order == .lt;
    }
    return false;
}
fn isDevice(s: B) bool {
    return eq(s, "con") or eq(s, "prn") or eq(s, "aux") or eq(s, "nul") or
        (s.len == 4 and (eq(s[0..3], "com") or eq(s[0..3], "lpt")) and std.ascii.isDigit(s[3]));
}
fn hasMember(p: M.Package, e: E) bool {
    const other = M.find(p, e.kind, e.name) orelse return false;
    return eq(e.hash, other.hash);
}
fn loadChecked(c: *Ctx, root: B, e: E, save_as: ?B) !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    var temp: Ctx = .{ .io = c.io, .a = arena.allocator() };
    checked(&temp, root, e, save_as) catch |err| {
        c.where = try c.a.dupe(u8, temp.where);
        return err;
    };
}
fn checked(c: *Ctx, root: B, e: E, save_as: ?B) !void {
    const bytes = try M.load(c, try M.entryPath(c.*, root, e), e.hash);
    if (save_as) |dest| try c.save(dest, bytes);
}
fn verify(c: *Ctx, root: B, p: M.Package) !B {
    const license = try M.licenseBytes(c, root, p.license_hash);
    for (p.rows.items) |e| try loadChecked(c, root, e, null);
    return license;
}
fn resolved(c: *Ctx, op: Mode, ar: B, a: M.Package, br: B, b: M.Package) ![]Row {
    if (op == .complement) {
        for (b.rows.items) |e| {
            if (hasMember(a, e)) continue;
            c.where = try fmt(c.a, "{s}: {s}/{s}@{s} not in universe", .{ br, @tagName(e.kind), e.name, e.hash });
            return error.NotSubset;
        }
    }
    var result: std.ArrayList(Row) = .empty;
    for (a.rows.items) |e| {
        const both = hasMember(b, e);
        const include = switch (op) {
            .union_ => true,
            .intersect => both,
            .diff, .complement => !both,
        };
        if (include) try result.append(c.a, .{ .item = e, .root = ar, .origin = if (both) .both else .left });
    }
    if (op == .union_) {
        for (b.rows.items) |e| {
            if (hasMember(a, e)) continue;
            try result.append(c.a, .{ .item = e, .root = br, .origin = .right });
        }
    }
    std.mem.sort(Row, result.items, {}, rowOrder);
    return result.items;
}
fn display(c: *Ctx, op: Mode, a: M.Package, b: M.Package, result: []Row) !void {
    var out: std.ArrayList(u8) = .empty;
    try out.appendSlice(c.a, try fmt(c.a, "CAO-EXPORT-SET\t1\noperation\t{s}\nleft\t{s}\t{s}\nright\t{s}\t{s}\ncount\t{d}\n", .{ label(op), a.name, a.version, b.name, b.version, result.len }));
    for (result) |row| try out.appendSlice(c.a, try fmt(c.a, "entry\t{s}\t{s}\t{s}\t{s}\n", .{ @tagName(row.item.kind), row.item.name, row.item.hash, @tagName(row.origin) }));
    // These rows are diagnostics, not members of the resulting set.
    var conflicts: std.ArrayList(Row) = .empty;
    for (a.rows.items) |e| {
        const other = M.find(b, e.kind, e.name) orelse continue;
        if (!eq(e.hash, other.hash)) try conflicts.append(c.a, .{ .item = e, .root = "", .origin = .left });
    }
    std.mem.sort(Row, conflicts.items, {}, rowOrder);
    for (conflicts.items) |row| {
        const e = row.item;
        const other = M.find(b, e.kind, e.name).?;
        try out.appendSlice(c.a, try fmt(c.a, "conflict\t{s}\t{s}\t{s}\t{s}\n", .{ @tagName(e.kind), e.name, e.hash, other.hash }));
    }
    try c.print(out.items);
}
fn ensureNoDependencies(c: *Ctx, root: B) !void {
    const path = try std.fs.path.join(c.a, &.{ root, "cao.deps" });
    const raw = c.read(path, M.manifest_limit) catch |err| if (err == error.FileNotFound) return else return err;
    var it = try M.records(raw, "CAO-DEPS\t1");
    if (it.next() != null) return error.PackageDependenciesRequireExplicitPlan;
}
fn materialize(c: *Ctx, ar: B, br: B, result: []Row, license: B, name: B, version: B, dest: B) !void {
    c.where = dest;
    if (result.len == 0) return error.EmptyResult;
    if (result.len > 128) return error.TooManyEntries;
    if (!M.ident(name) or isDevice(name)) return error.BadPackage;
    if (version.len > 64) return error.BadVersion;
    _ = std.SemanticVersion.parse(version) catch return error.BadVersion;
    for (result, 0..) |row, i| {
        if (isDevice(row.item.name)) return error.BadPortableEntryName;
        if (i != 0) {
            const prev = result[i - 1].item;
            if (prev.kind == row.item.kind and eq(prev.name, row.item.name)) {
                c.where = try fmt(c.a, "{s}/{s}", .{ @tagName(prev.kind), prev.name });
                return error.ExportConflict;
            }
        }
    }
    // Set operations cannot infer new transitive dependencies from export names.
    try ensureNoDependencies(c, ar);
    try ensureNoDependencies(c, br);
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    var nonce: [16]u8 = undefined;
    try c.io.randomSecure(&nonce);
    const hex = std.fmt.bytesToHex(nonce, .lower);
    const stage = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-set-{s}", .{&hex}) });
    const cwd = Dir.cwd();
    c.where = dest;
    try cwd.createDir(c.io, stage, .default_dir);
    errdefer cwd.deleteTree(c.io, stage) catch {};
    for ([_]B{ "fragments", "tools", "examples" }) |sub| {
        try cwd.createDir(c.io, try std.fs.path.join(c.a, &.{ stage, sub }), .default_dir);
    }
    try c.save(try std.fs.path.join(c.a, &.{ stage, "LICENSE" }), license);
    var index: std.ArrayList(u8) = .empty;
    try index.appendSlice(c.a, try fmt(c.a, "CAO-INDEX\t1\npackage\t{s}\t{s}\n", .{ name, version }));
    for (result) |row| {
        const e = row.item;
        const path = try M.entryPath(c.*, stage, e);
        try loadChecked(c, row.root, e, path);
        try index.appendSlice(c.a, try fmt(c.a, "file\t{s}\t{s}\n", .{ @tagName(e.kind), e.name }));
    }
    const idx = try std.fs.path.join(c.a, &.{ stage, "cao.index" });
    try c.save(idx, index.items);
    try M.pack(c, stage, idx, try std.fs.path.join(c.a, &.{ stage, "cao.package" }));
    c.where = dest;
    try cwd.renamePreserve(stage, cwd, dest, c.io);
}
pub fn run(c: *Ctx, args: []const [:0]const u8) !void {
    const pack = eq(args[1], "set-pack");
    if (args.len != @as(usize, if (pack) 8 else 4)) return error.Usage;
    const op = try mode(if (pack) args[2] else args[1][4..]);
    const ar = args[if (pack) 3 else 2];
    const br = args[if (pack) 4 else 3];
    const a = try M.package(c, ar);
    const b = try M.package(c, br);
    const la = try verify(c, ar, a);
    const lb = try verify(c, br, b);
    const rows = try resolved(c, op, ar, a, br, b);
    if (!pack) return display(c, op, a, b, rows);
    if (!eq(la, lb)) {
        c.where = br;
        return error.LicenseMismatch;
    }
    try materialize(c, ar, br, rows, la, args[5], args[6], args[7]);
    try c.print(try fmt(c.a, "OK {s} {s}: {d} entries\n", .{ args[5], args[6], rows.len }));
}
