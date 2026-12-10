#include "flash.h"
#include "main.h"
#include <stddef.h>
#include <string.h>

#define NOR_PAGE_SIZE 256U
#define SPI_TIMEOUT_MS 100U
#define PROGRAM_TIMEOUT_MS 20U
#define ERASE_TIMEOUT_MS 1000U
#define RECORDING_HEADER_ADDRESS 0U
#define RECORDING_DATA_ADDRESS FLASH_SECTOR_SIZE
#define RECORDING_VALID 0x534C5746U

typedef struct {
    FlashRecordingInfo info;
    uint32_t valid;
} FlashRecordingHeader;

extern SPI_HandleTypeDef hspi1;

static FlashRecordingInfo pending;
static uint32_t samplesWritten;

static bool Transfer(const uint8_t *command, uint16_t commandLength,
                     const uint8_t *output, uint8_t *input, uint32_t length)
{
    HAL_GPIO_WritePin(FLASH_CS_GPIO_Port, FLASH_CS_Pin, GPIO_PIN_RESET);
    bool ok = HAL_SPI_Transmit(&hspi1, (uint8_t *)command, commandLength, SPI_TIMEOUT_MS) == HAL_OK;
    while (ok && length != 0U) {
        uint16_t chunk = length > NOR_PAGE_SIZE ? NOR_PAGE_SIZE : (uint16_t)length;
        if (input != NULL) {
            ok = HAL_SPI_Receive(&hspi1, input, chunk, SPI_TIMEOUT_MS) == HAL_OK;
            input += chunk;
        } else {
            ok = HAL_SPI_Transmit(&hspi1, (uint8_t *)output, chunk, SPI_TIMEOUT_MS) == HAL_OK;
            output += chunk;
        }
        length -= chunk;
    }
    HAL_GPIO_WritePin(FLASH_CS_GPIO_Port, FLASH_CS_Pin, GPIO_PIN_SET);
    return ok;
}

static bool ReadStatus(uint8_t *status)
{
    const uint8_t command = 0x05;
    return Transfer(&command, 1, NULL, status, 1);
}

static bool WaitReadyDuringErase(uint32_t timeout, bool (*keepGoing)(void))
{
    uint32_t start = HAL_GetTick();
    bool cancelled = false;
    do {
        if (keepGoing != NULL && !keepGoing()) {
            cancelled = true;
        }
        uint8_t status;
        if (!ReadStatus(&status)) {
            return false;
        }
        if ((status & 1U) == 0U) {
            return !cancelled;
        }
        HAL_Delay(1);
    } while (HAL_GetTick() - start < timeout);
    return false;
}

static bool WaitReady(uint32_t timeout)
{
    return WaitReadyDuringErase(timeout, NULL);
}

static bool WriteEnable(void)
{
    const uint8_t command = 0x06;
    uint8_t status;
    return Transfer(&command, 1, NULL, NULL, 0) && ReadStatus(&status) &&
           (status & 3U) == 2U;
}

static bool InBounds(uint32_t address, const void *data, uint32_t length)
{
    return data != NULL && length != 0U && address < FLASH_CAPACITY &&
           length <= FLASH_CAPACITY - address;
}

bool Flash_ReadId(uint8_t id[3])
{
    const uint8_t command = 0x9F;
    return id != NULL && WaitReady(ERASE_TIMEOUT_MS) &&
           Transfer(&command, 1, NULL, id, 3);
}

bool Flash_IsPresent(void)
{
    uint8_t id[3];
    return Flash_ReadId(id) && id[0] == 0xEFU && id[1] == 0x40U && id[2] == 0x17U;
}

bool Flash_Read(uint32_t address, void *data, uint32_t length)
{
    const uint8_t command[] = {0x03, address >> 16, address >> 8, address};
    return InBounds(address, data, length) && WaitReady(ERASE_TIMEOUT_MS) &&
           Transfer(command, sizeof(command), NULL, data, length);
}

static bool EraseSector(uint32_t address, bool (*keepGoing)(void))
{
    const uint8_t command[] = {0x20, address >> 16, address >> 8, address};
    if (address >= FLASH_CAPACITY || address % FLASH_SECTOR_SIZE != 0U ||
        !WaitReadyDuringErase(ERASE_TIMEOUT_MS, keepGoing) || !WriteEnable() ||
        !Transfer(command, sizeof(command), NULL, NULL, 0) ||
        !WaitReadyDuringErase(ERASE_TIMEOUT_MS, keepGoing)) {
        return false;
    }

    uint8_t bytes[64];
    for (uint32_t offset = 0; offset < FLASH_SECTOR_SIZE; offset += sizeof(bytes)) {
        if ((keepGoing != NULL && !keepGoing()) ||
            !Flash_Read(address + offset, bytes, sizeof(bytes))) {
            return false;
        }
        for (uint32_t i = 0; i < sizeof(bytes); ++i) {
            if (bytes[i] != 0xFFU) {
                return false;
            }
        }
    }
    return true;
}

