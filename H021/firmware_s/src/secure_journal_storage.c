#include "secure_journal_storage.h"
#include "secure_journal_flash_port.h"
#include "secure_fault_log.h"
#include <string.h>

/* Journal V2 extends the host model's device field to the full local MCU UID. */
#define JOURNAL_MAGIC          (0x4A524654U)
#define JOURNAL_VERSION_SIZE   (0x00800002U)
#define JOURNAL_GENERATION    (0x08U)
#define JOURNAL_EVENT_ID      (0x10U)
#define JOURNAL_PHASE         (0x18U)
#define JOURNAL_ACTION_ID     (0x1CU)
#define JOURNAL_GENESIS_PHASE (0U)
#define JOURNAL_RESERVED_PHASE (1U)
#define JOURNAL_ACTIVE_PHASE   (2U)
#define JOURNAL_CONSUMED_PHASE (3U)
#define JOURNAL_ABANDONED_PHASE (4U)
#define JOURNAL_DEVICE_ID     (0x40U)
#define JOURNAL_CRC_OFFSET    (0x78U)
#define JOURNAL_COMMIT_OFFSET (0x7CU)
#define JOURNAL_COMMIT        (0x54494D43U)

_Static_assert(JOURNAL_COMMIT_OFFSET >= JOURNAL_ERASE_SIZE, "Marker must be in second block");
_Static_assert(JOURNAL_COMMIT_OFFSET + JOURNAL_UNIT_SIZE == THERMOSEAL_JOURNAL_IMAGE_SIZE,
               "Marker must occupy the last program unit");
_Static_assert(JOURNAL_DEVICE_ID + JOURNAL_DEVICE_ID_BYTES == 0x50U, "Unexpected identity field end");

static uint32_t load_le32(const uint8_t * bytes)
{
    return (uint32_t) bytes[0] | ((uint32_t) bytes[1] << 8U) |
           ((uint32_t) bytes[2] << 16U) | ((uint32_t) bytes[3] << 24U);
}

static uint64_t load_le64(const uint8_t * bytes)
{
    return (uint64_t) load_le32(bytes) | ((uint64_t) load_le32(bytes + JOURNAL_UNIT_SIZE) << 32U);
}

static void store_le32(uint8_t * bytes, uint32_t word)
{
    for (unsigned int i = 0U; i < JOURNAL_UNIT_SIZE; ++i)
    {
        bytes[i] = (uint8_t) (word >> (8U * i));
    }
}

static void store_le64(uint8_t * bytes, uint64_t value)
{
    store_le32(bytes, (uint32_t) value);
    store_le32(bytes + JOURNAL_UNIT_SIZE, (uint32_t) (value >> 32U));
}

static bool bytes_zero(const uint8_t * bytes, unsigned int length)
{
    for (unsigned int i = 0U; i < length; ++i)
    {
        if (0U != bytes[i])
        {
            return false;
        }
    }
    return true;
}

static bool image_valid(const thermoseal_journal_image_t * image, const thermoseal_journal_device_id_t * device_id)
{
    const uint8_t * bytes = image->bytes;
    uint32_t phase = load_le32(bytes + JOURNAL_PHASE);
    uint64_t generation = load_le64(bytes + JOURNAL_GENERATION);
    if ((JOURNAL_MAGIC != load_le32(bytes)) ||
        (JOURNAL_VERSION_SIZE != load_le32(bytes + JOURNAL_UNIT_SIZE)) ||
        (0U != memcmp(device_id->bytes, bytes + JOURNAL_DEVICE_ID, JOURNAL_DEVICE_ID_BYTES)) ||
        (JOURNAL_COMMIT != load_le32(bytes + JOURNAL_COMMIT_OFFSET)) ||
        (load_le32(bytes + JOURNAL_CRC_OFFSET) != thermoseal_log_crc32(bytes, JOURNAL_CRC_OFFSET)))
    {
        return false;
    }

    if (JOURNAL_GENESIS_PHASE == phase)
    {
        return (1U == generation) &&
               bytes_zero(bytes + JOURNAL_EVENT_ID, JOURNAL_DEVICE_ID - JOURNAL_EVENT_ID) &&
               bytes_zero(bytes + 0x50U, JOURNAL_CRC_OFFSET - 0x50U);
    }

    return (generation >= 2U) && (0U != load_le64(bytes + JOURNAL_EVENT_ID)) &&
           (phase <= JOURNAL_ABANDONED_PHASE);
}

/* A blank marker can coexist with a partially written body. An unexpected
 * marker or a bad committed body prevents fallback to the other copy.
 */
