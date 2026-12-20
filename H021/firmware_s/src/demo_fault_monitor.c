
/*
 * secure_fault_monitor.c
 *
 * Created on: 01-Dec-2026
 * Author: moham
 */

#include "hal_data.h"
#include "secure_fault_log.h"
#include "fault_log_startup.h"
#include "secure_recovery.h"
#include "thermoseal_diag_policy.h"
#include "demo_fault_policy.h"
#include <string.h>

#if BSP_TZ_SECURE_BUILD

void HardFault_Handler(void);
void SecureFault_Handler(void);

#define FAULT_RECORD_MAGIC      (0x54484D46U)
#define FAULT_SECURITY          (1U)
#define FAULT_OTHER             (2U)

typedef struct
{
    uint32_t magic;
    uint32_t exception;
    uint32_t classification;
    uint32_t sfsr;
    uint32_t sfar;
    uint32_t hfsr;
    uint32_t cfsr;
    uint32_t icsr;
    uint32_t safe_state;
} thermoseal_fault_record_t;

/* Diagnostic record stored in Secure SRAM. */
volatile thermoseal_fault_record_t g_fault_record = {0};

/* =========================================================
 * F08.10E.5B - Controlled retained Secure fault capture.
 *
 * Separate NOLOAD SRAM record.
 * CRC32 integrity check.
 * Commit marker published last.
 *
 * No automatic reset.
 * No Data Flash operations.
 * Debugger authorization required.
 * ========================================================= */

#define THERMOSEAL_RETAINED_MAGIC   (0x54524631U)
#define THERMOSEAL_RETAINED_VERSION (1U)
#define THERMOSEAL_RETAINED_SIZE    (64U)
#define THERMOSEAL_RETAINED_COMMIT  (0x52434D54U)

typedef struct
{
    uint32_t magic;
    uint32_t version;
    uint32_t record_size;

    thermoseal_fault_record_t fault;

    uint32_t capture_boot_status;
    uint32_t reserved;
    uint32_t crc32;

} thermoseal_retained_body_t;

typedef struct
{
    thermoseal_retained_body_t body;
    uint32_t commit;

} thermoseal_retained_record_t;

_Static_assert(
    sizeof(thermoseal_fault_record_t) == 36U,
    "Invalid fault payload size");

_Static_assert(
    sizeof(thermoseal_retained_body_t) == 60U,
    "Invalid retained body size");

_Static_assert(
    offsetof(thermoseal_retained_body_t, crc32) == 56U,
    "Invalid retained CRC offset");

_Static_assert(
    offsetof(thermoseal_retained_record_t, commit) == 60U,
    "Invalid retained commit offset");

_Static_assert(
    sizeof(thermoseal_retained_record_t) == 64U,
    "Invalid retained record size");

/* Deliberately not initialized by C runtime startup. */
volatile thermoseal_retained_record_t g_retained_fault_record
    __attribute__((section(".thermoseal_retained"),
                   used, aligned(8)));

/* Ordinary zero-initialized debug diagnostics. */
volatile uint32_t g_retained_capture_stage = 0U;

/* Existing Secure startup diagnostics. */
extern volatile uint32_t g_reset_early_status;
extern volatile uint32_t g_reset_late_status;
extern volatile uint32_t g_reset_snapshot_ready;
extern volatile uint32_t g_reset_snapshot_match;
extern volatile uint32_t g_rstsar_pass;
extern volatile uint32_t g_boot_selftest_pass;
extern volatile uint32_t g_boot_classification_ready;

