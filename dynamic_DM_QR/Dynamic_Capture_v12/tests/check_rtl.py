"""Optional offline SystemVerilog semantic check. No Vivado is launched.

Install pyslang into the chosen Python environment, or supply its parent path.
This checks compilation semantics, not synthesis, timing or board correctness.
"""
import sys
from pathlib import Path

if len(sys.argv) > 1:
    sys.path.insert(0, sys.argv[1])
import pyslang

root = Path(__file__).resolve().parents[1]
compilation = pyslang.ast.Compilation()
sources = sorted((root / 'hardware/rtl/locator').glob('*.sv'))
sources += sorted((root / 'hardware/tb').glob('tb_*locator.sv'))
sources += [root / 'hardware/tb/tb_dm_l_finder.sv', root / 'hardware/tb/tb_texture_components.sv']
for source in sources:
    compilation.addSyntaxTree(pyslang.syntax.SyntaxTree.fromFile(str(source)))
diagnostics = compilation.getAllDiagnostics()
errors = [d for d in diagnostics if d.isError()]
print(pyslang.DiagnosticEngine.reportAll(compilation.sourceManager, errors))
print(f'RTL semantic errors: {len(errors)}; total diagnostics: {len(diagnostics)}')
raise SystemExit(bool(errors))
