# TEST ONLY. Do not use this waiver for real board deployment.
# Downgrade UCIO-1 so a debug bitstream can be generated before final PACKAGE_PIN
# constraints / board wrapper are ready.
set_property SEVERITY Warning [get_drc_checks UCIO-1]
