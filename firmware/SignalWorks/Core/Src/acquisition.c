#include "acquisition.h"
#include "main.h"

extern ADC_HandleTypeDef hadc1;
extern TIM_HandleTypeDef htim6;

_Alignas(uint32_t) static uint16_t samples[2][ACQUISITION_BUFFER_SAMPLES];
static volatile AcquisitionStatus status;
static volatile uint16_t readyCount[2];
static volatile uint32_t sequence[2];
static uint32_t nextSequence;
static uint32_t captured;
static uint16_t transferCount;
static uint8_t writeIndex;
static uint8_t readIndex;
static bool held;
static bool armed;

static uint32_t Lock(void)
{
    uint32_t mask = __get_PRIMASK();
    __disable_irq();
    return mask;
}

static bool StopHardware(void)
{
    __HAL_TIM_DISABLE(&htim6);
    if (armed && HAL_ADC_Stop_DMA(&hadc1) != HAL_OK) {
        status = ACQUISITION_ERROR;
        return false;
    }
    armed = false;
    return true;
}

static void FailInInterrupt(AcquisitionStatus failure)
{
    __HAL_TIM_DISABLE(&htim6);
    __HAL_DMA_DISABLE(hadc1.DMA_Handle);
    status = failure;
}

bool Acquisition_Start(void)
{
    if (held || status == ACQUISITION_RUNNING || status == ACQUISITION_DRAINING ||
        !StopHardware()) {
        return false;
    }

    uint32_t timerClock = HAL_RCC_GetPCLK1Freq();
    if ((RCC->CFGR & RCC_CFGR_PPRE1) >= RCC_CFGR_PPRE1_DIV2) {
        timerClock *= 2U;
    }
    if (timerClock < ACQUISITION_RATE || timerClock % ACQUISITION_RATE != 0U ||
        HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED) != HAL_OK) {
        status = ACQUISITION_ERROR;
        return false;
    }
    __HAL_TIM_SET_AUTORELOAD(&htim6, timerClock / ACQUISITION_RATE - 1U);
    __HAL_TIM_SET_COUNTER(&htim6, 0U);
    __HAL_TIM_CLEAR_FLAG(&htim6, TIM_FLAG_UPDATE);
    __HAL_ADC_CLEAR_FLAG(&hadc1, ADC_FLAG_EOC | ADC_FLAG_EOS | ADC_FLAG_OVR);
    __HAL_DMA_CLEAR_FLAG(hadc1.DMA_Handle, DMA_FLAG_GL1);
    HAL_NVIC_ClearPendingIRQ(DMA1_Channel1_IRQn);
    HAL_NVIC_ClearPendingIRQ(ADC1_2_IRQn);

    readyCount[0] = readyCount[1] = 0;
    sequence[0] = sequence[1] = 0;
    readIndex = writeIndex = 0;
    nextSequence = captured = 0;
    transferCount = ACQUISITION_BUFFER_SAMPLES;

    armed = true;
    if (HAL_ADC_Start_DMA(&hadc1, (uint32_t *)samples[0], transferCount) != HAL_OK ||
        HAL_DMA_GetState(hadc1.DMA_Handle) != HAL_DMA_STATE_BUSY) {
        status = ACQUISITION_ERROR;
        StopHardware();
        return false;
    }
    hadc1.DMA_Handle->XferHalfCpltCallback = NULL;
    __HAL_DMA_DISABLE_IT(hadc1.DMA_Handle, DMA_IT_HT);
    status = ACQUISITION_RUNNING;
    SET_BIT(htim6.Instance->CR1, TIM_CR1_CEN);
    return true;
}

bool Acquisition_Stop(void)
{
    uint32_t mask = Lock();
    if (status == ACQUISITION_RUNNING || status == ACQUISITION_DRAINING) {
        status = ACQUISITION_IDLE;
    }
    __HAL_TIM_DISABLE(&htim6);
    __set_PRIMASK(mask);
    return StopHardware();
}

AcquisitionStatus Acquisition_GetStatus(void)
{
    return status;
}

bool Acquisition_TakeBuffer(AcquisitionBuffer *buffer)
{
    uint32_t mask = Lock();
    bool available = buffer != NULL && !held && readyCount[readIndex] != 0U &&
                     (status == ACQUISITION_RUNNING || status == ACQUISITION_DRAINING);
    if (available) {
        *buffer = (AcquisitionBuffer){samples[readIndex], sequence[readIndex], readyCount[readIndex]};
        held = true;
    }
    __set_PRIMASK(mask);
    return available;
}

bool Acquisition_ReleaseBuffer(void)
{
    uint32_t mask = Lock();
    if (!held) {
        __set_PRIMASK(mask);
        return false;
    }
    readyCount[readIndex] = 0;
    readIndex ^= 1U;
    held = false;
    bool final = status == ACQUISITION_DRAINING && readyCount[readIndex] == 0U;
    __set_PRIMASK(mask);
    if (final) {
        if (!StopHardware() || status != ACQUISITION_DRAINING) {
            return false;
        }
        status = ACQUISITION_COMPLETE;
    }
    return true;
}

void HAL_ADC_ConvCpltCallback(ADC_HandleTypeDef *adc)
{
    if (adc != &hadc1 || status != ACQUISITION_RUNNING) {
        return;
    }
    if (__HAL_ADC_GET_FLAG(adc, ADC_FLAG_OVR)) {
        FailInInterrupt(ACQUISITION_OVERRUN);
        return;
    }

    sequence[writeIndex] = nextSequence++;
    readyCount[writeIndex] = transferCount;
    captured += transferCount;
    if (captured == ACQUISITION_SAMPLES) {
        __HAL_TIM_DISABLE(&htim6);
        __HAL_DMA_DISABLE(adc->DMA_Handle);
        status = ACQUISITION_DRAINING;
        return;
    }

    writeIndex ^= 1U;
    if (readyCount[writeIndex] != 0U) {
        FailInInterrupt(ACQUISITION_OVERRUN);
        return;
    }
    uint32_t remaining = ACQUISITION_SAMPLES - captured;
    transferCount = remaining < ACQUISITION_BUFFER_SAMPLES ? remaining : ACQUISITION_BUFFER_SAMPLES;
    if (HAL_DMA_Start_IT(adc->DMA_Handle, (uint32_t)&adc->Instance->DR,
                        (uint32_t)samples[writeIndex], transferCount) != HAL_OK) {
        FailInInterrupt(ACQUISITION_ERROR);
    }
}

void HAL_ADC_ErrorCallback(ADC_HandleTypeDef *adc)
{
    if (adc == &hadc1 && (status == ACQUISITION_RUNNING || status == ACQUISITION_DRAINING)) {
        FailInInterrupt((adc->ErrorCode & HAL_ADC_ERROR_OVR) != 0U ?
                        ACQUISITION_OVERRUN : ACQUISITION_ERROR);
    }
}
