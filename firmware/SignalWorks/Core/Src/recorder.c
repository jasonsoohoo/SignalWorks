#include "recorder.h"
#include "acquisition.h"
#include "controls.h"
#include "flash.h"
#include "main.h"

#define EXPORT_CHUNK_SAMPLES 64U
#define EXPORT_UART_TIMEOUT_MS 100U

extern UART_HandleTypeDef huart2;

static uint32_t samplesSaved;
static uint32_t nextSequence;
static bool bufferHeld;
static bool resetDuringWork;

static bool ServiceBusyControls(void)
{
    RecorderInputs_t buttons = {0};
    Controls_Update(&buttons);
    resetDuringWork |= buttons.resetBtnPressed;
    return !resetDuringWork;
}

static void DiscardExportRequests(void)
{
    __HAL_UART_SEND_REQ(&huart2, UART_RXDATA_FLUSH_REQUEST);
    __HAL_UART_CLEAR_FLAG(&huart2, UART_CLEAR_PEF | UART_CLEAR_FEF | UART_CLEAR_NEF | UART_CLEAR_OREF);
}

static uint8_t ReadCommand(void)
{
    uint32_t flags = huart2.Instance->ISR;
    if ((flags & (USART_ISR_ORE | USART_ISR_NE | USART_ISR_FE | USART_ISR_PE)) != 0U) {
        DiscardExportRequests();
        return 0U;
    }
    if ((flags & USART_ISR_RXNE) == 0U) {
        return 0U;
    }
    return (uint8_t)huart2.Instance->RDR;
}

#if defined(SIGNALWORKS_BENCH_UART) && SIGNALWORKS_BENCH_UART
static void HandleBenchCommand(uint8_t command, RecorderState_t state, RecorderInputs_t *inputs)
{
    if (command == '?') {
        // Wire codes are stable even if the enum ordering changes.
        static const uint8_t codes[] = {
            [STATE_IDLE] = 'I', [STATE_PREPARING] = 'P', [STATE_READY] = 'Y',
            [STATE_RECORDING] = 'G', [STATE_FINALIZING] = 'F', [STATE_COMPLETE] = 'C',
            [STATE_EXPORTING] = 'X', [STATE_ERROR] = 'E',
        };
        uint8_t reply[] = {'S', 'W', 'B', '1', codes[state], '\n'};
        HAL_UART_Transmit(&huart2, reply, sizeof(reply), 5U);
        return;
    }
    if (!inputs->resetBtnPressed && !inputs->systemError && !inputs->hardwareFault) {
        inputs->startBtnPressed |=
            (command == 'A' && (state == STATE_IDLE || state == STATE_COMPLETE)) ||
            (command == 'G' && state == STATE_READY);
    }
}
#endif

static bool SendRecording(const FlashRecordingInfo *info)
{
    uint32_t header[] = {info->sampleRate, info->sampleCount};
    if (!ServiceBusyControls() ||
        HAL_UART_Transmit(&huart2, (uint8_t *)header, sizeof(header), EXPORT_UART_TIMEOUT_MS) != HAL_OK) {
        return false;
    }
    uint16_t samples[EXPORT_CHUNK_SAMPLES];
    for (uint32_t offset = 0; offset < info->sampleCount;) {
        uint32_t remaining = info->sampleCount - offset;
        uint32_t count = remaining < EXPORT_CHUNK_SAMPLES ? remaining : EXPORT_CHUNK_SAMPLES;
        if (!ServiceBusyControls() || !FlashRecording_ReadSamples(offset, samples, count) ||
            !ServiceBusyControls() ||
            HAL_UART_Transmit(&huart2, (uint8_t *)samples, count * sizeof(*samples),
                              EXPORT_UART_TIMEOUT_MS) != HAL_OK) {
            return false;
        }
        offset += count;
    }
    return ServiceBusyControls();
}

static bool CancelRecording(void)
{
    FlashRecording_Abort();
    if (!Acquisition_Stop()) {
        return false;
    }
    if (bufferHeld) {
        bufferHeld = false;
        return Acquisition_ReleaseBuffer();
    }
    return true;
}

static void ResetRecorder(RecorderInputs_t *inputs)
{
    inputs->startBtnPressed = false;
    if (!CancelRecording() || !Flash_IsPresent()) {
        inputs->resetBtnPressed = false;
        inputs->systemError = true;
    }
}

static bool AcquisitionFailed(void)
{
    AcquisitionStatus status = Acquisition_GetStatus();
    return status == ACQUISITION_ERROR || status == ACQUISITION_OVERRUN;
}

