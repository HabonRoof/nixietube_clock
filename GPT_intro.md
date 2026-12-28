# Nixie Clock 專案交接說明（給 ChatGPT）

## 2026-12-28 — V092 checkpoint（後續優先閱讀）

本文件下方為原 Cursor 交接歷史。最新工作副本改名為 `hardware/main_board_v092/` 與 `hardware/display_board_in4_v092/`，板上版本絲印同步 V0.9.2；歷史 V091 原始目錄不動。這次尚未 commit/push，韌體未變更。

- 顯示板 J1/J3 X 軸均 +0.25 mm，其他元件位置及旋轉維持；R1/R2 改貼裝，LED 更新 C52917434，C2/R63/U5 料號及接頭 BOM、絲印等一致。
- HV-to-LV 規則外層 0.4 mm、內層 0.35 mm；HV-to-GND 鋪銅原規則 0.6 / 0.4 mm 保留。重繞局部走線、移動過孔，/N1_B2 與 /N5_B0 的長距離 In2 路徑改至 F.Cu，D45-DOUT 局部增加兩顆過孔換層。完整檢查 42 → 14 → 2 → 0 clearance errors。主板 Q1/R5/R7 移除，Gate NC，VBUS 直連。
- 主板、顯示板皆在 KiCad 10.0.8 暫存副本重填鋪銅後：0 DRC errors、0 unconnected、0 schematic parity。保留 KiCad 9 格式，必須在 KiCad 9 與完整元件庫重新鋪銅、儲存並做正式檢查。主板有 206 warnings（含 194 library footprint warnings）；顯示板 196 library footprint warnings。主板 ERC 仍有 4 項既有 power pin not driven errors；顯示板 ERC 僅 library/footprint warnings。
- 下一階段：顯示板 5 V 去耦及全板電源主幹尚未完成；J1 5V 入口已加寬、增兩顆並聯過孔。Q1 移除後 VBUS 標稱總電容 34 µF，需確認 USB-C inrush、回灌、Hard Reset 與規格符合性。DRC 通過不等於可下單或實機安全驗證通過。

---


請先讀完這份文件，再開始修改。回覆請用繁體中文。

這份文件記錄 2026-12-28 時 V0.9.3 硬體改版的狀態。路徑都相對於 repo 根目錄，分支是 `dev/v091`。若檔案內容和這份說明不一致，以實際檔案為準，並先指出差異。

## 1. 專案概要

ESP32-S3 輝光管時鐘，分成主板和顯示板兩塊 PCB。韌體使用 PlatformIO + ESP-IDF，預設環境是 `esp32_s3_nixie`。

| 用途 | 位置 |
| --- | --- |
| 主板工作副本 V0.9.3 | `hardware/main_board_v093/` |
| IN-4 顯示板工作副本 V0.9.3 | `hardware/display_board_in4_v093/` |
| 原始主板（不要改） | `hardware/main_board/` |
| 原始顯示板（不要改） | `hardware/display_board_in4/` |
| 元件規格書 | `doc/datasheet/`，包含 `in4_datasheet.pdf` |
| 韌體說明與 GPIO 腳位表 | `README.md` |
| 輝光管驅動 | `src/nixie_driver.cpp` |
| 顯示板類型判斷 | `lib/include/display_board_config.h`、`lib/drivers/display_board/display_board_config.cpp` |

開機時由 GPIO8（ADC1 CH7）讀取 `DISPLAY_TYPE`：0 V 是 IN-4 六管，1.65 V 是 IN-14 八管，3.3 V 是 IN-14 六管。這塊 IN-4 板用 R63 0Ω 把 `DISPLAY_TYPE` 接地，R64（接 +3V3）是 DNP。

## 2. 必須遵守的限制

1. 只修改 `_v093` 工作副本。原始的 `hardware/main_board/` 和 `hardware/display_board_in4/` 保持不動。
2. 鎖定的零件和板框不可移動或旋轉。
   - 主板鎖定：J1、J3、J4、SW1–SW3、H1–H4。
   - 顯示板鎖定：J1 在 (145, 167)，J3 在 (216, 136) 旋轉 -90°，H1 (108, 171)、H2 (108, 131)、H3 (252, 171)、H4 (252, 131)。
