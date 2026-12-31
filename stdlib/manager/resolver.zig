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
const native_batch_limit = 128; // CAC1/CEP1 per-frame count, not a workspace quota
// Limit speculative retries, not selected vertices, declarations, version
// queries or a deterministic first traversal. A deep single-choice failure
// may unwind every vertex without having explored another branch.
const alternative_branch_limit = 512;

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
    effect_index: M.EntryIndex = M.empty_entry_index,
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
fn reqRow(row: [3]B, from: B, defer_parse: bool) !Req {
    if (!eq(row[0], "require") or !component(row[1])) return error.BadRequirement;
    if (row[2].len == 0 or row[2].len > 65 or std.mem.indexOfScalar(u8, row[2], '\n') != null)
        return error.BadConstraint;
    return .{ .name = row[1], .con = if (defer_parse)
        .{ .raw = row[2], .ver = undefined, .mode = undefined }
    else
        try Constraint.parse(row[2]), .from = from };
}
fn readWorkspace(c: *Ctx, path: B, gate: ?RegistryGate) !Workspace {
    const raw = try c.readPayload(path);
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
    while (it.next()) |line| {
        if (std.mem.startsWith(u8, line, "require\t")) {
            try req.append(c.a, try reqRow(try M.columns(3, line), "workspace", gate != null));
        } else {
            const r = try M.columns(4, line);
            if (!eq(r[0], "use") or !component(r[1]) or !M.ident(r[3])) return error.BadUse;
            try uses.append(c.a, .{ .name = r[1], .kind = std.meta.stringToEnum(M.Kind, r[2]) orelse return error.UnknownKind, .item = r[3] });
        }
    }
    if (req.items.len == 0) return error.NoRootRequirements;
    if (gate) |tool| try nativeConstraints(c, tool, req.items);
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
const RegistryGate = struct { exe: B, parent: B, runner: ?B };

fn scanRegistry(c: *Ctx, tool: RegistryGate, raw: B, cap: usize, receipt: u8) !B {
    const host = @import("builtin");
    if (host.os.tag != .linux) return error.UnsupportedNativeRegistryHost;
    const machine: u16 = switch (host.cpu.arch) {
        .x86_64 => 62,
        .aarch64 => 183,
        .riscv64 => 243,
        else => return error.UnsupportedNativeRegistryHost,
    };
    c.where = tool.exe;
    if (!std.fs.path.isAbsolute(tool.exe)) return error.TrustedRegistryMustBeAbsolute;
    const cwd = Dir.cwd();
    const exe = try cwd.realPathFileAlloc(c.io, tool.exe, c.a);
    try checkExecutableTarget(c, exe, machine);
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const id = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ tool.parent, try fmt(c.a, ".caolib-registry-{s}", .{&id}) });
    try cwd.createDir(c.io, stage, .fromMode(0o700));
    defer cwd.deleteTree(c.io, stage) catch {};
    const input = try std.fs.path.join(c.a, &.{ stage, "input" });
    const output = try std.fs.path.join(c.a, &.{ stage, "output" });
    try c.save(input, raw);
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "/nonexistent");
    c.where = exe;
    try runWinStep(c, &env, tool.runner, exe, input, output);
    const data = try c.read(output, cap);
    if (data.len == 0 or data[data.len - 1] != receipt) return error.BadNativeRegistryReceipt;
    return data[0 .. data.len - 1];
}

fn nativeRegistryVersion(raw: B, fields: *B) !V {
    if (fields.len < 26) return error.BadNativeRegistryReceipt;
    const row = fields.*[0..26];
    fields.* = fields.*[26..];
    const pre: usize = row[24];
    const build_off: usize = row[25];
    if (pre != 0 and (pre >= raw.len or raw[pre - 1] != '-')) return error.BadNativeRegistryReceipt;
    if (build_off != 0 and (build_off >= raw.len or raw[build_off - 1] != '+')) return error.BadNativeRegistryReceipt;
    if (pre != 0 and build_off != 0 and build_off <= pre + 1) return error.BadNativeRegistryReceipt;
    const max = std.math.maxInt(usize);
    const major = std.mem.readInt(u64, row[0..8], .little);
    const minor = std.mem.readInt(u64, row[8..16], .little);
    const patch = std.mem.readInt(u64, row[16..24], .little);
    if (major > max or minor > max or patch > max) return error.BadNativeRegistryReceipt;
    return .{ .major = @intCast(major), .minor = @intCast(minor), .patch = @intCast(patch), .pre = if (pre == 0) null else raw[pre..if (build_off != 0) build_off - 1 else raw.len], .build = if (build_off == 0) null else raw[build_off..] };
}

fn nativeConstraints(c: *Ctx, tool: RegistryGate, reqs: []Req) !void {
    if (reqs.len == 0) return;
    // The native constraint helper is invoked in bounded batches; the
    // manifest and its selected graph are not limited by a frame size.
    if (reqs.len > native_batch_limit) {
        var start: usize = 0;
        while (start < reqs.len) {
            const count = @min(native_batch_limit, reqs.len - start);
            try nativeConstraints(c, tool, reqs[start..][0..count]);
            start += count;
        }
        return;
    }
    var input: std.ArrayList(u8) = .empty;
    defer input.deinit(c.a);
    try input.appendSlice(c.a, "CAC1\n");
    for (reqs) |req| {
        try input.appendSlice(c.a, req.con.raw);
        try input.append(c.a, '\n');
    }
    const path = c.where;
    var fields = try scanRegistry(c, tool, input.items, 27 * reqs.len + 1, 0xaa);
    if (fields.len != 27 * reqs.len) return error.BadNativeRegistryReceipt;
    for (reqs) |*req| {
        const raw = req.con.raw;
        const seen = fields[0];
        fields = fields[1..];
        const mode: Constraint.Mode = switch (raw[0]) {
            '^' => .caret,
            '~' => .tilde,
            else => .exact,
        };
        if (seen != @as(u8, @backingInt(mode))) return error.BadNativeRegistryReceipt;
        const parsed = try nativeRegistryVersion(if (mode == .exact) raw else raw[1..], &fields);
        if (mode != .exact and (parsed.pre != null or parsed.build != null))
            return error.BadNativeRegistryReceipt;
        req.con = .{ .raw = raw, .ver = parsed, .mode = mode };
    }
    c.where = path;
}

fn readRegistry(c: *Ctx, root: B, inspect_duplicates: bool, gate: ?RegistryGate) ![]Candidate {
    const path = try std.fs.path.join(c.a, &.{ root, "cao.registry" });
    // Registry candidates are not simultaneously selected packages. Size the
    // snapshot and receipt from the actual file and keep two exact-key indices.
    const raw = try c.readPayload(path);
    var lines = try M.records(raw, "CAO-REGISTRY\t1");
    const rows = std.mem.count(u8, raw, "\n") - 1;
    const cap = try std.math.add(usize, raw.len, try std.math.mul(usize, rows, 26));
    var fields: B = if (gate) |tool| try scanRegistry(c, tool, raw, cap, 0xa9) else "";
    c.where = path;
    var reg: std.ArrayList(Candidate) = .empty;
    var identities: std.StringHashMap(void) = .init(c.a);
    defer identities.deinit();
    var paths: std.StringHashMap(B) = .init(c.a);
    defer paths.deinit();
    while (lines.next()) |line| {
        const r = try M.columns(4, line);
        if (!eq(r[0], "package") or !component(r[1]) or !safeRel(r[3]) or r[2].len > 64) return error.BadRegistryEntry;
        const v = if (gate != null) blk: {
            for (r[1..]) |expected| {
                if (!eq(expected, try nextScanField(&fields))) return error.BadNativeRegistryReceipt;
            }
            break :blk try nativeRegistryVersion(r[2], &fields);
        } else V.parse(r[2]) catch return error.BadRegistryVersion;
        // Validated names and versions cannot contain TAB: exact key, no
        // ambiguous concatenations and no hash-only equality.
        const identity = try std.mem.concat(c.a, u8, &.{ r[1], "\t", r[2] });
        const id = try identities.getOrPut(identity);
        if (!inspect_duplicates and id.found_existing) return error.DuplicateRegistryEntry;
        const rel = try paths.getOrPut(r[3]);
        if (rel.found_existing) {
            if (!inspect_duplicates) return error.DuplicateRegistryEntry;
            if (!eq(rel.value_ptr.*, identity)) return error.RegistryPathConflict;
        } else rel.value_ptr.* = identity;
        try reg.append(c.a, .{ .name = r[1], .ver_raw = r[2], .ver = v, .rel = r[3], .root = try std.fs.path.join(c.a, &.{ root, r[3] }) });
    }
    if (fields.len != 0) return error.BadNativeRegistryReceipt;
    std.mem.sort(Candidate, reg.items, {}, before);
    return reg.items;
}
const DepsScan = struct {
    exe: B,
    runner: ?B,
    parent: B,
};

fn scanDeps(c: *Ctx, gate: DepsScan, path: B, text: B) !B {
    c.where = path;
    if (std.mem.indexOfAny(u8, text, "\x00\xff") != null)
        return error.BadDependencyManifest;
    const cwd = Dir.cwd();
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const id = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ gate.parent, try fmt(c.a, ".caolib-deps-scan-{s}", .{&id}) });
    try cwd.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
    defer cwd.deleteTree(c.io, stage) catch {};
    const input = try std.fs.path.join(c.a, &.{ stage, "manifest" });
    const output = try std.fs.path.join(c.a, &.{ stage, "rows" });
    const frame = try std.mem.concat(c.a, u8, &.{ "CDS1", text, "\xff\xa5" });
    defer c.a.free(frame);
    try c.save(input, frame);
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", if (@import("builtin").os.tag == .windows) "C:\\nonexistent" else "/nonexistent");
    try runWinStep(c, &env, gate.runner, gate.exe, input, output);
    const cap = try std.math.add(usize, text.len, 1);
    const raw = try c.read(output, cap);
    c.where = path;
    if (raw.len == 0 or raw.len > cap or raw[raw.len - 1] != 0xa7)
        return error.BadDependencyManifest;
    return raw[0 .. raw.len - 1];
}

fn nextScanField(scan: *B) !B {
    const end = std.mem.indexOfScalar(u8, scan.*, 0) orelse return error.BadNativeDepsReceipt;
    if (end == 0) return error.BadNativeDepsReceipt;
    const value = scan.*[0..end];
    scan.* = scan.*[end + 1 ..];
    return value;
}
fn addEffect(c: *Ctx, pkg: M.Package, effects: *std.ArrayList(Effects.Rule), index: *M.EntryIndex, row: [4]B) !void {
    const kind = std.meta.stringToEnum(M.Kind, row[1]) orelse return error.UnknownKind;
    if (M.find(pkg, kind, row[2]) == null) return error.UnknownEffectEntry;
    const slot = try index[@intFromEnum(kind)].getOrPut(c.a, row[2]);
    if (slot.found_existing) return error.DuplicateEffectEntry;
    slot.value_ptr.* = effects.items.len;
    try effects.append(c.a, .{ .kind = kind, .entry = row[2], .mask = try Effects.parse(row[3]) });
}
fn materialize(c: *Ctx, p: *Candidate, scanner: ?DepsScan, registry: ?RegistryGate) !void {
    if (p.pkg != null) return;
    const pkg = try M.package(c, p.root);
    if (!eq(pkg.name, p.name) or !eq(pkg.version, p.ver_raw)) return error.RegistryManifestMismatch;
    const path = try std.fs.path.join(c.a, &.{ p.root, "cao.deps" });
    const raw: ?B = c.readPayload(path) catch |e| if (e == error.FileNotFound) null else return e;
    var deps: std.ArrayList(Req) = .empty;
    var effects: std.ArrayList(Effects.Rule) = .empty;
    var effect_index = M.empty_entry_index;
    if (raw) |source| {
        const from = try fmt(c.a, "{s}@{s}", .{ p.name, p.ver_raw });
        if (scanner) |gate| {
            var rows = try scanDeps(c, gate, path, source);
            while (rows.len != 0) {
                const kind = rows[0];
                rows = rows[1..];
                switch (kind) {
                    1 => try deps.append(c.a, try reqRow(.{ "require", try nextScanField(&rows), try nextScanField(&rows) }, from, registry != null)),
                    2 => try addEffect(c, pkg, &effects, &effect_index, .{ "effect", try nextScanField(&rows), try nextScanField(&rows), try nextScanField(&rows) }),
                    else => return error.BadNativeDepsReceipt,
                }
            }
        } else {
            const declared = std.mem.startsWith(u8, source, "CAO-DEPS\t2\n");
            var it = try M.records(source, if (declared) "CAO-DEPS\t2" else "CAO-DEPS\t1");
            while (it.next()) |line| {
                if (declared and std.mem.startsWith(u8, line, "effect\t")) {
                    try addEffect(c, pkg, &effects, &effect_index, try M.columns(4, line));
                } else try deps.append(c.a, try reqRow(try M.columns(3, line), from, registry != null));
            }
        }
    }
    if (registry) |tool| try nativeConstraints(c, tool, deps.items);
    p.pkg = pkg;
    p.deps_raw = raw;
    p.deps = deps.items;
    p.effects = effects.items;
    p.effect_index = effect_index;
}

