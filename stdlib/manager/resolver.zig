const std = @import("std");
const M = @import("main.zig");
const B = M.Bytes;
const Ctx = M.Context;
const Effects = @import("effects.zig");
const V = std.SemanticVersion;
const eq = struct {
    fn f(a: B, b: B) bool {
        return std.mem.eql(u8, a, b);
    }
}.f;
const fmt = std.fmt.allocPrint;
const Dir = std.Io.Dir;
const limit = 128;
const package_limit = 48;
const search_limit = 12000;

const Constraint = struct {
    raw: B,
    ver: V,
    mode: Mode,
    const Mode = enum { exact, caret, tilde };

    fn parse(raw: B) !Constraint {
        if (raw.len == 0 or raw.len > 65) return error.BadConstraint;
        const mode: Mode = switch (raw[0]) {
            '^' => .caret,
            '~' => .tilde,
            else => .exact,
        };
        const ver = V.parse(if (mode == .exact) raw else raw[1..]) catch return error.BadConstraint;
        if (mode != .exact and (ver.pre != null or ver.build != null)) return error.BadConstraint;
        return .{ .raw = raw, .ver = ver, .mode = mode };
    }
    fn matches(con: Constraint, raw: B, v: V) bool {
        if (con.mode == .exact) return eq(con.raw, raw);
        if (v.pre != null or V.order(v, con.ver) == .lt or v.major != con.ver.major) return false;
        if (con.mode == .tilde or con.ver.major == 0) {
            if (v.minor != con.ver.minor) return false;
            if (con.mode == .caret and con.ver.minor == 0 and v.patch != con.ver.patch) return false;
        }
        return true;
    }
};
const Req = struct { name: B, con: Constraint, from: B };
const Use = struct { name: B, kind: M.Kind, item: B };
const Workspace = struct { raw: B, req: []Req, uses: []Use, effect_budget: ?Effects.Mask };
const Candidate = struct {
    name: B,
    ver_raw: B,
    ver: V,
    rel: B,
    root: B,
    pkg: ?M.Package = null,
    deps_raw: ?B = null,
    deps: []Req = &.{},
    effects: []Effects.Rule = &.{},
};
const Pin = struct { name: B, version: B, manifest: B, deps: B };

fn component(p: B) bool {
    return M.ident(p) and !eq(p, "con") and !eq(p, "prn") and !eq(p, "aux") and !eq(p, "nul") and
        !(p.len == 4 and (eq(p[0..3], "com") or eq(p[0..3], "lpt")) and std.ascii.isDigit(p[3]));
}
fn safeRel(s: B) bool {
    if (s.len > 192 or s.len == 0) return false;
    var parts = std.mem.splitScalar(u8, s, '/');
    while (parts.next()) |p| if (!component(p)) return false;
    return true;
}
fn reqRow(row: [3]B, from: B) !Req {
    if (!eq(row[0], "require") or !component(row[1])) return error.BadRequirement;
    return .{ .name = row[1], .con = try Constraint.parse(row[2]), .from = from };
}
fn readWorkspace(c: *Ctx, path: B) !Workspace {
    const raw = try c.read(path, M.manifest_limit);
    const strict = std.mem.startsWith(u8, raw, "CAO-WORKSPACE\t2\n");
    var it = try M.records(raw, if (strict) "CAO-WORKSPACE\t2" else "CAO-WORKSPACE\t1");
    const budget: ?Effects.Mask = if (strict) blk: {
        const line = it.next() orelse return error.MissingEffectBudget;
        if (!std.mem.startsWith(u8, line, "allow\t")) return error.MissingEffectBudget;
        const row = try M.columns(2, line);
        break :blk try Effects.parse(row[1]);
    } else null;
    var req: std.ArrayList(Req) = .empty;
    var uses: std.ArrayList(Use) = .empty;
    var n: usize = 0;
    while (it.next()) |line| {
        n += 1;
        if (n > limit) return error.TooManyWorkspaceRows;
        if (std.mem.startsWith(u8, line, "require\t")) {
            try req.append(c.a, try reqRow(try M.columns(3, line), "workspace"));
        } else {
            const r = try M.columns(4, line);
            if (!eq(r[0], "use") or !component(r[1]) or !M.ident(r[3])) return error.BadUse;
            try uses.append(c.a, .{ .name = r[1], .kind = std.meta.stringToEnum(M.Kind, r[2]) orelse return error.UnknownKind, .item = r[3] });
        }
    }
    if (req.items.len == 0) return error.NoRootRequirements;
    return .{ .raw = raw, .req = req.items, .uses = uses.items, .effect_budget = budget };
}
fn before(_: void, a: Candidate, b: Candidate) bool {
    const name_order = std.mem.order(u8, a.name, b.name);
    if (name_order != .eq) return name_order == .lt;
    const ver_order = V.order(a.ver, b.ver);
    if (ver_order != .eq) return ver_order == .gt;
    const raw_order = std.mem.order(u8, a.ver_raw, b.ver_raw);
    if (raw_order != .eq) return raw_order == .lt;
    return std.mem.order(u8, a.rel, b.rel) == .lt;
}
fn readRegistry(c: *Ctx, root: B, inspect_duplicates: bool) ![]Candidate {
    const path = try std.fs.path.join(c.a, &.{ root, "cao.registry" });
    var lines = try M.records(try c.read(path, M.manifest_limit), "CAO-REGISTRY\t1");
    var reg: std.ArrayList(Candidate) = .empty;
    while (lines.next()) |line| {
        if (reg.items.len == limit) return error.TooManyRegistryEntries;
        const r = try M.columns(4, line);
        if (!eq(r[0], "package") or !component(r[1]) or !safeRel(r[3]) or r[2].len > 64) return error.BadRegistryEntry;
        const v = V.parse(r[2]) catch return error.BadRegistryVersion;
        for (reg.items) |e| {
            const same = eq(e.name, r[1]) and eq(e.ver_raw, r[2]);
            if (!inspect_duplicates and (same or eq(e.rel, r[3]))) return error.DuplicateRegistryEntry;
            if (inspect_duplicates and !same and eq(e.rel, r[3])) return error.RegistryPathConflict;
        }
        try reg.append(c.a, .{ .name = r[1], .ver_raw = r[2], .ver = v, .rel = r[3], .root = try std.fs.path.join(c.a, &.{ root, r[3] }) });
    }
    std.mem.sort(Candidate, reg.items, {}, before);
    return reg.items;
}
fn materialize(c: *Ctx, p: *Candidate) !void {
    if (p.pkg != null) return;
    const pkg = try M.package(c, p.root);
    if (!eq(pkg.name, p.name) or !eq(pkg.version, p.ver_raw)) return error.RegistryManifestMismatch;
    const path = try std.fs.path.join(c.a, &.{ p.root, "cao.deps" });
    const raw: ?B = c.read(path, M.manifest_limit) catch |e| if (e == error.FileNotFound) null else return e;
    var deps: std.ArrayList(Req) = .empty;
    var effects: std.ArrayList(Effects.Rule) = .empty;
    if (raw) |text| {
        const declared = std.mem.startsWith(u8, text, "CAO-DEPS\t2\n");
        var it = try M.records(text, if (declared) "CAO-DEPS\t2" else "CAO-DEPS\t1");
        const from = try fmt(c.a, "{s}@{s}", .{ p.name, p.ver_raw });
        while (it.next()) |line| {
            if (deps.items.len + effects.items.len == limit) return error.TooManyDependencyRows;
            if (declared and std.mem.startsWith(u8, line, "effect\t")) {
                const row = try M.columns(4, line);
                const kind = std.meta.stringToEnum(M.Kind, row[1]) orelse return error.UnknownKind;
                if (M.find(pkg, kind, row[2]) == null) return error.UnknownEffectEntry;
                for (effects.items) |rule| {
                    if (rule.kind == kind and eq(rule.entry, row[2])) return error.DuplicateEffectEntry;
                }
                try effects.append(c.a, .{ .kind = kind, .entry = row[2], .mask = try Effects.parse(row[3]) });
            } else try deps.append(c.a, try reqRow(try M.columns(3, line), from));
        }
    }
    p.pkg = pkg;
    p.deps_raw = raw;
    p.deps = deps.items;
    p.effects = effects.items;
}