__attribute__((noinline))
static void thermoseal_retained_capture(void)
{
    uint64_t event_id;
    if (!thermoseal_recovery_take_capture(&event_id))
    {
        return;
    }

    g_retained_capture_stage = 1U;

    __DSB();

    /* Require a completed and consistent Secure startup. */
    if ((!THERMOSEAL_DIAG_GATE_OK(g_boot_selftest_pass)) ||
        (1U != g_boot_classification_ready) ||
        (1U != g_reset_snapshot_ready) ||
        (1U != g_reset_snapshot_match) ||
        (1U != g_rstsar_pass) ||
        (g_reset_early_status != g_reset_late_status) ||
        (FAULT_RECORD_MAGIC != g_fault_record.magic) ||
        (1U != g_fault_record.safe_state))
    {
        g_retained_capture_stage = 9U;
        return;
    }

    /* Invalidate any previous commit before replacement. */
    g_retained_fault_record.commit = 0U;

    __DSB();

    thermoseal_retained_body_t body =
    {
        .magic = THERMOSEAL_RETAINED_MAGIC,
        .version = THERMOSEAL_RETAINED_VERSION,
        .record_size = THERMOSEAL_RETAINED_SIZE,

        .fault = g_fault_record,

        .capture_boot_status = g_reset_early_status,
        .reserved = 0U,
        .crc32 = 0U
    };

    /* Reuse the existing software-only CRC implementation. */
    body.crc32 = thermoseal_log_crc32(
        &body,
        offsetof(thermoseal_retained_body_t, crc32));

    /* Publish complete body before the commit marker. */
    g_retained_fault_record.body = body;

    __DSB();

    g_retained_fault_record.commit =
        THERMOSEAL_RETAINED_COMMIT;

    __DSB();

    /*
     * Associate the committed retained body with metadata.
     *
     * Association uses the retained body's validated CRC32.
     * CRC32 provides corruption detection, not authentication.
     */
    if (1U != thermoseal_recovery_metadata_bind_record(event_id, body.crc32))
    {
        g_retained_fault_record.commit = 0U;
        __DSB();
        g_retained_capture_stage = 11U;
        return;
    }
    g_retained_capture_stage = 2U;
}


/* =========================================================
 * F08.10E.6 - Retained record structural validation.
 *
 * No automatic retained-memory reads during startup.
 * No retained record modifications by the validator.
 * No Flash programming or reset requests.
 * Structural validity is not recovery authorization.
 * ========================================================= */

typedef enum
{
    RETAINED_VALID            = 1U,
    RETAINED_REJECT_NULL      = 2U,
    RETAINED_REJECT_COMMIT    = 3U,
    RETAINED_REJECT_HEADER    = 4U,
    RETAINED_REJECT_FAULT     = 5U,
    RETAINED_REJECT_EXCEPTION = 6U,
    RETAINED_REJECT_CLASS     = 7U,
    RETAINED_REJECT_STATE     = 8U,
    RETAINED_REJECT_RESERVED  = 9U,
    RETAINED_REJECT_CRC       = 10U,
    RETAINED_REJECT_ICSR      = 11U,
    RETAINED_PROBE_BLOCKED    = 12U

} thermoseal_retained_result_t;

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
#define RETAINED_SELFTEST_COUNT    (18U)
#define RETAINED_SELFTEST_EXPECTED (0x0003FFFFU)
#define RETAINED_REFERENCE_CRC     (0x3C9D1AC4U)
#define RETAINED_PROBE_ARM_KEY     (0xA55A106AU)

volatile uint32_t g_retained_selftest_mask = 0U;
volatile uint32_t g_retained_selftest_pass = 0U;
volatile uint32_t g_retained_selftest_reference_crc = 0U;

volatile uint32_t g_retained_probe_arm = 0U;
volatile uint32_t g_retained_probe_result = 0U;

/*
 * F08.10E.7C.3C.4A - Controlled recovery probe diagnostics.
 * These values never authorize recovery.
 */
volatile uint32_t g_recovery_probe_evaluated = 0U;
volatile uint32_t g_recovery_probe_decision = 0U;

void thermoseal_retained_selftest(void);
#else
/* Self-test omitted in deployment build; report honest NOT_RUN status. */
volatile uint32_t g_retained_selftest_pass = THERMOSEAL_DIAG_NOT_RUN;
#endif

