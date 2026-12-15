// SPDX-License-Identifier: MIT
#include "cao-source.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum {
    MAX_INPUT = 4 * 1024 * 1024,
    MAX_PRIMITIVES = 4 * 1024 * 1024,
    MAX_BODY = 16 * 1024 * 1024,
    MAX_NESTING = 120
};

typedef struct { uint32_t pair; const char *lower; } Opcode;
#define PAIR(first, second) (((uint32_t)(first) << 16) | (uint32_t)(second))
/* Canonical Cao16 lowering from examples/vm/opcodes.tsv. */
static const Opcode opcodes[] = {
    { PAIR(0x8349, 0x00b7), "+" }, /* 草· */
    { PAIR(0x8349, 0x8279), "-" }, /* 草艹 */
    { PAIR(0x8279, 0x8349), ">" }, /* 艹草 */
    { PAIR(0x8279, 0x8279), "<" }, /* 艹艹 */
    { PAIR(0x00b7, 0x8349), "," }, /* ·草 */
    { PAIR(0x00b7, 0x8279), "." }, /* ·艹 */
    { PAIR(0xff1f, 0x8349), "[" }, /* ？草 */
    { PAIR(0xff1f, 0xff1f), "]" }, /* ？？ */
    { PAIR(0xff1f, 0x8279), "N" }, /* ？艹 */
    { PAIR(0x00b7, 0x00b7), "Z" }, /* ·· */
    { PAIR(0x66f9, 0x00b7), "++++++++++" }, /* 曹· */
    { PAIR(0x64cd, 0x00b7), "----------" }, /* 操· */
    { PAIR(0x66f9, 0x8349), "++++++++++++++++" }, /* 曹草 */
    { PAIR(0x64cd, 0x8349), "----------------" }, /* 操草 */
    { PAIR(0x66f9, 0xff1f), "Z-" }, /* 曹？ */
    { PAIR(0x64cd, 0xff1f), "Z+" }, /* 操？ */
    { PAIR(0x66f9, 0x66f9), ">>>>>>>>" }, /* 曹曹 */
    { PAIR(0x64cd, 0x64cd), "<<<<<<<<" }, /* 操操 */
    { PAIR(0x8349, 0x66f9), ">Z>Z<<[->+>+<<]>>[-<<+>>]<<" }, /* 草曹 */
    { PAIR(0x8349, 0x64cd), ">>Z<<[->>+<<]>[-<+>]>[-<+>]<<" }, /* 草操 */
    { PAIR(0x8279, 0x66f9), "[->+<]" }, /* 艹曹 */
    { PAIR(0x8279, 0x64cd), ">[-<+>]<" }, /* 艹操 */
    { PAIR(0x00b7, 0x66f9), "Z," }, /* ·曹 */
    { PAIR(0x00b7, 0x64cd), ".>" }, /* ·操 */
    { PAIR(0xff1f, 0x66f9), "NZ" }, /* ？曹 */
    { PAIR(0xff1f, 0x64cd), "N>" }, /* ？操 */
    { PAIR(0x5c6e, 0x00b7), ">Z<[->++<]>[-<+>]<" }, /* 屮· */
    { PAIR(0x69fd, 0x00b7), ">>Z<[-<+>>+<]>[-<+>]<<" }, /* 槽· */
    { PAIR(0x4491, 0x00b7), ">>Z<[-<->>+<]>[-<+>]<<" }, /* 䒑· */
    { PAIR(0x7cd9, 0x00b7), ">Z<[->-<]>[-<+>]<" }, /* 糙· */
    { PAIR(0x5608, 0x00b7), ".Z" }, /* 嘈· */
    { PAIR(0x8959, 0x00b7), "[-<+>]" }, /* 襙· */
    { PAIR(0x66fa, 0x00b7), "<<<<<<<<<<<<<<<<" }, /* 曺· */
    { PAIR(0x6f15, 0x00b7), ">>>>>>>>>>>>>>>>" }, /* 漕· */
    { PAIR(0x825a, 0x00b7), "Z>>Z<[-<+>>+<]>[-<+>]<<" }, /* 艚· */
    { PAIR(0x87ac, 0x00b7), "Z>Z>Z<<" }, /* 螬· */
    { PAIR(0x66f9, 0x64cd), NULL }, /* 曹操: one native library call */
};
#undef PAIR

