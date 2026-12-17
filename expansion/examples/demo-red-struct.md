## analysis.impact — risk: **RED**

- Changed objects: ST_MotorConfig
- Impacted objects: FB_Conveyor, MAIN
- Affected tasks: PlcTask
- Deploy recommendation: `download_human_only`

### Reasons
- ST_MotorConfig: DUT/struct layout change affects memory layout and all consumers

### Required tests
- engineering.build_verify with expected symbols/types
- TcUnit suites for: FB_Conveyor, MAIN, ST_MotorConfig
- Consumer contract check: HMI/.NET/ADS clients of changed struct

### Rollback
- Keep the previous boot project and a persistent-data snapshot before deploying.
- If verification fails, restore the previous boot project (human-approved) and restart.
- Re-run the required tests above after any rollback.