static bool SaveNextBuffer(void)
{
    if (AcquisitionFailed()) {
        return false;
    }
    AcquisitionBuffer buffer;
    if (!Acquisition_TakeBuffer(&buffer)) {
        return !AcquisitionFailed();
    }
    bufferHeld = true;
    uint32_t remaining = ACQUISITION_SAMPLES - samplesSaved;
    uint32_t expected = remaining < ACQUISITION_BUFFER_SAMPLES ?
                        remaining : ACQUISITION_BUFFER_SAMPLES;
    if (buffer.sequence != nextSequence || expected == 0U || buffer.count != expected ||
        AcquisitionFailed() || !FlashRecording_WriteSamples(buffer.samples, buffer.count) ||
        AcquisitionFailed()) {
        return false;
    }
    samplesSaved += buffer.count;
    ++nextSequence;
    bufferHeld = false;
    return Acquisition_ReleaseBuffer() && !AcquisitionFailed();
}

void Recorder_Update(RecorderInputs_t *inputs)
{
    Controls_Update(inputs);
    resetDuringWork = false;
    RecorderState_t previous = FSM_GetState();
    uint8_t command = ReadCommand();
#if defined(SIGNALWORKS_BENCH_UART) && SIGNALWORKS_BENCH_UART
    HandleBenchCommand(command, previous, inputs);
#endif
    bool resetting = inputs->resetBtnPressed;
    bool readyToExport = (previous == STATE_IDLE || previous == STATE_COMPLETE) &&
                         !inputs->startBtnPressed && !inputs->resetBtnPressed &&
                         !inputs->systemError && !inputs->hardwareFault;
    bool requested = readyToExport && command == 'R';
    if (inputs->resetBtnPressed && previous != STATE_IDLE) {
        ResetRecorder(inputs);
    }

    FlashRecordingInfo info;
    inputs->exportBtnPressed = false;
    if (requested) {
        bool valid;
        if (!FlashRecording_ReadInfo(&info, &valid)) {
            inputs->systemError = true;
        } else {
            inputs->exportBtnPressed = valid && info.sampleRate == ACQUISITION_RATE &&
                                       info.sampleCount == ACQUISITION_SAMPLES;
        }
    }
    bool exportAccepted = inputs->exportBtnPressed;
    inputs->exportComplete = false;
    inputs->prepComplete = false;
    inputs->captureComplete = false;
    inputs->finalizeComplete = false;
    FSM_Update(inputs);
    if (resetting) {
        DiscardExportRequests();
    }
    RecorderState_t state = FSM_GetState();
    switch (state) {
        case STATE_PREPARING:
            samplesSaved = 0;
            nextSequence = 0;
            inputs->prepComplete = FlashRecording_Begin(ACQUISITION_RATE, ACQUISITION_SAMPLES,
                                                       ServiceBusyControls) &&
                                   ServiceBusyControls();
            inputs->systemError = !inputs->prepComplete;
            break;

        case STATE_RECORDING:
            if ((previous != STATE_RECORDING && !Acquisition_Start()) ||
                (Acquisition_GetStatus() == ACQUISITION_RUNNING && !SaveNextBuffer()) ||
                AcquisitionFailed()) {
                inputs->systemError = true;
                break;
            }
            inputs->captureComplete = Acquisition_GetStatus() == ACQUISITION_DRAINING ||
                                      Acquisition_GetStatus() == ACQUISITION_COMPLETE;
            break;

        case STATE_FINALIZING:
            if (!SaveNextBuffer()) {
                inputs->systemError = true;
            } else if (Acquisition_GetStatus() == ACQUISITION_COMPLETE) {
                inputs->finalizeComplete = samplesSaved == ACQUISITION_SAMPLES &&
                                           ServiceBusyControls() &&
                                           FlashRecording_Finish(ServiceBusyControls) &&
                                           ServiceBusyControls();
                inputs->systemError = !inputs->finalizeComplete;
            }
            break;

        case STATE_EXPORTING:
            inputs->exportComplete = exportAccepted && SendRecording(&info);
            inputs->systemError = !inputs->exportComplete;
            break;

        case STATE_ERROR:
            if (previous != STATE_ERROR) {
                CancelRecording();
            }
            return;

        default:
            return;
    }

    if (resetDuringWork) {
        inputs->resetBtnPressed = true;
        inputs->systemError = false;
        ResetRecorder(inputs);
    } else if (inputs->systemError) {
        CancelRecording();
    }
    bool finishing = inputs->finalizeComplete;
    FSM_Update(inputs);
    if (finishing || state == STATE_EXPORTING || resetDuringWork) {
        DiscardExportRequests();
    }
}