/* Validate an initialized, ordinary Secure RAM snapshot. */
__attribute__((noinline, noclone))
static uint32_t thermoseal_retained_validate(
    const thermoseal_retained_record_t *record)
{
    if (NULL == record)
    {
        return RETAINED_REJECT_NULL;
    }

    if (THERMOSEAL_RETAINED_COMMIT != record->commit)
    {
        return RETAINED_REJECT_COMMIT;
    }

    const thermoseal_retained_body_t *body = &record->body;
    const thermoseal_fault_record_t *fault = &body->fault;

    if ((THERMOSEAL_RETAINED_MAGIC != body->magic) ||
        (THERMOSEAL_RETAINED_VERSION != body->version) ||
        (THERMOSEAL_RETAINED_SIZE != body->record_size))
    {
        return RETAINED_REJECT_HEADER;
    }

    if (FAULT_RECORD_MAGIC != fault->magic)
    {
        return RETAINED_REJECT_FAULT;
    }

    /* Exception numbers supported by the capture handlers:
     * 3 = HardFault, 7 = SecureFault.
     */
    if ((3U != fault->exception) &&
        (7U != fault->exception))
    {
        return RETAINED_REJECT_EXCEPTION;
    }

    /* Match the original capture classification policy. */
    uint32_t expected_class =
        demo_secure_fault_status(fault->sfsr)
        ? FAULT_SECURITY : FAULT_OTHER;

    if (expected_class != fault->classification)
    {
        return RETAINED_REJECT_CLASS;
    }

    /* ICSR.VECTACTIVE must match the captured exception. */
    if ((fault->icsr & 0x1FFU) != fault->exception)
    {
        return RETAINED_REJECT_ICSR;
    }

    if (1U != fault->safe_state)
    {
        return RETAINED_REJECT_STATE;
    }

    if (0U != body->reserved)
    {
        return RETAINED_REJECT_RESERVED;
    }

    uint32_t calculated_crc = thermoseal_log_crc32(
        body,
        offsetof(thermoseal_retained_body_t, crc32));

    if (calculated_crc != body->crc32)
    {
        return RETAINED_REJECT_CRC;
    }

    return RETAINED_VALID;
}

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
/*
 * Controlled hardware diagnostic.
 * The debugger must initialize all 64 retained bytes
 * before arming this read-only probe.
 *
 * No automatic reads of uninitialized retained SRAM.
 */
__attribute__((noinline, noclone))
static void thermoseal_retained_probe(void)
{
    if (RETAINED_PROBE_ARM_KEY != g_retained_probe_arm)
    {
        return;
    }

    g_retained_probe_arm = 0U;

    g_recovery_probe_evaluated = 0U;
    g_recovery_probe_decision = 0U;

    __DSB();

    if ((1U != g_retained_selftest_pass) ||
        (1U != g_boot_selftest_pass) ||
        (1U != g_boot_classification_ready) ||
        (1U != g_reset_snapshot_ready) ||
        (1U != g_reset_snapshot_match) ||
        (1U != g_rstsar_pass) ||
        (g_reset_early_status != g_reset_late_status))
    {
        g_retained_probe_result = RETAINED_PROBE_BLOCKED;
        return;
    }

    /* Do not read the body of an uncommitted record. */
    if (THERMOSEAL_RETAINED_COMMIT !=
        g_retained_fault_record.commit)
    {
        g_retained_probe_result = RETAINED_REJECT_COMMIT;
        return;
    }

    __DMB();

    thermoseal_retained_record_t snapshot =
        g_retained_fault_record;

    g_retained_probe_result =
        thermoseal_retained_validate(&snapshot);

    /*
     * Evaluate the existing initialized local snapshot.
     *
     * Read the warm metadata and selected journal reservation.
     * The original debugger probe requirements still apply.
     * Structural validity does not establish authorization.
     */
    thermoseal_recovery_context_t recovery_context;

    thermoseal_recovery_record_context(
        &recovery_context,
        &snapshot,
        sizeof(snapshot));

    g_recovery_probe_decision =
        (uint32_t) thermoseal_recovery_precheck(
            &recovery_context);

    __DMB();

    g_recovery_probe_evaluated = 1U;
}

/*
 * Reference fixture reconstructed from the genuine
 * hardware capture verified in F08.10E.5C.
 *
 * Self-tests operate only on initialized local RAM.
 */