const VersionGate = struct {
    exe: B,
    runner: ?B,
    parent: B,
    memo: std.AutoHashMapUnmanaged(Key, bool) = .empty,

    const Key = [131]u8;
    const max_batch = 64;

    fn encode(con: Constraint, candidate: *const Candidate) ?Key {
        if (con.mode == .exact) {
            var raw: Key = @splat(1);
            raw[0] = 4;
            for (con.raw, 0..) |ch, j| raw[1 + 2 * j] = ch;
            for (candidate.ver_raw, 0..) |ch, j| raw[2 + 2 * j] = ch;
            return raw;
        }
        if (candidate.ver.pre != null) return null;
        const prefix: u8 = if (con.mode == .tilde) 2 else if (con.ver.major != 0) 1 else if (con.ver.minor != 0) 2 else 3;
        var frame: Key = @splat(0);
        frame[0] = prefix;
        var i: usize = 1;
        for ([_]u64{ candidate.ver.major, candidate.ver.minor, candidate.ver.patch }, [_]u64{ con.ver.major, con.ver.minor, con.ver.patch }) |a, b| {
            for (0..16) |j| {
                const shift: u6 = @intCast(60 - j * 4);
                frame[i] = @as(u8, @intCast((a >> shift) & 15)) + 1;
                frame[i + 1] = @as(u8, @intCast((b >> shift) & 15)) + 1;
                i += 2;
            }
        }
        return frame;
    }
    fn match(g: *VersionGate, c: *Ctx, con: Constraint, candidate: *const Candidate) !bool {
        const query = encode(con, candidate) orelse return false;
        if (g.memo.get(query)) |fits| return fits;
        try g.submit(c, &.{query});
        return g.memo.get(query).?;
    }
    fn submit(g: *VersionGate, c: *Ctx, keys: []const Key) !void {
        if (keys.len == 0) return;
        if (keys.len > max_batch) return error.BadNativeVersionInput;
        var frame: [6 + max_batch * @sizeOf(Key)]u8 = undefined;
        @memcpy(frame[0..4], "CVR3");
        frame[4] = @intCast(keys.len);
        var pos: usize = 5;
        for (keys) |*key| {
            const len: usize = if (key[0] == 4) 131 else 97;
            @memcpy(frame[pos..][0..len], key[0..len]);
            pos += len;
        }
        frame[pos] = 0xa5;
        const cwd = Dir.cwd();
        var entropy: [16]u8 = undefined;
        try c.io.randomSecure(&entropy);
        const id = std.fmt.bytesToHex(entropy, .lower);
        const stage = try std.fs.path.join(c.a, &.{ g.parent, try fmt(c.a, ".caolib-version-{s}", .{&id}) });
        try cwd.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
        defer cwd.deleteTree(c.io, stage) catch {};
        const in_path = try std.fs.path.join(c.a, &.{ stage, "input" });
        const out_path = try std.fs.path.join(c.a, &.{ stage, "output" });
        try c.save(in_path, frame[0 .. pos + 1]);
        var env = std.process.Environ.Map.init(c.a);
        defer env.deinit();
        try env.put("PATH", "/nonexistent");
        try runWinStep(c, &env, g.runner, g.exe, in_path, out_path);
        const raw = try c.read(out_path, keys.len + 1);
        c.where = g.exe;
        if (raw.len != keys.len + 1 or raw[keys.len] != 0xa7) return error.BadNativeVersionReceipt;
        for (raw[0..keys.len]) |v| if (v != 0xa8 and v != 0xd0) return error.BadNativeVersionReceipt;
        // Publish no entries until the whole batch has been verified.
        for (keys, raw[0..keys.len]) |key, v| try g.memo.put(c.a, key, v == 0xa8);
    }
};
// Registry is sorted by name first, then descending SemVer. Locate a
// name's contiguous range once rather than scan unrelated candidates.
fn candidateRange(reg: []Candidate, name: B) []Candidate {
    var low: usize = 0;
    var high = reg.len;
    while (low < high) {
        const mid = low + (high - low) / 2;
        if (std.mem.order(u8, reg[mid].name, name) == .lt) low = mid + 1 else high = mid;
    }
    const begin = low;
    high = reg.len;
    while (low < high) {
        const mid = low + (high - low) / 2;
        if (std.mem.order(u8, reg[mid].name, name) != .gt) low = mid + 1 else high = mid;
    }
    return reg[begin..low];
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
    selected_by_name: std.StringHashMapUnmanaged(*Candidate) = .empty,
    pin_versions: std.StringHashMapUnmanaged(B) = .empty,
    alternative_branches: usize = 0,
    why: ?Why = null,
    pins: ?[]Pin = null,
    version_gate: ?*VersionGate = null,
    graph_gate: ?struct { exe: B, runner: ?B, parent: B } = null,
    compose_gate: ?struct { exe: B, runner: ?B } = null,
    workspace_runner: ?B = null,
    deps_scan: ?DepsScan = null,
    registry: ?RegistryGate = null,

    fn resolved(s: *const Solver, name: B) ?*Candidate {
        return s.selected_by_name.get(name);
    }
    fn select(s: *Solver, p: *Candidate) !void {
        const slot = try s.selected_by_name.getOrPut(s.c.a, p.name);
        if (slot.found_existing) return error.DuplicateSelectedPackage;
        slot.value_ptr.* = p;
        errdefer _ = s.selected_by_name.remove(p.name);
        try s.selected.append(s.c.a, p);
    }
    fn unselect(s: *Solver) void {
        const p = s.selected.pop().?;
        const removed = s.selected_by_name.remove(p.name);
        std.debug.assert(removed);
    }
    fn allowedPin(s: *const Solver, p: *const Candidate) bool {
        if (s.pins == null) return true;
        const v = s.pin_versions.get(p.name) orelse return false;
        return eq(v, p.ver_raw);
    }
    fn note(s: *Solver, why: Why) bool {
        // Keep the deepest cause, rather than reporting a parent candidate generically.
        if (s.why == null) s.why = why;
        return false;
    }
    const WalkFrame = struct { index: usize, next_dep: usize = 0 };

    // Iterative DFS over actual selected vertices and existing dependency lists.
    // An edge is visited exactly once; no fixed bitset or process-stack depth.
    fn checkGraph(s: *Solver) !?Req {
        const allocator = s.c.a;
        const packages = s.selected.items;
        var index: std.StringHashMapUnmanaged(usize) = .empty;
        defer index.deinit(allocator);
        for (packages, 0..) |pkg, i| try index.put(allocator, pkg.name, i);
        const state = try allocator.alloc(u2, packages.len);
        defer allocator.free(state);
        @memset(state, 0);
        var stack: std.ArrayList(WalkFrame) = .empty;
        defer stack.deinit(allocator);
        for (0..packages.len) |start| {
            if (state[start] != 0) continue;
            state[start] = 1;
            try stack.append(allocator, .{ .index = start });
            while (stack.items.len != 0) {
                const top = &stack.items[stack.items.len - 1];
                const deps = packages[top.index].deps;
                if (top.next_dep == deps.len) {
                    state[top.index] = 2;
                    _ = stack.pop();
                    continue;
                }
                const req = deps[top.next_dep];
                top.next_dep += 1;
                const next = index.get(req.name) orelse return error.UnresolvedDependencies;
                if (state[next] == 1) return req;
                if (state[next] == 2) continue;
                state[next] = 1;
                try stack.append(allocator, .{ .index = next });
            }
        }
        return null;
    }
    fn graphFinish(s: *Solver) !bool {
        const gate = s.graph_gate.?;
        const c = s.c;
        const packages = s.selected.items;
        const n = packages.len;
        if (n == 0) return error.BadNativeGraphInput;
        const count = std.math.cast(u32, n) orelse return error.NativeGraphIndexOverflow;
        const allocator = c.a;
        // Build a sparse reverse index to propose a leaf-elimination order.
        // This is only a witness: the native CDG3 executable independently
        // checks every original edge in that order, including all residual rows.
        var index: std.StringHashMapUnmanaged(usize) = .empty;
        defer index.deinit(allocator);
        for (packages, 0..) |pkg, i| try index.put(allocator, pkg.name, i);
        const degree = try allocator.alloc(usize, n);
        defer allocator.free(degree);
        const offsets = try allocator.alloc(usize, try std.math.add(usize, n, 1));
        defer allocator.free(offsets);
        @memset(offsets, 0);
        for (packages, 0..) |pkg, i| {
            degree[i] = pkg.deps.len;
            for (pkg.deps) |dep| {
                const j = index.get(dep.name) orelse return error.BadNativeGraphInput;
                offsets[j + 1] = try std.math.add(usize, offsets[j + 1], 1);
            }
        }
        for (1..offsets.len) |i| offsets[i] = try std.math.add(usize, offsets[i], offsets[i - 1]);
        const edge_count = offsets[n];
        const parents = try allocator.alloc(usize, edge_count);
        defer allocator.free(parents);
        const cursor = try allocator.dupe(usize, offsets[0..n]);
        defer allocator.free(cursor);
        for (packages, 0..) |pkg, i| for (pkg.deps) |dep| {
            const j = index.get(dep.name) orelse return error.BadNativeGraphInput;
            parents[cursor[j]] = i;
            cursor[j] += 1;
        };
        const order = try allocator.alloc(usize, n);
        defer allocator.free(order);
        var tail: usize = 0;
        for (degree, 0..) |d, i| {
            if (d == 0) {
                order[tail] = i;
                tail += 1;
            }
        }
        var head: usize = 0;
        while (head < tail) : (head += 1) {
            const j = order[head];
            for (parents[offsets[j]..offsets[j + 1]]) |i| {
                if (degree[i] == 0) return error.BadNativeGraphInput;
                degree[i] -= 1;
                if (degree[i] == 0) {
                    order[tail] = i;
                    tail += 1;
                }
            }
        }
        const peeled = tail;
        for (degree, 0..) |d, i| {
            if (d != 0) {
                order[tail] = i;
                tail += 1;
            }
        }
        if (tail != n) return error.BadNativeGraphInput;
        const ranks = try allocator.alloc(u32, n);
        defer allocator.free(ranks);
        for (order, 0..) |i, rank| ranks[i] = @intCast(rank);
        const dir = Dir.cwd();
        var entropy: [16]u8 = undefined;
        try c.io.randomSecure(&entropy);
        const id = std.fmt.bytesToHex(entropy, .lower);
        const stage = try std.fs.path.join(c.a, &.{ gate.parent, try fmt(c.a, ".caolib-graph-{s}", .{&id}) });
        try dir.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
        defer dir.deleteTree(c.io, stage) catch {};
        const in_path = try std.fs.path.join(c.a, &.{ stage, "input" });
        const out_path = try std.fs.path.join(c.a, &.{ stage, "output" });
        var env = std.process.Environ.Map.init(c.a);
        defer env.deinit();
        try env.put("PATH", "/nonexistent");
        const row_bytes = try std.math.mul(usize, n, 2);
        const edge_bytes = try std.math.mul(usize, edge_count, 5);
        const frame_len = try std.math.add(usize, 13, try std.math.add(usize, row_bytes, edge_bytes));
        const frame = try allocator.alloc(u8, frame_len);
        defer allocator.free(frame);
        @memcpy(frame[0..4], "CDG3");
        std.mem.writeInt(u32, frame[4..8], count, .big);
        std.mem.writeInt(u32, frame[8..12], @intCast(peeled), .big);
        var pos: usize = 12;
        for (order) |i| {
            frame[pos] = 1;
            pos += 1;
            for (packages[i].deps) |dep| {
                const j = index.get(dep.name) orelse return error.BadNativeGraphInput;
                frame[pos] = 2;
                std.mem.writeInt(u32, frame[pos + 1 ..][0..4], ranks[j], .big);
                pos += 5;
            }
            frame[pos] = 3;
            pos += 1;
        }
        if (pos != frame.len - 1) return error.BadNativeGraphInput;
        frame[pos] = 0xa5;
        try c.save(in_path, frame);
        try runWinStep(c, &env, gate.runner, gate.exe, in_path, out_path);
        const result = c.readPayloadWithin(out_path, 2) catch return error.BadNativeGraphReceipt;
        defer allocator.free(result);
        c.where = gate.exe;
        if (result.len != 2 or result[1] != 0xa7 or
            result[0] != @as(u8, if (peeled == n) 1 else 2))
            return error.BadNativeGraphReceipt;
        if (result[0] == 2) {
            // Keep the former diagnostic order; a residual edge is a valid
            // witness of membership in the maximal cyclic residual closure.
            for (packages, 0..) |pkg, i| {
                if (ranks[i] < peeled) continue;
                for (pkg.deps) |dep| {
                    const j = index.get(dep.name) orelse return error.BadNativeGraphInput;
                    if (ranks[j] >= peeled) return s.note(.{ .err = error.DependencyCycle, .need = dep });
                }
            }
            return error.BadNativeGraphReceipt;
        }
        return true;
    }
    fn finish(s: *Solver) !bool {
        for (s.uses) |u| {
            if (s.resolved(u.name) == null) return s.note(.{ .err = error.UndeclaredUse, .need = .{ .name = u.name, .con = .{ .raw = u.item, .ver = .{ .major = 0, .minor = 0, .patch = 0 }, .mode = .exact }, .from = "workspace use" } });
        }
        if (s.graph_gate != null) return s.graphFinish();
        if (try s.checkGraph()) |bad| return s.note(.{ .err = error.DependencyCycle, .need = bad });
        return true;
    }
    fn matches(s: *Solver, con: Constraint, p: *const Candidate) !bool {
        if (s.version_gate) |gate| return gate.match(s.c, con, p);
        return con.matches(p.ver_raw, p.ver);
    }
    fn prefetch(s: *Solver, name: B) !void {
        const gate = s.version_gate orelse return;
        var batch: [VersionGate.max_batch]VersionGate.Key = undefined;
        var n: usize = 0;
        for (candidateRange(s.reg, name)) |*candidate| {
            if (!s.allowedPin(candidate)) continue;
            for (s.pending.items) |req| {
                if (!eq(req.name, name)) continue;
                const key = VersionGate.encode(req.con, candidate) orelse continue;
                if (gate.memo.contains(key)) continue;
                for (batch[0..n]) |prev| {
                    if (eq(&prev, &key)) break;
                } else {
                    batch[n] = key;
                    n += 1;
                    if (n == batch.len) {
                        try gate.submit(s.c, batch[0..n]);
                        n = 0;
                    }
                }
            }
        }
        try gate.submit(s.c, batch[0..n]);
    }
    const Next = union(enum) { need: Req, done, conflict };
    const ChoiceFrame = struct {
        need: Req,
        candidates: []Candidate,
        next: usize = 0,
        pending_before: usize = 0,
        chosen: bool = false,
        present: bool = false,
        eligible: bool = false,
        exports_miss: bool = false,
        other: ?Req = null,
    };

    fn nextRequirement(s: *Solver) !Next {
        var first: ?Req = null;
        for (s.pending.items) |req| {
            if (s.resolved(req.name)) |p| {
                if (!try s.matches(req.con, p)) {
                    var other: ?Req = null;
                    for (s.pending.items) |prev| if (eq(req.name, prev.name) and (try s.matches(prev.con, p))) {
                        other = prev;
                        break;
                    };
                    _ = s.note(.{ .err = error.VersionConflict, .need = req, .other = other, .selected = p });
                    return .conflict;
                }
            } else if (first == null or std.mem.order(u8, req.name, first.?.name) == .lt) first = req;
        }
        return if (first) |need| .{ .need = need } else .done;
    }

    // The previous DFS's deterministic order is preserved, but its choices
    // and rollback checkpoints are stored in an explicit growable vector.
    fn search(s: *Solver) !bool {
        var frames: std.ArrayList(ChoiceFrame) = .empty;
        defer frames.deinit(s.c.a);
        var descend = true;
        while (true) {
            if (descend) {
                switch (try s.nextRequirement()) {
                    .done => if (try s.finish()) return true,
                    .conflict => {},
                    .need => |need| {
                        try s.prefetch(need.name);
                        try frames.append(s.c.a, .{ .need = need, .candidates = candidateRange(s.reg, need.name) });
                    },
                }
            }
            if (frames.items.len == 0) return false;
            const frame = &frames.items[frames.items.len - 1];
            if (frame.chosen) {
                s.unselect();
                s.pending.shrinkRetainingCapacity(frame.pending_before);
                frame.chosen = false;
            }
            descend = false;
            while (frame.next < frame.candidates.len) {
                const p = &frame.candidates[frame.next];
                frame.next += 1;
                if (!s.allowedPin(p)) continue;
                frame.present = true;
                if (!try s.matches(frame.need.con, p)) continue;
                var fits = true;
                for (s.pending.items) |r| {
                    if (eq(r.name, p.name) and !try s.matches(r.con, p)) {
                        fits = false;
                        frame.other = r;
                        break;
                    }
                }
                if (!fits) continue;
                try materialize(s.c, p, s.deps_scan, s.registry);
                for (s.uses) |u| if (eq(u.name, p.name) and M.find(p.pkg.?, u.kind, u.item) == null) {
                    fits = false;
                    frame.exports_miss = true;
                    break;
                };
                if (!fits) continue;
                // The earlier eligible candidate was selected and failed
                // below this frame. Charge only selecting another candidate,
                // not rejected versions, deterministic descent or unwind.
                if (frame.eligible) {
                    if (s.alternative_branches == alternative_branch_limit) return error.DependencySearchLimit;
                    s.alternative_branches += 1;
                }
                frame.eligible = true;
                frame.pending_before = s.pending.items.len;
                try s.pending.appendSlice(s.c.a, p.deps);
                try s.select(p);
                frame.chosen = true;
                descend = true;
                break;
            }
            if (descend) continue;
            if (!frame.eligible) _ = s.note(.{
                .err = if (!frame.present) error.MissingPackage else if (frame.exports_miss) error.MissingExport else error.VersionConflict,
                .need = frame.need,
                .other = frame.other,
            });
            _ = frames.pop();
        }
    }
    fn solve(s: *Solver, ws: Workspace) !void {
        try s.pending.appendSlice(s.c.a, ws.req);
        if (try s.search()) return;
        const why = s.why orelse return error.UnresolvedDependencies;
        const base = try fmt(s.c.a, "{s} {s} required by {s}", .{ why.need.name, why.need.con.raw, why.need.from });
        const other = if (why.other) |o| try fmt(s.c.a, "; also {s} required by {s}", .{ o.con.raw, o.from }) else "";
        const sel = if (why.selected) |p| try fmt(s.c.a, "; trying {s}@{s}", .{ p.name, p.ver_raw }) else "";
        s.c.where = try fmt(s.c.a, "{s}{s}{s}", .{ base, other, sel });
        return why.err;
    }
};

