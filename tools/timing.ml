(* Independent checker for binary schedules. Follow the actual branch
   path of each byte. Refuse data-dependent waits and unhandled opcodes. *)
let instruction bytes pc =
  let at i = Char.code bytes.[1 + 2 * pc + i] in
  (at 0 lsl 8) lor at 1

let check bytes input =
  let word = instruction bytes in
  if word 0 lsr 12 <> 0 then failwith "missing gate";
  let rec step pc x count cycles =
    if pc <= 0 || pc > 31 || cycles > 65535 then failwith "unbounded frame";
    let w = word pc in
    let next = pc + 1 and target = w land 31 in
    let cost mask = 1 + (w land mask) in
    let advance dt = step next x count (cycles + dt) in
    match w lsr 12 with
    | 1 -> advance (1 + ((w lsr 8) land 15))
    | 2 -> advance (cost 4095)
    | 5 ->
      let after = if w land 512 = 0 then (2 * x) land 255 else x lsr 1 in
      step next after count (cycles + cost 511)
    | 6 -> advance (cost 511)
    | 7 -> step next x (w land 255) (cycles + 1)
    | 8 when count > 0 ->
      step (if count = 1 then next else target) x (count - 1) (cycles + 1)
    | 10 -> step target x count (cycles + 1)
    | 11 | 15 -> cycles + 1
    | 12 when w land 256 <> 0 -> advance (cost 255)
    | 9 when w land 256 <> 0 -> advance 1
    | 12 when w land 3584 = 2560 -> step next ((2 * x) land 255) count (cycles + 1)
    | 12 when w land 3584 <> 0 && w land 3584 <> 2048 -> advance 1
    | 12 when w land 3584 = 0 -> step next (w land 255) count (cycles + 1)
    | 13 when w land 256 = 0 ->
      let index = (w lsr 5) land 7 in
      let take = (x lsr index) land 1 = (w lsr 9) land 1 in
      step (if take then target else next) x count (cycles + 1)
    | _ -> failwith (Printf.sprintf "cannot certify PC %d" pc)
  in
  step 1 (if word 0 land 256 = 0 then 0 else input) 0 0

let () =
  for i = 1 to Array.length Sys.argv - 1 do
    let file, budget = String.split_on_char '=' Sys.argv.(i) |> function
      | [name; n] -> name, int_of_string n
      | _ -> failwith "expected image.bin=cycles" in
    let channel = open_in_bin file in
    if in_channel_length channel <> 65 then failwith "invalid image length";
    let image = really_input_string channel 65 in
    close_in channel;
    for x = 0 to 255 do
      let actual = check image x in
      if actual <> budget || actual > 65535 then
        failwith (Printf.sprintf "%s byte %d: expected %d, got %d" file x budget actual)
    done;
    Printf.printf "%s: all 256 payloads take %d clocks after admission\n" file budget
  done
