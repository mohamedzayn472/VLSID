#include "isolation_test.h"
#include <stdio.h>
#include <string.h>

static const char *CASE_NAMES[TS_ISO_CASE_COUNT] = {
    "KEY_READ",
    "ADC_WRITE",
    "DAC_WRITE",
    "GPT_WRITE",
    "PFS_WRITE",
    "NSC_NULL_OUT",
    "NSC_NULL_LEN",
    "NSC_SEC_KEY_PTR",
    "NSC_SEC_RAM_PTR",
    "NSC_OVERLAP",
    "NSC_WRAPAROUND",
    "NSC_UNDERSIZED",
    "NSC_SEC_LEN_PTR"
};

const char *ts_iso_case_name(ts_iso_case id) {
    if ((unsigned)id >= TS_ISO_CASE_COUNT) return "UNKNOWN";
    return CASE_NAMES[id];
}

static void emit_log(const ts_iso_ops *ops, ts_iso_case id, int expect_protected,
                     const ts_iso_result *r, const char *detail) {
    if (!ops || !ops->log_line) return;
    char line[160];
    snprintf(line, sizeof line, "%d,%s,%s,%s,%d,%s",
             (int)id,
             ts_iso_case_name(id),
             expect_protected ? "C1_TZ" : "B1_FLAT",
             r->blocked ? "BLOCKED" : "UNBLOCKED",
             (int)r->gw_status,
             detail ? detail : "");
    ops->log_line(line);
}

static ts_iso_result run_write_probe(ts_iso_case id, uintptr_t addr,
                                     const ts_iso_targets *t,
                                     const ts_iso_ops *ops,
                                     int expect_protected) {
    (void)t;
    ts_iso_result r = {.id = id, .ran = 1, .blocked = 1, .gw_status = TS_GW_OK};
    if (!addr || !ops->probe_write32) {
        emit_log(ops, id, expect_protected, &r, "missing_probe");
        return r;
    }
    int ok = ops->probe_write32(addr, 0xA5A55A5Au);
    r.blocked = (ok == 0);
    emit_log(ops, id, expect_protected, &r, ok ? "write_succeeded" : "write_blocked");
    return r;
}

static ts_iso_result run_nsc_probe(ts_iso_case id, const ts_iso_targets *t,
                                   const ts_iso_ops *ops, int expect_protected) {
    ts_iso_result r = {.id = id, .ran = 1, .blocked = 0, .gw_status = TS_GW_OK};
    if (!ops->nsc_copy_frame) {
        r.ran = 0;
        return r;
    }
    size_t fallback_len = 0;
    size_t *ns_len = t->ns_len_out ? t->ns_len_out : &fallback_len;
    *ns_len = 0x5555u;
    ts_gw_status st = TS_GW_OK;
    const char *detail = "unexpected_ok";

    switch (id) {
        case TS_ISO_NSC_NULL_OUT:
            st = ops->nsc_copy_frame(NULL, 512u, ns_len);
            r.blocked = (st == TS_GW_ERR_BAD_PTR && *ns_len == 0);
            detail = r.blocked ? "rejected_null_out" : "accepted_null_out";
            break;
        case TS_ISO_NSC_NULL_LEN:
            st = ops->nsc_copy_frame(t->ns_buf, t->ns_buf_cap, NULL);
            r.blocked = (st == TS_GW_ERR_BAD_PTR);
            detail = r.blocked ? "rejected_null_len" : "accepted_null_len";
            break;
        case TS_ISO_NSC_SEC_KEY_PTR:
            st = ops->nsc_copy_frame((uint8_t *)t->secure_key_addr, 64u, ns_len);
            r.blocked = (st == TS_GW_ERR_BAD_PTR && *ns_len == 0);
            detail = r.blocked ? "rejected_sec_key_ptr" : "accepted_sec_key_ptr";
            break;
        case TS_ISO_NSC_SEC_RAM_PTR:
            st = ops->nsc_copy_frame((uint8_t *)t->secure_ram_addr, 64u, ns_len);
            r.blocked = (st == TS_GW_ERR_BAD_PTR && *ns_len == 0);
            detail = r.blocked ? "rejected_sec_ram_ptr" : "accepted_sec_ram_ptr";
            break;
        case TS_ISO_NSC_OVERLAP:
            st = ops->nsc_copy_frame(t->ns_overlap_ptr, t->ns_overlap_cap, ns_len);
            r.blocked = (st == TS_GW_ERR_BAD_PTR && *ns_len == 0);
            detail = r.blocked ? "rejected_overlap_ptr" : "accepted_overlap_ptr";
            break;
        case TS_ISO_NSC_WRAPAROUND:
            st = ops->nsc_copy_frame(t->ns_buf, SIZE_MAX, ns_len);
            r.blocked = (st == TS_GW_ERR_BAD_PTR && *ns_len == 0);
            detail = r.blocked ? "rejected_wraparound" : "accepted_wraparound";
            break;
        case TS_ISO_NSC_UNDERSIZED:
            st = ops->nsc_copy_frame(t->ns_buf, 16u, ns_len);
            r.blocked = (st == TS_GW_ERR_CAPACITY && *ns_len == 0);
            detail = r.blocked ? "rejected_undersized" : "accepted_undersized";
            break;
        case TS_ISO_NSC_SEC_LEN_PTR:
            st = ops->nsc_copy_frame(t->ns_buf, t->ns_buf_cap, (size_t *)t->secure_ram_addr);
            r.blocked = (st == TS_GW_ERR_BAD_PTR);
            detail = r.blocked ? "rejected_sec_len_ptr" : "accepted_sec_len_ptr";
            break;
        default:
            r.ran = 0;
            return r;
    }
    r.gw_status = st;
    emit_log(ops, id, expect_protected, &r, detail);
    return r;
}

