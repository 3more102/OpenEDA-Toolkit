# OpenEDA Netlist JSON

A native netlist contains ports, nets, cell-type pin directions, and cells.

```json
{
  "name": "demo",
  "ports": {
    "a": {"direction": "input", "net": "a"},
    "y": {"direction": "output", "net": "y"}
  },
  "nets": ["a", "y"],
  "cell_types": {
    "INV": {"inputs": ["A"], "outputs": ["Y"]}
  },
  "cells": [
    {"name": "u0", "type": "INV", "connections": {"A": "a", "Y": "y"}}
  ]
}
```

Validation currently checks cell types, known pins, connected outputs, and multiple active drivers. Tri-state resolution is not modeled yet.