static thermoseal_journal_status_t inspect_copy(unsigned int copy, const thermoseal_journal_device_id_t * device_id,
                                               thermoseal_journal_image_t * image, uint64_t * generation)
{
    uint32_t word;
    *generation = 0U;
    if (!thermoseal_journal_flash_read(copy, JOURNAL_COMMIT_OFFSET, &word))
    {
        return THERMOSEAL_JOURNAL_IO_ERROR;
    }
    if (UINT32_MAX == word)
    {
        return THERMOSEAL_JOURNAL_OK;
    }
    if (JOURNAL_COMMIT != word)
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }

    store_le32(image->bytes + JOURNAL_COMMIT_OFFSET, word);
    for (unsigned int offset = 0U; offset < JOURNAL_COMMIT_OFFSET; offset += JOURNAL_UNIT_SIZE)
    {
        if (!thermoseal_journal_flash_read(copy, offset, &word))
        {
            return THERMOSEAL_JOURNAL_IO_ERROR;
        }
        store_le32(image->bytes + offset, word);
    }
    if (!image_valid(image, device_id))
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }

    *generation = load_le64(image->bytes + JOURNAL_GENERATION);
    return THERMOSEAL_JOURNAL_OK;
}

typedef struct
{
    uint64_t event_id;
    bool selected_matches;
} reserved_event_check_t;

static thermoseal_journal_status_t find_latest(const thermoseal_journal_device_id_t * device_id,
                                               unsigned int * latest, uint64_t * generation,
                                               reserved_event_check_t * event_check)
{
    thermoseal_journal_image_t scratch;
    uint64_t generations[JOURNAL_COPY_COUNT];
    uint64_t candidate_generation = 0U;
    for (unsigned int copy = 0U; copy < JOURNAL_COPY_COUNT; ++copy)
    {
        thermoseal_journal_status_t status = inspect_copy(copy, device_id, &scratch, &generations[copy]);
        if (THERMOSEAL_JOURNAL_OK != status)
        {
            return status;
        }

        /* A blank marker leaves scratch untouched. Use bytes only after
         * inspecting a committed image with a higher generation. */
        if ((NULL != event_check) && (generations[copy] > candidate_generation))
        {
            candidate_generation = generations[copy];
            event_check->selected_matches =
                (JOURNAL_RESERVED_PHASE == load_le32(scratch.bytes + JOURNAL_PHASE)) &&
                (event_check->event_id == load_le64(scratch.bytes + JOURNAL_EVENT_ID));
        }
    }

    *latest = (generations[0] > generations[1]) ? 0U : 1U;
    *generation = generations[*latest];
    uint64_t older = generations[1U - *latest];
    if ((0U == *generation) || ((0U != older) && (*generation - older != 1U)))
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }
    return THERMOSEAL_JOURNAL_OK;
}

static thermoseal_journal_status_t close_transaction(thermoseal_journal_status_t status)
{
    return thermoseal_journal_flash_close() ? status : THERMOSEAL_JOURNAL_IO_ERROR;
}

thermoseal_journal_status_t thermoseal_journal_read_latest(thermoseal_journal_image_t * image)
{
    if (NULL == image)
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }
    thermoseal_journal_device_id_t device_id;
    if (!thermoseal_journal_flash_device_id(&device_id))
    {
        memset(image, 0, sizeof(*image));
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }
    if (!thermoseal_journal_flash_open())
    {
        memset(image, 0, sizeof(*image));
        return THERMOSEAL_JOURNAL_IO_ERROR;
    }

    unsigned int latest;
    uint64_t generation;
    thermoseal_journal_status_t status = find_latest(&device_id, &latest, &generation, NULL);
    if (THERMOSEAL_JOURNAL_OK == status)
    {
        uint64_t readback_generation;
        status = inspect_copy(latest, &device_id, image, &readback_generation);
        if ((THERMOSEAL_JOURNAL_OK == status) && (readback_generation != generation))
        {
            status = THERMOSEAL_JOURNAL_UNAVAILABLE;
        }
    }
    status = close_transaction(status);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        memset(image, 0, sizeof(*image));
    }
    return status;
}

bool thermoseal_journal_reserved_event_matches(uint64_t event_id)
{
    thermoseal_journal_device_id_t device_id;
    if ((0U == event_id) || !thermoseal_journal_flash_device_id(&device_id) ||
        !thermoseal_journal_flash_open())
    {
        return false;
    }

    reserved_event_check_t event_check = {.event_id = event_id};
    unsigned int latest;
    uint64_t generation;
    thermoseal_journal_status_t status = find_latest(&device_id, &latest, &generation, &event_check);
    return (THERMOSEAL_JOURNAL_OK == close_transaction(status)) && event_check.selected_matches;
}