3. 主板的元件只能放在背面 B.Cu。正面只允許原本就在那裡的 J3、J4、SW1–SW3 和固定孔。
4. 顯示板兩面都有元件。正面 F.Cu 是輝光管 N1–N6、48 顆 LED、光感測器 U5 和 C2、C7；其餘大多在背面 B.Cu。
5. 輝光管驅動方式暫時不要動，使用者正在另外研究。不要改掃描方式、掃描頻率、blank 位址、陽極或陰極限流電阻、高壓設定值，以及 `~{OE}` 的 blanking 用法。
6. 高壓約 174 V。改走線時要維持高壓間距。
7. 不要自行 commit 或 push，除非使用者明確要求。
8. 修改 KiCad 檔案前先備份，並確認該專案沒有在 KiCad 中開啟。

## 3. 工具與檢查

硬體用 KiCad 9 編輯（原本使用 9.0.6）。料號欄位名稱是 `LCSC PN`，生產檔由 Fabrication Toolkit 產生。

改完 PCB 後，先在 KiCad 裡重填鋪銅（B 鍵）並存檔，再執行：

```bash
kicad-cli pcb drc --schematic-parity --severity-all --format json -o drc.json display_board_in4.kicad_pcb
kicad-cli sch erc --severity-all --format json -o erc.json display_board_in4.kicad_sch
```

KiCad 9 的 `kicad-cli pcb drc` 不會重填鋪銅。若用 Python 的 `pcbnew.ZONE_FILLER`，板子所在目錄要有同名的 `.kicad_pro` 和 `.kicad_dru`，自訂規則才會生效。

目前的基準結果：

- 主板：DRC 0 錯誤、0 未連接、0 parity。ERC 有 51 項原本就存在的項目。
- 顯示板：DRC 20 個 warning（封裝庫問題、R35 絲印重疊）、0 未連接、2 個 parity warning（J1、J3 的 exclude-from-BOM 不一致）。ERC 有 12 個 N1–N6 的元件庫 warning。

## 4. 兩板接頭對應

兩組都是 2.0 mm 間距 2x5。主板是排針 C42385473，顯示板是 SMD 排母 HC-PM200-4.3H-2x5PS（C22373873）。排母規格為每腳 1.5 A、耐電壓 AC 500 V。

### 主板 J3 對 顯示板 J1

| Pin | 主板 J3 | 顯示板 J1 |
| --- | --- | --- |
| 1 | I2C0_SDA | I2C0_SDA |
| 2 | +3V3 | +3V3 |
| 3 | I2C0_SCL | I2C0_SCL |
| 4 | ~{NIXIE_OE} | ~{OE} |
| 5 | I2C1_SDA | I2C1_SDA |
| 6 | RGB_LED_5V | DI |
| 7 | I2C1_SCL | I2C1_SCL |
| 8 | GND | GND |
| 9 | +5V | +5V |
| 10 | +5V | +5V |

### 主板 J4 對 顯示板 J3

| Pin | 主板 J4 | 顯示板 J3 |
| --- | --- | --- |
| 1 | DISPLAY_TYPE_IN | DISPLAY_TYPE |
| 2 | T0_E | ANODE1 |
| 3 | GND | GND |
| 4 | T1_E | ANODE2 |
| 5 | T7_E | 空接（對接後帶高壓） |
| 6 | T2_E | ANODE3 |
| 7 | T6_E | 空接（對接後帶高壓） |
| 8 | T3_E | ANODE4 |
| 9 | T5_E | ANODE6 |
| 10 | T4_E | ANODE5 |

## 5. 主板 V0.9.3 已完成的修改

改版起因是高壓啟動時 BQ25601 損壞。

