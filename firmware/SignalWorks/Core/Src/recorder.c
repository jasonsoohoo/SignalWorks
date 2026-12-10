#include "recorder.h"
#include "acquisition.h"
#include "flash.h"

static uint32_t samplesSaved;
static uint32_t nextSequence;
static bool bufferHeld;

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
    RecorderState_t previous = FSM_GetState();
    if (inputs->resetBtnPressed && previous != STATE_IDLE) {
        inputs->startBtnPressed = false;
        if (!CancelRecording()) {
            inputs->resetBtnPressed = false;
            inputs->systemError = true;
        }
    }

    inputs->exportBtnPressed = false;
    inputs->exportComplete = false;
    inputs->prepComplete = false;
    inputs->captureComplete = false;
    inputs->finalizeComplete = false;
    FSM_Update(inputs);
    switch (FSM_GetState()) {
        case STATE_PREPARING:
            samplesSaved = 0;
            nextSequence = 0;
            inputs->prepComplete = FlashRecording_Begin(ACQUISITION_RATE, ACQUISITION_SAMPLES);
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
                                           FlashRecording_Finish();
                inputs->systemError = !inputs->finalizeComplete;
            }
            break;

        case STATE_ERROR:
            if (previous != STATE_ERROR) {
                CancelRecording();
            }
            return;

        default:
            return;
    }

    if (inputs->systemError) {
        CancelRecording();
    }
    FSM_Update(inputs);
}
