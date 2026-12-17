## analysis.impact — risk: **GREEN**

- Changed objects: FB_Conveyor
- Impacted objects: MAIN
- Affected tasks: PlcTask
- Deploy recommendation: `online_change_candidate`

### Reasons
- FB_Conveyor: implementation-only change, interface unchanged

### Required tests
- engineering.build_verify with expected symbols/types
- TcUnit suites for: FB_Conveyor, MAIN

### Rollback
- Keep the previous boot project and a persistent-data snapshot before deploying.
- If verification fails, restore the previous boot project (human-approved) and restart.
- Re-run the required tests above after any rollback.

