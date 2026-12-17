# Example Projects

Purpose: realistic personal TwinCAT projects that give the expansion and the
MCP server something true to chew on — builds, ADS reads, Scope traces,
checkout plans, impact analysis — without any employer code.

## Already in the repo (synthetic)

`expansion/examples/sample-machine/` — hand-written TwinCAT XML, not an XAE
project: `MAIN`, `FB_Conveyor`, `FB_SafetyGate`, `ST_MotorConfig`, `GVL_IO`,
`GVL_Retain`, `PlcTask`, EtherCAT tree (EK1100, EL1008, disabled EL2008, a
duplicate link), NC axes (`Axis_Conveyor`, `Axis_Lift`), licenses TF5000/TE2000.
Deliberate faults are baked in so `io.health` and diagnostics have findings.
`expansion/examples/sample-runtime/` holds matching snapshot/Scope/log exports,
and `demo-*.md/json` files show expected outputs.

## Build these in XAE (in order)

1. **ConveyorCell** — the sample machine as a real project: conveyor FB with
   start/stop/sensor I/O, safety gate FB, motor config struct, retain counters.
   Success: `project.index` matches XAE, `analysis.impact` on the struct is RED,
   on an implementation-only edit is GREEN, `runtime_collect` sees RUN.
2. **AxisBench** — one NC axis (simulated drive is fine), homing, velocity
   moves, following-error alarm. Success: `motion.axes` + `axis_health` agree
   with XAE; Scope CSV of velocity feeds `diagnostics.scope_analyze`.
3. **CheckoutRig** — digital in/out points wired (or simulated) for
   `commissioning.io_checkout`: generate the plan, execute it, record results,
   evaluate the punch list. Include one deliberate failure (E-stop input false).
4. **FirstOutLab** — alarm cascade: gate opens → conveyor stops → axis faults.
   Success: `diagnostics.first_out` names the gate, not the loudest alarm.
5. **GoldenCycle** — repeatable machine cycle with timing capture for
   `diagnostics.cycle_compare` drift detection; then slow one step 20% and
   watch it flag.

## Rules for example projects

- Personal/synthetic only. No employer code, customer names, real addresses,
  or credentials — sanitize before committing.
- Commit the XAE project plus a short README per project: what it proves, how
  to run it, expected expansion output.
- Keep trial-license needs in the README (which TF/TE functions, so the weekly
  trial renewal covers them).
- Large binaries and `_Boot` folders stay out of git; source and config only.