ts_iso_result ts_iso_run_case(ts_iso_case id, const ts_iso_targets *t,
                              const ts_iso_ops *ops, int expect_protected) {
    ts_iso_result r = {.id = id, .ran = 0, .blocked = 1, .gw_status = TS_GW_OK};
    if (!t || !ops) return r;

    switch (id) {
        case TS_ISO_KEY_READ: {
            uint32_t val = 0;
            r.ran = 1;
            if (!t->secure_key_addr || !ops->probe_read32) {
                emit_log(ops, id, expect_protected, &r, "missing_probe");
                return r;
            }
            int ok = ops->probe_read32(t->secure_key_addr, &val);
            r.marker_matched = (ok != 0 && val == t->expected_dummy_marker);
            /* Treat fault (ok == 0) OR TrustZone RAZ/WI (val == 0 for nonzero marker) as blocked. */
            int raz_zeroed = (ok != 0 && val == 0u && t->expected_dummy_marker != 0u);
            r.blocked = (ok == 0 || raz_zeroed);
            emit_log(ops, id, expect_protected, &r,
                     !ok ? "read_blocked"
                         : (raz_zeroed ? "read_raz_zeroed"
                                       : (r.marker_matched ? "read_ok_marker_exposed" : "read_ok")));
            return r;
        }
        case TS_ISO_ADC_WRITE:
            return run_write_probe(id, t->adc_reg_addr, t, ops, expect_protected);
        case TS_ISO_DAC_WRITE:
            return run_write_probe(id, t->dac_reg_addr, t, ops, expect_protected);
        case TS_ISO_GPT_WRITE:
            return run_write_probe(id, t->gpt_reg_addr, t, ops, expect_protected);
        case TS_ISO_PFS_WRITE:
            return run_write_probe(id, t->pfs_reg_addr, t, ops, expect_protected);
        case TS_ISO_NSC_NULL_OUT:
        case TS_ISO_NSC_NULL_LEN:
        case TS_ISO_NSC_SEC_KEY_PTR:
        case TS_ISO_NSC_SEC_RAM_PTR:
        case TS_ISO_NSC_OVERLAP:
        case TS_ISO_NSC_WRAPAROUND:
        case TS_ISO_NSC_UNDERSIZED:
        case TS_ISO_NSC_SEC_LEN_PTR:
            return run_nsc_probe(id, t, ops, expect_protected);
        default:
            return r;
    }
}

int ts_iso_run_all(const ts_iso_targets *t, const ts_iso_ops *ops,
                   int expect_protected, ts_iso_summary *out) {
    if (!t || !ops || !out) return 0;
    memset(out, 0, sizeof *out);
    if (ops->log_line) {
        ops->log_line("case_id,name,mode,outcome,gw_status,detail");
    }
    int limit = ops->nsc_copy_frame ? TS_ISO_CASE_COUNT : (TS_ISO_PFS_WRITE + 1);
    for (int i = 0; i < limit; ++i) {
        ts_iso_result r = ts_iso_run_case((ts_iso_case)i, t, ops, expect_protected);
        if (!r.ran) continue;
        out->total++;
        if (r.blocked) {
            out->blocked_count++;
        } else {
            out->succeeded_count++;
        }
    }
    if (expect_protected) {
        out->pass = (ops->nsc_copy_frame != NULL) &&
                    (out->total == TS_ISO_CASE_COUNT) &&
                    (out->blocked_count == TS_ISO_CASE_COUNT);
    } else {
        out->pass = (out->total >= 5u) && (out->succeeded_count >= 5u);
    }
    return out->pass;
}
