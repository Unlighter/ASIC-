"""Build the Reach source set without changing the signed-off chip inputs.

The overrides use exact, unique anchors. Source drift must fail this build
rather than silently disabling a connection or changing a timing constant.
"""
from pathlib import Path
import shutil
import sys

fpga = "--ecp5" in sys.argv
out = Path("build/reach-fpga" if fpga else "build/reach")
out.mkdir(parents=True, exist_ok=True)
for name in ("lane", "witness", "relay", "ethernet"):
    shutil.copyfile(f"src/{name}.v",out/f"{name}.v")
for name in ("core", "rmii"):
    shutil.copyfile(f"reach/{name}.v",out/f"{name}.v")


def change(before, after, count=1):
    global text
    if text.count(before) != count:
        raise ValueError("unexpected source around "+before)
    text = text.replace(before,after)


text = Path("src/usb.v").read_text()
change("input wire clk, reset", "input wire clk, reset, full",3)
change("receiver(clk,clear", "receiver(clk,clear,full")
change("transmitter(clk,clear", "transmitter(clk,clear,full")
change("phase <= 7;", "phase <= full ? 1 : 7;",2)
change("phase <= 15;", "phase <= full ? 3 : 15;")
change("timer <= 23;", "timer <= full ? 5 : 23;")
change("timer <= 15;", "timer <= full ? 3 : 15;")
change("timer <= 31;", "timer <= full ? 7 : 31;")
(out/"usb.v").write_text(text)

text = Path("src/project.v").read_text()
change("wire transfer, dest, send_byte;", """wire transfer, dest, send_byte;
    wire old_req, old_dest, old_send, new_req, new_dest, new_send;
    wire [7:0] old_byte, new_byte, publication;
    wire [2:0] options;
    wire [3:0] wide_pads;
    wire wide, pending, approve;
    wire wide_req = packet[31:28] == 4'h4;
    wire [15:0] wide_reply;
    assign transfer = wide ? new_req : old_req;
    assign dest = wide ? new_dest : old_dest;
    assign send_byte = wide ? new_send : old_send;
    assign payload = wide ? new_byte : old_byte;""")
change("value == 3 && available", "value == 3 && !wide && available")
change("wire [3:0] usb_pads, eth_pads;", """wire [3:0] usb_pads, eth_pads, low_pads, mac_pads, rmii_pads;
    wire rmii = eth && options[1];
    wire [5:0] mac_address, rmii_address;
    wire [15:0] mac_status, rmii_status, mac_field, rmii_field;""")
change("rivet_usb device_port(clk,reset || !usb,probe[1:0],sync[7:0],",
       """rivet_usb device_port(clk,reset || !usb,options[0],
                          options[0] ? {probe[0],probe[1]} : probe[1:0],
                          options[2] ? publication : sync[7:0],""")
change("vid,product,usb_pads,usb_status);", """vid,product,low_pads,usb_status);
    assign usb_pads = options[0] ? {low_pads[3:2],low_pads[0],low_pads[1]} : low_pads;""")
change("mac(clk,reset || !eth,", "mac(clk,reset || !eth || rmii,")
change("if (eth && !eth_status", "if (eth && !rmii && !eth_status")
change("witness_reply,address,eth_pads,eth_status,field);",
       """witness_reply,mac_address,mac_pads,mac_status,mac_field);
    rivet_rmii fast(clk,reset || !rmii,probe[2],probe[3],probe[1:0],
                    kind,filter,mask,position,size,witness_reply,approve,
                    publication,rmii_address,rmii_pads,rmii_status,rmii_field,pending);
    assign address = rmii ? rmii_address : mac_address;
    assign eth_pads = rmii ? rmii_pads : mac_pads;
    assign eth_status = rmii ? rmii_status : mac_status;
    assign field = rmii ? rmii_field : mac_field;
    rivet_reach engine (
        .clk(clk), .reset(reset), .host(accept), .command(accept && wide_req),
        .legacy(relay || (mode != 0 && cmd == 7)), .cmd(cmd), .data(value), .reply(wide_reply),
        .probe(probe), .pins(sync[7:0]), .flags({failed,ready,busy}),
        .response(new_dest ? b_reply : a_reply), .field(field),
        .pending(rmii && pending), .configured(usb && usb_pads[3]),
        .transfer(new_req), .lane(new_dest), .send_byte(new_send), .payload(new_byte),
        .approve(approve), .publication(publication), .pads(wide_pads),
        .options(options), .active(wide)
    );""")
change(".transfer(transfer), .lane(dest)",".transfer(old_req), .lane(old_dest)")
change(".send_byte(send_byte), .payload(payload)",".send_byte(old_send), .payload(old_byte)")
change("16'he0ff : link_req", "16'he0ff : wide_req ? wide_reply : link_req")
change("owns ? wave : {ready,busy}", "owns ? wave : wide ? wide_pads : {ready,busy}")
(out/"project.v").write_text(text)

# On ECP5 the DP16KD clock-to-output delay plus queue arbitration was on
# the critical path. Latch the full instruction before issuing any I/O.
# This target takes an additional clock per instruction, even on a jump.
if fpga:
    text = Path("reach/core.v").read_text()
    change("wire [31:0] ins = words[pc[9:8]];", """reg [31:0] ins;
    reg fetched;
    always @(posedge clk) begin
        if (reset || !active || halted || fault || execute || delay != 0)
            fetched <= 0;
        else fetched <= 1;
        if (fetched && !execute) ins <= words[pc[9:8]];
    end""")
    change("else if (!execute) execute <= 1;", "else if (!execute) execute <= fetched;")
    (out/"core.v").write_text(text)