thermoseal_journal_status_t thermoseal_journal_make_genesis(thermoseal_journal_image_t * image)
{
    if (NULL == image)
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }

    thermoseal_journal_device_id_t device_id;
    memset(image, 0, sizeof(*image));
    if (!thermoseal_journal_flash_device_id(&device_id))
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }

    uint8_t * bytes = image->bytes;
    store_le32(bytes, JOURNAL_MAGIC);
    store_le32(bytes + JOURNAL_UNIT_SIZE, JOURNAL_VERSION_SIZE);
    store_le32(bytes + JOURNAL_GENERATION, 1U);
    memcpy(bytes + JOURNAL_DEVICE_ID, device_id.bytes, JOURNAL_DEVICE_ID_BYTES);
    store_le32(bytes + JOURNAL_CRC_OFFSET, thermoseal_log_crc32(bytes, JOURNAL_CRC_OFFSET));
    store_le32(bytes + JOURNAL_COMMIT_OFFSET, JOURNAL_COMMIT);
    return THERMOSEAL_JOURNAL_OK;
}

static bool verify_image(unsigned int copy, const thermoseal_journal_image_t * image, bool committed)
{
    for (unsigned int offset = 0U; offset < THERMOSEAL_JOURNAL_IMAGE_SIZE; offset += JOURNAL_UNIT_SIZE)
    {
        uint32_t word;
        uint32_t expected = (!committed && (JOURNAL_COMMIT_OFFSET == offset)) ?
                            UINT32_MAX : load_le32(image->bytes + offset);
        if (!thermoseal_journal_flash_read(copy, offset, &word) || (word != expected))
        {
            return false;
        }
    }
    return true;
}

/* Reopen and validate the pair, then compare the selected copy without a
 * second image in the reservation caller's frame. */
static bool confirm_latest_image(const thermoseal_journal_image_t * expected)
{
    thermoseal_journal_device_id_t device_id;
    if (!thermoseal_journal_flash_device_id(&device_id) || !thermoseal_journal_flash_open())
    {
        return false;
    }

    unsigned int latest;
    uint64_t generation;
    const bool matches = (THERMOSEAL_JOURNAL_OK == find_latest(&device_id, &latest, &generation, NULL)) &&
                         (generation == load_le64(expected->bytes + JOURNAL_GENERATION)) &&
                         verify_image(latest, expected, true);
    return thermoseal_journal_flash_close() && matches;
}

static bool replace_copy(unsigned int copy, const thermoseal_journal_image_t * image)
{
    /* Erase the old marker block first, then verify the body before publishing. */
    if (!thermoseal_journal_flash_erase(copy, JOURNAL_ERASE_SIZE) ||
        !thermoseal_journal_flash_erase(copy, 0U))
    {
        return false;
    }
    for (unsigned int offset = 0U; offset < JOURNAL_COMMIT_OFFSET; offset += JOURNAL_UNIT_SIZE)
    {
        uint32_t word = load_le32(image->bytes + offset);
        if ((UINT32_MAX != word) && !thermoseal_journal_flash_program(copy, offset, word))
        {
            return false;
        }
    }

    return verify_image(copy, image, false) &&
           thermoseal_journal_flash_program(copy, JOURNAL_COMMIT_OFFSET, JOURNAL_COMMIT) &&
           verify_image(copy, image, true);
}

thermoseal_journal_status_t thermoseal_journal_replace(uint64_t expected_generation,
                                                     const thermoseal_journal_image_t * candidate)
{
    if ((NULL == candidate) || (0U == expected_generation) || (UINT64_MAX == expected_generation) ||
        (load_le64(candidate->bytes + JOURNAL_GENERATION) != expected_generation + 1U))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }
    thermoseal_journal_device_id_t device_id;
    if (!thermoseal_journal_flash_device_id(&device_id))
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }
    if (!image_valid(candidate, &device_id))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }
    if ((1U == expected_generation) &&
        ((1U != load_le64(candidate->bytes + JOURNAL_EVENT_ID)) ||
         (JOURNAL_RESERVED_PHASE != load_le32(candidate->bytes + JOURNAL_PHASE))))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }
    if (!thermoseal_journal_flash_open())
    {
        return THERMOSEAL_JOURNAL_IO_ERROR;
    }

    unsigned int latest;
    uint64_t generation;
    thermoseal_journal_status_t status = find_latest(&device_id, &latest, &generation, NULL);
    if (THERMOSEAL_JOURNAL_OK == status)
    {
        if (expected_generation != generation)
        {
            status = THERMOSEAL_JOURNAL_CONFLICT;
        }
        else if (!replace_copy(1U - latest, candidate))
        {
            status = THERMOSEAL_JOURNAL_IO_ERROR;
        }
    }
    return close_transaction(status);
}