void thermoseal_retained_selftest(void)
{
    static const thermoseal_retained_record_t fixture =
    {
        .body =
        {
            .magic = THERMOSEAL_RETAINED_MAGIC,
            .version = THERMOSEAL_RETAINED_VERSION,
            .record_size = THERMOSEAL_RETAINED_SIZE,

            .fault =
            {
                .magic = FAULT_RECORD_MAGIC,
                .exception = 3U,
                .classification = FAULT_SECURITY,
                .sfsr = 0x48U,
                .sfar = 0x200004B8U,
                .hfsr = 0x40000000U,
                .cfsr = 0U,
                .icsr = 0x803U,
                .safe_state = 1U
            },

            .capture_boot_status = 0x401U,
            .reserved = 0U,
            .crc32 = RETAINED_REFERENCE_CRC
        },

        .commit = THERMOSEAL_RETAINED_COMMIT
    };

    uint32_t mask = 0U;

    g_retained_selftest_reference_crc =
        thermoseal_log_crc32(
            &fixture.body,
            offsetof(thermoseal_retained_body_t, crc32));

    for (uint32_t i = 0U;
         i < RETAINED_SELFTEST_COUNT;
         i++)
    {
        thermoseal_retained_record_t record = fixture;

        const thermoseal_retained_record_t *candidate =
            &record;

        uint32_t expected = RETAINED_VALID;

        switch (i)
        {
            case 0U:
                break;

            case 1U:
                candidate = NULL;
                expected = RETAINED_REJECT_NULL;
                break;

            case 2U:
                record.commit = 0U;
                expected = RETAINED_REJECT_COMMIT;
                break;

            case 3U:
                record.commit ^= 1U;
                expected = RETAINED_REJECT_COMMIT;
                break;

            case 4U:
                record.body.magic ^= 1U;
                expected = RETAINED_REJECT_HEADER;
                break;

            case 5U:
                record.body.version = 2U;
                expected = RETAINED_REJECT_HEADER;
                break;

            case 6U:
                record.body.record_size = 60U;
                expected = RETAINED_REJECT_HEADER;
                break;

            case 7U:
                record.body.fault.magic = 0U;
                expected = RETAINED_REJECT_FAULT;
                break;

            case 8U:
                record.body.fault.exception = 15U;
                expected = RETAINED_REJECT_EXCEPTION;
                break;

            case 9U:
                record.body.fault.classification = 9U;
                expected = RETAINED_REJECT_CLASS;
                break;

            case 10U:
                record.body.fault.classification =
                    FAULT_OTHER;
                expected = RETAINED_REJECT_CLASS;
                break;

            case 11U:
                record.body.fault.safe_state = 0U;
                expected = RETAINED_REJECT_STATE;
                break;

            case 12U:
                record.body.reserved = 1U;
                expected = RETAINED_REJECT_RESERVED;
                break;

            case 13U:
                record.body.fault.sfar ^= 4U;
                expected = RETAINED_REJECT_CRC;
                break;

            case 14U:
                record.body.crc32 ^= 1U;
                expected = RETAINED_REJECT_CRC;
                break;

            case 15U:
                record.body.fault.icsr = 0x807U;
                expected = RETAINED_REJECT_ICSR;
                break;

            case 16U:
                record.body.fault.sfsr = 0U;
                record.body.fault.classification =
                    FAULT_OTHER;
                break;

            case 17U:
                record.body.fault.exception = 7U;
                record.body.fault.icsr = 0x807U;
                break;

            default:
                break;
        }

        /*
         * Semantic rejection tests use a matching CRC.
         * This proves they are rejected for their invalid
         * metadata, not merely because the CRC is wrong.
         *
         * Cases 13 and 14 deliberately retain bad CRCs.
         */
        if (((i >= 4U) && (i <= 12U)) ||
            (i >= 15U))
        {
            record.body.crc32 =
                thermoseal_log_crc32(
                    &record.body,
                    offsetof(
                        thermoseal_retained_body_t,
                        crc32));
        }

        if (expected ==
            thermoseal_retained_validate(candidate))
        {
            mask |= (1UL << i);
        }
    }

    g_retained_selftest_mask = mask;

    g_retained_selftest_pass =
        ((RETAINED_SELFTEST_EXPECTED == mask) &&
         (RETAINED_REFERENCE_CRC ==
            g_retained_selftest_reference_crc))
        ? THERMOSEAL_DIAG_PASS : THERMOSEAL_DIAG_FAIL;

    __DMB();

    /* Disabled unless explicitly armed by the debugger. */
    thermoseal_retained_probe();
}
#endif


/* =========================================================
 * F08.10E.7B - Retained memory initialization policy.
 *
 * No automatic retained record reads.
 * No automatic recovery, reset or Flash operations.
 * Warm-compatible does not establish memory validity.
 * ========================================================= */

#define RETAINED_LIFECYCLE_NOT_RUN    (0U)
#define RETAINED_LIFECYCLE_CLEARED    (1U)
#define RETAINED_LIFECYCLE_PRESERVED  (2U)
#define RETAINED_LIFECYCLE_BLOCKED    (3U)

#define RETAINED_LIFECYCLE_TEST_COUNT (10U)
#define RETAINED_LIFECYCLE_TEST_MASK  (0x000003FFU)

#define RETAINED_BOOT_COLD_CLASS      (1U)
#define RETAINED_BOOT_WARM_CLASS      (2U)
#define RETAINED_BOOT_COLD_STATUS     (0x00000001U)
#define RETAINED_BOOT_WARM_STATUS     (0x01000400U)

