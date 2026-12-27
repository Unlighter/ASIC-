"""Compare all eleven trace channels at every clock with a fresh RTL run."""
import subprocess
import json
from wirelab import replay, ethernet, DEFAULT

body = bytes.fromhex(DEFAULT)
cases = [{},{"flip":511},{"flip":128},{"mask":0,"filter":12},
         {"body_hex":(body[:12]+b"\x08\x00"+body[14:]).hex()},
         {"filter":42},{"damage":106},{"cut":4},{"position":58,"filter":0},
         {"position":2030},{"cut":64},{"damage":0},{"damage":1500}]
total = 0
for options in cases:
    args,expected = replay(**options)
    node = "const run=require('./build/ether.cjs');console.log(JSON.stringify(run("+json.dumps(args)+")))"
    result = json.loads(subprocess.check_output(["node","-e",node]))
    assert len(expected)==len(result)
    for i,(a,b) in enumerate(zip(expected,result)):
        assert a==b,(options,i,a,b)
    total += len(result)
    print(options.get("damage","-"),expected[2304-args["cut"]][5])
for options,reason in zip([{},{"flip":511},{"damage":1500},{"cut":4},{"filter":0}],
                          ["match","bad FCS","line error","length","filter miss"]):
    response = ethernet(**options)
    assert response["verdict"]==reason,response
    assert bool(response["response_hex"])==(reason=="match")
print(len(cases),"experiments,",total,"clocks identical")