const Why = struct {
    err: anyerror,
    need: Req,
    other: ?Req = null,
    selected: ?*Candidate = null,
};
const Solver = struct {
    c: *Ctx,
    reg: []Candidate,
    uses: []Use,
    pending: std.ArrayList(Req) = .empty,
    selected: std.ArrayList(*Candidate) = .empty,
    steps: usize = 0,
    why: ?Why = null,
    pins: ?[]Pin = null,

    fn resolved(s: *const Solver, name: B) ?*Candidate {
        for (s.selected.items) |p| if (eq(p.name, name)) return p;
        return null;
    }
    fn allowedPin(s: *const Solver, p: *Candidate) bool {
        for (s.pins orelse return true) |pin| {
            if (eq(p.name, pin.name)) return eq(p.ver_raw, pin.version);
        }
        return false;
    }
    fn note(s: *Solver, why: Why) bool {
        // Keep the deepest cause, rather than reporting a parent candidate generically.
        if (s.why == null) s.why = why;
        return false;
    }
    fn visit(s: *Solver, index: usize, state: *[package_limit]u2) ?Req {
        if (state[index] == 2) return null;
        state[index] = 1;
        const p = s.selected.items[index];
        for (p.deps) |req| {
            for (s.selected.items, 0..) |next, j| {
                if (!eq(next.name, req.name)) continue;
                if (state[j] == 1) return req;
                if (s.visit(j, state)) |bad| return bad;
                break;
            }
        }
        state[index] = 2;
        return null;
    }
    fn finish(s: *Solver) bool {
        for (s.uses) |u| {
            if (s.resolved(u.name) == null) return s.note(.{ .err = error.UndeclaredUse, .need = .{ .name = u.name, .con = .{ .raw = u.item, .ver = .{ .major = 0, .minor = 0, .patch = 0 }, .mode = .exact }, .from = "workspace use" } });
        }
        var state: [package_limit]u2 = @splat(0);
        for (0..s.selected.items.len) |index| if (s.visit(index, &state)) |bad| return s.note(.{ .err = error.DependencyCycle, .need = bad });
        return true;
    }
    fn one(s: *Solver) !bool {
        s.steps += 1;
        if (s.steps > search_limit) return error.DependencySearchLimit;
        var first: ?Req = null;
        for (s.pending.items) |req| {
            if (s.resolved(req.name)) |p| {
                if (!req.con.matches(p.ver_raw, p.ver)) {
                    var other: ?Req = null;
                    for (s.pending.items) |prev| if (eq(req.name, prev.name) and prev.con.matches(p.ver_raw, p.ver)) {
                        other = prev;
                        break;
                    };
                    return s.note(.{ .err = error.VersionConflict, .need = req, .other = other, .selected = p });
                }
            } else if (first == null or std.mem.order(u8, req.name, first.?.name) == .lt) first = req;
        }
        const need = first orelse return s.finish();
        if (s.selected.items.len == package_limit) return error.TooManyResolvedPackages;
        var present = false;
        var eligible = false;
        var exports_miss = false;
        var other: ?Req = null;
        for (s.reg) |*p| {
            if (!eq(p.name, need.name) or !s.allowedPin(p)) continue;
            present = true;
            if (!need.con.matches(p.ver_raw, p.ver)) continue;
            var fits = true;
            for (s.pending.items) |r| {
                if (eq(r.name, p.name) and !r.con.matches(p.ver_raw, p.ver)) {
                    fits = false;
                    other = r;
                    break;
                }
            }
            if (!fits) continue;
            try materialize(s.c, p);
            for (s.uses) |u| if (eq(u.name, p.name) and M.find(p.pkg.?, u.kind, u.item) == null) {
                fits = false;
                exports_miss = true;
                break;
            };
            if (!fits) continue;
            eligible = true;
            const old_len = s.pending.items.len;
            try s.pending.appendSlice(s.c.a, p.deps);
            try s.selected.append(s.c.a, p);
            if (try s.one()) return true;
            _ = s.selected.pop();
            s.pending.shrinkRetainingCapacity(old_len);
        }
        if (!eligible) return s.note(.{
            .err = if (!present) error.MissingPackage else if (exports_miss) error.MissingExport else error.VersionConflict,
            .need = need,
            .other = other,
        });
        return false;
    }
    fn solve(s: *Solver, ws: Workspace) !void {
        try s.pending.appendSlice(s.c.a, ws.req);
        if (try s.one()) return;
        const why = s.why orelse return error.UnresolvedDependencies;
        const base = try fmt(s.c.a, "{s} {s} required by {s}", .{ why.need.name, why.need.con.raw, why.need.from });
        const other = if (why.other) |o| try fmt(s.c.a, "; also {s} required by {s}", .{ o.con.raw, o.from }) else "";
        const sel = if (why.selected) |p| try fmt(s.c.a, "; trying {s}@{s}", .{ p.name, p.ver_raw }) else "";
        s.c.where = try fmt(s.c.a, "{s}{s}{s}", .{ base, other, sel });
        return why.err;
    }
};