extern volatile uint32_t g_boot_classification;

volatile uint32_t g_retained_lifecycle_state = 0U;
volatile uint32_t g_retained_lifecycle_selftest_mask = 0U;
volatile uint32_t g_retained_lifecycle_selftest_pass = 0U;

void thermoseal_retained_lifecycle_init(void);

/* Pure decision function: no peripheral or retained access. */
__attribute__((noinline, noclone))
static uint32_t thermoseal_retained_lifecycle_policy(
    uint32_t boot_class,
    uint32_t boot_status,
    uint32_t prerequisites)
{
    if (1U != prerequisites)
    {
        return RETAINED_LIFECYCLE_BLOCKED;
    }

    if ((RETAINED_BOOT_COLD_CLASS == boot_class) &&
        (RETAINED_BOOT_COLD_STATUS == boot_status))
    {
        return RETAINED_LIFECYCLE_CLEARED;
    }

    if ((RETAINED_BOOT_WARM_CLASS == boot_class) &&
        (RETAINED_BOOT_WARM_STATUS == boot_status))
    {
        return RETAINED_LIFECYCLE_PRESERVED;
    }

    return RETAINED_LIFECYCLE_BLOCKED;
}

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
/* Tests operate exclusively on initialized arguments. */
static void thermoseal_retained_lifecycle_selftest(void)
{
    static const struct
    {
        uint32_t boot_class;
        uint32_t boot_status;
        uint32_t prerequisites;
        uint32_t expected;
    } tests[RETAINED_LIFECYCLE_TEST_COUNT] =
    {
        {1U, 0x00000001U, 1U, 1U},
        {2U, 0x01000400U, 1U, 2U},
        {0U, 0x00000000U, 1U, 3U},
        {3U, 0x00000401U, 1U, 3U},
        {4U, 0x00000001U, 1U, 3U},
        {1U, 0x01000400U, 1U, 3U},
        {2U, 0x00000001U, 1U, 3U},
        {1U, 0x00000001U, 0U, 3U},
        {2U, 0x01000400U, 0U, 3U},
        {1U, 0x00000001U, 2U, 3U}
    };

    uint32_t mask = 0U;

    for (uint32_t i = 0U;
         i < RETAINED_LIFECYCLE_TEST_COUNT;
         i++)
    {
        uint32_t result =
            thermoseal_retained_lifecycle_policy(
                tests[i].boot_class,
                tests[i].boot_status,
                tests[i].prerequisites);

        if (tests[i].expected == result)
        {
            mask |= (1UL << i);
        }
    }

    g_retained_lifecycle_selftest_mask = mask;

    g_retained_lifecycle_selftest_pass =
        (RETAINED_LIFECYCLE_TEST_MASK == mask)
        ? THERMOSEAL_DIAG_PASS : THERMOSEAL_DIAG_FAIL;
}
#endif

/*
 * Write-only initialization.
 * Explicit volatile 32-bit field stores.
 * No read-modify-write operations.
 */
__attribute__((noinline, noclone))
static void thermoseal_retained_clear(void)
{
    /* Invalidate the publication marker first. */
    g_retained_fault_record.commit = 0U;

    __DSB();

    g_retained_fault_record.body.magic = 0U;
    g_retained_fault_record.body.version = 0U;
    g_retained_fault_record.body.record_size = 0U;

    g_retained_fault_record.body.fault.magic = 0U;
    g_retained_fault_record.body.fault.exception = 0U;
    g_retained_fault_record.body.fault.classification = 0U;
    g_retained_fault_record.body.fault.sfsr = 0U;
    g_retained_fault_record.body.fault.sfar = 0U;
    g_retained_fault_record.body.fault.hfsr = 0U;
    g_retained_fault_record.body.fault.cfsr = 0U;
    g_retained_fault_record.body.fault.icsr = 0U;
    g_retained_fault_record.body.fault.safe_state = 0U;

    g_retained_fault_record.body.capture_boot_status = 0U;
    g_retained_fault_record.body.reserved = 0U;
    g_retained_fault_record.body.crc32 = 0U;

    __DSB();
}

/*
 * Called after internal C runtime and security initialization.
 *
 * Metadata lifecycle is integrated here:
 * - Cold-compatible boot: initialize metadata after clearing.
 * - Warm-compatible boot: validate previously retained metadata.
 *
 * Metadata failures do not change the established retained
 * lifecycle decision. They leave recovery association unavailable.
 */