const NativePlan = struct {
    names: std.ArrayList(B) = .empty,
    by_name: std.StringHashMapUnmanaged(u32) = .empty,
    candidates: std.ArrayList(*Candidate) = .empty,
    offsets: std.ArrayList(u32) = .empty,

    fn slot(p: *const NativePlan, name: B) ?u32 {
        return p.by_name.get(name);
    }
    fn append(p: *NativePlan, a: std.mem.Allocator, candidate: *Candidate) !void {
        if (p.names.items.len == 0 or !eq(p.names.items[p.names.items.len - 1], candidate.name)) {
            const owner = std.math.cast(u32, p.names.items.len) orelse return error.NativeSolverIndexOverflow;
            if (owner == std.math.maxInt(u32)) return error.NativeSolverIndexOverflow;
            const first = std.math.cast(u32, p.candidates.items.len) orelse return error.NativeSolverIndexOverflow;
            const entry = try p.by_name.getOrPut(a, candidate.name);
            if (entry.found_existing) return error.BadNativeSolverInput;
            entry.value_ptr.* = owner;
            try p.names.append(a, candidate.name);
            try p.offsets.append(a, first);
        }
        if (p.candidates.items.len == std.math.maxInt(u32)) return error.NativeSolverIndexOverflow;
        try p.candidates.append(a, candidate);
    }
    fn deinit(p: *NativePlan, a: std.mem.Allocator) void {
        p.names.deinit(a);
        p.by_name.deinit(a);
        p.candidates.deinit(a);
        p.offsets.deinit(a);
    }
};

fn appendSolverWord(a: std.mem.Allocator, frame: *std.ArrayList(u8), word: u32) !void {
    var raw: [4]u8 = undefined;
    std.mem.writeInt(u32, &raw, word, .little);
    try frame.appendSlice(a, &raw);
}

// Batch the exact same native version queries used in search, rather than
// launch a process per version in a wide group. Memo storage grows with
// distinct validated queries; the native CVR3 frame still has a batch limit.
fn prefetchNativeVersions(s: *Solver, con: Constraint, candidates: anytype) !void {
    const gate = s.version_gate orelse return;
    var batch: [VersionGate.max_batch]VersionGate.Key = undefined;
    var n: usize = 0;
    for (candidates) |*item| {
        const candidate: *const Candidate = if (@TypeOf(item.*) == Candidate) item else item.*;
        if (!s.allowedPin(candidate)) continue;
        const key = VersionGate.encode(con, candidate) orelse continue;
        if (gate.memo.contains(key)) continue;
        for (batch[0..n]) |prev| {
            if (eq(&prev, &key)) break;
        } else {
            batch[n] = key;
            n += 1;
            if (n == batch.len) {
                try gate.submit(s.c, batch[0..n]);
                n = 0;
            }
        }
    }
    try gate.submit(s.c, batch[0..n]);
}

