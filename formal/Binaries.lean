
open Rivet

-- Check both control flow and event position against an independent encoding.
theorem pulse_program :
    pulse_lock_od = 0 ∧ pulse_lock.take 8 =
      [0x20, 0x9007, packWindow 1 5 9, packWindow 0 8 12,
       packWindow 1 11 15, 0xc70f, 0xc500, 0xf000] := by decide

theorem pulse_contract (a b c : Nat) :
    responds (((pulse_lock.drop 2).take 3).map readWindow) [a,b,c] = true ↔
      ((6 ≤ a ∧ a ≤ 10) ∧ (9 ≤ b ∧ b ≤ 13) ∧ (12 ≤ c ∧ c ≤ 16)) := by
  rw [sequence_exact]
  change ((6 ≤ a ∧ a ≤ 10) ∧ (9 ≤ b ∧ b ≤ 13) ∧ (12 ≤ c ∧ c ≤ 16) ∧ True) ↔ _
  simp

theorem tx_program :
    uart_tx_od = 0 ∧ uart_tx.take 7 =
    [0x111, 0x7008, 0xc1d8, 0x52d7, 0x8003, 0xc3d8, 0xf000] := by decide

theorem rx_program :
    uart_rx_od = 0 ∧ uart_rx.take 11 =
    [0x200, 0x920a, 0x206a, 0x920a, 0x7008, 0x20d6,
     0x62d7, 0x8006, 0x4200, 0xb000, 0xf000] := by decide

def ticks (w : Nat) : Nat :=
  match w / 4096 with
  | 2 => w % 4096 + 1
  | 5 | 6 => w % 512 + 1
  | 12 => w % 256 + 1
  | _ => 1

theorem equal_cells :
    ticks uart_tx[2]! = 217 ∧ ticks uart_tx[3]! + ticks uart_tx[4]! = 217 ∧
    ticks uart_tx[5]! = 217 ∧ ticks uart_rx[6]! + ticks uart_rx[7]! = 217 := by decide

#print axioms pulse_contract
#print axioms Rivet.eight_bits
#print axioms equal_cells

theorem forty_mhz_cells :
    uart40_tx.take 9 = [0x111, 0x7008, 0xc1ff, 0x205a, 0x5359, 0x8004,
      0xc3ff, 0x205a, 0xf000] ∧
    uart40_rx.take 11 = [0x200, 0x920a, 0x20ab, 0x920a, 0x7008, 0x2158,
      0x6359, 0x8006, 0x4200, 0xb000, 0xf000] ∧
    ticks uart40_tx[2]! + ticks uart40_tx[3]! = 347 ∧
    ticks uart40_tx[4]! + ticks uart40_tx[5]! = 347 ∧
    ticks uart40_tx[6]! + ticks uart40_tx[7]! = 347 ∧
    ticks uart40_rx[6]! + ticks uart40_rx[7]! = 347 := by decide

theorem bus_fixture :
    i2c_target_od = 3 ∧ i2c_write_od = 3 ∧
    i2c_write[15]! = 0xc036 ∧ i2c_write[31]! = 0xb000 ∧
    (i2c_target.drop 26).take 5 = [0x37ff,0x4000,0x33ff,0x4600,0xb000] := by decide

#print axioms forty_mhz_cells
#print axioms bus_fixture
