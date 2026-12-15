# Cao Hosted CVM2 Profile

The hosted profile runs an already assembled CVM2 program without a shell or
an external command selected by the guest. It is a separate entry point;
existing standalone programs keep their original stdin/stdout behavior.

In hosted mode, the Cao glyphs **·艹** and **·草** read and write a virtual
UA1 connection, not the process's raw stdin/stdout. The unified host assembles ordinary Cao source in memory. Its bytecode starts with
`43 56 4d 02`, ends with `ff`, and must not carry trailing input in
hosted mode. The host validates all lowering and loop pairing before
performing any guest operations. The lowering table matches CVM2's
canonical `examples/vm/opcodes.tsv`.

## Calling in the guest

Use ordinary write instructions to emit the UA1 request header and bytes.
The runner dispatches synchronously when the last request byte arrives.
Read the entire UA1 response (including status and remaining payload)
before writing another request, even if its only payload is the two-byte
status. Reading beyond the received response does not change the cell;
an unfinished request or a new request with a pending response fails.
The guest may end without reading its final acknowledgement. Decimal-output
instructions write their ASCII digits and newline to that same virtual wire;
they are not a raw console shortcut.

Raw CLI I/O is reserved behind service 0:

- Method 1 writes the request body as raw process stdout and, on success,
  returns status 0 and no body.
- Method 2 expects exactly one little-endian u32 limit (0–8 MiB minus 2)
  and reads up to that many stdin bytes, waiting for input or EOF. It
  returns status 0 and the actual bytes read, or empty data at EOF.
  Bad arguments return status 2. Unsupported SYS methods return status 1.

A common UA1 message uses magic/version/reserved bytes `43 55 01 00`, a
two-byte service, a two-byte method and a four-byte body size, all little
endian. A response repeats service and method, with a body prefixed by a
two-byte status. The body cap (including status on responses) is 8 MiB.

## Integration

Link `cao-host.c` with the owning CLI. The central broker is passed as
one C callback to `cao_host_run()` (or `cao_host_run_bytes()` for the in-memory
assembler path), so every guest call uses the same
service catalogue and payload checks as non-guest clients. Services are linked directly; hosted requests do not launch tools. SYS 0 is handled
inside this transport instead of being forwarded to broker adapters.
The callback reference never becomes guest-controlled. The CLI decides
which CVM2 file to open; there is no guest filesystem interface.

The profile limits each invocation to 4,194,304 lowered instructions,
250,000,000 executed instructions, 16 MiB of tape on each side of origin
and 65,536 calls. Program exit is 0 on successful guest completion, 1 on
guest/frame errors or limits, and 2 on host I/O/allocation/dispatch failure.
Protocol status values in a valid response are distinct from process exits.
These are hosted-policy limits, not a change to the existing Cao language.
