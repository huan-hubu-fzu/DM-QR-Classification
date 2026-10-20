# FPGA candidate locator

`matrix_candidate_locator.sv` is the first hardware localization stage.  It
accepts a 320x240 grayscale pixel stream and emits a loose, axis-aligned
candidate box.  It intentionally accepts uncertain QR/DM texture instead of
requiring successful decoding.

This module is an integration building block, not a claim of a completed
camera-to-classifier datapath.  Before board use it still requires:

1. a full-frame JTAG or OV5640 input adapter;
2. ROI frame storage and 128x128 resampling;
3. connection to `tiny_barcode_int8_bnn_core`;
4. background/uncertain result policy and RTL simulation vectors.

The existing V25 classifier and weights are copied into this version and are
unchanged.
V10.2 locator files:

- `matrix_candidate_locator.sv`: one configurable cell-scale feature path.
- `texture_components.sv`: separates disconnected active cells and emits a
  padded local ROI.
- `multiscale_matrix_locator.sv`: strict 8x8 path plus soft 4x4 fallback.
- `dm_l_finder.sv`: solid-border structural hint; it does not classify DM.
- `candidate_selector.sv`: combines matrix and border candidates with a
  centre-distance preference and rejects oversized candidates.

All modules consume the FPGA grayscale pixel stream. Final DM/QR classification
is performed only by `tiny_barcode_int8_bnn_core.sv`.