__attribute__((noinline, noclone))
void thermoseal_retained_lifecycle_init(void)
{
    g_retained_lifecycle_state =
        RETAINED_LIFECYCLE_NOT_RUN;

#if THERMOSEAL_VALIDATION_DIAGNOSTICS
    thermoseal_retained_lifecycle_selftest();
#else
    /* Lifecycle self-test omitted in deployment build; never fabricate PASS. */
    g_retained_lifecycle_selftest_mask = 0U;
    g_retained_lifecycle_selftest_pass = THERMOSEAL_DIAG_NOT_RUN;
#endif

    uint32_t early = g_reset_early_status;
    uint32_t late = g_reset_late_status;

    uint32_t prerequisites =
        (THERMOSEAL_DIAG_GATE_OK(g_retained_lifecycle_selftest_pass) &&
         THERMOSEAL_DIAG_GATE_OK(g_boot_selftest_pass) &&
         (1U == g_boot_classification_ready) &&
         (1U == g_reset_snapshot_ready) &&
         (1U == g_reset_snapshot_match) &&
         (1U == g_rstsar_pass) &&
         (early == late))
        ? 1U : 0U;

    uint32_t action =
        thermoseal_retained_lifecycle_policy(
            g_boot_classification,
            early,
            prerequisites);

    if (RETAINED_LIFECYCLE_CLEARED == action)
    {
        thermoseal_retained_clear();
    }

    /* Publish the decision only after any stores complete. */
    __DSB();

    g_retained_lifecycle_state = action;

    __DSB();

    /*
     * Initialize or validate metadata only after the
     * retained lifecycle result has been published.
     */
    if (RETAINED_LIFECYCLE_CLEARED == action)
    {
        (void) thermoseal_recovery_metadata_cold_init();
    }
    else if (RETAINED_LIFECYCLE_PRESERVED == action)
    {
        (void) thermoseal_recovery_metadata_warm_validate();
    }

    __DSB();
}


/* =========================================================
 * F08.10E.7C.3C.2 - Trusted recovery startup context.
 *
 * Reuses the established boot/lifecycle policy.
 * Does not read retained SRAM.
 * Does not modify fault records or hardware state.
 * Does not authorize or execute recovery.
 * ========================================================= */

void thermoseal_recovery_startup_context(
    thermoseal_recovery_context_t *context)
{
    if (NULL == context)
    {
        return;
    }

    memset(context, 0, sizeof(*context));

    const uint32_t early = g_reset_early_status;
    const uint32_t late = g_reset_late_status;

    const uint32_t boot_prerequisites =
        (THERMOSEAL_DIAG_GATE_OK(g_boot_selftest_pass) &&
         (1U == g_boot_classification_ready) &&
         (1U == g_reset_snapshot_ready) &&
         (1U == g_reset_snapshot_match) &&
         (1U == g_rstsar_pass) &&
         (early == late))
        ? 1U : 0U;

    const uint32_t expected_lifecycle =
        thermoseal_retained_lifecycle_policy(
            g_boot_classification,
            early,
            boot_prerequisites);

    /*
     * Both known cold-compatible and warm-compatible
     * startup classifications can be structurally valid.
     */
    if ((RETAINED_LIFECYCLE_CLEARED == expected_lifecycle) ||
        (RETAINED_LIFECYCLE_PRESERVED == expected_lifecycle))
    {
        context->boot_valid = 1U;
    }

    /*
     * Retained-record recovery requires a successfully
     * completed warm-compatible preservation lifecycle.
     *
     * Preservation does not prove record validity.
     */
    if ((1U == context->boot_valid) &&
        THERMOSEAL_DIAG_GATE_OK(g_retained_lifecycle_selftest_pass) &&
        (RETAINED_LIFECYCLE_PRESERVED == expected_lifecycle) &&
        (RETAINED_LIFECYCLE_PRESERVED ==
            g_retained_lifecycle_state))
    {
        context->lifecycle_valid = 1U;
    }

    /*
     * record_valid remains zero until safe snapshot
     * acquisition and private validator integration.
     *
     * Authentication, policy, physical safety, freshness
     * and durable storage are not implemented here.
     */
    return;
}