bool Flash_EraseSector(uint32_t address)
{
    return EraseSector(address, NULL);
}

bool Flash_Write(uint32_t address, const void *data, uint32_t length)
{
    if (!InBounds(address, data, length) || !WaitReady(ERASE_TIMEOUT_MS)) {
        return false;
    }

    const uint8_t *bytes = data;
    uint8_t readback[NOR_PAGE_SIZE];
    while (length != 0U) {
        uint32_t pageSpace = NOR_PAGE_SIZE - address % NOR_PAGE_SIZE;
        uint32_t chunk = length < pageSpace ? length : pageSpace;
        const uint8_t command[] = {0x02, address >> 16, address >> 8, address};
        if (!WriteEnable() || !Transfer(command, sizeof(command), bytes, NULL, chunk) ||
            !WaitReady(PROGRAM_TIMEOUT_MS) || !Flash_Read(address, readback, chunk) ||
            memcmp(bytes, readback, chunk) != 0) {
            return false;
        }
        address += chunk;
        bytes += chunk;
        length -= chunk;
    }
    return true;
}

bool FlashRecording_Begin(uint32_t sampleRate, uint32_t sampleCount, bool (*keepGoing)(void))
{
    if (sampleRate == 0U || sampleCount == 0U || sampleCount > FLASH_RECORDING_MAX_SAMPLES) {
        return false;
    }
    pending.sampleRate = 0;
    if (!Flash_IsPresent() || !EraseSector(RECORDING_HEADER_ADDRESS, keepGoing)) {
        return false;
    }
    uint32_t end = RECORDING_DATA_ADDRESS + sampleCount * sizeof(uint16_t);
    for (uint32_t address = RECORDING_DATA_ADDRESS; address < end; address += FLASH_SECTOR_SIZE) {
        if (!EraseSector(address, keepGoing)) {
            return false;
        }
    }
    pending = (FlashRecordingInfo){sampleRate, sampleCount};
    samplesWritten = 0;
    return true;
}

bool FlashRecording_WriteSamples(const uint16_t *samples, uint32_t count)
{
    if (pending.sampleRate == 0U || samples == NULL || count == 0U ||
        count > pending.sampleCount - samplesWritten) {
        return false;
    }
    if (!Flash_Write(RECORDING_DATA_ADDRESS + samplesWritten * sizeof(*samples),
                     samples, count * sizeof(*samples))) {
        pending.sampleRate = 0;
        return false;
    }
    samplesWritten += count;
    return true;
}

bool FlashRecording_Finish(bool (*keepGoing)(void))
{
    if (pending.sampleRate == 0U || samplesWritten != pending.sampleCount) {
        return false;
    }
    FlashRecordingInfo info = pending;
    FlashRecording_Abort();
    const uint32_t valid = RECORDING_VALID;
    const uint32_t markerAddress = RECORDING_HEADER_ADDRESS + offsetof(FlashRecordingHeader, valid);
    if (!Flash_Write(RECORDING_HEADER_ADDRESS, &info, sizeof(info)) ||
        (keepGoing != NULL && !keepGoing())) {
        return false;
    }
    if (Flash_Write(markerAddress, &valid, sizeof(valid))) {
        return true;
    }
    const uint32_t invalid = 0;
    Flash_Write(markerAddress, &invalid, sizeof(invalid));
    return false;
}

void FlashRecording_Abort(void)
{
    pending.sampleRate = 0;
    samplesWritten = 0;
}

bool FlashRecording_ReadInfo(FlashRecordingInfo *info, bool *valid)
{
    FlashRecordingHeader header;
    if (info == NULL || valid == NULL ||
        !Flash_Read(RECORDING_HEADER_ADDRESS, &header, sizeof(header))) {
        return false;
    }
    *info = header.info;
    *valid = header.valid == RECORDING_VALID && header.info.sampleRate != 0U &&
             header.info.sampleCount != 0U && header.info.sampleCount <= FLASH_RECORDING_MAX_SAMPLES;
    return true;
}

bool FlashRecording_GetInfo(FlashRecordingInfo *info)
{
    bool valid;
    return FlashRecording_ReadInfo(info, &valid) && valid;
}

bool FlashRecording_ReadSamples(uint32_t offset, uint16_t *samples, uint32_t count)
{
    FlashRecordingInfo info;
    return FlashRecording_GetInfo(&info) && offset < info.sampleCount &&
           count <= info.sampleCount - offset &&
           Flash_Read(RECORDING_DATA_ADDRESS + offset * sizeof(*samples),
                      samples, count * sizeof(*samples));
}
