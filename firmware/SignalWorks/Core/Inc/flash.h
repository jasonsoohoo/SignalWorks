#ifndef FLASH_H_
#define FLASH_H_

#include <stdbool.h>
#include <stdint.h>

#define FLASH_CAPACITY (8U * 1024U * 1024U)
#define FLASH_SECTOR_SIZE 4096U
#define FLASH_RECORDING_MAX_SAMPLES 24000U

typedef struct {
    uint32_t sampleRate;
    uint32_t sampleCount;
} FlashRecordingInfo;

bool Flash_ReadId(uint8_t id[3]);
bool Flash_IsPresent(void);
bool Flash_EraseSector(uint32_t address);
bool Flash_Write(uint32_t address, const void *data, uint32_t length);
bool Flash_Read(uint32_t address, void *data, uint32_t length);

bool FlashRecording_Begin(uint32_t sampleRate, uint32_t sampleCount, bool (*keepGoing)(void));
bool FlashRecording_WriteSamples(const uint16_t *samples, uint32_t count);
bool FlashRecording_Finish(bool (*keepGoing)(void));
void FlashRecording_Abort(void);
bool FlashRecording_ReadInfo(FlashRecordingInfo *info, bool *valid);
bool FlashRecording_GetInfo(FlashRecordingInfo *info);
bool FlashRecording_ReadSamples(uint32_t offset, uint16_t *samples, uint32_t count);

#endif