/* =========================================================
 * F08.10E.7C.3C.3A - Trusted record validation interface.
 *
 * Reuses the existing private retained V1 validator.
 * Accepts an initialized ordinary Secure RAM snapshot.
 * No direct access to the retained SRAM object.
 * No changes to persistent or retained memory.
 * No authorization or recovery dispatch.
 * ========================================================= */

void thermoseal_recovery_record_context(
    thermoseal_recovery_context_t *context,
    const void *snapshot,
    size_t snapshot_size)
{
    if (NULL == context)
    {
        return;
    }

    thermoseal_recovery_startup_context(context);

    /*
     * Do not inspect snapshot contents unless all
     * startup and validation prerequisites are met.
     */
    if ((1U != context->boot_valid) ||
        (1U != context->lifecycle_valid) ||
        (!THERMOSEAL_DIAG_GATE_OK(g_retained_selftest_pass)))
    {
        return;
    }

    if ((NULL == snapshot) ||
        (sizeof(thermoseal_retained_record_t) != snapshot_size))
    {
        return;
    }

    /*
     * Work with an aligned, local native V1 record.
     * The caller owns snapshot acquisition and provenance.
     */
    thermoseal_retained_record_t candidate;

    memcpy(
        &candidate,
        snapshot,
        sizeof(candidate));

    if (RETAINED_VALID !=
        thermoseal_retained_validate(&candidate))
    {
        return;
    }

    context->record_valid = 1U;

    if (thermoseal_recovery_metadata_record_matches(candidate.body.crc32))
    {
        context->association_valid = 1U;
    }
    return;
}


/* Secure boot owns the Flash session before Non-Secure entry. */
void thermoseal_fault_log_startup(void)
{
    thermoseal_recovery_context_t boot;
    thermoseal_recovery_startup_context(&boot);
    if ((1U != boot.lifecycle_valid) ||
        (!THERMOSEAL_DIAG_GATE_OK(g_retained_selftest_pass)) ||
        (THERMOSEAL_RETAINED_COMMIT != g_retained_fault_record.commit))
    {
        return;
    }

    __DMB();
    const thermoseal_retained_record_t snapshot = g_retained_fault_record;
    if (RETAINED_VALID != thermoseal_retained_validate(&snapshot))
    {
        return;
    }

    const uint64_t event_id = thermoseal_recovery_bound_event_id(snapshot.body.crc32);
    if (0U == event_id)
    {
        return;
    }

    thermoseal_log_record_t payload = {0};
    _Static_assert(sizeof(snapshot.body.fault) ==
                   offsetof(thermoseal_log_record_t, reset_status) -
                   offsetof(thermoseal_log_record_t, fault_magic),
                   "Fault fields do not match log payload");
    memcpy((uint8_t *) &payload + offsetof(thermoseal_log_record_t, fault_magic),
           &snapshot.body.fault, sizeof(snapshot.body.fault));
    payload.reset_status = snapshot.body.capture_boot_status;
    thermoseal_fault_log_store(event_id, &payload);
}


static void thermoseal_capture_fault(void)
{
    __disable_irq();

    (void)R_IOPORT_PinWrite(&g_ioport_ctrl, BSP_IO_PORT_01_PIN_04, BSP_IO_LEVEL_HIGH);
    g_fault_record.magic = 0U;

    /* Capture hardware exception information. */
    g_fault_record.exception = __get_IPSR();
    g_fault_record.sfsr = SAU->SFSR;
    g_fault_record.sfar = SAU->SFAR;
    g_fault_record.hfsr = SCB->HFSR;
    g_fault_record.cfsr = SCB->CFSR;
    g_fault_record.icsr = SCB->ICSR;

    /* Classify security attribution violations. */
    if (demo_secure_fault_status(g_fault_record.sfsr))
    {
        g_fault_record.classification = FAULT_SECURITY;
    }
    else
    {
        g_fault_record.classification = FAULT_OTHER;
    }

    /* Prevent further application execution. */
    g_fault_record.safe_state = 1U;

    /* Mark the diagnostic record as complete. */
    __DMB();
    g_fault_record.magic = FAULT_RECORD_MAGIC;
    __DSB();

    /* Optional retained fault capture. */
    thermoseal_retained_capture();

    while (1)
    {
        __NOP();
    }
}

/* Override the FSP weak exception handlers. */
void HardFault_Handler(void)
{
    thermoseal_capture_fault();
}

void SecureFault_Handler(void)
{
    thermoseal_capture_fault();
}

#endif