電源路徑：USB-C J1 → D5 → Q1（HUSB238 U3 控制）→ VBUS。VBUS 供給 U5 BQ25601 和 U12 TPS2121 的 IN1。U12 的 IN2 接 U10 TPS61022 的 +5V。U12 輸出 → U13 TPS22810（HV_EN，GPIO15）→ HV_PWR+ → LM5155 升壓 → `/HV_boost/PWR_HV+`，約 174 V。

疊構與接地：

- 四層板：F.Cu / 0.1 mm / In1.Cu / 1.24 mm / In2.Cu / 0.1 mm / B.Cu。
- 移除 NT1–NT3，所有地合併成同一個 GND。
- B.Cu 放元件，In2.Cu 是完整地平面且沒有走線，In1.Cu 走電源和訊號，F.Cu 走訊號並補地。

充電與輸入：

- C6 改為 10µF/50V 1206，並聯 C35 100nF/50V，緊貼 PMID。
- D5 改為 SMF13A。C19 改為 22µF/25V。
- U12 IN1 加 C36，U13 VIN 加 C37，都是 10µF/25V。

高壓升壓：

- 輸入電容為 C25、C38 10µF/25V、C39 47µF/25V 電解和 C40 100nF。U15 BIAS 加 C41 100nF。
- C29、C30 為 220pF C0G。C26 為 2.2µF 陶瓷電容，軟啟動約 220 ms。
- R80、R81 改 1206，R82 為 5.76kΩ，輸出約 174 V。R77 改 4.7Ω，C33 改 100nF/250V。
- 預留 DNP 的 RC 緩衝 C42 100pF/250V 和 R86 100Ω。
- 移除 U9、R73、R83。
- UVLO 約 10.1 V 開啟、9.1 V 關閉，配合韌體只在 12V PD 時開高壓。若要用電池經 5V 供高壓，需改回 50k/25k。

高壓規則：`main_board.kicad_pro` 有 HV 和 HV_MUX net class，`main_board.kicad_dru` 設定外層高壓對鋪銅 0.8 mm、HV_MUX 對鋪銅 0.5 mm、內層對地平面 0.4 mm，以及 `HV_BOOST` 區域內 0.8 mm。

其他電源與訊號：

- C13、C15 改為 10µF/25V 陶瓷電容，5V 輸出加 C43 22µF/10V。
- R85、R87、R88 是 HV_EN、DF_EN、5V_MODE 的 100kΩ 下拉。R89 是 NIXIE_OE 的 10kΩ 上拉。
- I2C0 上拉 R22、R23 為 4.7kΩ，I2C1 上拉 R20、R21 為 2.2kΩ。
- U2（CP2102N）加 C44 100nF。
- DFPlayer RX 串 R90 1kΩ，VCC 加 C45 100µF 和 C46 100nF。
- WS2812 資料線經 U17 SN74AHCT1G125 轉成 5V，再串 R91 330Ω 到 J3.6。
- R76 上拉到 +3V3，BAT_LOW 改到 GPIO14，GPIO3 空接。
- DISPLAY_TYPE 改到 GPIO8，加 R92 1kΩ 和 C48 100nF 濾波。BTN_0 改到 GPIO21，GPIO19 空接。
- J3.9 和 J3.10 為 +5V，J3.8 為 GND。

目前主板最大編號是 C48、R92、U17。

## 6. 韌體已完成的修改

- `sdkconfig.esp32_s3_nixie` 和 `sdkconfig.defaults` 關閉 USB Serial/JTAG 次要主控台，因為 GPIO20 用作 VIN_ST。
- DISPLAY_TYPE 改用 GPIO8 / ADC1 CH7。
- `lib/include/button_config.h` 的 BTN_0 改為 GPIO21。
- `README.md` 的腳位表已同步。

這些韌體修改尚未編譯驗證。韌體現在對應 V0.9.3 腳位，燒到舊版主板時 BTN_0 和顯示板類型判斷會不正確。

## 7. 顯示板 V0.9.3 現況

檔案：`display_board_in4.kicad_sch`、`led_backlight_array.kicad_sch`、`display_board_in4.kicad_pcb`、`display_board_in4.kicad_pro`、`display_board_in4.kicad_dru`。

