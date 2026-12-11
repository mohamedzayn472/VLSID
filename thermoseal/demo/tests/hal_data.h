#ifndef DEMO_TEST_HAL_DATA_H
#define DEMO_TEST_HAL_DATA_H

#include <stddef.h>
#include <stdint.h>

#define BSP_CMSE_NONSECURE_ENTRY
#define __NOP() ((void)0)
#define R_BSP_NonSecureEnter() ((void)0)

enum {
    FSP_SUCCESS, BSP_IO_LEVEL_LOW = 0, BSP_IO_LEVEL_HIGH = 1,
    BSP_IO_PORT_01_PIN_04 = 0x0104, BSP_DELAY_UNITS_MILLISECONDS
};
typedef int fsp_err_t;
typedef enum { FLASH_RESULT_BGO_ACTIVE, FLASH_RESULT_BLANK, FLASH_RESULT_NOT_BLANK } flash_result_t;

extern int g_flash0_ctrl, g_flash0_cfg, g_ioport_ctrl;
fsp_err_t R_IOPORT_PinWrite(int *ctrl, int pin, int level);
fsp_err_t R_FLASH_HP_Open(int *ctrl, const int *cfg);
fsp_err_t R_FLASH_HP_Close(int *ctrl);
fsp_err_t R_FLASH_HP_BlankCheck(int *ctrl, uint32_t address, size_t size, flash_result_t *result);
fsp_err_t R_FLASH_HP_Erase(int *ctrl, uint32_t address, size_t blocks);
fsp_err_t R_FLASH_HP_Write(int *ctrl, uintptr_t source, uint32_t address, uint32_t length);
void R_BSP_SoftwareDelay(unsigned ms, int units);

#endif