fn pinRows(c: *Ctx, raw: B, workspace: B) ![]Pin {
    var it = try M.records(raw, "CAO-DEPS-LOCK\t1");
    const ws = try M.columns(2, it.next() orelse return error.BadDepsLock);
    if (!eq(ws[0], "workspace") or !M.isHash(ws[1])) return error.BadDepsLock;
    const expected_digest = M.hash(workspace);
    if (!eq(ws[1], &expected_digest)) return error.WorkspaceLockMismatch;
    var pins: std.ArrayList(Pin) = .empty;
    var exports_started = false;
    var rows: usize = 0;
    while (it.next()) |line| {
        rows += 1;
        if (rows > limit + package_limit) return error.BadDepsLock;
        if (std.mem.startsWith(u8, line, "package\t") and !exports_started) {
            const r = try M.columns(5, line);
            if (!component(r[1]) or !M.isHash(r[3]) or !(M.isHash(r[4]) or eq(r[4], "-"))) return error.BadDepsLock;
            if (r[2].len > 64) return error.BadDepsLock;
            _ = V.parse(r[2]) catch return error.BadDepsLock;
            if (pins.items.len >= package_limit) return error.BadDepsLock;
            for (pins.items) |pin| if (eq(pin.name, r[1])) return error.DuplicateLockPackage;
            try pins.append(c.a, .{ .name = r[1], .version = r[2], .manifest = r[3], .deps = r[4] });
        } else {
            exports_started = true;
            const r = try M.columns(6, line);
            if (!eq(r[0], "use") or !component(r[1]) or !M.isHash(r[5])) return error.BadDepsLock;
        }
    }
    if (pins.items.len == 0) return error.BadDepsLock;
    return pins.items;
}
fn verifyPins(c: *Ctx, candidates: []Candidate, pins: []Pin) !void {
    for (pins) |pin| {
        const p = for (candidates) |*v| {
            if (eq(v.name, pin.name) and eq(v.ver_raw, pin.version)) break v;
        } else {
            c.where = try fmt(c.a, "{s}@{s}", .{ pin.name, pin.version });
            return error.LockedVersionMissing;
        };
        try materialize(c, p);
        const actual_manifest = M.hash(p.pkg.?.raw);
        c.where = try fmt(c.a, "{s}@{s}", .{ p.name, p.ver_raw });
        if (!eq(pin.manifest, &actual_manifest)) return error.LockedManifestMismatch;
        const actual_deps = if (p.deps_raw) |text| M.hash(text) else undefined;
        if (!eq(pin.deps, if (p.deps_raw != null) &actual_deps else "-")) return error.LockedDependencyMetadataMismatch;
    }
}
fn packageBefore(_: void, a: *Candidate, b: *Candidate) bool {
    return std.mem.order(u8, a.name, b.name) == .lt;
}
fn append(c: *Ctx, out: *std.ArrayList(u8), text: B, max: usize) !void {
    if (out.items.len + text.len > max) return error.OutputTooLarge;
    try out.appendSlice(c.a, text);
}
fn lockBytes(s: *Solver, ws: Workspace) !B {
    const c = s.c;
    var out: std.ArrayList(u8) = .empty;
    const ws_hash = M.hash(ws.raw);
    try append(c, &out, try fmt(c.a, "CAO-DEPS-LOCK\t1\nworkspace\t{s}\n", .{&ws_hash}), M.manifest_limit);
    std.mem.sort(*Candidate, s.selected.items, {}, packageBefore);
    for (s.selected.items) |p| {
        const pkg_hash = M.hash(p.pkg.?.raw);
        const dep_hash = if (p.deps_raw) |text| M.hash(text) else undefined;
        try append(c, &out, try fmt(c.a, "package\t{s}\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, &pkg_hash, if (p.deps_raw != null) &dep_hash else "-" }), M.manifest_limit);
    }
    for (ws.uses) |u| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        try append(c, &out, try fmt(c.a, "use\t{s}\t{s}\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, @tagName(u.kind), u.item, e.hash }), M.manifest_limit);
    }
    return out.items;
}
fn verifyAll(s: *Solver) !void {
    for (s.selected.items) |p| {
        var a = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer a.deinit();
        var tmp: Ctx = .{ .a = a.allocator(), .io = s.c.io };
        verifyPkg(&tmp, p) catch |err| {
            s.c.where = try s.c.a.dupe(u8, tmp.where);
            return err;
        };
    }
}
fn verifyPkg(tmp: *Ctx, p: *Candidate) !void {
    _ = try M.licenseBytes(tmp, p.root, p.pkg.?.license_hash);
    for (p.pkg.?.rows.items) |e| _ = try M.load(tmp, try M.entryPath(tmp.*, p.root, e), e.hash);
}
fn show(s: *Solver, ws: Workspace) !void {
    const c = s.c;
    std.mem.sort(*Candidate, s.selected.items, {}, packageBefore);
    for (ws.req) |req| try c.print(try fmt(c.a, "workspace -> {s}@{s} ({s})\n", .{ req.name, s.resolved(req.name).?.ver_raw, req.con.raw }));
    for (s.selected.items) |p| for (p.deps) |req| try c.print(try fmt(c.a, "{s}@{s} -> {s}@{s} ({s})\n", .{ p.name, p.ver_raw, req.name, s.resolved(req.name).?.ver_raw, req.con.raw }));
}
fn build(s: *Solver, ws: Workspace, dest: B) !void {
    const c = s.c;
    if (ws.uses.len == 0) return error.NoBuildEntries;
    c.where = dest;
    if (!std.mem.endsWith(u8, dest, ".cao")) return error.OutputMustBeCao;
    var out: std.ArrayList(u8) = .empty;
    for (ws.uses) |u| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        const data = try M.load(c, try M.entryPath(c.*, p.root, e), e.hash);
        try append(c, &out, data, M.output_limit);
    }
    try c.save(dest, out.items);
}
// The existing dependency resolver authenticates each selected emitter.
// The CBL3 record must also agree byte for byte with both its source and
// the actual emitted ELF object. Never mint a replacement lock here.
fn runSdk(c: *Ctx, env: *const std.process.Environ.Map, runner: ?B, exe: B, argv_tail: []const B, in: std.process.SpawnOptions.StdIo, out: std.process.SpawnOptions.StdIo) !void {
    var argv: std.ArrayList(B) = .empty;
    if (runner) |path| try argv.append(c.a, path);
    try argv.append(c.a, exe);
    try argv.appendSlice(c.a, argv_tail);
    c.where = exe;
    var child = try std.process.spawn(c.io, .{
        .argv = argv.items,
        .environ_map = env,
        .stdin = in,
        .stdout = out,
    });
    if (!(try child.wait(c.io)).success()) return error.NativeBuildFailed;
}
fn cbl3Match(record: B, machine: u32, role: u32, source: B, object: B) !void {
    const header = 216;
    if (record.len < header or !eq(record[0..4], "CBL3")) return error.BadObjectLock;
    const read = std.mem.readInt;
    if (read(u32, record[4..8], .little) != machine) return error.WrongNativeTarget;
    if (read(u32, record[8..12], .little) != role) return error.WrongObjectRole;
    const sl: usize = read(u32, record[12..16], .little);
    const al: usize = read(u32, record[16..20], .little);
    const ol: usize = read(u32, record[20..24], .little);
    if (sl == 0 or al == 0 or sl > 65536 or al > 4096 or ol < 64 or ol > 65536 or
        record.len != header + sl + al + ol) return error.BadObjectLock;
    if (!eq(source, record[header..][0..sl])) return error.LockedEmitterMismatch;
    if (!eq(object, record[header + sl + al ..])) return error.LockedObjectMismatch;
}
fn buildTrio(s: *Solver, ws: Workspace, args: []const [:0]const u8) !void {
    const host = @import("builtin");
    if (host.os.tag != .linux) return error.NativeSdkUnavailable;
    const target: B = args[8];
    const arm = eq(target, "linux-arm64");
    if (!arm and !eq(target, "linux-riscv64")) return error.WrongNativeTarget;
    const machine: u32 = if (arm) 183 else 243;
    const c = s.c;
    const cwd = Dir.cwd();
    const dest = args[6];
    const base = std.fs.path.basename(dest);
    c.where = dest;
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    if (cwd.access(c.io, dest, .{})) |_| return error.PathAlreadyExists else |err| {
        if (err != error.FileNotFound) return err;
    }
    const author = eq(args[7], "--armrv-author");
    const runner_index: usize = if (author) 11 else 13;
    const runner: ?B = if (args.len == runner_index + 1) blk: {
        if (!std.fs.path.isAbsolute(args[runner_index])) return error.TrustedRunnerMustBeAbsolute;
        break :blk try cwd.realPathFileAlloc(c.io, args[runner_index], c.a);
    } else null;
    if (runner == null and (if (arm) host.cpu.arch != .aarch64 else host.cpu.arch != .riscv64)) return error.NativeSdkUnavailable;
    if (ws.uses.len != 3) return error.ExpectedThreeBuildEntries;
    for (ws.uses, 0..) |u, i| {
        for (ws.uses[0..i]) |v| if (eq(v.name, u.name)) return error.ExpectedDistinctPackages;
    }
    const sdk = try cwd.realPathFileAlloc(c.io, args[5], c.a);
    const cross_x64 = host.cpu.arch == .x86_64;
    const compiler = try std.fs.path.join(c.a, &.{ sdk, "bootstrap", if (cross_x64) "linux-x64" else target, "cao" });
    const linker = try std.fs.path.join(c.a, &.{ sdk, "native-toolchain/experimental", target, "cao-prel-link-trio" });
    const parent = std.fs.path.dirname(dest) orelse ".";
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const temp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-trio-{s}", .{&rand}) });
    try cwd.createDir(c.io, temp, .fromMode(0o700));
    defer cwd.deleteTree(c.io, temp) catch {};
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "/nonexistent");
    var packet: std.ArrayList(u8) = .empty;
    var sources: [3]B = undefined;
    var records: [3]B = undefined;
    const abi = if (author) try c.read(args[9], 4096) else "";
    if (author and abi.len == 0) return error.BadObjectLock;
    const author_options = [_]B{ "--author-app", "--author-stdlib", "--author-provider" };
    for (ws.uses, 0..) |u, i| {
        const pkg = s.resolved(u.name).?;
        const entry = M.find(pkg.pkg.?, u.kind, u.item).?;
        const source = try M.load(c, try M.entryPath(c.*, pkg.root, entry), entry.hash);
        sources[i] = source;
        if (author) continue;
        const record = try c.read(args[9 + i], 216 + 2 * 65536 + 4096);
        // Check source and sizes before any executable is built.
        if (record.len < 216 or !eq(record[0..4], "CBL3")) return error.BadObjectLock;
        const sl: usize = std.mem.readInt(u32, record[12..16], .little);
        const al: usize = std.mem.readInt(u32, record[16..20], .little);
        const ol: usize = std.mem.readInt(u32, record[20..24], .little);
        if (sl > 65536 or al > 4096 or ol > 65536 or record.len != 216 + sl + al + ol) return error.BadObjectLock;
        try cbl3Match(record, machine, @intCast(i + 1), source, record[216 + sl + al ..]);
        records[i] = record;
    }
    for (sources, 0..) |source, i| {
        const src = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "{d}.cao", .{i}) });
        const writer = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "{d}.emit", .{i}) });
        const obj = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "{d}.obj", .{i}) });
        try c.save(src, source);
        try runSdk(c, &env, if (cross_x64) null else runner, compiler, &.{ target, src, writer }, .ignore, .ignore);
        {
            const fd = try cwd.createFile(c.io, obj, .{ .exclusive = true });
            defer fd.close(c.io);
            try runSdk(c, &env, runner, writer, &.{}, .ignore, .{ .file = fd });
        }
        const bytes = try c.read(obj, 65536);
        if (author) {
            if (source.len == 0 or source.len > 65536 or bytes.len < 64) return error.BadObjectLock;
            var header: [16]u8 = undefined;
            @memcpy(header[0..4], "CBI3");
            std.mem.writeInt(u32, header[4..8], @intCast(source.len), .little);
            std.mem.writeInt(u32, header[8..12], @intCast(abi.len), .little);
            std.mem.writeInt(u32, header[12..16], @intCast(bytes.len), .little);
            var request: std.ArrayList(u8) = .empty;
            try request.appendSlice(c.a, &header);
            try request.appendSlice(c.a, source);
            try request.appendSlice(c.a, abi);
            try request.appendSlice(c.a, bytes);
            const input = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "{d}.cbi3", .{i}) });
            const lock = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "{d}.cbl3", .{i}) });
            try c.save(input, request.items);
            {
                const in = try cwd.openFile(c.io, input, .{});
                defer in.close(c.io);
                const out = try cwd.createFile(c.io, lock, .{ .exclusive = true });
                defer out.close(c.io);
                try runSdk(c, &env, runner, linker, &.{author_options[i]}, .{ .file = in }, .{ .file = out });
            }
            records[i] = try c.read(lock, 216 + 2 * 65536 + 4096);
        } else {
            c.where = args[9 + i];
        }
        const record = records[i];
        try cbl3Match(record, machine, @intCast(i + 1), source, bytes);
        try packet.appendSlice(c.a, record);
    }
    const frame = try std.fs.path.join(c.a, &.{ temp, "locked" });
    const output = try std.fs.path.join(c.a, &.{ temp, "app" });
    try c.save(frame, packet.items);
    {
        const in = try cwd.openFile(c.io, frame, .{});
        defer in.close(c.io);
        const out = try cwd.createFile(c.io, output, .{ .exclusive = true, .permissions = .fromMode(0o700) });
        defer out.close(c.io);
        try runSdk(c, &env, runner, linker, &.{}, .{ .file = in }, .{ .file = out });
    }
    c.where = dest;
    try cwd.renamePreserve(output, cwd, dest, c.io);
}
fn runWinStep(c: *Ctx, env: *const std.process.Environ.Map, runner: ?B, tool: B, from: B, to: B) !void {
    const host = @import("builtin");
    const cwd = Dir.cwd();
    const in = try cwd.openFile(c.io, from, .{});
    defer in.close(c.io);
    const out = try cwd.createFile(c.io, to, .{ .exclusive = true, .permissions = if (host.os.tag == .windows) .default_file else .fromMode(0o700) });
    defer out.close(c.io);
    try runSdk(c, env, runner, tool, &.{}, .{ .file = in }, .{ .file = out });
}
const win_frame_limit = 24 + 5 * 4096 + 65536;
fn checkWinFrame(frame: B, source: B) !void {
    if (frame.len < 24 or frame.len > win_frame_limit or !eq(frame[0..4], "CWB3")) return error.BadNativeInput;
    var end: usize = 24;
    for (0..5) |i| {
        const n = std.mem.readInt(u32, frame[4 + 4 * i ..][0..4], .little);
        if (n == 0 or n > 4096 or n > frame.len - end) return error.BadNativeInput;
        if (i == 0 and !eq(source, frame[end..][0..n])) return error.LockedSourceMismatch;
        end += n;
    }
    if (frame.len - end < 20 or frame.len - end > 65536) return error.BadNativeInput;
}
// CWA1 authoring is explicit and accepts a trusted ABI and COFF, not a
// promise about the provenance of those external inputs. The Cao builder
// independently checks the CWB3 authored by the Cao executable.
fn buildWin(s: *Solver, ws: Workspace, args: []const [:0]const u8) !void {
    const host = @import("builtin");
    const c = s.c;
    const cwd = Dir.cwd();
    const fresh = eq(args[7], "--win64-author");
    const runner_index: usize = if (fresh) 11 else 10;
    const runner: ?B = if (args.len == runner_index + 1) blk: {
        if (host.os.tag != .linux) return error.NativeSdkUnavailable;
        if (!std.fs.path.isAbsolute(args[runner_index])) return error.TrustedRunnerMustBeAbsolute;
        break :blk try cwd.realPathFileAlloc(c.io, args[runner_index], c.a);
    } else null;
    if (runner == null and (host.os.tag != .windows or host.cpu.arch != .x86_64)) return error.NativeSdkUnavailable;

    const dest = args[6];
    const base = std.fs.path.basename(dest);
    c.where = dest;
    if (base.len <= 4 or !std.ascii.endsWithIgnoreCase(base, ".exe")) return error.OutputMustBeExe;
    if (cwd.access(c.io, dest, .{})) |_| return error.PathAlreadyExists else |err| {
        if (err != error.FileNotFound) return err;
    }
    const sdk = try cwd.realPathFileAlloc(c.io, args[5], c.a);
    const dir = try std.fs.path.join(c.a, &.{ sdk, "native-toolchain", "experimental", "win64" });
    const author = try std.fs.path.join(c.a, &.{ dir, "cao-coff-lock-author.exe" });
    const linker = try std.fs.path.join(c.a, &.{ dir, "cao-coff-build-stdlib.exe" });
    const parent = std.fs.path.dirname(dest) orelse ".";
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const temp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-win-{s}", .{&rand}) });
    try cwd.createDir(c.io, temp, if (host.os.tag == .windows) .default_dir else .fromMode(0o700));
    defer cwd.deleteTree(c.io, temp) catch {};
    const package_src = try std.fs.path.join(c.a, &.{ temp, "app.cao" });
    try build(s, ws, package_src);
    const source = try c.read(package_src, 4096);
    if (source.len == 0 or source.len > 4096) return error.BadNativeInput;
    const locked = try std.fs.path.join(c.a, &.{ temp, "locked" });
    const output = try std.fs.path.join(c.a, &.{ temp, "app.exe" });
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "");
    if (fresh) {
        const abi = try c.read(args[8], 4096);
        const obj = try c.read(args[9], 65536);
        if (abi.len == 0 or abi.len > 4096 or obj.len < 20 or obj.len > 65536) return error.BadNativeInput;
        var header: [12]u8 = undefined;
        @memcpy(header[0..4], "CWA1");
        std.mem.writeInt(u32, header[4..8], @intCast(source.len), .little);
        std.mem.writeInt(u32, header[8..12], @intCast(abi.len), .little);
        const request = try std.mem.concat(c.a, u8, &.{ &header, source, abi, obj });
        const input = try std.fs.path.join(c.a, &.{ temp, "request" });
        try c.save(input, request);
        try runWinStep(c, &env, runner, author, input, locked);
    } else {
        const frame = try c.read(args[8], win_frame_limit);
        try checkWinFrame(frame, source);
        try c.save(locked, frame);
    }
    try runWinStep(c, &env, runner, linker, locked, output);
    const pe = try c.read(output, M.output_limit);
    if (pe.len < 64 or pe.len > M.output_limit or !eq(pe[0..2], "MZ")) return error.BadNativeOutput;
    c.where = dest;
    try cwd.renamePreserve(output, cwd, dest, c.io);
}
// Use the same checked resolver snapshot as deps-build. The trusted SDK
// root supplies fixed executable paths, not a shell command or PATH lookup.
fn dynamicBoundSuffix(args: []const [:0]const u8) usize {
    if (args.len < 18 or !eq(args[8], "--provider-objects")) return 0;
    for ([_]usize{ 16, 18, 20 }) |n| {
        if (args.len <= n) continue;
        const tail = args[n..];
        const shared = eq(tail[0], "--shared");
        const step: usize = if (shared) 2 else if (eq(tail[0], "--dynamic")) 3 else continue;
        if (tail.len % step != 0 or tail.len > step * 8) continue;
        var i: usize = 0;
        while (i < tail.len and eq(tail[i], tail[0])) : (i += step) {}
        if (i == tail.len) return tail.len;
    }
    return 0;
}
fn buildExecutable(s: *Solver, ws: Workspace, args: []const [:0]const u8) !void {
    if (args.len >= 9 and (eq(args[7], "--win64-author") or eq(args[7], "--win64-locked"))) return buildWin(s, ws, args);
    if (args.len >= 10 and (eq(args[7], "--armrv-objects") or eq(args[7], "--armrv-author"))) return buildTrio(s, ws, args);
    const target = @import("builtin");
    if (target.os.tag != .linux or target.cpu.arch != .x86_64) return error.NativeSdkUnavailable;
    const c = s.c;
    const cwd = Dir.cwd();
    const dest = args[6];
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    c.where = dest;
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    if (cwd.access(c.io, dest, .{})) |_| return error.PathAlreadyExists else |err| {
        if (err != error.FileNotFound) return err;
    }
    const sdk = try cwd.realPathFileAlloc(c.io, args[5], c.a);
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const temp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-build-{s}", .{&rand}) });
    try cwd.createDir(c.io, temp, .fromMode(0o700));
    defer cwd.deleteTree(c.io, temp) catch {};
    const source = try std.fs.path.join(c.a, &.{ temp, "app.cao" });
    const output = try std.fs.path.join(c.a, &.{ temp, "app" });
    try build(s, ws, source);
    var argv: std.ArrayList(B) = .empty;
    if (args.len == 7) {
        const exe = try std.fs.path.join(c.a, &.{ sdk, "bootstrap/linux-x64/cao" });
        try argv.appendSlice(c.a, &.{ exe, "linux-x64", source, output });
    } else {
        const exe = try std.fs.path.join(c.a, &.{ sdk, "native-toolchain/experimental/linux-x64/cao-bound-schedule" });
        const n = args.len - dynamicBoundSuffix(args);
        if (n == 16 or n == 18 or n == 20) {
            // The native SDK reads and verifies each original object; the
            // resolver never reissues an object lock or rewrites provider input.
            try argv.appendSlice(c.a, &.{ exe, if (n == 16) "--native-bound-two" else if (n == 18) "--native-bound-three" else "--native-bound-four", sdk, output, source, args[7] });
            for (args[9..]) |arg| try argv.append(c.a, arg);
        } else {
            try argv.appendSlice(c.a, &.{ exe, "--native-bound" });
            if (args.len == 13 and eq(args[8], "--provider-object")) try argv.append(c.a, args[8]);
            try argv.appendSlice(c.a, &.{ sdk, output, source, args[7] });
            if (args.len == 12 or args.len == 13) {
                const from: usize = if (args.len == 12) 8 else 9;
                for (args[from..]) |arg| try argv.append(c.a, arg);
            }
        }
    }
    c.where = argv.items[0];
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "/nonexistent");
    var child = try std.process.spawn(c.io, .{ .argv = argv.items, .environ_map = &env, .stdin = .ignore });
    if (!(try child.wait(c.io)).success()) return error.NativeBuildFailed;
    c.where = dest;
    try cwd.renamePreserve(output, cwd, dest, c.io);
}
fn vendor(s: *Solver, ws: Workspace, locked: B, dest: B) !void {
    const c = s.c;
    c.where = dest;
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const temp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-vendor-{s}", .{&rand}) });
    const cwd = Dir.cwd();
    try cwd.createDir(c.io, temp, .default_dir);
    errdefer cwd.deleteTree(c.io, temp) catch {};
    var idx: std.ArrayList(u8) = .empty;
    try append(c, &idx, "CAO-REGISTRY\t1\n", M.manifest_limit);
    for (s.selected.items) |p| {
        const target = try std.fs.path.join(c.a, &.{ temp, p.name });
        var a = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer a.deinit();
        var tmp: Ctx = .{ .a = a.allocator(), .io = c.io };
        M.install(&tmp, p.root, target) catch |err| {
            c.where = try c.a.dupe(u8, tmp.where);
            return err;
        };
        const copied_manifest = try std.fs.path.join(c.a, &.{ target, "cao.package" });
        if (!eq(try c.read(copied_manifest, M.manifest_limit), p.pkg.?.raw)) return error.LockedManifestMismatch;
        if (p.deps_raw) |raw| try c.save(try std.fs.path.join(c.a, &.{ target, "cao.deps" }), raw);
        try append(c, &idx, try fmt(c.a, "package\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, p.name }), M.manifest_limit);
    }
    try c.save(try std.fs.path.join(c.a, &.{ temp, "cao.registry" }), idx.items);
    try c.save(try std.fs.path.join(c.a, &.{ temp, "cao.workspace" }), ws.raw);
    try c.save(try std.fs.path.join(c.a, &.{ temp, "cao.resolved" }), locked);
    c.where = dest;
    try cwd.renamePreserve(temp, cwd, dest, c.io);
}
fn checkEffects(s: *Solver, ws: Workspace) !void {
    const budget = ws.effect_budget orelse return;
    const c = s.c;
    for (ws.uses) |u| {
        const pkg = s.resolved(u.name).?;
        const mask = for (pkg.effects) |rule| {
            if (rule.kind == u.kind and eq(rule.entry, u.item)) break rule.mask;
        } else {
            c.where = try fmt(c.a, "{s}@{s}/{s}/{s}", .{ pkg.name, pkg.ver_raw, @tagName(u.kind), u.item });
            return error.MissingEffectDeclaration;
        };
        if (Effects.missing(mask, budget)) |name| {
            c.where = try fmt(c.a, "{s}@{s}/{s}/{s} requires {s}", .{ pkg.name, pkg.ver_raw, @tagName(u.kind), u.item, name });
            return error.EffectNotAllowed;
        }
    }
}

pub fn run(c: *Ctx, args: []const [:0]const u8) !void {
    const cmd = args[1];
    const tree = eq(cmd, "deps-tree");
    const create = eq(cmd, "deps-lock");
    const check = eq(cmd, "deps-check");
    const compile = eq(cmd, "deps-build");
    const copy = eq(cmd, "deps-vendor");
    const exe = eq(cmd, "deps-exe");
    if (exe) {
        const trio = (args.len == 12 or args.len == 14) and eq(args[7], "--armrv-objects");
        const win = (args.len == 10 or args.len == 12) and eq(args[7], "--win64-author");
        if (win and args.len == 12 and !eq(args[10], "--runner")) return error.Usage;
        const win_locked = (args.len == 9 or args.len == 11) and eq(args[7], "--win64-locked");
        if (win_locked and args.len == 11 and !eq(args[9], "--runner")) return error.Usage;
        if (!win and !win_locked and args.len >= 8 and
            (eq(args[7], "--win64-author") or eq(args[7], "--win64-locked"))) return error.Usage;
        const fresh = (args.len == 10 or args.len == 12) and eq(args[7], "--armrv-author");
        if (fresh and args.len == 12 and !eq(args[10], "--runner")) return error.Usage;
        if (!trio and !fresh and args.len >= 8 and
            (eq(args[7], "--armrv-author") or eq(args[7], "--armrv-objects"))) return error.Usage;
        if (trio and args.len == 14 and !eq(args[12], "--runner")) return error.Usage;
        if (!trio and !fresh and !win and !win_locked and dynamicBoundSuffix(args) == 0 and args.len != 7 and args.len != 8 and args.len != 12 and
            (args.len != 13 or !eq(args[8], "--provider-object")) and
            (args.len != 16 or !eq(args[8], "--provider-objects")) and
            (args.len != 18 or !eq(args[8], "--provider-objects")) and
            (args.len != 20 or !eq(args[8], "--provider-objects"))) return error.Usage;
    } else if ((!tree and !create and !check and !compile and !copy) or args.len != @as(usize, if (tree) 4 else if (compile or copy) 6 else 5)) return error.Usage;
    const ws = try readWorkspace(c, args[3]);
    // Extra native inputs are not governed by package export declarations.
    // A strict workspace must not silently let such inputs bypass its policy.
    if (ws.effect_budget != null and exe and args.len != 7) return error.UncheckedNativeEffects;
    const candidates = try readRegistry(c, args[2], false);
    var s: Solver = .{ .c = c, .reg = candidates, .uses = ws.uses };
    const pinned: ?B = if (check or compile or copy or exe) try c.read(args[4], M.manifest_limit) else null;
    if (pinned) |text| {
        s.pins = try pinRows(c, text, ws.raw);
        try verifyPins(c, candidates, s.pins.?);
    }
    try s.solve(ws);
    try checkEffects(&s, ws);
    if (tree) return show(&s, ws);
    const result = try lockBytes(&s, ws);
    if (pinned) |text| {
        c.where = args[4];
        if (!eq(text, result)) return error.DependencyLockMismatch;
    }
    try verifyAll(&s);
    if (create) return c.save(args[4], result);
    if (check) return c.print(try fmt(c.a, "OK: {d} locked packages, {d} build entries\n", .{ s.selected.items.len, ws.uses.len }));
    if (compile) return build(&s, ws, args[5]);
    if (exe) return buildExecutable(&s, ws, args);
    return vendor(&s, ws, result, args[5]);
}

const Audit = struct {
    chosen: []*Candidate,
    conflicts: usize,
    duplicates: usize,
    aliases: usize,
    report: B,
};
fn sameIdentity(a: *const Candidate, b: *const Candidate) bool {
    return eq(a.name, b.name) and eq(a.ver_raw, b.ver_raw);
}
fn sameDeps(a: *const Candidate, b: *const Candidate) bool {
    const x = a.deps_raw orelse return b.deps_raw == null;
    return eq(x, b.deps_raw orelse return false);
}
fn exactCopy(a: *const Candidate, b: *const Candidate) bool {
    return eq(a.pkg.?.raw, b.pkg.?.raw) and sameDeps(a, b);
}
fn samePayload(a: *const Candidate, b: *const Candidate) bool {
    const x = a.pkg.?;
    const y = b.pkg.?;
    if (!eq(x.license_hash, y.license_hash) or x.rows.items.len != y.rows.items.len or !sameDeps(a, b)) return false;
    for (x.rows.items) |entry| {
        const other = M.find(y, entry.kind, entry.name) orelse return false;
        if (!eq(entry.hash, other.hash)) return false;
    }
    return true;
}
fn auditRegistry(c: *Ctx, root: B) !Audit {
    const candidates = try readRegistry(c, root, true);
    var chosen: std.ArrayList(*Candidate) = .empty;
    var out: std.ArrayList(u8) = .empty;
    var conflicts: usize = 0;
    var duplicates: usize = 0;
    var aliases: usize = 0;
    var previous: ?*Candidate = null;
    try out.appendSlice(c.a, "CAO-REGISTRY-AUDIT\t1\n");
    for (candidates) |*p| {
        try materialize(c, p);
        var a = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer a.deinit();
        var tmp: Ctx = .{ .a = a.allocator(), .io = c.io };
        verifyPkg(&tmp, p) catch |err| {
            c.where = try c.a.dupe(u8, tmp.where);
            return err;
        };
        if (previous) |canonical| {
            if (sameIdentity(canonical, p)) {
                const same = exactCopy(canonical, p);
                if (same) duplicates += 1 else conflicts += 1;
                try out.appendSlice(c.a, try fmt(c.a, "{s}\t{s}\t{s}\t{s}\t{s}\n", .{ if (same) "duplicate" else "conflict", p.name, p.ver_raw, canonical.rel, p.rel }));
                continue;
            }
        }
        try chosen.append(c.a, p);
        previous = p;
    }
    for (chosen.items, 0..) |a, i| {
        for (chosen.items[0..i]) |b| {
            if (eq(a.name, b.name)) continue;
            if (!samePayload(a, b)) continue;
            aliases += 1;
            try out.appendSlice(c.a, try fmt(c.a, "alias\t{s}\t{s}\t{s}\t{s}\n", .{ b.name, b.ver_raw, a.name, a.ver_raw }));
        }
    }
    try out.appendSlice(c.a, try fmt(c.a, "summary\tregistrations={d}\tunique={d}\tduplicates={d}\tconflicts={d}\talias-pairs={d}\n", .{ candidates.len, chosen.items.len, duplicates, conflicts, aliases }));
    return .{ .chosen = chosen.items, .conflicts = conflicts, .duplicates = duplicates, .aliases = aliases, .report = out.items };
}
fn saveCleanRegistry(c: *Ctx, audit: Audit, dest: B) !void {
    c.where = dest;
    if (audit.chosen.len == 0) return error.EmptyRegistry;
    const dir = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const hex = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ dir, try fmt(c.a, ".caolib-registry-{s}", .{&hex}) });
    const cwd = Dir.cwd();
    try cwd.createDir(c.io, stage, .default_dir);
    errdefer cwd.deleteTree(c.io, stage) catch {};
    var idx: std.ArrayList(u8) = .empty;
    try idx.appendSlice(c.a, "CAO-REGISTRY\t1\n");
    for (audit.chosen, 1..) |p, i| {
        const rel = try fmt(c.a, "pkg-{d}", .{i});
        const target = try std.fs.path.join(c.a, &.{ stage, rel });
        var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer arena.deinit();
        var tmp: Ctx = .{ .a = arena.allocator(), .io = c.io };
        M.install(&tmp, p.root, target) catch |err| {
            c.where = try c.a.dupe(u8, tmp.where);
            return err;
        };
        const man = try std.fs.path.join(c.a, &.{ target, "cao.package" });
        if (!eq(try c.read(man, M.manifest_limit), p.pkg.?.raw)) return error.LockedManifestMismatch;
        if (p.deps_raw) |raw| try c.save(try std.fs.path.join(c.a, &.{ target, "cao.deps" }), raw);
        try idx.appendSlice(c.a, try fmt(c.a, "package\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, rel }));
    }
    try c.save(try std.fs.path.join(c.a, &.{ stage, "cao.registry" }), idx.items);
    try c.save(try std.fs.path.join(c.a, &.{ stage, "cao.registry-audit" }), audit.report);
    c.where = dest;
    try cwd.renamePreserve(stage, cwd, dest, c.io);
}
pub fn dedupRun(c: *Ctx, args: []const [:0]const u8) !void {
    const save = eq(args[1], "registry-dedup");
    if ((!save and !eq(args[1], "registry-audit")) or args.len != @as(usize, if (save) 4 else 3)) return error.Usage;
    const audit = try auditRegistry(c, args[2]);
    if (audit.conflicts != 0) {
        try c.print(audit.report);
        c.where = args[2];
        return error.ConflictingPackageCopies;
    }
    if (save) try saveCleanRegistry(c, audit, args[3]);
    try c.print(audit.report);
}
