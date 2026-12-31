#include "ws2812.h"

#include "esp_log.h"
#include "esp_rom_gpio.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"
#include <vector>

namespace
{
constexpr uint32_t kRmtResolutionHz = 40000000; // 25 ns per tick
constexpr uint32_t kNsPerTick = 1000000000 / kRmtResolutionHz;

// WS2812B-2020-V6: T0H 220-380 ns, T1H 580 ns-1 us, T0L/T1L 580 ns-1 us,
// bit period >= 1.25 us, reset low >= 280 us.
constexpr uint32_t kT0hTicks = 300 / kNsPerTick;
constexpr uint32_t kT0lTicks = 950 / kNsPerTick;
constexpr uint32_t kT1hTicks = 650 / kNsPerTick;
constexpr uint32_t kT1lTicks = 650 / kNsPerTick;
constexpr uint32_t kResetUs = 300;

constexpr std::size_t kBytesPerPixel = 3;
constexpr std::size_t kItemsPerLed = 24;

const char *kTag = "ws2812";
} // namespace

Ws2812Strip::Ws2812Strip(rmt_channel_handle_t tx_channel, rmt_encoder_handle_t copy_encoder, std::size_t led_count)
    : led_count_(led_count),
      tx_channel_(tx_channel),
      copy_encoder_(copy_encoder),
      pixel_buffer_()
{
    if (led_count_ == 0)
    {
#ifdef CONFIG_WS2812_LED_COUNT
        led_count_ = CONFIG_WS2812_LED_COUNT;
#else
        led_count_ = kTotalLedCount;
#endif
    }
    pixel_buffer_.assign(led_count_ * kBytesPerPixel, 0);
    ESP_LOGI(kTag, "WS2812 initialized (total led_count=%zu)", led_count_);
}

Ws2812Strip::~Ws2812Strip()
{
    // Handles are owned by SystemController/HardwareManager
}

std::size_t Ws2812Strip::get_led_count() const
{
    return led_count_;
}

uint32_t Ws2812Strip::get_max_pixel_sum() const
{
    return led_count_ ? kBudgetSum / led_count_ : 3 * 255;
}

esp_err_t Ws2812Strip::set_pixel(std::size_t index, uint8_t red, uint8_t green, uint8_t blue)
{
    if (index >= led_count_ || pixel_buffer_.empty())
    {
        return ESP_ERR_INVALID_ARG;
    }

    std::size_t offset = index * kBytesPerPixel;
    pixel_buffer_[offset + 0] = red;
    pixel_buffer_[offset + 1] = green;
    pixel_buffer_[offset + 2] = blue;
    return ESP_OK;
}

esp_err_t Ws2812Strip::set_group(std::size_t group_index, uint8_t red, uint8_t green, uint8_t blue)
{
    std::size_t first_led = group_index * kGroupSize;
    if (first_led >= led_count_ || first_led + kGroupSize > led_count_)
    {
        return ESP_ERR_INVALID_ARG;
    }
    for (std::size_t led = 0; led < kGroupSize; ++led)
    {
        esp_err_t status = set_pixel(first_led + led, red, green, blue);
        if (status != ESP_OK)
        {
            return status;
        }
    }
    return ESP_OK;
}

esp_err_t Ws2812Strip::fill(uint8_t red, uint8_t green, uint8_t blue)
{
    if (pixel_buffer_.empty())
    {
        return ESP_ERR_INVALID_STATE;
    }
    for (std::size_t index = 0; index < led_count_; ++index)
    {
        std::size_t offset = index * kBytesPerPixel;
        pixel_buffer_[offset + 0] = red;
        pixel_buffer_[offset + 1] = green;
        pixel_buffer_[offset + 2] = blue;
    }
    return ESP_OK;
}

esp_err_t Ws2812Strip::show()
{
    if (!tx_channel_ || !copy_encoder_ || pixel_buffer_.empty())
    {
        return ESP_ERR_INVALID_STATE;
    }

    // Scale the whole frame down when it would exceed the current budget.
    // pixel_buffer_ is left untouched so repeated show() calls stay identical.
    uint32_t channel_sum = 0;
    for (uint8_t value : pixel_buffer_)
    {
        channel_sum += value;
    }
    const uint32_t scale_den = channel_sum > kBudgetSum ? channel_sum : kBudgetSum;
    auto limit = [scale_den](uint8_t value) -> uint8_t {
        return static_cast<uint8_t>(static_cast<uint32_t>(value) * kBudgetSum / scale_den);
    };

    std::vector<rmt_symbol_word_t> symbols(led_count_ * kItemsPerLed);
    for (std::size_t led = 0; led < led_count_; ++led)
    {
        uint8_t red = limit(pixel_buffer_[led * kBytesPerPixel + 0]);
        uint8_t green = limit(pixel_buffer_[led * kBytesPerPixel + 1]);
        uint8_t blue = limit(pixel_buffer_[led * kBytesPerPixel + 2]);
        uint8_t grb_bytes[3] = {green, red, blue};
        for (std::size_t byte_index = 0; byte_index < 3; ++byte_index)
        {
            build_symbols_for_byte(&symbols[led * kItemsPerLed + byte_index * 8], grb_bytes[byte_index]);
        }
    }

    rmt_transmit_config_t transmit_config = {
        .loop_count = 0,
        .flags = {
            .eot_level = 0,
            .queue_nonblocking = 0,
        },
    };
    esp_err_t status = rmt_transmit(tx_channel_, copy_encoder_, symbols.data(),
                                    symbols.size() * sizeof(rmt_symbol_word_t), &transmit_config);
    if (status != ESP_OK)
    {
        ESP_LOGE(kTag, "rmt_transmit failed: %d", status);
        return status;
    }

    status = rmt_tx_wait_all_done(tx_channel_, pdMS_TO_TICKS(100));
    if (status != ESP_OK)
    {
        ESP_LOGE(kTag, "rmt_tx_wait_all_done failed: %d", status);
        return status;
    }

    // Hold DIN low for the V6 reset interval before the next frame.
    esp_rom_delay_us(kResetUs);
    return ESP_OK;
}


void Ws2812Strip::build_symbols_for_byte(rmt_symbol_word_t *symbols, uint8_t byte_value) const
{
    for (int bit = 0; bit < 8; ++bit)
    {
        bool is_one = (byte_value & (1 << (7 - bit))) != 0;
        if (is_one)
        {
            symbols[bit].level0 = 1;
            symbols[bit].duration0 = kT1hTicks;
            symbols[bit].level1 = 0;
            symbols[bit].duration1 = kT1lTicks;
        }
        else
        {
            symbols[bit].level0 = 1;
            symbols[bit].duration0 = kT0hTicks;
            symbols[bit].level1 = 0;
            symbols[bit].duration1 = kT0lTicks;
        }
    }
}
