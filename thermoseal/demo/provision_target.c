#include "hal_data.h"
#include "provision.h"
#include <string.h>

volatile demo_provision_mailbox g_provision_mailbox;

_Static_assert(TS_BOARD_KEY_SLOT_A_ADDR == 0x08000E00U && TS_BOARD_KEY_SLOT_B_ADDR == 0x08000E40U &&
               TS_BOARD_BOOT_SLOT_A_ADDR == 0x08000E80U && TS_BOARD_BOOT_SLOT_B_ADDR == 0x08000EC0U,
               "Unexpected provisioning allocation");

static int all_signer_slots(uint32_t address)
{
    return address == TS_BOARD_KEY_SLOT_A_ADDR || address == TS_BOARD_KEY_SLOT_B_ADDR ||
           address == TS_BOARD_BOOT_SLOT_A_ADDR || address == TS_BOARD_BOOT_SLOT_B_ADDR;
}

static int flash_read(void *context, uint32_t address, void *data, size_t length)
{
    (void)context;
    if (!all_signer_slots(address) || length != DEMO_PROVISION_BLOCK_SIZE) return -1;
    memcpy(data, (const void *)(uintptr_t)address, length);
    return 0;
}

static int flash_blank(void *context, uint32_t address, int *blank)
{
    (void)context;
    if (!all_signer_slots(address)) return -1;
    flash_result_t result = FLASH_RESULT_BGO_ACTIVE;
    if (R_FLASH_HP_BlankCheck(&g_flash0_ctrl, address, DEMO_PROVISION_BLOCK_SIZE, &result) != FSP_SUCCESS ||
        (result != FLASH_RESULT_BLANK && result != FLASH_RESULT_NOT_BLANK))
        return -1;
    *blank = result == FLASH_RESULT_BLANK;
    return 0;
}

static int flash_write(void *context, uint32_t address, const void *data, size_t length)
{
    (void)context;
    const uint32_t block = address & ~(DEMO_PROVISION_BLOCK_SIZE - 1U);
    const uint32_t offset = address - block;
    if ((block != TS_BOARD_KEY_SLOT_A_ADDR && block != TS_BOARD_BOOT_SLOT_A_ADDR) ||
        !((offset == 0U && length == DEMO_PROVISION_COMMIT_OFFSET) ||
          (offset == DEMO_PROVISION_COMMIT_OFFSET && length == 4U)))
        return -1;
    return R_FLASH_HP_Write(&g_flash0_ctrl, (uintptr_t)data, address, (uint32_t)length) == FSP_SUCCESS ? 0 : -1;
}

void hal_entry(void)
{
    /* Secure-only, single request. The normal demo image has no mailbox or writer. */
    g_provision_mailbox.status = DEMO_PROVISION_READY;
    while (g_provision_mailbox.trigger != DEMO_PROVISION_START) { __NOP(); }
    __DMB();
    g_provision_mailbox.status = DEMO_PROVISION_BUSY;
    g_provision_mailbox.trigger = 0U;
    demo_provision_request request = g_provision_mailbox.request;
    demo_provision_scrub(&g_provision_mailbox.request, sizeof(g_provision_mailbox.request));
    int32_t status = DEMO_PROVISION_IO;
    if (!g_flash0_cfg.data_flash_bgo && R_FLASH_HP_Open(&g_flash0_ctrl, &g_flash0_cfg) == FSP_SUCCESS)
    {
        const sensor_flash_hal_t flash = {flash_read, flash_blank, NULL, flash_write, NULL};
        status = demo_provision_new(&flash, &request);
        if (R_FLASH_HP_Close(&g_flash0_ctrl) != FSP_SUCCESS) status = DEMO_PROVISION_IO;
    }
    demo_provision_scrub(&request, sizeof(request));
    __DMB();
    g_provision_mailbox.status = status;
    for (;;) { __NOP(); }
}
