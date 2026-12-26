// Inserted inside tb for the optional mutation campaign. Snapshot inputs
// before NBA and observe outputs after the selected block has settled.
integer usb_fd, mac_fd;
reg closing = 0;
reg [42:0] usb_sample;
reg [86:0] mac_sample;
initial begin
    usb_fd = $fopen("../build/usb.mem","w");
    mac_fd = $fopen("../build/mac.mem","w");
end
always @(posedge clk) begin
    if (rst_n && user_project.usb) begin
        usb_sample = {user_project.device_port.reset,user_project.probe[1:0],
                      user_project.sync[7:0],user_project.vid,user_project.product};
        #1;
        $fdisplay(usb_fd,"%b",{usb_sample,user_project.usb_pads,user_project.usb_status});
    end else if (rst_n && (user_project.eth || closing)) begin
        closing = user_project.eth;
        mac_sample = {user_project.mac.reset,user_project.probe[0],user_project.probe[1],
                      user_project.mac.send,user_project.kind,user_project.filter,user_project.mask,
                      user_project.position,user_project.size,user_project.witness_reply};
        #1;
        $fdisplay(mac_fd,"%b",{mac_sample,user_project.address,user_project.eth_pads,
                               user_project.eth_status,user_project.field});
    end
end
