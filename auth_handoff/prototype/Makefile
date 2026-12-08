CC ?= gcc
CFLAGS := -std=c11 -O2 -Wall -Wextra -Werror -Wpedantic
CORE_CFLAGS := $(CFLAGS) -Wshadow -Wconversion
LDFLAGS := -lm

BUILD_DIR := build

CORE_SRCS := \
	thermoseal_security/src/auth_errors.c \
	thermoseal_security/src/auth_state.c \
	thermoseal_security/src/key_manager.c \
	thermoseal_security/src/auth_engine.c \
	thermoseal_security/src/freshness_flash.c

FW_SRCS := \
	thermoseal_security/firmware/hmac_sha256.c \
	thermoseal_security/firmware/window.c \
	thermoseal_security/firmware/capture.c \
	thermoseal_security/firmware/gateway.c

MOCK_SRCS := \
	thermoseal_security/platform/mock_crypto.c \
	thermoseal_security/platform/mock_random.c \
	thermoseal_security/platform/mock_timer.c \
	thermoseal_security/platform/mock_storage.c \
	thermoseal_security/platform/mock_key_provider.c \
	thermoseal_security/platform/mock_flash.c

INCLUDES := -Ithermoseal_security/include -Ithermoseal_security/firmware -Ithermoseal_security/platform

CORE_OBJS := $(patsubst thermoseal_security/src/%.c,$(BUILD_DIR)/core_%.o,$(CORE_SRCS))
FW_OBJS   := $(patsubst thermoseal_security/firmware/%.c,$(BUILD_DIR)/fw_%.o,$(FW_SRCS))
MOCK_OBJS := $(patsubst thermoseal_security/platform/%.c,$(BUILD_DIR)/mock_%.o,$(MOCK_SRCS))

ALL_OBJS := $(CORE_OBJS) $(FW_OBJS) $(MOCK_OBJS)

TEST_BINS := \
	$(BUILD_DIR)/test_authentication.exe \
	$(BUILD_DIR)/test_replay_protection.exe \
	$(BUILD_DIR)/test_payload_integrity.exe \
	$(BUILD_DIR)/test_challenge_expiry.exe \
	$(BUILD_DIR)/test_key_management.exe \
	$(BUILD_DIR)/test_state_machine.exe \
	$(BUILD_DIR)/test_challenge_handoff.exe \
	$(BUILD_DIR)/test_freshness_flash.exe \
	$(BUILD_DIR)/test_fixture_validation.exe \
	$(BUILD_DIR)/test_flash_overlap.exe \
	$(BUILD_DIR)/test_epoch_persistence.exe

.PRECIOUS: $(ALL_OBJS)
.PHONY: all test clean analyze

all: $(TEST_BINS)

$(BUILD_DIR)/core_%.o: thermoseal_security/src/%.c
	$(CC) $(CORE_CFLAGS) $(INCLUDES) -c $< -o $@

$(BUILD_DIR)/fw_%.o: thermoseal_security/firmware/%.c
	$(CC) $(CFLAGS) $(INCLUDES) -c $< -o $@

$(BUILD_DIR)/mock_%.o: thermoseal_security/platform/%.c
	$(CC) $(CORE_CFLAGS) $(INCLUDES) -c $< -o $@

$(BUILD_DIR)/%.exe: tests/%.c $(ALL_OBJS)
	$(CC) $(CORE_CFLAGS) $(INCLUDES) $< $(ALL_OBJS) $(LDFLAGS) -o $@

test: all
	@for t in $(TEST_BINS); do echo "Running $$t"; ./$$t || exit 1; done

analyze:
	$(CC) $(CORE_CFLAGS) -fanalyzer $(INCLUDES) -fsyntax-only $(CORE_SRCS) $(MOCK_SRCS)

clean:
	rm -f $(BUILD_DIR)/*.o $(BUILD_DIR)/*.exe
