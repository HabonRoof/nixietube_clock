#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"

#include "nixie_driver.h"
#include "led_driver.h"
#include "audio_driver.h"
#include "daemons/display_daemon.h"
#include "daemons/audio_daemon.h"
#include "gasgauge_service.h"
#include "charger_controller.h"
#include "bq27441/bq27441.h"
#include "power_switch/gpio_power_switch.h"
#include "bq25601/bq25601.h"
#include "husb238/husb238.h"
#include "power_controller.h"
#include "system_controller.h"
#include "system_state.h"
#include "daemons/cli_daemon.h"
#include "daemons/input_daemon.h"
#include "web_server.h"
#include "wifi_manager.h"
#include "ntp_scheduler.h"
#include "nvs_flash.h"
#include "i2c_debug_config.h"
#include "driver/i2c_master.h"
#include "ltr303/ltr303.h"
#include "daemons/als_daemon.h"

static const char *kLogTag = "main";

extern "C" void app_main(void)
{
    esp_log_level_set("*", ESP_LOG_INFO);

    ESP_LOGI(kLogTag, "Starting Nixie Clock System...");

    esp_err_t nvs_err = nvs_flash_init();
    if (nvs_err == ESP_ERR_NVS_NO_FREE_PAGES || nvs_err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    } else {
        ESP_ERROR_CHECK(nvs_err);
    }

    HardwareHandles hw_handles = SystemController::init_hardware();
    
    // Driver injection points
    static Bq27441 gasgauge_driver(hw_handles.i2c0_port);
    static GasgaugeService gasgauge_service(gasgauge_driver);
    static SystemState system_state;

    static LedDriver led_driver(hw_handles.led_rmt_channel, hw_handles.led_rmt_encoder);
    static NixieDriver nixie_driver;

    static AudioDriver audio_driver(hw_handles.audio_uart_port);
    static GpioPowerSwitch power_switch_driver;
    // Temporary v091 rework only: HUSB238 SDA/SCL are wired to I2C1.
    // V092 puts HUSB238 back on I2C0 with BQ25601 and BQ27441.
    static Husb238 husb238(hw_handles.i2c1_port);
    static Bq25601 charger_driver(hw_handles.i2c0_port);

    bool gasgauge_ready = false;
    if (!i2c_debug::kDisableGasgauge) {
        GasgaugeDeviceInfo info;
        if (gasgauge_service.probe_device_info(info) && gasgauge_service.is_ready()) {
            if (gasgauge_service.configure_capacity(GasgaugeService::kDefaultCapacityMah, false)) {
                gasgauge_ready = true;
                ESP_LOGI(kLogTag, "Gasgauge probed and capacity configured");
            } else {
                ESP_LOGW(kLogTag, "Gasgauge probe OK but capacity configure failed");
            }
        } else {
            ESP_LOGW(kLogTag, "Gasgauge probe failed at boot; SystemController will retry");
        }
    } else {
        ESP_LOGW(kLogTag, "Gasgauge disabled");
    }

    static DisplayDaemon display_daemon(nixie_driver, led_driver, system_state);
    static PowerController power_controller(power_switch_driver, &husb238);

    system_state.load();
    ClockSettings boot_settings = SystemState::defaults();
    system_state.get_settings(&boot_settings);

    static AudioDaemon audio_daemon(audio_driver, power_controller, boot_settings.volume);
    static ChargerController charger_controller(charger_driver);
    static SystemController system_controller(display_daemon, audio_daemon, system_state,
                                              i2c_debug::kDisableGasgauge ? nullptr : &gasgauge_service,
                                              gasgauge_ready,
                                              &charger_controller);
    display_daemon.set_system_queue(system_controller.get_queue());
    static WifiManager wifi_manager;
    static InputDaemon input_daemon(system_controller, &wifi_manager);

    ClockSettings settings;
    system_state.get_settings(&settings);
    system_controller.apply_settings(settings, nullptr);

    static CliDaemon cli_daemon(system_controller, charger_controller, gasgauge_service,
                                power_controller, system_state, audio_daemon);
    static WebServer web_server(system_controller, system_state, audio_daemon, wifi_manager);
    static NtpScheduler ntp_scheduler(wifi_manager, system_state);

    static Ltr303 *ltr303 = nullptr;
    static AlsDaemon *als_daemon = nullptr;
    if (!i2c_debug::kDisableALS && hw_handles.i2c1_port < I2C_NUM_MAX) {
        static Ltr303 ltr303_instance(hw_handles.i2c1_port);
        ltr303 = &ltr303_instance;
        static AlsDaemon als_daemon_instance(*ltr303, display_daemon, system_state);
        als_daemon = &als_daemon_instance;
    }

    ESP_LOGI(kLogTag, "Starting Daemons...");
    // BQ25601 powers up with VAC OVP at 5.5V. Confirm the 14V step, which is
    // what accepts 12V, before HUSB238 is allowed to leave the default 5V PDO.
    if (!charger_controller.init()) {
        ESP_LOGW(kLogTag, "BQ25601 init failed");
    }
    if (power_controller.init()) {
        if (charger_controller.input_ovp_allows_12v()) {
            power_controller.bring_up_hv();
        } else {
            power_controller.keep_default_5v(
                "BQ25601 OVP readback failed, 12V PDO not requested, staying at 5V, HV off");
        }
    }
    power_controller.set_dfplayer_enabled(true);
    vTaskDelay(pdMS_TO_TICKS(50));

    if (!i2c_debug::kDisablePca9685I2c) {
        nixie_driver.nixie_scan_start(hw_handles.i2c0_port);
    } else {
        ESP_LOGW(kLogTag, "PCA9685 I2C disabled (nixie scan not started)");
    }

    display_daemon.start();
    audio_daemon.start();
    system_controller.start();
    // system_controller is function-local static; do not capture it.
    wifi_manager.set_config_callbacks(
        [](uint16_t code) { system_controller.enter_wifi_config_ui(code); },
        []() { system_controller.on_wifi_config_client_connected(); },
        []() { system_controller.exit_wifi_config_ui(); });
    wifi_manager.set_ntp_apply_callback([](time_t utc) {
        SystemMessage msg = {};
        msg.event = SystemEvent::RTC_UPDATE;
        msg.data.rtc_utc = utc;
        return xQueueSend(system_controller.get_queue(), &msg, pdMS_TO_TICKS(200)) == pdTRUE;
    });
    wifi_manager.start();
    ntp_scheduler.start();
    input_daemon.start();
    if (ltr303 != nullptr && als_daemon != nullptr) {
        if (ltr303->init()) {
            als_daemon->apply_stored_sensor_gain();
            als_daemon->start();
        } else {
            ESP_LOGW(kLogTag, "LTR-303 probe failed; ALS daemon not started");
        }
    } else if (i2c_debug::kDisableALS) {
        ESP_LOGW(kLogTag, "ALS disabled");
    }
    vTaskDelay(pdMS_TO_TICKS(100));
    cli_daemon.start();
    vTaskDelay(pdMS_TO_TICKS(100));
    web_server.start();
    vTaskDelay(pdMS_TO_TICKS(100));

    ESP_LOGI(kLogTag, "System Running.");

    vTaskDelete(nullptr);
}
