cmake_minimum_required(VERSION 3.16)
project(thermoseal_security C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

add_library(thermoseal_security STATIC
    src/auth_errors.c
    src/auth_state.c
    src/key_manager.c
    src/auth_engine.c
    src/freshness_flash.c
    firmware/hmac_sha256.c
    firmware/window.c
    firmware/capture.c
    firmware/gateway.c
)

target_include_directories(thermoseal_security
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
        ${CMAKE_CURRENT_SOURCE_DIR}/firmware
)

target_link_libraries(thermoseal_security PUBLIC m)

if(CMAKE_C_COMPILER_ID MATCHES "GNU|Clang")
    target_compile_options(thermoseal_security PRIVATE -Wall -Wextra -Werror -Wpedantic)
endif()

add_library(thermoseal_mock_platform STATIC
    platform/mock_crypto.c
    platform/mock_random.c
    platform/mock_timer.c
    platform/mock_storage.c
    platform/mock_key_provider.c
    platform/mock_flash.c
)

target_include_directories(thermoseal_mock_platform
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/platform
)

target_link_libraries(thermoseal_mock_platform PUBLIC thermoseal_security)