fn solveNative(s: *Solver, ws: Workspace, tool: B, parent: B) !void {
    const host = @import("builtin");
    if (host.os.tag != .linux) return error.UnsupportedNativeSolverHost;
    const machine: u16 = switch (host.cpu.arch) {
        .x86_64 => 62,
        .aarch64 => 183,
        .riscv64 => 243,
        else => return error.UnsupportedNativeSolverHost,
    };
    const c = s.c;
    c.where = tool;
    if (!std.fs.path.isAbsolute(tool)) return error.TrustedSolverMustBeAbsolute;
    const cwd = Dir.cwd();
    const path = try cwd.realPathFileAlloc(c.io, tool, c.a);
    try checkExecutableTarget(c, path, machine);
    var plan: NativePlan = .{};
    const allocator = c.a;
    defer plan.deinit(allocator);
    for (ws.req) |req| try prefetchNativeVersions(s, req.con, candidateRange(s.reg, req.name));
    // Candidate ordering is existing canonical registry ordering. Eligible
    // alternatives form contiguous ranges per package name.
    candidates: for (s.reg) |*p| {
        if (!s.allowedPin(p)) continue;
        for (ws.req) |req| if (eq(req.name, p.name) and !try s.matches(req.con, p)) continue :candidates;
        try materialize(s.c, p, s.deps_scan, s.registry);
        for (s.uses) |u| if (eq(u.name, p.name) and M.find(p.pkg.?, u.kind, u.item) == null) continue :candidates;
        try plan.append(allocator, p);
    }
    const n = std.math.cast(u32, plan.names.items.len) orelse return error.NativeSolverIndexOverflow;
    const m = std.math.cast(u32, plan.candidates.items.len) orelse return error.NativeSolverIndexOverflow;
    if (n == 0 or m == 0) return error.UnresolvedDependencies;
    try plan.offsets.append(allocator, m);
    const roots = try allocator.alloc(bool, n);
    defer allocator.free(roots);
    @memset(roots, false);
    const required = try allocator.alloc(bool, n);
    defer allocator.free(required);
    @memset(required, false);
    for (ws.req) |req| roots[plan.slot(req.name) orelse return error.UnresolvedDependencies] = true;
    for (s.uses) |u| required[plan.slot(u.name) orelse return error.UnresolvedDependencies] = true;
    var root_count: u32 = 0;
    var use_count: u32 = 0;
    for (roots, required) |root, used| {
        if (root) root_count += 1;
        if (used) use_count += 1;
    }
    if (root_count == 0) return error.UnresolvedDependencies;
    var frame: std.ArrayList(u8) = .empty;
    defer frame.deinit(allocator);
    try frame.appendSlice(allocator, "CDP2");
    for ([_]u32{ n, m, root_count, use_count }) |word| try appendSolverWord(allocator, &frame, word);
    for (roots, 0..) |root, slot| if (root) {
        try appendSolverWord(allocator, &frame, @intCast(slot));
    };
    for (required, 0..) |used, slot| if (used) {
        try appendSolverWord(allocator, &frame, @intCast(slot));
    };
    const offsets = plan.offsets.items;
    for (0..n) |slot| try appendSolverWord(allocator, &frame, offsets[slot + 1] - offsets[slot]);
    // Each dependency supplies a variable-length list of eligible indices,
    // not a global candidate bitmask or dense slots × choices matrix.
    for (plan.candidates.items) |p| {
        const owner = plan.slot(p.name) orelse return error.BadNativeSolverInput;
        const count = std.math.cast(u32, p.deps.len) orelse return error.NativeSolverIndexOverflow;
        try appendSolverWord(allocator, &frame, count);
        for (p.deps) |req| {
            const slot = plan.slot(req.name) orelse {
                // An absent dependency means this choice is impossible.
                try appendSolverWord(allocator, &frame, owner);
                try appendSolverWord(allocator, &frame, 0);
                continue;
            };
            try appendSolverWord(allocator, &frame, slot);
            const count_at = frame.items.len;
            try appendSolverWord(allocator, &frame, 0);
            const first = offsets[slot];
            const alternatives = plan.candidates.items[first..offsets[slot + 1]];
            try prefetchNativeVersions(s, req.con, alternatives);
            var allowed: u32 = 0;
            for (alternatives, 0..) |alt, i| if (try s.matches(req.con, alt)) {
                try appendSolverWord(allocator, &frame, first + @as(u32, @intCast(i)));
                allowed += 1;
            };
            std.mem.writeInt(u32, frame.items[count_at..][0..4], allowed, .little);
        }
    }
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const id = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-solve-{s}", .{&id}) });
    try cwd.createDir(c.io, stage, .fromMode(0o700));
    defer cwd.deleteTree(c.io, stage) catch {};
    const input = try std.fs.path.join(c.a, &.{ stage, "input" });
    const output = try std.fs.path.join(c.a, &.{ stage, "output" });
    try c.save(input, frame.items);
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "/nonexistent");
    c.where = path;
    try runWinStep(c, &env, s.workspace_runner, path, input, output);
    const result_len = try std.math.add(usize, 1, try std.math.mul(usize, n, 4));
    const result = c.readPayloadWithin(output, result_len) catch return error.BadNativeSolverReceipt;
    defer allocator.free(result);
    c.where = path;
    if (result.len != result_len or result[0] != 0xa7) return error.BadNativeSolverReceipt;
    const chosen = try allocator.alloc(bool, n);
    defer allocator.free(chosen);
    @memset(chosen, false);
    for (0..n) |owner| {
        const index = std.mem.readInt(u32, result[1 + 4 * owner ..][0..4], .little);
        if (index == std.math.maxInt(u32)) continue;
        if (index < offsets[owner] or index >= offsets[owner + 1]) return error.BadNativeSolverReceipt;
        chosen[owner] = true;
        try s.select(plan.candidates.items[index]);
    }
    // Independently check the exact reachability closure, all dependency
    // constraints and required exports. Do not accept unsolicited packages.
    const active = try allocator.dupe(bool, roots);
    defer allocator.free(active);
    const queue = try allocator.alloc(u32, n);
    defer allocator.free(queue);
    var tail: usize = 0;
    for (roots, 0..) |root, slot| if (root) {
        queue[tail] = @intCast(slot);
        tail += 1;
    };
    var head: usize = 0;
    while (head < tail) : (head += 1) {
        const owner = queue[head];
        if (!chosen[owner]) return error.BadNativeSolverReceipt;
        const candidate = s.resolved(plan.names.items[owner]) orelse return error.BadNativeSolverReceipt;
        for (candidate.deps) |req| {
            const dep = s.resolved(req.name) orelse return error.BadNativeSolverReceipt;
            if (!try s.matches(req.con, dep)) return error.BadNativeSolverReceipt;
            const slot = plan.slot(req.name) orelse return error.BadNativeSolverReceipt;
            if (!active[slot]) {
                active[slot] = true;
                queue[tail] = slot;
                tail += 1;
            }
        }
    }
    for (active, chosen, required) |reachable, selected, used| {
        if (reachable != selected or (used and !selected)) return error.BadNativeSolverReceipt;
    }
    if (!try s.finish()) return error.BadNativeSolverReceipt;
}

