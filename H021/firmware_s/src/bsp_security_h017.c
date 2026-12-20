#include "bsp_api.h"
#undef BSP_TZ_CFG_PSARD
#undef BSP_TZ_CFG_PSARE
#define BSP_TZ_CFG_PSARD (0xFFEEFFFFU)
#define BSP_TZ_CFG_PSARE (0x3FFFFFFFU)
#include "../ra/fsp/src/bsp/mcu/all/bsp_security.c"
