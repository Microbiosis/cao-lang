# Dynamic CMX ordinary and short-import archive capacity

CMX1/CMX2 no longer place a common 4,096-record quota on ar input or use fixed 4,096-entry static/short-import candidate arrays. The input packet is still bounded by its ordinary U32 length; every ar header, size, alignment byte, long-name table reference and candidate's applicable COFF format is validated. Metadata/index records need no candidate allocation. Ordinary and import candidate vectors grow geometrically only after validation, preserve input order, and refuse allocation failure cleanly. All ordinary candidates are checked even if unused. Existing archive selection and COMDAT semantics are unchanged. At that stage the independent six-selected-short-import PE constraint was not lifted; [CWP7/8 subsequently removed it](../win64-import-capacity/README.md). Supported object/metadata profiles were unchanged. The ABI and CWP/CWB envelopes are unchanged.

## Reproduce

Run `python3 verification/win64-archive-capacity/verify.py --receipt result.json`. Optionally pass `--prior` pointing to the immediately previous Win64 executable directory. The test constructs ordinary AMD64 COFF and short-import ar records independently of the linker, executes the output, and verifies direct, provider and staged output equality against explicitly selected objects. GNU ar independently listed the 16,385-record ordinary fixture; generated archive bytes are reproducible without committed large binary fixtures.

- Ordinary and short-import archives each accept 4,095, 4,096, 4,097 and 16,385 members. The first two sizes reproduce the previous exact result; 4,097 was previously refused.
- The largest ordinary archive is 2,457,794 bytes (two recursively selected members), and the largest short-import archive is 1,736,808 bytes (one selected import); each executable returns 42.
- 4,096 unused ordinary members plus a 129-member live chain: all 129 selected, exact explicit output.
- Mixed 4,097 ordinary and 4,097 short-import records plus two metadata entries: one-archive and two-archive results match; declared native workspace fresh/review/replay, frozen lock and caolib match, CWB3 lock 1,049,828 bytes.
- 13 malformed input and allocation/lock rejection classes. Both dynamic vectors' actual 8,192-entry growth allocations are fault-injected.

Reproduce the benchmark and independent ar listing on Linux with `python3 verification/win64-archive-capacity/benchmark.py --prior /path/to/previous/win64 --receipt perf.json --ar-receipt ar.txt`.
Twelve-run CPU/RSS measurements include process launch and Win64 ABI harness overhead. Same-size 4,096-member ordinary CPU median 15.519 ms before and 16.871 ms after; import 3.7745→4.259 ms. The 16,385-member cases execute in median 60.891 ms (ordinary) and 10.747 ms (short import), with median 16,584 and 18,400 KiB peak RSS. Dynamic allocation removes the capacity quota, not a claim of improved selection time.

Linux Win64 ABI fixture execution is not a native Windows OS test.
