  initial $sdf_annotate("paths.sdf", user_project);

  // MISO is driven by a registered shifter. Reject a zero-delay replay.
  realtime launch;
  realtime earliest = 25.0;
  realtime latest = 0.0;
  integer transitions = 0;
  always @(posedge clk) launch = $realtime;
  always @(uo_out[0]) begin
    if (rst_n === 1'b1 && ena === 1'b1 && $realtime > 500.0) begin
      if ($realtime - launch < earliest) earliest = $realtime - launch;
      if ($realtime - launch > latest) latest = $realtime - launch;
      transitions = transitions + 1;
    end
  end
  final begin
    if (transitions >= 100 && earliest > 0.1 && latest < 12.5)
      $display("Measured MISO %0d transitions at %0.3f..%0.3f ns",transitions,earliest,latest);
  end

