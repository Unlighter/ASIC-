"""Differential checks for the two independent structured compilers."""
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path("tools").resolve()))
from structured import compile_source


sources = [p.read_text() for p in sorted(Path("programs").glob("*.rpy"))]
for op in ("+", "-", "&", "^", "|", "<<", ">>", "<", "=="):
    for arg in (0, 1, 3, 7):
        sources += [f"x = 0x73\ny = x {op} {arg}\nsend_b(y)",
                    f"x = probe()\nx = (x {op} {arg}) ^ (x + 1)"]
        if op not in ("<", "=="):
            sources.append(f"x {op}= {arg}")
for fn in ("swap", "rol", "ror", "reverse"):
    for port in ("probe", "pins", "flags", "ticklo", "tickhi", "pads"):
        sources.append(f"x = {fn}(~{port}())\nsend_a(fold(x, 0x31))")
sources += [
    "while True:\n    x = recv_b()\n    if x:\n        break\n    else:\n        continue\nhalt()",
    "wait(4, 0)\ndelay(4097)\ndrive(0b0101, 0o17)",
    "x = recv_a() | 1 & 3 ^ 5 + 7 << 2\nsend_b(x == (x & 1))",
    "x = 1\nwhile x:\n    while True:\n        if x:\n            break\n    x -= 1",
    "halt()\n"*64,
]
invalid = ["x = 256", "x = 0x100", "if 3:\n", "x = missing", "x = 01", "exec(1)",
           "delay(2)", "x = 5 < 6 < 7", "x = probe(1)", "while 2:\n    pass",
           "halt()\n"*65, "x = 1 << 8", "break", "x = a.b()", "drive(1, 16)",
           "x = ~", "x = 2\n  y = 3", "a=b=c=1", "send_a()", "wait(5,1)",
           "\n".join(f"v{i}=0" for i in range(8))+"\nsend_b(1)"]
for src in invalid:
    try:
        compile_source(src)
    except (SyntaxError, ValueError):
        continue
    raise AssertionError(src)
expected = [compile_source(src) for src in sources]
subprocess.run(["node", "-e", """
const compile=require('./lab/structured.js'), assert=require('assert');
const {assemble}=require('./lab/router.js');
const {sources,expected,invalid}=JSON.parse(require('fs').readFileSync(0,'utf8'));
sources.forEach((s,i)=>{
  const result=compile(s);
  assert.strictEqual(result.source,expected[i],s);
  assert.strictEqual(result.origin.length,assemble(result.source).rows.length);
  assert(result.origin.every(x=>x>=1 && x<=s.split('\\n').length));
});
for(const s of invalid)assert.throws(()=>compile(s),s);
"""], input=json.dumps(dict(sources=sources,expected=expected,invalid=invalid)),
               text=True, check=True)
print(f"Matched {len(sources)} programs and rejected {len(invalid)} invalid inputs")
