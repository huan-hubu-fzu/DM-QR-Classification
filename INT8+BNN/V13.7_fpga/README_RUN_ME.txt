V13.7 FPGA 802 FULL TEST
========================
Use only:
  00_run\10_RUN_802_FULL.bat

Model / weights / MEM / CNN RTL / JTAG top RTL are unchanged.
The 802 runner directly carries forward the V13.6.1 JTAG per-burst word-order rule that produced 12/12 FPGA-vs-CPU prediction agreement.
Old per-image staging/CRC debug checks are not used as a gate in this full run.

Final result:
  06_results\fpga_802\LATEST_802_SUMMARY.txt