typedef struct {
    const char *filename;
    int (*emit)(void *, const char *, size_t);
    void *ctx;
    unsigned calls;
    int pending;
    char type;
    size_t out;
} Code;

static int diagnostic(const char *filename, size_t pos, const char *why) {
    fprintf(stderr, "cao-link: %s: byte %zu: %s\n", filename, pos + 1, why);
    return 1;
}

static int white(unsigned char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

static int continuation(unsigned c) { return (c & 0xc0u) == 0x80u; }

/* Only BMP code points can be Cao16 glyphs. Reject invalid encodings,
 * overlong forms, UTF-16 surrogates, and all out-of-alphabet code points. */
static size_t rune(const unsigned char *s, size_t n, uint32_t *c) {
    if (n == 0) return 0;
    const unsigned a = s[0];
    if (a < 0x80u) { *c = a; return 1; }
    if (a >= 0xc2u && a <= 0xdfu && n >= 2 && continuation(s[1])) {
        *c = ((a & 0x1fu) << 6) | (s[1] & 0x3fu);
        return 2;
    }
    if (a >= 0xe0u && a <= 0xefu && n >= 3 && continuation(s[1]) &&
        continuation(s[2]) && !(a == 0xe0u && s[1] < 0xa0u) &&
        !(a == 0xedu && s[1] >= 0xa0u)) {
        *c = ((a & 0x0fu) << 12) | ((s[1] & 0x3fu) << 6) | (s[2] & 0x3fu);
        return 3;
    }
    return 0;
}

static unsigned find_opcode(uint32_t a, uint32_t b) {
    const uint32_t pair = (a << 16) | b;
    for (unsigned i = 0; i < sizeof opcodes / sizeof *opcodes; ++i)
        if (opcodes[i].pair == pair) return i;
    return (unsigned)(sizeof opcodes / sizeof *opcodes);
}

static int write_stmt(Code *c, const char *s) {
    const size_t n = strlen(s);
    if (n > MAX_BODY - c->out) return diagnostic(c->filename, 0, "native C body exceeds output budget");
    if (c->emit(c->ctx, s, n)) return diagnostic(c->filename, 0, "cannot append native C body");
    c->out += n;
    return 0;
}

static int flush(Code *c) {
    char stmt[160];
    if (c->pending == 0) return 0;
    int n;
    if (c->type == 'm')
        n = snprintf(stmt, sizeof stmt, "    if (cao_tape_move(&tape, %d)) goto done;\n", c->pending);
    else
        n = snprintf(stmt, sizeof stmt,
            "    if (cao_tape_set(&tape, (cao_tape_get(&tape) + %uu) & 255u)) goto done;\n",
            (unsigned)c->pending);
    c->pending = 0;
    if (n < 0 || (size_t)n >= sizeof stmt)
        return diagnostic(c->filename, 0, "cannot format native tape operation");
    return write_stmt(c, stmt);
}

static int primitive(Code *c, char op) {
    switch (op) {
    case '+': case '-':
        if (c->type != 'a' && flush(c)) return 1;
        c->type = 'a';
        /* A complete 256-step wrapping update is exactly identity. */
        c->pending = (c->pending + (op == '+' ? 1 : 255)) % 256;
        return 0;
    case '>': case '<': {
        const int step = op == '>' ? 1 : -1;
        if ((c->type != 'm' || c->pending * step < 0 || c->pending == 16 * step) && flush(c)) return 1;
        c->type = 'm';
        c->pending += step;
        return 0;
    }
    default: break;
    }
    if (flush(c)) return 1;
    switch (op) {
    case '[': return write_stmt(c, "    while (cao_tape_get(&tape)) {\n");
    case ']': return write_stmt(c, "    }\n");
    case 'Z': return write_stmt(c, "    if (cao_tape_set(&tape, 0u)) goto done;\n");
    case ',': return write_stmt(c, "    if (cao_tape_read(&tape)) goto done;\n");
    case '.': return write_stmt(c, "    if (cao_tape_emit(&tape, 0)) goto done;\n");
    case 'N': return write_stmt(c, "    if (cao_tape_emit(&tape, 1)) goto done;\n");
    default: return diagnostic(c->filename, 0, "unknown internal primitive");
    }
}

static int call_site(Code *c) {
    if (flush(c)) return 1;
    char stmt[160];
    const int n = snprintf(stmt, sizeof stmt,
        "    if (cao_tape_call(&tape, runtime, &cao_bindings[%uu])) goto done;\n", c->calls++);
    if (n < 0 || (size_t)n >= sizeof stmt)
        return diagnostic(c->filename, 0, "cannot format native call");
    return write_stmt(c, stmt);
}

int cao_source_walk(const char *filename, const unsigned char *src, size_t len,
                       unsigned expected_calls,
                       int (*walk)(void *, char, unsigned), void *ctx) {
    if (filename == NULL) filename = "<source>";
    if ((!src && len) || !walk || len > MAX_INPUT)
        return diagnostic(filename, 0, "invalid input or Cao16 source exceeds byte budget");

    /* No output until the entire source and static binding count are checked. */
    unsigned char *program = malloc(len / 2 + 1);
    if (!program) return diagnostic(filename, 0, "out of memory reading Cao16 source");
    size_t pc = 0, pos = 0, primitives = 0;
    unsigned calls = 0, depth = 0;
    const char *problem = NULL;
    while (pos < len) {
        if (white(src[pos])) { ++pos; continue; }
        uint32_t a, b;
        const size_t first = rune(src + pos, len - pos, &a);
        if (!first) { problem = "invalid first Cao16 glyph"; break; }
        if (first == len - pos || white(src[pos + first])) {
            problem = "Cao16 opcode requires a contiguous glyph pair"; break;
        }
        const size_t second = rune(src + pos + first, len - pos - first, &b);
        if (!second) { problem = "invalid second Cao16 glyph"; break; }
        const unsigned op = find_opcode(a, b);
        if (op == sizeof opcodes / sizeof *opcodes) {
            problem = "unrecognized Cao16 glyph pair"; break;
        }
        const char *lower = opcodes[op].lower;
        if (!lower) {
            ++calls;
            if (calls > expected_calls) { problem = "native callsite has no corresponding binding"; break; }
            if (++primitives > MAX_PRIMITIVES) { problem = "Cao16 lowered instruction budget exceeded"; break; }
        } else {
            const size_t count = strlen(lower);
            if (count > MAX_PRIMITIVES - primitives) { problem = "Cao16 lowered instruction budget exceeded"; break; }
            primitives += count;
            for (const char *p = lower; *p; ++p) {
                if (*p == '[' && ++depth > MAX_NESTING) {
                    problem = "native C loop nesting limit exceeded"; break;
                }
                if (*p == ']') {
                    if (!depth) { problem = "closing Cao16 loop without opening loop"; break; }
                    --depth;
                }
            }
            if (problem) break;
        }
        program[pc++] = (unsigned char)op;
        pos += first + second;
    }
    if (!problem && depth) problem = "unclosed Cao16 loop";
    if (!problem && calls != expected_calls) problem = "unused native call bindings";
    if (problem) {
        free(program);
        return diagnostic(filename, pos, problem);
    }

    calls = 0;
    for (size_t i=0;i<pc;++i) {
        const char *lower=opcodes[program[i]].lower;
        if(!lower) {if(walk(ctx,'C',calls++))goto failed;}
        else for(const char *p=lower;*p;++p)if(walk(ctx,*p,0))goto failed;
    }
    free(program);
    return 0;
failed:
    free(program);
    return 1;
}
static int text_walk(void *ctx,char op,unsigned index) {
    Code *c=ctx;
    (void)index;
    return op=='C'?call_site(c):primitive(c,op);
}
int cao_source_codegen(const char *filename,const unsigned char *src,size_t len,
                       unsigned expected_calls,int (*emit)(void *,const char *,size_t),void *ctx) {
    if(!emit)return 1;
    Code c={.filename=filename,.emit=emit,.ctx=ctx};
    if(cao_source_walk(filename,src,len,expected_calls,text_walk,&c))return 1;
    return flush(&c);
}