- 疊構和主板相同，四層都有走線和 GND 鋪銅。板框約 (64.95, 125.95) 到 (295.05, 176.05)。
- 預設 net class：clearance 0.2 mm，track 0.25 mm。板上過孔多為 0.6/0.3 mm。
- 6 支 IN-4（N1–N6），中心約在 x = 90、126、162、198、234、270。IN-4 的 pin 4 是陽極，pin 10 和 13 未使用，pin 7 是 NC。封裝焊盤依數字編號，A3 是陽極。
- 4 顆 PCA9685PW（U1–U4，I2C0 位址 0x40–0x43）。輸出直接驅動 60 顆 MMBTA42 的基極（`/Nx_By`），集極接陰極（`/Nx_Dy`），射極經 1kΩ 到 GND（`/Nx_Ey`）。
- U5 是 LTR-303ALS-01，接 I2C1。
- 48 顆 WS2812B-2020，每支管周圍 8 顆。
- 高壓網路：`ANODE1`–`ANODE6`、`/Nx_Dy`、J3 的 pin 5 和 7，以及 N1–N6 的所有焊盤。

已完成：

- U1–U4 各加 100nF（C3–C6），U5 加 100nF（C7）。C2–C7 全部在 +3V3 上。
- J1.9 和 J1.10 改為 +5V，J1.8 為 GND。
- 新增 `display_board_in4.kicad_dru`：GND 鋪銅對高壓銅箔外層退開 0.6 mm，內層 0.4 mm。
- 新增 110 顆 GND 縫合過孔，總數 224 顆，其中約 80 顆沿板邊排列。

## 8. 顯示板尚未完成的修改

以下項目使用者已同意修正，但 `hardware/display_board_in4_v093/` 裡都還沒改。

1. **高壓間距。** 陰極走線到低壓網路最近約 0.2 mm，例如 `/N5_D9` 到 Q50 基極、`/N3_D9` 到 I2C1_SDA 過孔、`/N5_D3` 到 +5V 過孔。目標是外層至少 0.4 mm、內層至少 0.35 mm。目前 `.kicad_dru` 只管 GND 鋪銅，走線和焊盤之間的間距需要另外檢查。
2. **陽極長距離並行。** ANODE2 和 ANODE3 在 In2 並行約 45 mm，ANODE6 和 `/N6_B2` 並行約 34 mm，ANODE1 和 `/N1_B2` 並行約 16 mm。可把陽極集中到 In2 靠上板邊的走廊，並把低壓線移開。
3. **DISPLAY_TYPE 疊在高壓上方。** B.Cu 上約 13 mm 正好在 In2 的 ANODE2 上方，中間只隔 0.1 mm。把兩者錯開。
4. **J3 pin 5、7。** 保持空接和隔離，並在電路圖註明對接後會帶主板 T7_E、T6_E 的高壓。
5. **+5V 去耦。** +5V 目前沒有任何電容。建議在 J1 旁放 22µF（0805，C45783）和 100nF（0402，C1525），並在每組燈環旁各放一顆 1µF（0603，C15849）。可從 C8 開始編號。
6. **+5V 供電路徑。** 全部電流只經過一顆 0.3 mm 過孔，之後是 0.5 mm 走線，到最遠 LED 約 0.2Ω。48 顆 LED 全白約 1.7 A。建議在 J1 旁加寬到約 1.0–1.2 mm、並聯多顆過孔，並沿下板邊在 In1 拉一條 +5V 主幹分接到各燈環。J1 只有一根 GND 腳，每腳額定 1.5 A，高亮度使用時韌體仍應限制總亮度。
7. **I2C0 上拉。** 主板 4.7kΩ 要帶 7 顆裝置，顯示板上走線約 160 mm，400 kHz 時上升沿可能太慢。把原本 DNP 的 R1、R2（2.2kΩ）改為貼裝，並聯後約 1.5kΩ。電路圖和 PCB 的 DNP 與 BOM 設定要一致。
8. **絲印。**
   - J1 旁的 `5V / GND / GND / SCL / SDA` 對應 pin 9、7、5、3、1，應改成 5V、I2C1_SCL、I2C1_SDA、I2C0_SCL、I2C0_SDA。
   - J3 旁的 `GND / GND / GND / X / A6` 對應 pin 1、3、5、7、9，應改成 DISPLAY_TYPE、GND、HV、HV、A6。
