#include "secure_journal_flash_port.h"
#include "secure_journal_storage.h"
#include "secure_fault_log.h"
#include "hal_data.h"
#include "r_flash_hp_cfg.h"

#if !defined(_RA_TZ_SECURE) || !FLASH_HP_CFG_DATA_FLASH_PROGRAMMING_ENABLE
#error "The journal requires Secure Data Flash programming"
#endif

#define JOURNAL_COPY_A (0x08000F00U)
#define JOURNAL_COPY_B (0x08000F80U)
#define JOURNAL_END    (0x08001000U)

_Static_assert(JOURNAL_COPY_A == THERMOSEAL_LOG_END, "Journal overlaps the logger");
_Static_assert(JOURNAL_COPY_A % JOURNAL_ERASE_SIZE == 0U, "Unaligned journal base");
_Static_assert(JOURNAL_ERASE_SIZE == BSP_FEATURE_FLASH_HP_DF_BLOCK_SIZE, "Unexpected erase size");
_Static_assert(JOURNAL_UNIT_SIZE == BSP_FEATURE_FLASH_HP_DF_WRITE_SIZE, "Unexpected write size");
_Static_assert(THERMOSEAL_JOURNAL_IMAGE_SIZE == 2U * JOURNAL_ERASE_SIZE, "Unexpected copy size");
_Static_assert(JOURNAL_COPY_A + THERMOSEAL_JOURNAL_IMAGE_SIZE == JOURNAL_COPY_B, "Copy A bounds");
_Static_assert(JOURNAL_COPY_B + THERMOSEAL_JOURNAL_IMAGE_SIZE == JOURNAL_END, "Copy B bounds");
_Static_assert(JOURNAL_END == BSP_FEATURE_FLASH_DATA_FLASH_START + BSP_DATA_FLASH_SIZE_BYTES,
               "Unexpected Data Flash end");
_Static_assert(sizeof(((bsp_unique_id_t *) 0)->unique_id_words) == JOURNAL_DEVICE_ID_BYTES,
               "Unexpected MCU identity width");

static uint32_t flash_address(unsigned int copy, unsigned int offset, unsigned int unit)
{
    if ((copy >= JOURNAL_COPY_COUNT) || (offset % unit != 0U) ||
        (offset > THERMOSEAL_JOURNAL_IMAGE_SIZE - unit))
    {
        return 0U;
    }

    return ((0U == copy) ? JOURNAL_COPY_A : JOURNAL_COPY_B) + offset;
}

bool thermoseal_journal_flash_open(void)
{
    return !g_flash0_cfg.data_flash_bgo &&
           (FSP_SUCCESS == R_FLASH_HP_Open(&g_flash0_ctrl, &g_flash0_cfg));
}

bool thermoseal_journal_flash_device_id(thermoseal_journal_device_id_t * id)
{
    if (NULL == id)
    {
        return false;
    }

    const volatile bsp_unique_id_t * uid = R_BSP_UniqueIdGet();
    uint32_t any_bit = 0U;
    uint32_t all_bits = UINT32_MAX;
    for (unsigned int i = 0U; i < JOURNAL_DEVICE_ID_BYTES / 4U; ++i)
    {
        uint32_t word = uid->unique_id_words[i];
        any_bit |= word;
        all_bits &= word;
        for (unsigned int j = 0U; j < 4U; ++j)
        {
            id->bytes[(4U * i) + j] = (uint8_t) (word >> (8U * j));
        }
    }
    return (0U != any_bit) && (UINT32_MAX != all_bits);
}

bool thermoseal_journal_flash_close(void)
{
    return FSP_SUCCESS == R_FLASH_HP_Close(&g_flash0_ctrl);
}

bool thermoseal_journal_flash_read(unsigned int copy, unsigned int offset, uint32_t * word)
{
    uint32_t address = flash_address(copy, offset, JOURNAL_UNIT_SIZE);
    flash_result_t result = FLASH_RESULT_BGO_ACTIVE;
    if ((0U == address) || (NULL == word) ||
        (FSP_SUCCESS != R_FLASH_HP_BlankCheck(&g_flash0_ctrl, address, JOURNAL_UNIT_SIZE, &result)))
    {
        return false;
    }

    if (FLASH_RESULT_BLANK == result)
    {
        *word = UINT32_MAX;
        return true;
    }

    if (FLASH_RESULT_NOT_BLANK != result)
    {
        return false;
    }

    __DSB();
    *word = *(volatile const uint32_t *) (uintptr_t) address;
    return UINT32_MAX != *word;
}

bool thermoseal_journal_flash_erase(unsigned int copy, unsigned int offset)
{
    uint32_t address = flash_address(copy, offset, JOURNAL_ERASE_SIZE);
    flash_result_t result = FLASH_RESULT_BGO_ACTIVE;
    return (0U != address) &&
           (FSP_SUCCESS == R_FLASH_HP_Erase(&g_flash0_ctrl, address, 1U)) &&
           (FSP_SUCCESS == R_FLASH_HP_BlankCheck(&g_flash0_ctrl, address, JOURNAL_ERASE_SIZE, &result)) &&
           (FLASH_RESULT_BLANK == result);
}

bool thermoseal_journal_flash_program(unsigned int copy, unsigned int offset, uint32_t word)
{
    uint32_t address = flash_address(copy, offset, JOURNAL_UNIT_SIZE);
    flash_result_t result = FLASH_RESULT_BGO_ACTIVE;
    return (0U != address) && (UINT32_MAX != word) &&
           (FSP_SUCCESS == R_FLASH_HP_BlankCheck(&g_flash0_ctrl, address, JOURNAL_UNIT_SIZE, &result)) &&
           (FLASH_RESULT_BLANK == result) &&
           (FSP_SUCCESS == R_FLASH_HP_Write(&g_flash0_ctrl, (uint32_t) (uintptr_t) &word,
                                          address, JOURNAL_UNIT_SIZE));
}
