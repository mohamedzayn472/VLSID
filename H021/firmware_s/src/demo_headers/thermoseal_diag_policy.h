#ifndef THERMOSEAL_DIAG_POLICY_H
#define THERMOSEAL_DIAG_POLICY_H

/*
 * Build-profile switch:
 *   1 = validation image (executes startup self-tests and gates runtime paths on PASS)
 *   0 = deployment-oriented image (self-tests excluded; status reported honestly as NOT_RUN)
 */
#ifndef THERMOSEAL_VALIDATION_DIAGNOSTICS
#define THERMOSEAL_VALIDATION_DIAGNOSTICS (1)
#endif

/* Tri-state self-test telemetry status (never fabricate PASS when diagnostics did not run). */
#define THERMOSEAL_DIAG_NOT_RUN (0U)
#define THERMOSEAL_DIAG_PASS    (1U)
#define THERMOSEAL_DIAG_FAIL    (2U)

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
#define THERMOSEAL_DIAG_GATE_OK(flag) (THERMOSEAL_DIAG_PASS == (flag))
#else
/* In deployment mode, skipped startup self-tests remain NOT_RUN; runtime checks still run. */
#define THERMOSEAL_DIAG_GATE_OK(flag) (1)
#endif

#endif /* THERMOSEAL_DIAG_POLICY_H */
