"""Pass the actual assembled words to Lean as data, without generating proofs."""
from pathlib import Path
from rivet import assemble

for name in ("pulse_lock", "uart_tx", "uart_rx", "uart40_tx", "uart40_rx", "i2c_target", "i2c_write"):
    img = assemble(Path(f"firmware/{name}.rv").read_text())
    print(f"def {name} : List Nat := {list(img.words)}")
    print(f"def {name}_od : Nat := {img.od}")