static thermoseal_journal_status_t commit_next_generation(
    thermoseal_journal_image_t * image,
    uint64_t generation,
    uint64_t event_id,
    uint32_t phase,
    uint32_t action_id)
{
    uint8_t * bytes = image->bytes;
    store_le64(bytes + JOURNAL_GENERATION, generation + 1U);
    store_le64(bytes + JOURNAL_EVENT_ID, event_id);
    memset(bytes + JOURNAL_PHASE, 0, JOURNAL_DEVICE_ID - JOURNAL_PHASE);
    store_le32(bytes + JOURNAL_PHASE, phase);
    store_le32(bytes + JOURNAL_ACTION_ID, action_id);
    memset(bytes + JOURNAL_DEVICE_ID + JOURNAL_DEVICE_ID_BYTES, 0,
           JOURNAL_CRC_OFFSET - JOURNAL_DEVICE_ID - JOURNAL_DEVICE_ID_BYTES);
    store_le32(bytes + JOURNAL_CRC_OFFSET, thermoseal_log_crc32(bytes, JOURNAL_CRC_OFFSET));

    thermoseal_journal_status_t status = thermoseal_journal_replace(generation, image);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        return (THERMOSEAL_JOURNAL_IO_ERROR == status) ? THERMOSEAL_JOURNAL_RECONCILE : status;
    }

    return confirm_latest_image(image) ? THERMOSEAL_JOURNAL_OK : THERMOSEAL_JOURNAL_RECONCILE;
}

thermoseal_journal_status_t thermoseal_journal_reserve_next(uint64_t * event_id)
{
    if (NULL == event_id)
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }
    *event_id = 0U;

    thermoseal_journal_image_t reserved;
    thermoseal_journal_status_t status = thermoseal_journal_read_latest(&reserved);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        return status;
    }

    uint8_t * bytes = reserved.bytes;
    uint32_t phase = load_le32(bytes + JOURNAL_PHASE);
    if ((JOURNAL_RESERVED_PHASE == phase) || (JOURNAL_ACTIVE_PHASE == phase))
    {
        return THERMOSEAL_JOURNAL_EVENT_OUTSTANDING;
    }
    if ((JOURNAL_GENESIS_PHASE != phase) && (JOURNAL_CONSUMED_PHASE != phase) &&
        (JOURNAL_ABANDONED_PHASE != phase))
    {
        return THERMOSEAL_JOURNAL_UNAVAILABLE;
    }

    uint64_t generation = load_le64(bytes + JOURNAL_GENERATION);
    uint64_t previous_id = load_le64(bytes + JOURNAL_EVENT_ID);
    if ((UINT64_MAX == generation) || (UINT64_MAX == previous_id))
    {
        return THERMOSEAL_JOURNAL_EXHAUSTED;
    }

    const uint64_t next_id = previous_id + 1U;
    status = commit_next_generation(&reserved, generation, next_id, JOURNAL_RESERVED_PHASE, 0U);
    if (THERMOSEAL_JOURNAL_OK == status)
    {
        *event_id = next_id;
    }
    return status;
}

thermoseal_journal_status_t thermoseal_journal_consume_reserved(uint64_t event_id, uint32_t action_id)
{
    if ((0U == event_id) || (0U == action_id))
    {
        return THERMOSEAL_JOURNAL_INVALID_ARGUMENT;
    }

    thermoseal_journal_image_t consumed;
    thermoseal_journal_status_t status = thermoseal_journal_read_latest(&consumed);
    if (THERMOSEAL_JOURNAL_OK != status)
    {
        return status;
    }

    const uint8_t * bytes = consumed.bytes;
    const uint32_t phase = load_le32(bytes + JOURNAL_PHASE);
    const uint64_t current_id = load_le64(bytes + JOURNAL_EVENT_ID);
    const uint64_t generation = load_le64(bytes + JOURNAL_GENERATION);
    if ((JOURNAL_RESERVED_PHASE != phase) || (event_id != current_id))
    {
        return THERMOSEAL_JOURNAL_CONFLICT;
    }
    if (UINT64_MAX == generation)
    {
        return THERMOSEAL_JOURNAL_EXHAUSTED;
    }

    return commit_next_generation(&consumed, generation, event_id, JOURNAL_CONSUMED_PHASE, action_id);
}
