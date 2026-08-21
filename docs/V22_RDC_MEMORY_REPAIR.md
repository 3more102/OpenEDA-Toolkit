# OpenEDA v2.2 — Reset Intent and SRAM Repair

## Reset-domain intent

`openeda rdc-check` supplements the existing generic `cdc-check` structural screening with an explicit reset-intent contract. An intent names exactly one reset source (`port`, `net`, or `cell/pin`) and may restrict the state that reset is expected to control by clock domain and cell glob.

Example:

```json
{
  "resets": [
    {
      "name": "por_n",
      "source": {"port": "rst_n"},
      "active": "low",
      "async_assert": true,
      "sync_deassert_required": true,
      "min_sync_stages": 2,
      "target_domains": ["core"],
      "pass_through_cell_types": ["BUF*"],
      "inverting_cell_types": ["INV*"]
    }
  ]
}
```

The analyzer performs conservative structural checks:

1. Resolve the declared reset source net.
2. Trace only explicitly permitted combinational reset-tree cell types.
3. Identify sequential cells whose asynchronous reset pins share that source tree.
4. Build same-domain Q-to-D chains among those cells.
5. Accept chains at or above `min_sync_stages` as structural synchronized-deassertion evidence.
6. Trace the recognized synchronizer output through the same explicitly permitted reset-tree cells.
7. Classify each selected state reset pin as `synchronized_deassertion`, `direct_async_reset`, `async_reset_allowed`, or `unproven_reset_path`.

The report is deterministic and machine-readable. It is **not** a metastability calculation, protocol proof, or replacement for a signoff RDC/formal tool.

## SRAM BIRA/BISR planning

`openeda memory-repair` consumes measured failing bit coordinates and available row/column redundancy. The exact deterministic search chooses spare rows and columns that maximize repaired failures; when all failures can be repaired, it minimizes spare use and then applies deterministic lexical tie-breaking.

Example:

```json
{
  "memories": [
    {
      "name": "sram0",
      "words": 256,
      "data_width": 32,
      "spare_rows": 1,
      "spare_columns": 1,
      "failures": [
        {"row": 17, "column": 3},
        {"row": 17, "column": 9},
        {"row": 91, "column": 9}
      ]
    }
  ]
}
```

For this example the optimal repair is row 17 plus column 9. The report includes logical fuse assignments, unrepaired coordinates (if any), batch coverage and a SHA-256 signature over the selected repair map.

The generic planner does not invent a foundry or compiler-specific fuse encoding, spare decoder, redundancy mux timing model, or silicon repair guarantee. Those remain macro-specific integration tasks.

## Generated-clock transforms

OpenEDA v2.2 also expands `create_generated_clock` parsing. Alongside `-divide_by` and `-multiply_by`, the dependency-free SDC parser supports:

- `-invert` for ratio-generated clocks.
- Three-edge definitions such as `-edges {2 3 4}`.
- Per-edge shifts such as `-edge_shift {0.5 1.0 1.5}`.

The parser resolves the generated period, duty cycle and phase offset from the source clock waveform. The internal multi-clock STA engine adds the resolved phase offset to the generated clock root before clock-tree propagation.
