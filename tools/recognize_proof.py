"""Check a compiled recognizer against direct suffix comparisons on input history."""
from pathlib import Path
import subprocess
from relay import assemble


def suffix(signal, pattern):
    # One validity bit per character distinguishes reset from a genuine NUL.
    if not pattern:
        return "1'b1"
    width = 9*len(pattern)
    value = sum((256+b)<<(9*i) for i,b in enumerate(reversed(pattern)))
    return f"({signal}[{width-1}:0]=={width}'h{value:x})"


def monitor(machine):
    width = 9*max(len(p) for p,v in machine.rules)
    states = " ".join(f"{suffix('h',p)} ? {i} :" for i,p in
                      reversed(list(enumerate(machine.states))[1:]))+" 0"
    response = " ".join(f"{suffix('h',p)} ? 9'd{256+v} :" for p,v in machine.rules)+" 0"
    rows = []
    for pc,(kind,*args) in enumerate(machine.cuts):
        if kind == "receive":
            terms = [f"state_of(history)=={args[0]}", "!owed"]
            budget = 0
        elif kind == "dispatch":
            state, offset, skipped, left, phase = args
            terms = [f"state_of(history>>9)=={state}", "owed==expected[8]",
                     f"regs[0]==(history[7:0]^8'd{offset})", "history[8]"]
            terms += [f"history[7:0]!={v}" for v in skipped]
            budget = 8+4*left-2*phase
        else:
            state, value, phase = args
            terms = [f"state_of(history)=={state}",f"expected==9'd{256+value}",
                     "!owed" if phase==2 else "owed"]
            if phase==1:
                terms.append("regs[1]==expected[7:0]")
            budget = 6-2*phase
        rows.append(f"6'd{pc}: begin cut = {' && '.join(terms)}; budget = {budget}; end")
    cases = "\n".join(rows)
    return f"""
function [5:0] state_of;
    input [{width-1}:0] h;
    begin state_of = {states}; end
endfunction
function [8:0] event_of;
    input [{width-1}:0] h;
    begin event_of = {response}; end
endfunction

reg [{width-1}:0] history;
wire [{width-1}:0] appended = (history << 9) | {{1'b1,response[7:0]}};
wire [8:0] detected = event_of(appended);
wire [8:0] expected = event_of(history);
wire rx = transfer && !send_byte && !response[15];
wire tx = transfer && send_byte && !response[15];
reg owed;
always @(posedge clk) begin
    if (reset) begin
        history <= 0;
        owed <= 0;
    end else if (rx) begin
        history <= appended;
        owed <= detected[8];
    end else if (tx) owed <= 0;
end

reg cut;
reg [7:0] budget;
always @* begin
    cut = 0;
    budget = 0;
    case(pc)
        {cases}
        default: cut = 0;
    endcase
end
wire invariant = cut && !halted && delay==0 && (!execute || ir==rom(pc));
wire [7:0] rank = budget - (budget!=0 && execute);
reg check_step, progress;
reg [7:0] previous;
always @(posedge clk) begin
    check_step <= reset || invariant;
    progress <= invariant && !reset && rank!=0 &&
                !(execute && send_byte && !tx);
    previous <= rank;
end
always @* begin
    assume(word==rom(pc));
    assert(!check_step || invariant);
    assert(!progress || rank < previous);
    if (invariant) begin
        assert(!transfer || (lane==send_byte && !reset && !host));
        assert(!rx || !owed);
        assert(!tx || (owed && payload==expected[7:0]));
        assert(!owed || rank!=0);
        if (!reset && execute && !host && rank==0)
            assert(transfer && !send_byte);
        if (!reset && execute && send_byte && rank!=0)
            assert(owed && payload==expected[7:0] && transfer==!host);
    end
end
"""


def prove(machine, mutation=None, folder=Path("build"), timeout=60):
    program = machine.source
    name = "recognize"
    if mutation:
        name, before, after = mutation
        assert before in program
        program = program.replace(before,after,1)
    words = assemble(program)
    rom = "function [15:0] rom; input [5:0] addr; begin case(addr)\n"
    rom += "".join(f"6'd{i}: rom=16'h{w:04x};\n" for i,w in enumerate(words))
    rom += "default: rom=0; endcase end endfunction\n"
    path = folder/(name+".sv")
    path.parent.mkdir(exist_ok=True)
    source = (Path(__file__).resolve().parents[1]/"src/relay.v").read_text()
    path.write_text(source.replace("endmodule",rom+monitor(machine)+"\nendmodule",1))
    log = path.with_suffix(".log")
    script = (f"read_verilog -formal -sv {path.name}; prep -top rivet_relay -flatten; "
              "memory_map; opt; chformal -lower; sat -seq 2 -set-assumes "
              "-prove-asserts -prove-skip 1 -verify -show-ports")
    run = subprocess.run(["yosys","-ql",log.name,"-p",script],cwd=folder,timeout=timeout,capture_output=True)
    expected = "model found: FAIL!" if mutation else "no model found: SUCCESS!"
    if bool(run.returncode)!=bool(mutation) or expected not in log.read_text():
        raise RuntimeError(f"unexpected {name} result, see {log}\n{run.stderr.decode()[-500:]}")
    return len(words)