fn pinRows(c: *Ctx, raw: B, workspace: B) ![]Pin {
    var it = try M.records(raw, "CAO-DEPS-LOCK\t1");
    const ws = try M.columns(2, it.next() orelse return error.BadDepsLock);
    if (!eq(ws[0], "workspace") or !M.isHash(ws[1])) return error.BadDepsLock;
    const expected_digest = M.hash(workspace);
    if (!eq(ws[1], &expected_digest)) return error.WorkspaceLockMismatch;
    var pins: std.ArrayList(Pin) = .empty;
    var exports_started = false;
    var names: std.StringHashMapUnmanaged(void) = .empty;
    defer names.deinit(c.a);
    while (it.next()) |line| {
        if (std.mem.startsWith(u8, line, "package\t") and !exports_started) {
            const r = try M.columns(5, line);
            if (!component(r[1]) or !M.isHash(r[3]) or !(M.isHash(r[4]) or eq(r[4], "-"))) return error.BadDepsLock;
            if (r[2].len > 64) return error.BadDepsLock;
            _ = V.parse(r[2]) catch return error.BadDepsLock;
            if ((try names.getOrPut(c.a, r[1])).found_existing) return error.DuplicateLockPackage;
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
fn verifyPins(c: *Ctx, candidates: []Candidate, pins: []Pin, scanner: ?DepsScan, registry: ?RegistryGate) !void {
    for (pins) |pin| {
        const p = for (candidateRange(candidates, pin.name)) |*v| {
            if (eq(v.ver_raw, pin.version)) break v;
        } else {
            c.where = try fmt(c.a, "{s}@{s}", .{ pin.name, pin.version });
            return error.LockedVersionMissing;
        };
        try materialize(c, p, scanner, registry);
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
fn lockBytes(s: *Solver, ws: Workspace) !B {
    const c = s.c;
    var out: std.ArrayList(u8) = .empty;
    const ws_hash = M.hash(ws.raw);
    try out.appendSlice(c.a, try fmt(c.a, "CAO-DEPS-LOCK\t1\nworkspace\t{s}\n", .{&ws_hash}));
    std.mem.sort(*Candidate, s.selected.items, {}, packageBefore);
    for (s.selected.items) |p| {
        const pkg_hash = M.hash(p.pkg.?.raw);
        const dep_hash = if (p.deps_raw) |text| M.hash(text) else undefined;
        try out.appendSlice(c.a, try fmt(c.a, "package\t{s}\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, &pkg_hash, if (p.deps_raw != null) &dep_hash else "-" }));
    }
    for (ws.uses) |u| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        try out.appendSlice(c.a, try fmt(c.a, "use\t{s}\t{s}\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, @tagName(u.kind), u.item, e.hash }));
    }
    return out.items;
}
// The stage receives only resolved structured rows, never Zig-rendered TSV.
const WorkspaceLockWriter = struct { exe: B, runner: ?B, compare: ?B = null, effects: ?B = null, version: ?B = null, graph: ?B = null, compose: ?B = null, deps_scan: ?B = null };

fn frameColumn(c: *Ctx, frame: *std.ArrayList(u8), field: B) !void {
    if (field.len == 0 or field.len > 255) return error.BadNativeLockField;
    for (field) |ch| if (ch < 33 or ch > 126) return error.BadNativeLockField;
    try frame.append(c.a, @intCast(field.len));
    try frame.appendSlice(c.a, field);
}
fn frameHash(c: *Ctx, frame: *std.ArrayList(u8), hex: B) !void {
    if (!M.isHash(hex)) return error.BadNativeLockField;
    var encoded: [64]u8 = undefined;
    for (hex, &encoded) |ch, *n| n.* = if (ch <= '9') ch - '0' + 1 else ch - 'a' + 11;
    try frame.appendSlice(c.a, &encoded);
}
// Validate the native output as canonical rows, checking each field against
// the resolved input without formatting another lock or using it as fallback.
fn matchLine(comptime n: usize, line: B, expected: [n]B) !void {
    const cols = M.columns(n, line) catch return error.BadNativeLockOutput;
    for (cols, expected) |col, value| if (!eq(col, value)) return error.BadNativeLockOutput;
}
// Exact serializer output length, including separators. Check arithmetic
// without formatting a second lock or trusting a tool-supplied size.
fn rowSize(total: usize, fields: []const B) !usize {
    var n = try std.math.add(usize, total, fields.len);
    for (fields) |field| n = try std.math.add(usize, n, field.len);
    return n;
}
fn nativeLockBytes(s: *Solver, ws: Workspace, spec: WorkspaceLockWriter, lock_path: B, pinned: ?B) !B {
    const c = s.c;
    const cwd = Dir.cwd();
    if (s.selected.items.len == 0) return error.BadNativeLockField;
    const ws_hash = M.hash(ws.raw);
    var frame: std.ArrayList(u8) = .empty;
    try frame.appendSlice(c.a, "CDL2");
    try frameHash(c, &frame, &ws_hash);
    var out_len: usize = "CAO-DEPS-LOCK\t1\nworkspace\t".len + ws_hash.len + 1 + 1; // including A8 receipt
    std.mem.sort(*Candidate, s.selected.items, {}, packageBefore);
    var pkgs: std.ArrayList([5]B) = .empty;
    for (s.selected.items) |p| {
        const pkg_hash = try c.a.dupe(u8, &M.hash(p.pkg.?.raw));
        const dep_hash = if (p.deps_raw) |raw| try c.a.dupe(u8, &M.hash(raw)) else "-";
        try pkgs.append(c.a, .{ "package", p.name, p.ver_raw, pkg_hash, dep_hash });
        out_len = try rowSize(out_len, &pkgs.items[pkgs.items.len - 1]);
        try frame.append(c.a, 1);
        try frameColumn(c, &frame, p.name);
        try frameColumn(c, &frame, p.ver_raw);
        try frameHash(c, &frame, pkg_hash);
        try frame.append(c.a, if (p.deps_raw == null) 1 else 2);
        if (p.deps_raw != null) try frameHash(c, &frame, dep_hash);
    }
    var uses: std.ArrayList([6]B) = .empty;
    for (ws.uses) |u| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        const fields = [_]B{ p.name, p.ver_raw, @tagName(u.kind), u.item };
        try uses.append(c.a, .{ "use", fields[0], fields[1], fields[2], fields[3], e.hash });
        out_len = try rowSize(out_len, &uses.items[uses.items.len - 1]);
        try frame.append(c.a, 2);
        for (fields) |field| try frameColumn(c, &frame, field);
        try frameHash(c, &frame, e.hash);
    }
    try frame.append(c.a, 0xa5);
    c.where = spec.exe;
    if (!std.fs.path.isAbsolute(spec.exe)) return error.TrustedLockWriterMustBeAbsolute;
    const writer = try cwd.realPathFileAlloc(c.io, spec.exe, c.a);
    const runner: ?B = if (spec.runner) |path| blk: {
        c.where = path;
        if (!std.fs.path.isAbsolute(path)) return error.TrustedRunnerMustBeAbsolute;
        break :blk try cwd.realPathFileAlloc(c.io, path, c.a);
    } else null;
    const parent = std.fs.path.dirname(lock_path) orelse ".";
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-lock-writer-{s}", .{&rand}) });
    try cwd.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
    defer cwd.deleteTree(c.io, stage) catch {};
    const in_path = try std.fs.path.join(c.a, &.{ stage, "input" });
    const out_path = try std.fs.path.join(c.a, &.{ stage, "output" });
    try c.save(in_path, frame.items);
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "/nonexistent");
    if (spec.effects) |tool| try nativeEffectCheck(s, ws, tool, runner, &env, stage);
    try runWinStep(c, &env, runner, writer, in_path, out_path);
    const raw = try c.readPayloadWithin(out_path, out_len);
    c.where = spec.exe;
    if (raw.len != out_len or raw[raw.len - 1] != 0xa8)
        return error.BadNativeLockOutput;
    const result = raw[0 .. raw.len - 1];
    var lines = M.records(result, "CAO-DEPS-LOCK\t1") catch return error.BadNativeLockOutput;
    try matchLine(2, lines.next() orelse return error.BadNativeLockOutput, .{ "workspace", &ws_hash });
    for (pkgs.items) |expected| try matchLine(5, lines.next() orelse return error.BadNativeLockOutput, expected);
    for (uses.items) |expected| try matchLine(6, lines.next() orelse return error.BadNativeLockOutput, expected);
    if (lines.next() != null) return error.BadNativeLockOutput;
    if (spec.compare) |path| {
        // Use the same immutable lock snapshot used for pin verification.
        const stored = pinned orelse return error.Usage;
        c.where = lock_path;
        if (stored.len != result.len or std.mem.indexOfScalar(u8, stored, 0) != null)
            return error.DependencyLockMismatch;
        c.where = path;
        if (!std.fs.path.isAbsolute(path)) return error.TrustedLockComparatorMustBeAbsolute;
        const comparator = try cwd.realPathFileAlloc(c.io, path, c.a);
        var check_frame: std.ArrayList(u8) = .empty;
        try check_frame.appendSlice(c.a, "CLC1");
        var off: usize = 0;
        while (off < stored.len) {
            const n = @min(255, stored.len - off);
            try check_frame.append(c.a, @intCast(n));
            for (stored[off .. off + n], result[off .. off + n]) |actual, expected|
                try check_frame.appendSlice(c.a, &.{ actual, expected });
            off += n;
        }
        try check_frame.appendSlice(c.a, &.{ 0, 0xa5 });
        const check_in = try std.fs.path.join(c.a, &.{ stage, "compare-input" });
        const check_out = try std.fs.path.join(c.a, &.{ stage, "compare-output" });
        try c.save(check_in, check_frame.items);
        try runWinStep(c, &env, runner, comparator, check_in, check_out);
        const reply = try c.readPayloadWithin(check_out, 1);
        c.where = lock_path;
        if (!eq(reply, &.{0xa8})) return error.DependencyLockMismatch;
    }
    return result;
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
    tmp.a.free(try M.licenseBytes(tmp, p.root, p.pkg.?.license_hash));
    for (p.pkg.?.rows.items) |e| tmp.a.free(try M.load(tmp, try M.entryPath(tmp.*, p.root, e), e.hash));
}
fn show(s: *Solver, ws: Workspace) !void {
    const c = s.c;
    std.mem.sort(*Candidate, s.selected.items, {}, packageBefore);
    for (ws.req) |req| try c.print(try fmt(c.a, "workspace -> {s}@{s} ({s})\n", .{ req.name, s.resolved(req.name).?.ver_raw, req.con.raw }));
    for (s.selected.items) |p| for (p.deps) |req| try c.print(try fmt(c.a, "{s}@{s} -> {s}@{s} ({s})\n", .{ p.name, p.ver_raw, req.name, s.resolved(req.name).?.ver_raw, req.con.raw }));
}
fn composeNative(s: *Solver, ws: Workspace, dest: B) !void {
    const c = s.c;
    const tool = s.compose_gate.?;
    const cwd = Dir.cwd();
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const id = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ std.fs.path.dirname(dest) orelse ".", try fmt(c.a, ".caolib-compose-{s}", .{&id}) });
    try cwd.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
    defer cwd.deleteTree(c.io, stage) catch {};
    const input = try std.fs.path.join(c.a, &.{ stage, "chunks" });
    const receipt = try std.fs.path.join(c.a, &.{ stage, "receipt" });
    var total: usize = 0;
    var expected = std.crypto.hash.sha2.Sha256.init(.{});
    {
        const frame = try cwd.createFile(c.io, input, .{ .exclusive = true });
        defer frame.close(c.io);
        try frame.writeStreamingAll(c.io, "CCB1");
        for (ws.uses) |u| {
            const p = s.resolved(u.name).?;
            const e = M.find(p.pkg.?, u.kind, u.item).?;
            const data = try M.load(c, try M.entryPath(c.*, p.root, e), e.hash);
            defer c.a.free(data);
            total = try std.math.add(usize, total, data.len);
            if (total > std.math.maxInt(u64) / 8) return error.ShaLengthOverflow;
            expected.update(data);
            var rest = data;
            while (rest.len != 0) {
                const n = @min(rest.len, 255);
                try frame.writeStreamingAll(c.io, &.{@intCast(n)});
                try frame.writeStreamingAll(c.io, rest[0..n]);
                rest = rest[n..];
            }
        }
        try frame.writeStreamingAll(c.io, &.{ 0, 0xa5 });
    }
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", if (@import("builtin").os.tag == .windows) "C:\\nonexistent" else "/nonexistent");
    try runWinStep(c, &env, tool.runner, tool.exe, input, receipt);
    // Verify the actual streamed receipt bytes as well as length/seal.
    c.where = tool.exe;
    const result = try cwd.openFile(c.io, receipt, .{ .allow_directory = false, .follow_symlinks = false });
    defer result.close(c.io);
    const stat = try result.stat(c.io);
    if (stat.kind != .file or stat.size != try std.math.add(usize, total, 1))
        return error.BadNativeComposeReceipt;
    var tmp = try cwd.createFileAtomic(c.io, dest, .{});
    defer tmp.deinit(c.io);
    var io_buffer: [16384]u8 = undefined;
    var reader = result.reader(c.io, &io_buffer);
    var buffer: [65536]u8 = undefined;
    var actual = std.crypto.hash.sha2.Sha256.init(.{});
    var remaining = total;
    while (remaining != 0) {
        const chunk = buffer[0..@min(remaining, buffer.len)];
        try reader.interface.readSliceAll(chunk);
        actual.update(chunk);
        try tmp.file.writeStreamingAll(c.io, chunk);
        remaining -= chunk.len;
    }
    var seal: [2]u8 = undefined;
    if (try reader.interface.readSliceShort(&seal) != 1 or seal[0] != 0xa7)
        return error.BadNativeComposeReceipt;
    var a_digest: [32]u8 = undefined;
    var e_digest: [32]u8 = undefined;
    actual.final(&a_digest);
    expected.final(&e_digest);
    if (!eq(&a_digest, &e_digest)) return error.BadNativeComposeReceipt;
    c.where = dest;
    try tmp.link(c.io);
}
fn build(s: *Solver, ws: Workspace, dest: B) !void {
    const c = s.c;
    if (ws.uses.len == 0) return error.NoBuildEntries;
    c.where = dest;
    if (!std.mem.endsWith(u8, dest, ".cao")) return error.OutputMustBeCao;
    if (s.compose_gate != null) return composeNative(s, ws, dest);
    var tmp = try Dir.cwd().createFileAtomic(c.io, dest, .{});
    defer tmp.deinit(c.io);
    for (ws.uses) |u| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        const data = try M.load(c, try M.entryPath(c.*, p.root, e), e.hash);
        defer c.a.free(data);
        try tmp.file.writeStreamingAll(c.io, data);
    }
    c.where = dest;
    try tmp.link(c.io);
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
    switch (try child.wait(c.io)) {
        .exited => |code| if (code != 0) return error.NativeBuildFailed,
        else => return error.NativeBuildFailed,
    }
}
const cbl3_source_limit: usize = std.math.maxInt(u32);
// Both ordinary ELF and CMR1 packets are exact U32-length payloads.
// Native parsing validates all member boundaries and independent link limits.
const cbl3_object_limit: usize = std.math.maxInt(u32);
const cbl3_record_limit: usize = cbl3_source_limit + 216 + 4096 + cbl3_object_limit;

fn cbl3Match(record: B, machine: u32, role: u32, source: B, object: B) !void {
    const header = 216;
    if (record.len < header or !eq(record[0..4], "CBL3")) return error.BadObjectLock;
    const read = std.mem.readInt;
    if (read(u32, record[4..8], .little) != machine) return error.WrongNativeTarget;
    if (read(u32, record[8..12], .little) != role) return error.WrongObjectRole;
    const sl: usize = read(u32, record[12..16], .little);
    const al: usize = read(u32, record[16..20], .little);
    const ol: usize = read(u32, record[20..24], .little);
    if (sl == 0 or al == 0 or al > 4096 or ol < 64 or ol > cbl3_object_limit or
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
        if (source.len == 0 or source.len > cbl3_source_limit) return error.BadObjectLock;
        sources[i] = source;
        if (author) continue;
        const record = try c.readPayloadWithin(args[9 + i], cbl3_record_limit);
        // Check source and sizes before any executable is built.
        if (record.len < 216 or !eq(record[0..4], "CBL3")) return error.BadObjectLock;
        const sl: usize = std.mem.readInt(u32, record[12..16], .little);
        const al: usize = std.mem.readInt(u32, record[16..20], .little);
        const ol: usize = std.mem.readInt(u32, record[20..24], .little);
        if (al > 4096 or ol > cbl3_object_limit or record.len != 216 + sl + al + ol) return error.BadObjectLock;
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
        const bytes = try c.readPayloadWithin(obj, cbl3_object_limit);
        if (author) {
            if (source.len == 0 or source.len > cbl3_source_limit or bytes.len < 64) return error.BadObjectLock;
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
            records[i] = try c.readPayloadWithin(lock, cbl3_record_limit);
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
const win_frame_limit = std.math.maxInt(u32); // representable native packet count
fn checkWinFrame(frame: B, source: B) !void {
    if (frame.len < 24 or frame.len > win_frame_limit or !eq(frame[0..4], "CWB3")) return error.BadNativeInput;
    var end: usize = 24;
    for (0..5) |i| {
        const n = std.mem.readInt(u32, frame[4 + 4 * i ..][0..4], .little);
        if (n == 0 or (i != 0 and n > 4096) or n > frame.len - end) return error.BadNativeInput;
        if (i == 0 and !eq(source, frame[end..][0..n])) return error.LockedSourceMismatch;
        end += n;
    }
    if (frame.len - end < 20) return error.BadNativeInput; // native linker validates the exact object packet
}
// Accept only the bounded additive emitter dialect: no arbitrary execution
// while assembling COFF. The expected bytes are an oracle, not the build.
fn expectedWinObject(c: *Ctx, source: B) !B {
    if (source.len == 0 or source.len > 2 * 1024 * 1024) return error.BadCoffEmitter;
    var bytes: std.ArrayList(u8) = .empty;
    const ops = [_]B{ "草·", "草艹", "曹·", "操·", "曹草", "操草", "·艹" };
    const steps = [_]u8{ 1, 255, 10, 246, 16, 240 };
    var current: u8 = 0;
    var at: usize = 0;
    var complete = false;
    while (at < source.len) {
        if (std.mem.indexOfScalar(u8, " \t\r\n", source[at]) != null) {
            at += 1;
            continue;
        }
        const token = for (ops, 0..) |op, j| {
            if (std.mem.startsWith(u8, source[at..], op)) break j;
        } else return error.BadCoffEmitter;
        at += ops[token].len;
        complete = token == 6;
        if (complete) {
            if (bytes.items.len == 65536) return error.BadCoffEmitter;
            try bytes.append(c.a, current);
        } else current +%= steps[token];
    }
    if (!complete or bytes.items.len < 20 or !eq(bytes.items[0..2], "\x64\x86"))
        return error.BadCoffEmitter;
    return bytes.toOwnedSlice(c.a);
}

fn emitWinObject(c: *Ctx, env: *const std.process.Environ.Map, runner: ?B, sdk: B, temp: B, path: B) !B {
    const host = @import("builtin");
    if (host.cpu.arch != .x86_64) return error.NativeSdkUnavailable;
    const raw = try c.read(path, 2 * 1024 * 1024);
    const expected = try expectedWinObject(c, raw);
    const snapshot = try std.fs.path.join(c.a, &.{ temp, "provider.cao" });
    const emitter = try std.fs.path.join(c.a, &.{ temp, "provider.exe" });
    const object_path = try std.fs.path.join(c.a, &.{ temp, "provider.obj" });
    const input = try std.fs.path.join(c.a, &.{ temp, "provider.stdin" });
    const compiler = try std.fs.path.join(c.a, &.{ sdk, "bootstrap", if (runner == null) "win64/cao.exe" else "linux-x64/cao" });
    if (runner == null) try checkWinExecutable(c, compiler) else try checkExecutableTarget(c, compiler, 62);
    try c.save(snapshot, raw);
    try runSdk(c, env, null, compiler, &.{ "win64", snapshot, emitter }, .ignore, .inherit);
    try checkWinExecutable(c, emitter);
    try c.save(input, "");
    try runWinStep(c, env, runner, emitter, input, object_path);
    const object = try c.read(object_path, 65536);
    if (!eq(object, expected)) return error.BadCoffEmitterOutput;
    return object;
}
// CWA1 authoring is explicit and accepts a trusted ABI and COFF, not a
// promise about the provenance of those external inputs. The Cao builder
// independently checks the CWB3 authored by the Cao executable.
fn buildWin(s: *Solver, ws: Workspace, args: []const [:0]const u8, bundle_lock: ?B) !void {
    const host = @import("builtin");
    const c = s.c;
    const cwd = Dir.cwd();
    const fresh = bundle_lock != null or eq(args[7], "--win64-author");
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
    if (bundle_lock == null and (base.len <= 4 or !std.ascii.endsWithIgnoreCase(base, ".exe"))) return error.OutputMustBeExe;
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
    const source = try c.readPayloadWithin(package_src, win_frame_limit - 12);
    if (source.len == 0 or source.len >= win_frame_limit - 12) return error.BadNativeInput;
    const locked = try std.fs.path.join(c.a, &.{ temp, "locked" });
    const output = try std.fs.path.join(c.a, &.{ temp, "app.exe" });
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", "");
    if (fresh) {
        const abi = try c.read(args[8], 4096);
        const obj = if (eq(args[7], "--win64-source-bundle"))
            try emitWinObject(c, &env, runner, sdk, temp, args[9])
        else if (try StaticArchive.symbolSelector(args[9])) |which| blk: {
            c.where = args[8];
            const header_end = std.mem.indexOfScalar(u8, abi, '\n') orelse return error.BadNativeInput;
            const export_start = std.mem.lastIndexOfScalar(u8, abi[0..header_end], '\t') orelse return error.BadNativeInput;
            if (!eq(abi[export_start + 1 .. header_end], which.name)) return error.CoffArchiveAbiSymbolMismatch;
            const archive = try c.read(which.path, StaticArchive.limit);
            c.where = args[9];
            break :blk try StaticArchive.coffSymbol(archive, which.name);
        } else if (try StaticArchive.selector(args[9])) |which| blk: {
            const archive = try c.read(which.path, StaticArchive.limit);
            c.where = args[9];
            break :blk try StaticArchive.member(archive, which.name, .coff);
        } else try c.readPayloadWithin(args[9], win_frame_limit - 12);
        if (abi.len == 0 or abi.len > 4096 or obj.len < 20 or obj.len > win_frame_limit - 12 - abi.len) return error.BadNativeInput;
        var header: [12]u8 = undefined;
        @memcpy(header[0..4], "CWA1");
        std.mem.writeInt(u32, header[4..8], @intCast(source.len), .little);
        std.mem.writeInt(u32, header[8..12], @intCast(abi.len), .little);
        if (source.len > win_frame_limit - header.len - abi.len - obj.len) return error.BadNativeInput;
        const request = try std.mem.concat(c.a, u8, &.{ &header, source, abi, obj });
        const input = try std.fs.path.join(c.a, &.{ temp, "request" });
        try c.save(input, request);
        try runWinStep(c, &env, runner, author, input, locked);
    } else {
        const frame = try c.readPayloadWithin(args[8], win_frame_limit);
        try checkWinFrame(frame, source);
        try c.save(locked, frame);
    }
    try runWinStep(c, &env, runner, linker, locked, output);
    try checkWinExecutable(c, output);
    if (bundle_lock) |dependency_lock| {
        const stage = try std.fs.path.join(c.a, &.{ temp, "bundle" });
        try cwd.createDir(c.io, stage, if (host.os.tag == .windows) .default_dir else .fromMode(0o700));
        const resolved_path = try std.fs.path.join(c.a, &.{ stage, "cao.resolved" });
        const frame_path = try std.fs.path.join(c.a, &.{ stage, "provider.cwb3" });
        const app_path = try std.fs.path.join(c.a, &.{ stage, "app.exe" });
        const frame = try c.readPayloadWithin(locked, win_frame_limit);
        try checkWinFrame(frame, source);
        try c.save(resolved_path, dependency_lock);
        try cwd.renamePreserve(locked, cwd, frame_path, c.io);
        try cwd.renamePreserve(output, cwd, app_path, c.io);
        c.where = dest;
        return cwd.renamePreserve(stage, cwd, dest, c.io);
    }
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
fn ordinaryExe(args: []const [:0]const u8) bool {
    return args.len == 7 or (args.len == 9 and (eq(args[7], "--runner") or eq(args[7], "--target")));
}
fn checkExecutableTarget(c: *Ctx, path: B, machine: u16) !void {
    c.where = path;
    const file = try Dir.cwd().openFile(c.io, path, .{});
    defer file.close(c.io);
    var head: [64]u8 = undefined;
    if (try file.readPositionalAll(c.io, &head, 0) != head.len or
        !eq(head[0..7], "\x7fELF\x02\x01\x01") or
        std.mem.readInt(u16, head[16..18], .little) != 2 or
        std.mem.readInt(u16, head[18..20], .little) != machine)
        return error.WrongNativeTarget;
}
fn checkWinExecutable(c: *Ctx, path: B) !void {
    c.where = path;
    const file = try Dir.cwd().openFile(c.io, path, .{});
    defer file.close(c.io);
    var dos: [64]u8 = undefined;
    if (try file.readPositionalAll(c.io, &dos, 0) != dos.len or !eq(dos[0..2], "MZ"))
        return error.WrongNativeTarget;
    const off = std.mem.readInt(u32, dos[60..64], .little);
    if (off < dos.len) return error.WrongNativeTarget;
    var pe: [26]u8 = undefined;
    if (try file.readPositionalAll(c.io, &pe, off) != pe.len or
        !eq(pe[0..4], "PE\x00\x00") or
        std.mem.readInt(u16, pe[4..6], .little) != 0x8664 or
        std.mem.readInt(u16, pe[6..8], .little) == 0 or
        std.mem.readInt(u16, pe[20..22], .little) < 112 or
        std.mem.readInt(u16, pe[22..24], .little) & 0x2002 != 0x0002 or
        std.mem.readInt(u16, pe[24..26], .little) != 0x20b)
        return error.WrongNativeTarget;
}
const StaticArchive = @import("archive.zig");
const ArchiveInputs = struct {
    paths: [4]B = undefined,
    snapshots: [4]B = undefined,
    len: usize = 0,

    fn resolve(self: *ArchiveInputs, c: *Ctx, temp: B, index: usize, spec: B) !B {
        const indexed = try StaticArchive.symbolSelector(spec);
        const which = indexed orelse (try StaticArchive.selector(spec)) orelse return spec;
        const path = which.path;
        const bytes = for (self.paths[0..self.len], 0..) |seen, j| {
            if (eq(seen, path)) break self.snapshots[j];
        } else blk: {
            if (self.len == self.paths.len) return error.TooManyArchives;
            const input = try c.read(path, StaticArchive.limit);
            self.paths[self.len] = path;
            self.snapshots[self.len] = input;
            self.len += 1;
            break :blk input;
        };
        c.where = spec;
        const object = if (indexed != null) try StaticArchive.elfSymbol(bytes, which.name) else try StaticArchive.member(bytes, which.name, .elf);
        const staged = try std.fs.path.join(c.a, &.{ temp, try fmt(c.a, "archive-object-{d}.o", .{index}) });
        try c.save(staged, object);
        return staged;
    }
};
fn buildExecutable(s: *Solver, ws: Workspace, args: []const [:0]const u8) !void {
    if (args.len >= 9 and (eq(args[7], "--win64-author") or eq(args[7], "--win64-locked"))) return buildWin(s, ws, args, null);
    if (args.len >= 10 and (eq(args[7], "--armrv-objects") or eq(args[7], "--armrv-author"))) return buildTrio(s, ws, args);
    const target = @import("builtin");
    const ordinary = ordinaryExe(args);
    const windows = target.os.tag == .windows;
    const linux = target.os.tag == .linux;
    if (!ordinary and (!linux or target.cpu.arch != .x86_64)) return error.NativeSdkUnavailable;
    if (ordinary and !windows and !linux) return error.NativeSdkUnavailable;
    if (windows and target.cpu.arch != .x86_64) return error.NativeSdkUnavailable;
    const cross_win = ordinary and args.len == 9 and eq(args[7], "--target");
    if (cross_win and (!linux or target.cpu.arch != .x86_64 or !eq(args[8], "win64")))
        return error.WrongNativeTarget;
    if (windows and args.len != 7) return error.Usage;
    const output_win = windows or cross_win;
    const isa: struct { name: B, machine: u16 } = switch (target.cpu.arch) {
        .x86_64 => .{ .name = if (windows) "win64" else "linux-x64", .machine = 62 },
        .aarch64 => .{ .name = "linux-arm64", .machine = 183 },
        .riscv64 => .{ .name = "linux-riscv64", .machine = 243 },
        else => return error.NativeSdkUnavailable,
    };
    const c = s.c;
    const cwd = Dir.cwd();
    const dest = args[6];
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    c.where = dest;
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    if (output_win and (base.len <= 4 or !std.ascii.endsWithIgnoreCase(base, ".exe"))) return error.OutputMustBeExe;
    if (cwd.access(c.io, dest, .{})) |_| return error.PathAlreadyExists else |err| {
        if (err != error.FileNotFound) return err;
    }
    const sdk = try cwd.realPathFileAlloc(c.io, args[5], c.a);
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const rand = std.fmt.bytesToHex(entropy, .lower);
    const temp = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-build-{s}", .{&rand}) });
    try cwd.createDir(c.io, temp, if (windows) .default_dir else .fromMode(0o700));
    defer cwd.deleteTree(c.io, temp) catch {};
    const source = try std.fs.path.join(c.a, &.{ temp, "app.cao" });
    const output = try std.fs.path.join(c.a, &.{ temp, if (output_win) "app.exe" else "app" });
    try build(s, ws, source);
    var env = std.process.Environ.Map.init(c.a);
    defer env.deinit();
    try env.put("PATH", if (windows) "C:\\nonexistent" else "/nonexistent");
    if (ordinary) {
        const runner: ?B = if (args.len == 9 and !cross_win) blk: {
            c.where = args[8];
            if (!std.fs.path.isAbsolute(args[8])) return error.TrustedRunnerMustBeAbsolute;
            break :blk try cwd.realPathFileAlloc(c.io, args[8], c.a);
        } else s.workspace_runner;
        const exe = try std.fs.path.join(c.a, &.{ sdk, "bootstrap", isa.name, if (windows) "cao.exe" else "cao" });
        if (windows) try checkWinExecutable(c, exe) else try checkExecutableTarget(c, exe, isa.machine);
        try runSdk(c, &env, runner, exe, &.{ if (output_win) "win64" else isa.name, source, output }, .ignore, .inherit);
        if (output_win) try checkWinExecutable(c, output) else try checkExecutableTarget(c, output, isa.machine);
    } else {
        var argv: std.ArrayList(B) = .empty;
        const exe = try std.fs.path.join(c.a, &.{ sdk, "native-toolchain/experimental/linux-x64/cao-bound-schedule" });
        const n = args.len - dynamicBoundSuffix(args);
        if (n == 16 or n == 18 or n == 20) {
            // The native SDK verifies each standalone object or verbatim
            // archive member against its existing object lock.
            try argv.appendSlice(c.a, &.{ exe, if (n == 16) "--native-bound-two" else if (n == 18) "--native-bound-three" else "--native-bound-four", sdk, output, source, args[7] });
            var archives: ArchiveInputs = .{};
            for (args[9..], 9..) |arg, i| {
                const object_arg = i >= 11 and i < n - 1 and i % 2 == 1;
                try argv.append(c.a, if (object_arg) try archives.resolve(c, temp, i, arg) else arg);
            }
        } else {
            try argv.appendSlice(c.a, &.{ exe, "--native-bound" });
            if (args.len == 13 and eq(args[8], "--provider-object")) try argv.append(c.a, args[8]);
            try argv.appendSlice(c.a, &.{ sdk, output, source, args[7] });
            if (args.len == 12 or args.len == 13) {
                const from: usize = if (args.len == 12) 8 else 9;
                for (args[from..]) |arg| try argv.append(c.a, arg);
            }
        }
        try runSdk(c, &env, null, argv.items[0], argv.items[1..], .ignore, .inherit);
    }
    c.where = dest;
    try cwd.renamePreserve(output, cwd, dest, c.io);
}
fn exportReplay(s: *Solver, ws: Workspace, locked: B, dest: B) !void {
    const c = s.c;
    if (ws.uses.len == 0) return error.NoBuildEntries;
    // CSP1 snapshot row counter includes the header and uses signed 31-bit capacity.
    if (ws.uses.len >= std.math.maxInt(i32)) return error.ReplayPlanRowCountOverflow;
    c.where = dest;
    const cwd = Dir.cwd();
    const parent = std.fs.path.dirname(dest) orelse ".";
    const base = std.fs.path.basename(dest);
    if (base.len == 0 or eq(base, ".") or eq(base, "..")) return error.BadDestination;
    var entropy: [16]u8 = undefined;
    try c.io.randomSecure(&entropy);
    const id = std.fmt.bytesToHex(entropy, .lower);
    const stage = try std.fs.path.join(c.a, &.{ parent, try fmt(c.a, ".caolib-replay-{s}", .{&id}) });
    try cwd.createDir(c.io, stage, if (@import("builtin").os.tag == .windows) .default_dir else .fromMode(0o700));
    errdefer cwd.deleteTree(c.io, stage) catch {};
    var plan: std.ArrayList(u8) = .empty;
    defer plan.deinit(c.a);
    try plan.appendSlice(c.a, "CSP1\n");
    for (ws.uses, 0..) |u, i| {
        const p = s.resolved(u.name).?;
        const e = M.find(p.pkg.?, u.kind, u.item).?;
        const filename = try fmt(c.a, "{d:0>3}.cao", .{i});
        const target = try std.fs.path.join(c.a, &.{ stage, filename });
        {
            const data = try M.load(c, try M.entryPath(c.*, p.root, e), e.hash);
            defer c.a.free(data);
            try c.save(target, data);
        }
        try plan.appendSlice(c.a, e.hash);
        try plan.append(c.a, '\n');
    }
    try c.save(try std.fs.path.join(c.a, &.{ stage, "build.csp" }), plan.items);
    try c.save(try std.fs.path.join(c.a, &.{ stage, "cao.resolved" }), locked);
    c.where = dest;
    try cwd.renamePreserve(stage, cwd, dest, c.io);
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
    try idx.appendSlice(c.a, "CAO-REGISTRY\t1\n");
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
        if (!eq(try c.readPayload(copied_manifest), p.pkg.?.raw)) return error.LockedManifestMismatch;
        if (p.deps_raw) |raw| try c.save(try std.fs.path.join(c.a, &.{ target, "cao.deps" }), raw);
        try idx.appendSlice(c.a, try fmt(c.a, "package\t{s}\t{s}\t{s}\n", .{ p.name, p.ver_raw, p.name }));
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
        const i = pkg.effect_index[@intFromEnum(u.kind)].get(u.item) orelse {
            c.where = try fmt(c.a, "{s}@{s}/{s}/{s}", .{ pkg.name, pkg.ver_raw, @tagName(u.kind), u.item });
            return error.MissingEffectDeclaration;
        };
        if (Effects.missing(pkg.effects[i].mask, budget)) |name| {
            c.where = try fmt(c.a, "{s}@{s}/{s}/{s} requires {s}", .{ pkg.name, pkg.ver_raw, @tagName(u.kind), u.item, name });
            return error.EffectNotAllowed;
        }
    }
}

// Perform the budget decision inside Cao. Zig selects the declared records but
// does not calculate a fallback policy result when the native stage is selected.
fn nativeEffectCheck(s: *Solver, ws: Workspace, path: B, runner: ?B, env: *const std.process.Environ.Map, stage: B) !void {
    const c = s.c;
    c.where = path;
    if (!std.fs.path.isAbsolute(path)) return error.TrustedEffectCheckerMustBeAbsolute;
    const checker = try Dir.cwd().realPathFileAlloc(c.io, path, c.a);
    const budget = ws.effect_budget orelse return;
    // CEP1 uses a byte count and local byte index. Chunk the ordered use
    // vector, never the workspace policy, and require a fresh receipt per batch.
    const cwd = Dir.cwd();
    const in_path = try std.fs.path.join(c.a, &.{ stage, "effect-input" });
    const out_path = try std.fs.path.join(c.a, &.{ stage, "effect-output" });
    var start: usize = 0;
    while (true) {
        const count = @min(native_batch_limit, ws.uses.len - start);
        var frame: [7 + native_batch_limit]u8 = undefined;
        @memcpy(frame[0..4], "CEP1");
        frame[4] = budget + 1;
        frame[5] = @intCast(count + 1);
        for (ws.uses[start..][0..count], 0..) |u, i| {
            const pkg = s.resolved(u.name).?;
            frame[6 + i] = if (pkg.effect_index[@intFromEnum(u.kind)].get(u.item)) |j| pkg.effects[j].mask + 1 else 9;
        }
        frame[6 + count] = 0xa5;
        try c.save(in_path, frame[0 .. 7 + count]);
        try runWinStep(c, env, runner, checker, in_path, out_path);
        const receipt = try c.readPayloadWithin(out_path, 3);
        defer c.a.free(receipt);
        if (receipt.len != 3 or receipt[0] != 0xa8) return error.BadNativeEffectReceipt;
        if (receipt[1] != 0 or receipt[2] != 0) {
            if (receipt[1] == 0 or receipt[1] > count or receipt[2] == 0 or receipt[2] > 4)
                return error.BadNativeEffectReceipt;
            const u = ws.uses[start + @as(usize, receipt[1]) - 1];
            const pkg = s.resolved(u.name).?;
            c.where = try fmt(c.a, "{s}@{s}/{s}/{s}", .{ pkg.name, pkg.ver_raw, @tagName(u.kind), u.item });
            if (receipt[2] == 4) return error.MissingEffectDeclaration;
            const names = [_]B{ "read", "write", "spawn" };
            c.where = try fmt(c.a, "{s} requires {s}", .{ c.where, names[receipt[2] - 1] });
            return error.EffectNotAllowed;
        }
        try cwd.deleteFile(c.io, in_path);
        try cwd.deleteFile(c.io, out_path);
        start += count;
        if (start == ws.uses.len) break;
    }
}

fn nativeWorkspaceProfile(c: *Ctx, root: B, runner: ?B, create: bool, builds_source: bool) !WorkspaceLockWriter {
    c.where = root;
    if (!std.fs.path.isAbsolute(root)) return error.TrustedWorkspaceProfileMustBeAbsolute;
    const target = @import("builtin").target;
    const windows = target.os.tag == .windows;
    if (windows and (target.cpu.arch != .x86_64 or runner != null)) return error.NativeSdkUnavailable;
    if (!windows and target.os.tag != .linux) return error.NativeSdkUnavailable;
    const platform: struct { name: B, machine: u16 } = switch (target.cpu.arch) {
        .x86_64 => .{ .name = if (windows) "win64" else "linux-x64", .machine = 62 },
        .aarch64 => .{ .name = "linux-arm64", .machine = 183 },
        .riscv64 => .{ .name = "linux-riscv64", .machine = 243 },
        else => return error.NativeSdkUnavailable,
    };
    const cwd = Dir.cwd();
    const base = try cwd.realPathFileAlloc(c.io, root, c.a);
    const bin = try std.fs.path.join(c.a, &.{ base, "native-workspace", platform.name });
    const names = [_]B{ "lock-write", "lock-compare", "effects", "versions", "graph", "compose", "deps-scan" };
    var tools: [names.len]B = undefined;
    for (names, 0..) |name, i| {
        const filename = if (windows) try fmt(c.a, "{s}.exe", .{name}) else name;
        const path = try std.fs.path.join(c.a, &.{ bin, filename });
        c.where = path;
        tools[i] = try cwd.realPathFileAlloc(c.io, path, c.a);
        if (windows) try checkWinExecutable(c, tools[i]) else try checkExecutableTarget(c, tools[i], platform.machine);
    }
    const exec_runner: ?B = if (runner) |path| blk: {
        c.where = path;
        if (!std.fs.path.isAbsolute(path)) return error.TrustedRunnerMustBeAbsolute;
        break :blk try cwd.realPathFileAlloc(c.io, path, c.a);
    } else null;
    return .{
        .exe = tools[0],
        .runner = exec_runner,
        .compare = if (create) null else tools[1],
        .effects = tools[2],
        .version = tools[3],
        .graph = tools[4],
        .compose = if (builds_source) tools[5] else null,
        .deps_scan = tools[6],
    };
}

pub fn run(c: *Ctx, original: []const [:0]const u8) !void {
    var args = original;
    var native_registry: ?B = null;
    if (args.len >= 6 and eq(args[args.len - 2], "--native-registry")) {
        native_registry = args[args.len - 1];
        args = args[0 .. args.len - 2];
    }
    var native_solver: ?B = null;
    if (args.len >= 6 and eq(args[args.len - 2], "--native-solver")) {
        native_solver = args[args.len - 1];
        args = args[0 .. args.len - 2];
    }
    var native_writer: ?WorkspaceLockWriter = null;
    var profile: ?B = null;
    var profile_runner: ?B = null;
    if (args.len >= 8 and eq(args[args.len - 4], "--native-workspace") and eq(args[args.len - 2], "--native-lock-runner")) {
        profile = args[args.len - 3];
        profile_runner = args[args.len - 1];
        args = args[0 .. args.len - 4];
    } else if (args.len >= 6 and eq(args[args.len - 2], "--native-workspace")) {
        profile = args[args.len - 1];
        args = args[0 .. args.len - 2];
    }
    if (args.len >= 8 and eq(args[args.len - 4], "--native-lock-writer") and eq(args[args.len - 2], "--native-lock-runner")) {
        native_writer = .{ .exe = args[args.len - 3], .runner = args[args.len - 1] };
        args = args[0 .. args.len - 4];
    } else if (args.len >= 6 and eq(args[args.len - 2], "--native-lock-writer")) {
        native_writer = .{ .exe = args[args.len - 1], .runner = null };
        args = args[0 .. args.len - 2];
    }
    if (args.len >= 7 and eq(args[args.len - 2], "--native-lock-compare")) {
        if (native_writer) |*writer| {
            writer.compare = args[args.len - 1];
            args = args[0 .. args.len - 2];
        } else return error.Usage;
    }
    if (args.len >= 7 and eq(args[args.len - 2], "--native-effects")) {
        if (native_writer) |*writer| {
            writer.effects = args[args.len - 1];
            args = args[0 .. args.len - 2];
        } else return error.Usage;
    }
    if (args.len >= 7 and eq(args[args.len - 2], "--native-version-gate")) {
        if (native_writer) |*writer| {
            writer.version = args[args.len - 1];
            args = args[0 .. args.len - 2];
        } else return error.Usage;
    }
    if (args.len >= 7 and eq(args[args.len - 2], "--native-graph-gate")) {
        if (native_writer) |*writer| {
            writer.graph = args[args.len - 1];
            args = args[0 .. args.len - 2];
        } else return error.Usage;
    }
    if (args.len >= 7 and eq(args[args.len - 2], "--native-compose")) {
        if (native_writer) |*writer| {
            writer.compose = args[args.len - 1];
            args = args[0 .. args.len - 2];
        } else return error.Usage;
    }
    const cmd = args[1];
    const tree = eq(cmd, "deps-tree");
    const create = eq(cmd, "deps-lock");
    const check = eq(cmd, "deps-check");
    const compile = eq(cmd, "deps-build");
    const copy = eq(cmd, "deps-vendor");
    const replay = eq(cmd, "deps-replay-plan");
    const exe = eq(cmd, "deps-exe");
    const win_bundle = exe and args.len >= 8 and
        (eq(args[7], "--win64-bundle") or eq(args[7], "--win64-source-bundle"));
    if (exe) {
        if (win_bundle and ((args.len != 10 and args.len != 12) or
            (args.len == 12 and !eq(args[10], "--runner")))) return error.Usage;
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
        if (!trio and !fresh and !win and !win_locked and !win_bundle and dynamicBoundSuffix(args) == 0 and !ordinaryExe(args) and args.len != 8 and args.len != 12 and
            (args.len != 13 or !eq(args[8], "--provider-object")) and
            (args.len != 16 or !eq(args[8], "--provider-objects")) and
            (args.len != 18 or !eq(args[8], "--provider-objects")) and
            (args.len != 20 or !eq(args[8], "--provider-objects"))) return error.Usage;
    } else if ((!tree and !create and !check and !compile and !copy and !replay) or args.len != @as(usize, if (tree) 4 else if (compile or copy or replay) 6 else 5)) return error.Usage;
    if (profile) |root| {
        if (native_writer != null or tree) return error.Usage;
        // This profile owns the source-based path. Object-focused SDK paths
        // have independent authoring, locking and linker options.
        if (exe and !(args.len == 7 or (args.len == 9 and eq(args[7], "--target")))) return error.Usage;
        native_writer = try nativeWorkspaceProfile(c, root, profile_runner, create, compile or exe);
    }
    if (create and native_writer != null and native_writer.?.compare != null) return error.Usage;
    const registry_gate: ?RegistryGate = if (native_registry) |tool| blk: {
        if (profile == null) return error.Usage;
        break :blk .{
            .exe = tool,
            .parent = std.fs.path.dirname(args[4]) orelse ".",
            .runner = native_writer.?.runner,
        };
    } else null;
    const ws = try readWorkspace(c, args[3], registry_gate);
    // Extra native inputs are not governed by package export declarations.
    // A strict workspace must not silently let such inputs bypass its policy.
    if (ws.effect_budget != null and exe and !ordinaryExe(args)) return error.UncheckedNativeEffects;
    const candidates = try readRegistry(c, args[2], false, registry_gate);
    var s: Solver = .{ .c = c, .reg = candidates, .uses = ws.uses, .registry = registry_gate, .workspace_runner = if (profile != null) native_writer.?.runner else null };
    if (native_writer) |writer| if (writer.deps_scan) |tool| {
        s.deps_scan = .{ .exe = tool, .runner = writer.runner, .parent = std.fs.path.dirname(args[4]) orelse "." };
    };
    const pinned: ?B = if (check or compile or copy or replay or (exe and (!win_bundle or !eq(args[4], "-")))) try c.readPayload(args[4]) else null;
    if (pinned) |text| {
        s.pins = try pinRows(c, text, ws.raw);
        for (s.pins.?) |pin| try s.pin_versions.put(c.a, pin.name, pin.version);
        try verifyPins(c, candidates, s.pins.?, s.deps_scan, registry_gate);
    }
    var gate: VersionGate = undefined;
    defer if (s.version_gate) |v| v.memo.deinit(c.a);
    if (native_writer) |writer| if (writer.version) |tool| {
        if (tree) return error.Usage;
        c.where = tool;
        if (!std.fs.path.isAbsolute(tool)) return error.TrustedVersionGateMustBeAbsolute;
        const cwd = Dir.cwd();
        const exe_path = try cwd.realPathFileAlloc(c.io, tool, c.a);
        const runner: ?B = if (writer.runner) |path| blk: {
            c.where = path;
            if (!std.fs.path.isAbsolute(path)) return error.TrustedRunnerMustBeAbsolute;
            break :blk try cwd.realPathFileAlloc(c.io, path, c.a);
        } else null;
        gate = .{ .exe = exe_path, .runner = runner, .parent = std.fs.path.dirname(args[4]) orelse "." };
        s.version_gate = &gate;
    };
    if (native_writer) |writer| if (writer.graph) |tool| {
        if (tree) return error.Usage;
        c.where = tool;
        if (!std.fs.path.isAbsolute(tool)) return error.TrustedGraphGateMustBeAbsolute;
        const cwd = Dir.cwd();
        const exe_path = try cwd.realPathFileAlloc(c.io, tool, c.a);
        const runner: ?B = if (writer.runner) |path| blk: {
            c.where = path;
            if (!std.fs.path.isAbsolute(path)) return error.TrustedRunnerMustBeAbsolute;
            break :blk try cwd.realPathFileAlloc(c.io, path, c.a);
        } else null;
        s.graph_gate = .{ .exe = exe_path, .runner = runner, .parent = std.fs.path.dirname(args[4]) orelse "." };
    };
    if (native_writer) |writer| if (writer.compose) |tool| {
        if (!compile and !exe) return error.Usage;
        if (exe and args.len >= 8 and
            (eq(args[7], "--armrv-objects") or eq(args[7], "--armrv-author") or
                eq(args[7], "--win64-author") or eq(args[7], "--win64-locked") or win_bundle)) return error.Usage;
        c.where = tool;
        if (!std.fs.path.isAbsolute(tool)) return error.TrustedComposerMustBeAbsolute;
        const cwd = Dir.cwd();
        const resolved = try cwd.realPathFileAlloc(c.io, tool, c.a);
        const runner: ?B = if (writer.runner) |path| blk: {
            c.where = path;
            if (!std.fs.path.isAbsolute(path)) return error.TrustedRunnerMustBeAbsolute;
            break :blk try cwd.realPathFileAlloc(c.io, path, c.a);
        } else null;
        s.compose_gate = .{ .exe = resolved, .runner = runner };
    };
    if (native_solver) |tool| {
        if (profile == null) return error.Usage;
        try solveNative(&s, ws, tool, std.fs.path.dirname(args[4]) orelse ".");
    } else try s.solve(ws);
    if (native_writer == null or native_writer.?.effects == null) try checkEffects(&s, ws);
    if (tree) {
        if (native_writer != null) return error.Usage;
        return show(&s, ws);
    }
    const result = if (native_writer) |writer| try nativeLockBytes(&s, ws, writer, args[4], pinned) else try lockBytes(&s, ws);
    if (pinned) |text| {
        c.where = args[4];
        if ((native_writer == null or native_writer.?.compare == null) and !eq(text, result)) return error.DependencyLockMismatch;
    }
    try verifyAll(&s);
    if (create) return c.save(args[4], result);
    if (check) return c.print(try fmt(c.a, "OK: {d} locked packages, {d} build entries\n", .{ s.selected.items.len, ws.uses.len }));
    if (compile) return build(&s, ws, args[5]);
    if (win_bundle) return buildWin(&s, ws, args, result);
    if (exe) return buildExecutable(&s, ws, args);
    if (replay) return exportReplay(&s, ws, result, args[5]);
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
    const candidates = try readRegistry(c, root, true, null);
    var chosen: std.ArrayList(*Candidate) = .empty;
    var out: std.ArrayList(u8) = .empty;
    var conflicts: usize = 0;
    var duplicates: usize = 0;
    var aliases: usize = 0;
    var previous: ?*Candidate = null;
    try out.appendSlice(c.a, "CAO-REGISTRY-AUDIT\t1\n");
    for (candidates) |*p| {
        try materialize(c, p, null, null);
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
        if (!eq(try c.readPayload(man), p.pkg.?.raw)) return error.LockedManifestMismatch;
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
