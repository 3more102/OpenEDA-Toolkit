# JTAG, scan compression and MBIST

OpenEDA 1.6 adds deterministic **integration/planning** layers around the native DFT flow. These features are designed for architecture studies, RTL wrappers and flow automation; they do not claim production tester-format generation or memory-vendor qualification.

## Scan compression

```bash
openeda scan-compress --chains 32 --input-channels 4 --output-channels 4 \
  --verilog-output build/openeda_scan_codec.sv -o build/scan_compression.json
```

The planner creates deterministic XOR decompressor/compactor masks and a nominal channel-compression ratio. The generated codec is synthesizable. X masking, unknown-state tolerance, phase-shifter optimization and compactor alias-probability guarantees are intentionally outside this analytical model.

## Fault diagnosis

```bash
openeda fault-diagnose build/atpg.json --failing-pattern 0 --failing-pattern 3 --top 20
```

Diagnosis ranks faults from the ATPG report's pattern/fault detection dictionary. It is signature matching, not layout-aware defect diagnosis.

## JTAG / boundary scan

```bash
openeda jtag-plan netlist.json --ir-length 4 \
  --verilog-output build/openeda_jtag_tap.sv -o build/jtag.json
openeda tap-walk 111110100 --start Test-Logic-Reset
```

The planner implements the IEEE 1149.1 16-state TAP architecture and builds boundary cells from top-level ports. The generated integration RTL includes EXTEST, SAMPLE/PRELOAD and BYPASS behavior. OpenEDA does not claim BSDL generation, board-level interconnect ATPG, optional IDCODE implementation or compliance certification.

## MBIST

Memory geometry is supplied explicitly:

```json
{
  "memories": [
    {"name": "data_sram", "words": 256, "data_width": 32}
  ]
}
```

```bash
openeda mbist-plan memories.json --verilog-dir build/mbist -o build/mbist.json
```

OpenEDA emits a March C- operation plan, cycle estimate and a controller skeleton for a word-wide single-cycle-read interface. A real memory macro may require different latency, masks, byte-write behavior, power sequencing, BIRA/BISR/repair fuses and foundry-specific constraints; those must be supplied before silicon use.
