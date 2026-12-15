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
fn backend(c: C, tool: B, data: B) !B {
    const leaf = try fmt(c.a, "{s}{s}", .{ tool, ext });
    const full = try std.fs.path.join(c.a, &.{ c.root, "stdlib", "value", "bin", platform, leaf });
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
const Packet = struct { tag: u8, payload: B };
fn exchange(c: C, tool: B, request_bytes: B) !Packet {
    const out = try backend(c, tool, request_bytes);
    if (out.len < 3 or out[0] != 202 or out[1] != 1) return error.Backend;
    if (out[2] == 0) {
        if (out.len < 4) return error.Backend;
        return .{ .tag = out[3], .payload = out[4..] };
    }
    if (out.len != 3) return error.Backend;
    return switch (out[2]) {
        1 => error.Format,
        2 => error.Type,
        3 => error.Format,
        4 => error.Overflow,
        5 => error.Underflow,
        6 => error.DivisionByZero,
        7 => error.Domain,
        8 => error.Shape,
        else => error.Backend,
    };
}
fn exactPacket(p: Packet, tag: u8, n: usize) !B {
    if (p.tag != tag or p.payload.len != n) return error.Backend;
    return p.payload;
}
fn orderResult(c: C, p: Packet, invert: bool) !Result {
    const v = try exactPacket(p, 7, 1);
    const x: i8 = @bitCast(v[0]);
    if (x < -1 or x > 1) return error.Backend;
    return make("order", try scalar(c, if (invert) -x else x));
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
        if (eq(op, "add")) break :blk "uadd";
        if (eq(op, "sub")) break :blk "usub";
        if (eq(op, "mul")) break :blk "umul";
        if (eq(op, "cmp")) break :blk "ucmp";
        if (eq(op, "divmod")) break :blk "udivmod";
        if (eq(op, "gcd")) break :blk "ugcd";
        if (eq(op, "isqrt")) break :blk "uisqrt";
        return error.Operation;
    };
    const tag: u8 = if (signed) 3 else 2;
    var buf = [_]u8{ 202, 1, tag, 0, 0, tag, 0, 0, 165 };
    framePut(buf[3..], @truncate(@as(u128, @bitCast(x))));
    framePut(buf[6..], @truncate(@as(u128, @bitCast(y))));
    if (b == null) buf[5] = 165;
    const result = try exchange(c, tool, buf[0..if (b == null) 6 else 9]);
    if (eq(op, "cmp")) return orderResult(c, result, false);
    if (eq(op, "divmod")) {
        const p = try exactPacket(result, if (signed) 6 else 5, 4);
        if (signed) {
            const quo: i16 = @bitCast(frameGet(p));
            const rem: i16 = @bitCast(frameGet(p[2..]));
            return pair(c, "i16.divmod", try scalar(c, quo), try scalar(c, rem));
        }
        return pair(c, if (t == .u8) "u8.divmod" else "u16.divmod", try scalar(c, frameGet(p)), try scalar(c, frameGet(p[2..])));
    }
    const p = try exactPacket(result, tag, 2);
    const bits = frameGet(p);
    if (t == .u8 and bits > 255) return error.Overflow;
    const value: i32 = if (signed) @as(i16, @bitCast(bits)) else bits;
    return make(@tagName(t), try scalar(c, value));
}
fn big(c: C, op: B, a: J, b: J) !Result {
    const x = try Dec.parse(try str(a));
    var y = try Dec.parse(try str(b));
    if (x.digits.len > 4096 or y.digits.len > 4096) return error.Range;
    if (eq(op, "sub")) y = y.invert() else if (!eq(op, "add") and !eq(op, "cmp")) return error.Operation;
    const compare = eq(op, "cmp");
    if (compare and x.neg != y.neg) return make("order", val(if (x.neg) "-1" else "1"));
    const tool = if (compare) "bigcmp" else if (x.neg == y.neg) "bigadd" else "bigsub";
    const buf = try std.mem.concat(c.a, u8, &.{ &.{ 202, 1, 32 }, x.digits, &.{ 10, 32 }, y.digits, &.{ 10, 165 } });
    const p = try exchange(c, tool, buf);
    if (compare) return orderResult(c, p, x.neg);
    if (p.tag != 33 or p.payload.len < 2 or p.payload[p.payload.len - 1] != 10) return error.Backend;
    const out = Dec.parse(p.payload[0 .. p.payload.len - 1]) catch return error.Backend;
    const sign = (if (x.neg == y.neg) x.neg else x.neg != out.neg) and !eq(out.digits, "0");
    return make("big", val(try (Dec{ .digits = out.digits, .neg = sign }).text(c)));
}
fn real(c: C, op: B, a: J, b: ?J) !Result {
    const x = try float(a);
    var buf = [_]u8{ 202, 1, 4, x[0], x[1], 165, 0, 0, 165 };
    const tool = if (b) |v| blk: {
        const y = try float(v);
        buf[5] = 4;
        buf[6] = y[0];
        buf[7] = y[1];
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
    const result = try exchange(c, tool, buf[0..if (b == null) 6 else 9]);
    if (eq(op, "cmp")) return orderResult(c, result, false);
    return floatResult(c, (try exactPacket(result, 4, 2))[0..2].*);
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
    const tool = if (matrix) blk: {
        if (!eq(op, "matmul")) return error.Operation;
        if (x.cols != y.rows) return error.Shape;
        break :blk "matmul";
    } else blk: {
        if (x.cols != y.cols or (eq(op, "cross") and x.cols != 3)) return error.Shape;
        if (eq(op, "add")) break :blk "vadd";
        if (eq(op, "sub")) break :blk "vsub";
        if (eq(op, "dot")) break :blk "vdot";
        if (eq(op, "cross")) break :blk "cross3";
        return error.Operation;
    };
    const prefix = if (matrix) &[_]u8{ 202, 1, 21, x.rows, x.cols } else &[_]u8{ 202, 1, 17, x.cols };
    const mid = if (matrix) &[_]u8{ 21, y.rows, y.cols } else &[_]u8{ 17, y.cols };
    const frame = try std.mem.concat(c.a, u8, &.{ prefix, x.b[0..x.len], mid, y.b[0..y.len], &.{165} });
    const result = try exchange(c, tool, frame);
    if (matrix) {
        const out = try exactPacket(result, 22, 2 + @as(usize, x.rows) * @as(usize, y.cols) * 2);
        if (out[0] != x.rows or out[1] != y.cols) return error.Backend;
        var mat = arr(c.a);
        var at: usize = 2;
        for (0..x.rows) |_| {
            var row = arr(c.a);
            for (0..y.cols) |_| {
                try push(&row, try scalar(c, frameGet(out[at..])));
                at += 2;
            }
            try push(&mat, row);
        }
        return make("u16mat", mat);
    }
    if (eq(op, "dot")) return make("u16", try scalar(c, frameGet(try exactPacket(result, 2, 2))));
    const cross = eq(op, "cross");
    const sub = eq(op, "sub");
    const cols: usize = x.cols;
    const out = try exactPacket(result, if (cross) 20 else if (sub) 19 else 18, 1 + cols * @as(usize, if (cross) 4 else 2));
    if (out[0] != cols) return error.Backend;
    var vec = arr(c.a);
    var at: usize = 1;
    for (0..cols) |_| {
        const n: i64 = if (cross) std.mem.readInt(i32, out[at..][0..4], .little) else if (sub) @as(i16, @bitCast(frameGet(out[at..]))) else frameGet(out[at..]);
        try push(&vec, try scalar(c, n));
        at += if (cross) @as(usize, 4) else 2;
    }
    return make(if (cross) "i32vec" else if (sub) "i16vec" else "u16vec", vec);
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
        const out = try exchange(c, "rconst", &.{ 202, 1, 1, n, 165 });
        return floatResult(c, (try exactPacket(out, 4, 2))[0..2].*);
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
        std.Io.File.stdout().writeStreamingAll(c.io, "caonum 2.0.0\n") catch return 1;
        return 0;
    }
    if (args.len == start + 1 and eq(args[start], "--help")) {
        std.Io.File.stdout().writeStreamingAll(c.io, "caonum 2.0.0 | [--root DIR] OP type:value [type:value] | cast TYPE type:value | json FILE|-\n") catch return 1;
        return 0;
    }
    const response = evaluate(c, args[start..]) catch |e| {
        output(c, .{ .ok = false, .code = code(e) }) catch return 1;
        return 2;
    };
    output(c, .{ .ok = true, .type = response.type, .value = response.value }) catch return 1;
    return 0;
}