9. **料號。**
   - WS2812B-2020（C965555）在 JLCPCB 缺貨。可換成 WS2812B-2020-V6（C52917434），腳位同為 1 DO、2 GND、3 DI、4 VDD，同為 2020 封裝、800 kHz。
   - C2 在電路圖是 C15849，PCB 是 C5199872，兩者都是 1µF/50V 0603，統一成其中一個。
10. **收尾。** 重填鋪銅，跑 DRC 和 ERC，確認沒有新增錯誤或未連接，並確認鎖定零件位置不變。

### 需要使用者決定：接頭偏移 0.25 mm

以固定孔為基準，主板 J3、J4 的焊盤中心相對固定孔是 x = 37.25、108.25 mm，顯示板 J1、J3 是 x = 37.0、108.0 mm，Y 方向一致。兩組接頭都有 0.25 mm 的 X 偏移。這些接頭都是鎖定零件，修改前必須先問使用者要移動哪一側。

## 9. 暫時不要動的驅動問題

- 顯示板 1kΩ 射極電阻和主板 9.1kΩ 陽極電阻都把峰值電流限制在約 2.6 mA。韌體以 1/6 佔空比輪流點亮，平均約 0.4 mA，低於 IN-4 的 2.5–3 mA。每根陰極都有獨立驅動，但 74HC238 一次只能選一根陽極。
- IN-4 起輝電壓最高 170 V，目前高壓約 174 V，餘裕很小。
- `src/nixie_driver.cpp` 中 `kAnodeScanHz = 1000`、`kAnodeBlankAddress = 7`，`anode_timer_callback()` 裡切換 `~{OE}` 的程式目前被註解掉。
- 74HC238 一直致能，blank 位址 7 會打開 T7。若接 8 管顯示板，會點亮第 8 管。
- 主板陽極開關的 470kΩ 和 9.1kΩ 是 0402，470kΩ 在關斷時可能承受接近 175 V。PNP 的 1MΩ 接在 B-C 之間。

## 10. 其他已知但尚未處理的事項

- `src/main.cpp` 第 61 行的 HUSB238 使用 `i2c1_port`，這是 v091 改線用的設定。V0.9.3 硬體上 HUSB238 在 I2C0，上新板前要改成 `i2c0_port`，否則高壓不會啟動。
- BQ27441 在 400 kHz 下建議一次寫一個位元組，`bq27441.cpp` 的 `i2c_write_word` 一次寫兩個位元組。
- 主板 In1 上的 T1、T2 經過 L4 的 SW 節點下方，中間隔著 In2 地平面，風險低。
- LM5155 補償網路沿用原值，新板需量測負載跳變。
- 料件庫存：TPS61022（C2071784）當時缺貨，Q1（C556450）、FDS2734 和 L3 庫存偏低。下單前重新確認。
- 新板首次上電先不接顯示板，量 3.3V、5V 和 PMID 波形，再開高壓確認輸出和切換節點振鈴。

## 11. 建議的下一步

1. 備份 `hardware/display_board_in4_v093/`。
2. 修改電路圖：R1、R2 貼裝，新增 +5V 電容，更新 LED 料號，統一 C2 料號，加上 J3 pin 5、7 註記。
3. 修改 PCB：陽極走線、高壓間距、DISPLAY_TYPE、+5V 供電與去耦、絲印和料號。
4. 重填鋪銅並跑 DRC、ERC。
5. 向使用者回報結果。

## 12. 協作方式

- 用繁體中文，先講結論再講依據。
- 不確定的腳位、料號或數值先查檔案。
- 一次處理一個主題，修改後說明改了哪些檔案和元件。
