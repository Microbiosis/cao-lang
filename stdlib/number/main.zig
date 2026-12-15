const std = @import("std");
const builtin = @import("builtin");
const J = std.json.Value;
const B = []const u8;
const C = struct { a: std.mem.Allocator, io: std.Io, root: B = "." };
const Arg = struct { type: B, value: J };
const Request = struct { op: B, args: []Arg, to: ?B = null };
const Result = struct { type: B, value: J };
const Family = enum { u8, u16, i16, big, f16, u8vec, u16vec, i16vec, i32vec, u8mat, u16mat };
const fmt = std.fmt.allocPrint;
const platform = if (builtin.os.tag == .windows) "win64" else switch (builtin.cpu.arch) {
    .x86_64 => "linux-x64",
    .aarch64 => "linux-arm64",
    .riscv64 => "linux-riscv64",
    else => @compileError("unsupported target"),
};
const ext = if (builtin.os.tag == .windows) ".exe" else "";
fn eq(a: B, b: B) bool {
    return std.mem.eql(u8, a, b);
}
fn val(s: B) J {
    return .{ .string = s };
}
fn str(v: J) !B {
    return switch (v) {
        .string => |s| s,
        .number_string => |s| s,
        else => error.Type,
    };
}
fn arr(a: std.mem.Allocator) J {
    return .{ .array = std.array_list.Managed(J).init(a) };
}
fn push(out: *J, v: J) !void {
    try out.array.append(v);
}
fn scalar(c: C, n: anytype) !J {
    return val(try fmt(c.a, "{d}", .{n}));
}
fn make(name: B, value: J) Result {
    return .{ .type = name, .value = value };
}
fn fam(name: B) !Family {
    return std.meta.stringToEnum(Family, name) orelse error.Type;
}
fn pair(c: C, name: B, x: J, y: J) !Result {
    var v: J = .{ .object = .empty };
    try v.object.put(c.a, "quotient", x);
    try v.object.put(c.a, "remainder", y);
    return make(name, v);
}
fn framePut(out: []u8, v: u16) void {
    std.mem.writeInt(u16, out[0..2], v, .little);
}
fn frameGet(in: B) u16 {
    return std.mem.readInt(u16, in[0..2], .little);
}
fn size(out: B, n: usize) !void {
    if (out.len != n) return error.Backend;
}
fn familyInt(t: Family) bool {
    return switch (t) {
        .u8, .u16, .i16, .big => true,
        else => false,
    };
}
const Dec = struct {
    digits: B,
    neg: bool,
    fn parse(s: B) !Dec {
        if (s.len == 0) return error.Format;
        var body = s;
        const neg = s[0] == '-';
        if (neg) body = s[1..];
        if (body.len == 0) return error.Format;
        if (body.len > 4097) return error.Range;
        for (body) |b| if (!std.ascii.isDigit(b)) return error.Format;
        while (body.len > 1 and body[0] == '0') body = body[1..];
        return .{ .digits = body, .neg = neg and !eq(body, "0") };
    }
    fn text(x: Dec, c: C) !B {
        return if (x.neg) fmt(c.a, "-{s}", .{x.digits}) else x.digits;
    }
    fn invert(x: Dec) Dec {
        return .{ .digits = x.digits, .neg = !x.neg and !eq(x.digits, "0") };
    }
    fn asInt(x: Dec, c: C) !i128 {
        return std.fmt.parseInt(i128, try x.text(c), 10) catch return error.Range;
    }
};
fn checkRange(n: i128, t: Family) !void {
    switch (t) {
        .u8 => if (n < 0 or n > 255) return error.Range,
        .u16 => if (n < 0 or n > 65535) return error.Range,
        .i16 => if (n < -32768 or n > 32767) return error.Range,
        else => return error.Type,
    }
}
fn int(c: C, t: Family, v: J) !i128 {
    const n = try (try Dec.parse(try str(v))).asInt(c);
    try checkRange(n, t);
    return n;
}
fn float(v: J) ![2]u8 {
    const s = try str(v);
    if (s.len != 4) return error.Format;
    var b: [2]u8 = undefined;
    _ = std.fmt.hexToBytes(&b, s) catch return error.Format;
    if (!validF(b)) return error.Format;
    return b;
}
fn validF(b: [2]u8) bool {
    return (b[0] == 0 and b[1] == 0) or (b[0] >= 128 and b[1] & 127 != 0);
}
fn floatResult(c: C, v: [2]u8) !Result {
    if (!validF(v)) return error.Backend;
    const h = std.fmt.bytesToHex(v, .lower);
    return make("f16", val(try c.a.dupe(u8, &h)));
}
fn intToF(x: i128) ![2]u8 {
    if (x == 0) return .{ 0, 0 };
    const m: u128 = @abs(x);
    const e: i32 = 127 - @as(i32, @intCast(@clz(m)));
    if (e > 63) return error.Range;
    const sh: u7 = @intCast(@abs(e - 7));
    if (e > 7 and ((m >> sh) << sh) != m) return error.Inexact;
    const normalized = if (e >= 7) m >> sh else m << sh;
    return .{ @intCast(normalized), @as(u8, @intCast(e + 64)) | @as(u8, if (x < 0) 128 else 0) };
}
fn fToInt(b: [2]u8) !i128 {
    if (b[0] == 0) return 0;
    const e: i32 = @as(i32, b[1] & 127) - 64 - 7;
    const sh: u7 = @intCast(@abs(e));
    const m: u128 = b[0];
    if (e < 0 and ((m >> sh) << sh) != m) return error.Inexact;
    const x: i128 = @intCast(if (e >= 0) m << sh else m >> sh);
    return if (b[1] & 128 != 0) -x else x;
}
fn backend(c: C, lib: B, tool: B, data: B) !B {
    const leaf = try fmt(c.a, "{s}{s}", .{ tool, ext });
    const full = try std.fs.path.join(c.a, &.{ c.root, "stdlib", lib, "bin", platform, leaf });
    const path = if (std.fs.path.isAbsolute(full)) full else try fmt(c.a, ".{c}{s}", .{ std.fs.path.sep, full });
    const argv = &[_]B{path};
    var child = std.process.spawn(c.io, .{ .argv = argv, .stdin = .pipe, .stdout = .pipe, .stderr = .ignore, .create_no_window = true }) catch return error.Backend;
    defer child.kill(c.io);
    child.stdin.?.writeStreamingAll(c.io, data) catch return error.Backend;
    child.stdin.?.close(c.io);
    child.stdin = null;
    var buffer: [512]u8 = undefined;
    var fr = child.stdout.?.readerStreaming(c.io, &buffer);
    const out = fr.interface.allocRemaining(c.a, .limited(8200)) catch return error.Backend;
    const term = child.wait(c.io) catch return error.Backend;
    if (term != .exited or term.exited != 0) return error.Backend;
    return out;
}
fn fixed(c: C, op: B, t: Family, a: J, b: ?J) !Result {
    const unary = eq(op, "neg") or eq(op, "abs") or eq(op, "isqrt");
    if (unary != (b == null)) return error.Arity;
    const x = try int(c, t, a);
    const y = if (b) |v| try int(c, t, v) else 0;
    const signed = t == .i16;
    const tool: B = if (signed) blk: {
        if (eq(op, "add")) break :blk "sadd";
        if (eq(op, "sub")) break :blk "ssub";
        if (eq(op, "mul")) break :blk "smul";
        if (eq(op, "cmp")) break :blk "scmp";
        if (eq(op, "divmod")) break :blk "sdivmod";
        if (eq(op, "neg")) break :blk "sneg";
        if (eq(op, "abs")) break :blk "sabs";
        return error.Operation;
    } else blk: {
        if (eq(op, "add")) break :blk "add16";
        if (eq(op, "sub")) break :blk "sub16";
        if (eq(op, "mul")) break :blk "mul16";
        if (eq(op, "cmp")) break :blk "cmp16";
        if (eq(op, "divmod")) break :blk "divmod16";
        if (eq(op, "gcd")) break :blk "gcd16";
        if (eq(op, "isqrt")) break :blk "isqrt16";
        return error.Operation;
    };
    if (!signed and eq(op, "mul") and x * y > (if (t == .u8) @as(i128, 255) else 65535)) return error.Overflow;
    var buf: [5]u8 = undefined;
    framePut(buf[0..], @truncate(@as(u128, @bitCast(x))));
    if (b != null) framePut(buf[2..], @truncate(@as(u128, @bitCast(y))));
    var n: usize = if (b == null) 2 else 4;
    if (signed) {
        buf[n] = 165;
        n += 1;
    }
    const out = try backend(c, if (signed) "signed" else "math", tool, buf[0..n]);
    if (signed) {
        const divmod = eq(op, "divmod");
        try size(out, if (divmod) 5 else 3);
        switch (out[out.len - 1]) {
            0 => {},
            1 => return error.Overflow,
            2 => return error.DivisionByZero,
            else => return error.Backend,
        }
        const lo: i16 = @bitCast(frameGet(out));
        if (divmod) {
            const hi: i16 = @bitCast(frameGet(out[2..]));
            return pair(c, "i16.divmod", try scalar(c, lo), try scalar(c, hi));
        }
        if (eq(op, "cmp") and (lo < -1 or lo > 1)) return error.Backend;
        return make(if (eq(op, "cmp")) "order" else "i16", try scalar(c, lo));
    }
    if (eq(op, "cmp")) {
        try size(out, 1);
        return make("order", val(switch (out[0]) {
            0 => "0",
            1 => "-1",
            2 => "1",
            else => return error.Backend,
        }));
    }
    if (eq(op, "divmod")) {
        try size(out, 5);
        if (out[4] == 1) return error.DivisionByZero;
        if (out[4] != 0) return error.Backend;
        return pair(c, if (t == .u8) "u8.divmod" else "u16.divmod", try scalar(c, frameGet(out)), try scalar(c, frameGet(out[2..])));
    }
    const has_flag = eq(op, "add") or eq(op, "sub");
    try size(out, if (has_flag) 3 else 2);
    if (has_flag and out[2] > 1) return error.Backend;
    if (has_flag and out[2] == 1) return if (eq(op, "sub")) error.Underflow else error.Overflow;
    const result = frameGet(out);
    if (t == .u8 and result > 255) return error.Overflow;
    return make(@tagName(t), try scalar(c, result));
}
fn big(c: C, op: B, a: J, b: J) !Result {
    const x = try Dec.parse(try str(a));
    var y = try Dec.parse(try str(b));
    if (x.digits.len > 4096 or y.digits.len > 4096) return error.Range;
    if (eq(op, "sub")) y = y.invert() else if (!eq(op, "add") and !eq(op, "cmp")) return error.Operation;
    const compare = eq(op, "cmp");
    const tool = if (compare) "bigcmp" else if (x.neg == y.neg) "bigadd" else "bigsub";
    const input = try fmt(c.a, "{s}\n{s}\n", .{ x.digits, y.digits });
    const out = try backend(c, "big", tool, input);
    if (out.len < 2 or out[out.len - 1] != '\n') return error.Backend;
    const signed_out = Dec.parse(out[0 .. out.len - 1]) catch return error.Backend;
    if (compare) {
        if (!eq(signed_out.digits, "0") and !eq(signed_out.digits, "1")) return error.Backend;
        if (x.neg != y.neg) return make("order", val(if (x.neg) "-1" else "1"));
        return make("order", val(try (if (x.neg) signed_out.invert() else signed_out).text(c)));
    }
    // bigsub returns the sign of |x|-|y|; reverse that direction for negative x.
    const sign = (if (x.neg == y.neg) x.neg else x.neg != signed_out.neg) and !eq(signed_out.digits, "0");
    return make("big", val(try (Dec{ .digits = signed_out.digits, .neg = sign }).text(c)));
}
fn real(c: C, op: B, a: J, b: ?J) !Result {
    const x = try float(a);
    var buf: [4]u8 = undefined;
    buf[0] = x[0];
    buf[1] = x[1];
    const lib = if (b == null) "real" else "float";
    const tool = if (b) |v| blk: {
        const y = try float(v);
        buf[2] = y[0];
        buf[3] = y[1];
        if (eq(op, "add")) break :blk "fadd";
        if (eq(op, "sub")) break :blk "fsub";
        if (eq(op, "mul")) break :blk "fmul";
        if (eq(op, "div")) break :blk "fdiv";
        if (eq(op, "cmp")) break :blk "fcmp";
        return error.Operation;
    } else blk: {
        if (eq(op, "abs")) break :blk "rabs";
        if (eq(op, "neg")) break :blk "rneg";
        if (eq(op, "sign")) break :blk "rsign";
        if (eq(op, "sqrt")) break :blk "rsqrt";
        if (eq(op, "floor")) break :blk "rfloor";
        if (eq(op, "ceil")) break :blk "rceil";
        if (eq(op, "trunc")) break :blk "rtrunc";
        if (eq(op, "round")) break :blk "rround";
        return error.Operation;
    };
    const out = try backend(c, lib, tool, buf[0..if (b == null) 2 else 4]);
    try size(out, 3);
    switch (out[2]) {
        0 => {},
        2 => return error.Underflow,
        3 => return error.Overflow,
        4 => return error.DivisionByZero,
        5 => return error.Domain,
        else => return error.Backend,
    }
    if (eq(op, "cmp")) {
        if (out[1] != 0) return error.Backend;
        return make("order", val(switch (out[0]) {
            0 => "0",
            1 => "-1",
            2 => "1",
            else => return error.Backend,
        }));
    }
    return floatResult(c, out[0..2].*);
}
const Block = struct { rows: u8, cols: u8, b: [64]u8 = undefined, len: usize = 0 };
fn shape(v: J) ![]J {
    if (v != .array) return error.Type;
    if (v.array.items.len == 0 or v.array.items.len > 8) return error.Shape;
    return v.array.items;
}
fn block(c: C, v: J, matrix: bool) !Block {
    const elements = try shape(v);
    var out: Block = .{ .rows = 1, .cols = @intCast(elements.len) };
    if (matrix) {
        out.rows = @intCast(elements.len);
        out.cols = @intCast((try shape(elements[0])).len);
        for (elements) |row| {
            const cols = try shape(row);
            if (cols.len != out.cols) return error.Shape;
            for (cols) |z| {
                out.b[out.len] = @intCast(try int(c, .u8, z));
                out.len += 1;
            }
        }
    } else for (elements) |z| {
        out.b[out.len] = @intCast(try int(c, .u8, z));
        out.len += 1;
    }
    return out;
}
fn linear(c: C, op: B, t: Family, a: J, b: J) !Result {
    const matrix = t == .u8mat;
    const x = try block(c, a, matrix);
    const y = try block(c, b, matrix);
    var input: [133]u8 = undefined;
    var header: usize = 2;
    if (matrix) {
        if (!eq(op, "matmul")) return error.Operation;
        if (x.cols != y.rows) return error.Shape;
        input[0..4].* = .{ x.rows, x.cols, y.rows, y.cols };
        header = 4;
    } else {
        if (x.cols != y.cols or (eq(op, "cross") and x.cols != 3)) return error.Shape;
        input[0] = x.cols;
        input[1] = y.cols;
    }
    @memcpy(input[header..][0..x.len], x.b[0..x.len]);
    @memcpy(input[header + x.len ..][0..y.len], y.b[0..y.len]);
    const count = header + x.len + y.len;
    input[count] = 165;
    const tool = if (matrix) "matmul-u8" else if (eq(op, "add")) "vadd" else if (eq(op, "sub")) "vsub" else if (eq(op, "dot")) "vdot" else if (eq(op, "cross")) "cross3" else return error.Operation;
    const out = try backend(c, if (matrix) "matrix" else "vector", tool, input[0 .. count + 1]);
    if (out.len == 0) return error.Backend;
    if (out[0] != 0) {
        try size(out, 1);
        if (out[0] == 4) return error.Overflow;
        return error.Backend;
    }
    if (matrix) {
        try size(out, 3 + @as(usize, x.rows) * @as(usize, y.cols) * 2);
        if (out[1] != x.rows or out[2] != y.cols) return error.Backend;
        var result = arr(c.a);
        var at: usize = 3;
        for (0..x.rows) |_| {
            var row = arr(c.a);
            for (0..y.cols) |_| {
                try push(&row, try scalar(c, frameGet(out[at..])));
                at += 2;
            }
            try push(&result, row);
        }
        return make("u16mat", result);
    }
    const dot = eq(op, "dot");
    const cross = eq(op, "cross");
    const sub = eq(op, "sub");
    const cols: usize = if (dot) 1 else x.cols;
    try size(out, 2 + cols * @as(usize, if (cross) 4 else 2));
    if (out[1] != cols) return error.Backend;
    if (dot) return make("u16", try scalar(c, frameGet(out[2..])));
    var result = arr(c.a);
    var at: usize = 2;
    for (0..cols) |_| {
        const n: i64 = if (cross) std.mem.readInt(i32, out[at..][0..4], .little) else if (sub) @as(i16, @bitCast(frameGet(out[at..]))) else frameGet(out[at..]);
        try push(&result, try scalar(c, n));
        at += if (cross) @as(usize, 4) else 2;
    }
    return make(if (cross) "i32vec" else if (sub) "i16vec" else "u16vec", result);
}
fn cast(c: C, source: Arg, target: B) !Result {
    const from = try fam(source.type);
    const to = try fam(target);
    if ((to == .u8vec and (from == .u8vec or from == .u16vec or from == .i16vec or from == .i32vec)) or (to == .u8mat and (from == .u8mat or from == .u16mat))) {
        var result = arr(c.a);
        for (try shape(source.value)) |row| {
            if (to == .u8mat) {
                var result_row = arr(c.a);
                const width = (try shape(source.value.array.items[0])).len;
                const cols = try shape(row);
                if (cols.len != width) return error.Shape;
                for (cols) |cell| try push(&result_row, try scalar(c, try int(c, .u8, cell)));
                try push(&result, result_row);
            } else try push(&result, try scalar(c, try int(c, .u8, row)));
        }
        return make(target, result);
    }
    if (!(familyInt(from) or from == .f16) or !(familyInt(to) or to == .f16)) return error.Type;
    if (from == .f16 and to == .f16) return floatResult(c, try float(source.value));
    if (from == .big and to == .big) return make("big", val(try (try Dec.parse(try str(source.value))).text(c)));
    const n = if (from == .f16) try fToInt(try float(source.value)) else if (from == .big) try (try Dec.parse(try str(source.value))).asInt(c) else try int(c, from, source.value);
    if (to == .f16) return floatResult(c, try intToF(n));
    if (to != .big) try checkRange(n, to);
    return make(target, try scalar(c, n));
}
fn run(c: C, q: Request) !Result {
    if (eq(q.op, "cast")) {
        if (q.args.len != 1) return error.Arity;
        return cast(c, q.args[0], q.to orelse return error.Type);
    }
    if (q.to != null or q.args.len == 0 or q.args.len > 2) return error.Arity;
    const it = q.args[0];
    const t = try fam(it.type);
    const b: ?J = if (q.args.len == 2) blk: {
        if (!eq(it.type, q.args[1].type)) return error.Type;
        break :blk q.args[1].value;
    } else null;
    if (eq(q.op, "constant")) {
        if (q.args.len != 1 or t != .u8) return error.Type;
        const n: u8 = @intCast(try int(c, .u8, it.value));
        const out = try backend(c, "real", "rconst", &.{n});
        try size(out, 3);
        if (out[2] == 6) return error.Domain;
        if (out[2] != 0) return error.Backend;
        return floatResult(c, out[0..2].*);
    }
    return switch (t) {
        .u8, .u16, .i16 => fixed(c, q.op, t, it.value, b),
        .big => big(c, q.op, it.value, b orelse return error.Arity),
        .f16 => real(c, q.op, it.value, b),
        .u8vec, .u8mat => linear(c, q.op, t, it.value, b orelse return error.Arity),
        else => error.Type,
    };
}
fn request(c: C, argv: []const [:0]const u8) !Request {
    if (argv.len == 0) return error.Arity;
    if (eq(argv[0], "json")) {
        if (argv.len != 2) return error.Arity;
        const file = argv[1];
        const data = if (eq(file, "-")) blk: {
            var buf: [2048]u8 = undefined;
            var reader = std.Io.File.stdin().readerStreaming(c.io, &buf);
            break :blk reader.interface.allocRemaining(c.a, .limited(16384)) catch return error.Format;
        } else std.Io.Dir.cwd().readFileAlloc(c.io, file, c.a, .limited(16384)) catch return error.Format;
        return std.json.parseFromSliceLeaky(Request, c.a, data, .{ .parse_numbers = false }) catch return error.Format;
    }
    var q: Request = .{ .op = argv[0], .args = undefined };
    var start: usize = 1;
    if (eq(argv[0], "cast")) {
        if (argv.len != 3) return error.Arity;
        q.to = argv[1];
        start = 2;
    }
    if (argv.len <= start or argv.len - start > 2) return error.Arity;
    q.args = try c.a.alloc(Arg, argv.len - start);
    for (argv[start..], q.args) |arg, *dst| {
        const i = std.mem.indexOfScalar(u8, arg, ':') orelse return error.Type;
        const t = try fam(arg[0..i]);
        const raw = arg[i + 1 ..];
        if (raw.len > 16384) return error.Range;
        dst.* = .{ .type = arg[0..i], .value = switch (t) {
            .u8vec, .u16vec, .i16vec, .i32vec, .u8mat, .u16mat => std.json.parseFromSliceLeaky(J, c.a, raw, .{ .parse_numbers = false }) catch return error.Format,
            else => val(raw),
        } };
    }
    return q;
}
fn code(e: anyerror) B {
    return switch (e) {
        error.Arity => "E_ARITY",
        error.Type => "E_TYPE",
        error.Format => "E_FORMAT",
        error.Range => "E_RANGE",
        error.Inexact => "E_INEXACT",
        error.Overflow => "E_OVERFLOW",
        error.Underflow => "E_UNDERFLOW",
        error.DivisionByZero => "E_DIVZERO",
        error.Domain => "E_DOMAIN",
        error.Shape => "E_SHAPE",
        error.Operation => "E_OPERATION",
        error.Backend => "E_BACKEND",
        else => "E_INTERNAL",
    };
}
fn output(c: C, b: anytype) !void {
    const j = try std.json.Stringify.valueAlloc(c.a, b, .{});
    const out = std.Io.File.stdout();
    try out.writeStreamingAll(c.io, j);
    try out.writeStreamingAll(c.io, "\n");
}
fn evaluate(c: C, args: []const [:0]const u8) !Result {
    return run(c, try request(c, args));
}
pub fn main(init: std.process.Init) u8 {
    var c: C = .{ .a = init.arena.allocator(), .io = init.io };
    const args = init.minimal.args.toSlice(c.a) catch return 1;
    var start: usize = 1;
    if (args.len > 2 and eq(args[1], "--root")) {
        c.root = args[2];
        start = 3;
    }
    if (args.len == start + 1 and eq(args[start], "--version")) {
        std.Io.File.stdout().writeStreamingAll(c.io, "caonum 0.1.0\n") catch return 1;
        return 0;
    }
    if (args.len == start + 1 and eq(args[start], "--help")) {
        std.Io.File.stdout().writeStreamingAll(c.io, "caonum 0.1.0 | [--root DIR] OP type:value [type:value] | cast TYPE type:value | json FILE|-\n") catch return 1;
        return 0;
    }
    const response = evaluate(c, args[start..]) catch |e| {
        output(c, .{ .ok = false, .code = code(e) }) catch return 1;
        return 2;
    };
    output(c, .{ .ok = true, .type = response.type, .value = response.value }) catch return 1;
    return 0;
}
