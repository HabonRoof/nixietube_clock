#include "pca9685.h"
#include "i2c_bus.h"

namespace
{
constexpr uint8_t kMode1 = 0x00;
constexpr uint8_t kMode2 = 0x01;
constexpr uint8_t kPrescale = 0xFE;
constexpr uint8_t kLed0OnL = 0x06;
constexpr uint8_t kAllLedOffL = 0xFC;

constexpr uint8_t kMode1Sleep = 0x10;
constexpr uint8_t kMode1Restart = 0x80;
constexpr uint8_t kMode1AutoInc = 0x20;
constexpr uint8_t kMode2TotemPole = 0x04;
constexpr uint8_t kLedFullOn = 0x10;
constexpr uint8_t kLedFullOff = 0x10;

constexpr float kOscillatorHz = 25000000.0f;

void pack_pwm(uint16_t on, uint16_t off, uint8_t data[4])
{
    on &= 0x0FFF;
    off &= 0x0FFF;
    if (on == off) {
        // NXP: LEDn_ON and LEDn_OFF must not be programmed with the same count.
        data[0] = 0x00;
        data[1] = 0x00;
        data[2] = 0x00;
        data[3] = kLedFullOff;
        return;
    }
    data[0] = static_cast<uint8_t>(on & 0xFF);
    data[1] = static_cast<uint8_t>((on >> 8) & 0x0F);
    data[2] = static_cast<uint8_t>(off & 0xFF);
    data[3] = static_cast<uint8_t>((off >> 8) & 0x0F);
}

void pack_duty(uint16_t duty, uint8_t data[4])
{
    if (duty == 0) {
        data[0] = 0x00;
        data[1] = 0x00;
        data[2] = 0x00;
        data[3] = kLedFullOff;
        return;
    }
    if (duty >= 4095) {
        data[0] = 0x00;
        data[1] = kLedFullOn;
        data[2] = 0x00;
        data[3] = 0x00;
        return;
    }
    pack_pwm(0, duty, data);
}
} // namespace

Pca9685::Pca9685(i2c_port_t port, uint8_t address)
    : port_(port), dev_(i2c_bus_add_device(port, address))
{
}

bool Pca9685::init(float pwm_frequency_hz)
{
    const uint8_t mode1 = kMode1AutoInc;
    if (!write_register(kMode1, mode1)) {
        return false;
    }
    if (!write_register(kMode2, kMode2TotemPole)) {
        return false;
    }

    float prescale_f = (kOscillatorHz / (4096.0f * pwm_frequency_hz)) - 1.0f;
    if (prescale_f < 3.0f) {
        prescale_f = 3.0f;
    }
    if (prescale_f > 255.0f) {
        prescale_f = 255.0f;
    }
    const uint8_t prescale = static_cast<uint8_t>(prescale_f + 0.5f);

    if (!write_register(kMode1, static_cast<uint8_t>(mode1 | kMode1Sleep))) {
        return false;
    }
    if (!write_register(kPrescale, prescale)) {
        return false;
    }
    if (!write_register(kMode1, mode1)) {
        return false;
    }
    if (!write_register(kMode1, static_cast<uint8_t>(mode1 | kMode1Restart))) {
        return false;
    }
    return true;
}

bool Pca9685::set_pwm(uint8_t channel, uint16_t on, uint16_t off)
{
    if (channel >= 16) {
        return false;
    }
    const uint8_t reg = static_cast<uint8_t>(kLed0OnL + 4 * channel);
    uint8_t data[4] = {};
    pack_pwm(on, off, data);
    return write_registers(reg, data, sizeof(data));
}

bool Pca9685::set_duty(uint8_t channel, uint16_t duty)
{
    if (channel >= 16) {
        return false;
    }
    const uint8_t reg = static_cast<uint8_t>(kLed0OnL + 4 * channel);
    uint8_t data[4] = {};
    pack_duty(duty, data);
    return write_registers(reg, data, sizeof(data));
}

bool Pca9685::set_pwm_block(uint8_t start_channel, const uint16_t duties[], uint8_t channel_count)
{
    if (channel_count == 0 || start_channel >= 16 ||
        static_cast<uint32_t>(start_channel) + channel_count > 16) {
        return false;
    }

    uint8_t data[64] = {};
    for (uint8_t i = 0; i < channel_count; ++i) {
        pack_duty(duties[i], &data[i * 4]);
    }

    const uint8_t reg = static_cast<uint8_t>(kLed0OnL + (4 * start_channel));
    return write_registers(reg, data, 4 * channel_count);
}

bool Pca9685::zero_all_channels()
{
    uint8_t data[64] = {};
    for (uint8_t i = 0; i < 16; ++i) {
        pack_duty(0, &data[i * 4]);
    }
    return write_registers(kLed0OnL, data, sizeof(data));
}

bool Pca9685::set_all_off()
{
    uint8_t data[4] = {0x00, 0x00, 0x00, 0x10};
    return write_registers(kAllLedOffL, data, sizeof(data));
}

bool Pca9685::write_register(uint8_t reg, uint8_t value)
{
    return write_registers(reg, &value, 1);
}

bool Pca9685::write_registers(uint8_t reg, const uint8_t *data, size_t length)
{
    I2cBusLock lock(port_);
    return i2c_bus_write(dev_, reg, data, length, 50) == ESP_OK;
}
