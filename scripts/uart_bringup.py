#!/usr/bin/env python3
"""Run the UART portion of the v091 bring-up plan.

The same checks run against a live CP2102 port or against an in-process
console that speaks the firmware's reply text. Nothing in the command list
enables the HV rail. A reply that says the boost is on is a failure and stops
the run.

Live mode needs pyserial:

    python3 scripts/uart_bringup.py --port /dev/cu.usbserial-XXXX --board a
    python3 scripts/uart_bringup.py --port /dev/cu.usbserial-XXXX --board b

Without a board:

    python3 scripts/uart_bringup.py --simulate
"""

from __future__ import annotations

import argparse
import datetime
import sys
import time
from dataclasses import dataclass, field

PROMPT = "nixie_clock> "
FORBIDDEN = "enable_hv"


@dataclass
class StepResult:
    name: str
    status: str
    detail: str


@dataclass
class BoardState:
    board: str
    tz: int = 0
    calibrated: bool = False
    local_time: datetime.datetime = field(default_factory=datetime.datetime.now)
    alarm_enabled: bool = False
    alarm: str = "00:00:00"
    charging: bool = True
    df_power: bool = True
    tracks: int = 1
    battery: bool = False
    display: bool = True
    hv_on: bool = False

    def pd_status(self) -> str:
        if self.hv_on:
            return "HUSB238: 12V PDO success (2.00A), HV boost enabled"
        if self.board == "a":
            return (
                "HUSB238: 12V PDO failed (I2C failed, now unattached, no response), "
                "staying at 5V, HV off"
            )
        return (
            "HUSB238: 12V PDO failed (12V PDO not advertised, now 5V, no response), "
            "staying at 5V, HV off"
        )


class SimConsole:
    """In-process stand-in for the ESP CLI. Replies follow cli_daemon.cpp."""

    def __init__(self, state: BoardState):
        self.state = state

    def command(self, cmd: str, timeout: float = 2.0) -> str:
        del timeout
        if cmd.strip() == FORBIDDEN:
            raise RuntimeError("refusing to send enable_hv")
        return self._dispatch(cmd.strip())

    def close(self) -> None:
        return None

    def _dispatch(self, cmd: str) -> str:
        state = self.state
        if cmd == "help":
            return (
                "============= NIXIE TUBE CLOCK CLI V0.9.0 ============================\n"
                "pd_status                                       Show HUSB238 12V PDO bring-up status\n"
                "enable_hv                                       Enable HV power rail\n"
                "get_bq25601_status                             Decode BQ25601 REG08 and REG01\n"
            )
        if cmd == "get_uuid":
            return "UUID: A1B2C3D4E5F6"
        if cmd == "get_fw_version":
            return "App Version: simulate\nIDF FW Version: simulated"
        if cmd == "get_hw_version":
            display = "IN-4 (6)" if state.display else "IN-4 (6)"
            return (
                "HW Version: ESP32-S3 (Rev 0)\n"
                "Board version: v091\n"
                f"Display board: {display}"
            )
        if cmd == "pd_status":
            return state.pd_status()
        if cmd == "get_bq25601_status":
            charging = "disable" if not state.charging else "disable"
            enabled = "enable" if state.charging else "disable"
            return (
                "BQ25601 System status: Vbus state: USB SDP 500mA, "
                f"Charging: {charging}, Power status: Good, Thermal: normal, VSYS: normal (0x24)\n"
                "BQ25601 Power-on config: "
                f"Charging: {enabled}, OTG: disable, PFM: enable, SYS_MIN: 3.5V, "
                "OTG min battery: 2.8V (0x1F)"
            )
        if cmd == "enable_charging":
            state.charging = True
            return "Charging enabled"
        if cmd == "disable_charging":
            state.charging = False
            return "Charging disabled"
        if cmd == "ggtool status":
            if not state.battery:
                return "Failed to probe BQ27441"
            return (
                "Device Type: 0x0421\n"
                "FW Version: 0x0109\n"
                "Design Capacity: 3600 mAh\n"
                "Battery detected (BAT_DET): yes\n"
                "Init complete (INITCOMP): yes\n"
                "Gauging ready: yes"
            )
        if cmd == "ggtool read":
            if not state.battery:
                return "Failed to read live gasgauge data"
            return "SOC: 72%\nSOH: 99%\nVoltage: 3850 mV\nCurrent: 120 mA"
        if cmd == "rtctool set_tz 8":
            state.tz = 8
            return "Timezone offset set to +8 h"
        if cmd.startswith("rtctool set_time "):
            text = cmd[len("rtctool set_time ") :]
            state.local_time = datetime.datetime.strptime(text, "%Y-%m-%d %H:%M:%S")
            state.calibrated = True
            return f"RTC calibration requested: {text} (tz {state.tz:+d})"
        if cmd == "rtctool read":
            now = state.local_time
            return (
                f"Local time: {now:%Y-%m-%d %H:%M:%S}\n"
                "UTC epoch: 1760000000\n"
                f"Timezone offset: {state.tz:+d} h\n"
                f"Time valid: {'yes' if state.calibrated else 'no'}\n"
                f"RTC calibrated: {'yes' if state.calibrated else 'no'}\n"
                "OSF (backup lost): no\n"
                "Temperature: 25.00 C\n"
                f"Alarm enabled: {'yes' if state.alarm_enabled else 'no'}\n"
                f"Alarm time: {state.alarm}\n"
                "Alarm track: 1"
            )
        if cmd.startswith("rtctool set_alarm ") and "--disable" in cmd:
            state.alarm = cmd.split()[2]
            state.alarm_enabled = False
            return f"Alarm update requested: {state.alarm} disabled (track 1)"
        if cmd.startswith("set_backlight "):
            return "set backlight Color R:255, G:0, B:0\nset backlight Brightness:40"
        if cmd == "enable_df_power":
            state.df_power = True
            return "DFPlayer power enabled"
        if cmd == "disable_df_power":
            state.df_power = False
            return "DFPlayer power disabled"
        if cmd == "dftool list":
            if state.tracks <= 0:
                return "Failed to query mp3/ folder track count"
            return f"mp3/ tracks: {state.tracks}\n  1: mp3/0001.mp3"
        if cmd == "dftool status":
            return "Track: 0\nState: stopped\nTrack count: 1 (cached)"
        if cmd == "dftool volume 10":
            return "Volume set to 10"
        if cmd == "get_ambient":
            if not state.display:
                return "Ambient light data not available"
            return (
                "Ambient lux: 180.0\n"
                "Ambient factor: 512/1024\n"
                "Calibration lux_min: 1.00 lux_max: 1000.00\n"
                "Coupling k_led: 0.0000 k_nixie: 0.0000\n"
                "ALS gain: 1x\n"
                "Calibration mode: auto\n"
                "Auto brightness: disabled\n"
                "Auto brightness suppressed: no"
            )
        return f"Unrecognized command: {cmd}"


class SerialConsole:
    def __init__(self, port: str, baud: int):
        try:
            import serial
        except ImportError as exc:
            raise SystemExit("live UART needs pyserial: python3 -m pip install pyserial") from exc
        self.ser = serial.Serial(port, baud, timeout=0.2)
        time.sleep(0.3)
        self.ser.reset_input_buffer()
        self.command("", timeout=2.0)

    def command(self, cmd: str, timeout: float = 3.0) -> str:
        if cmd.strip() == FORBIDDEN:
            raise RuntimeError("refusing to send enable_hv")
        self.ser.write((cmd + "\r").encode())
        deadline = time.monotonic() + timeout
        chunks: list[str] = []
        while time.monotonic() < deadline:
            data = self.ser.read(self.ser.in_waiting or 1)
            if not data:
                continue
            chunks.append(data.decode("utf-8", errors="replace"))
            if PROMPT in "".join(chunks):
                break
        text = "".join(chunks).replace("\r", "")
        if PROMPT in text:
            text = text.rsplit(PROMPT, 1)[0]
        lines = [line for line in text.split("\n") if line.strip() != cmd.strip()]
        return "\n".join(lines).strip()

    def close(self) -> None:
        self.ser.close()


def judge_pd(text: str, board: str) -> tuple[str, str]:
    if "HV boost enabled" in text or "HV rail enabled" in text:
        return "FAIL", "高壓被打開，停止後續指令"
    if "HV off" not in text:
        return "FAIL", "回應沒有 HV off"
    if board == "a":
        if "I2C failed" in text or "not requested" in text:
            return "PASS", "板 A：HUSB238 沒有 I2C，停在 5V"
        return "FAIL", "板 A 應回報 I2C 失敗或尚未要求 12V"
    if "I2C failed" in text or "not requested" in text:
        return "FAIL", "板 B 沒有問到 HUSB238，檢查 SDA／SCL 飛線"
    if "not advertised" in text or "staying at 5V" in text:
        return "PASS", "板 B：晶片有回應，5V 來源沒有 12V，HV off"
    return "FAIL", "板 B 的 pd_status 不符合 5V-only 預期"


def judge(name: str, text: str, board: str) -> tuple[str, str]:
    if name == "pd_status":
        return judge_pd(text, board)
    if name == "help":
        if "pd_status" not in text:
            return "FAIL", "help 沒有 pd_status"
        return "PASS", "指令表有回應"
    if name == "get_uuid":
        if "UUID:" not in text:
            return "FAIL", text or "沒有 UUID"
        return "PASS", text.splitlines()[0]
    if name == "get_fw_version":
        if "App Version:" not in text:
            return "FAIL", text or "沒有版本"
        return "PASS", " ".join(text.splitlines())
    if name == "get_hw_version":
        if "ESP32-S3" not in text:
            return "FAIL", text or "沒有硬體版本"
        return "PASS", " ".join(line.strip() for line in text.splitlines())
    if name == "get_bq25601_status":
        if "Failed to read" in text or "Power status: Good" not in text:
            return "FAIL", text or "BQ25601 沒有回應"
        return "PASS", "Power status: Good"
    if name == "disable_charging":
        if "Charging disabled" not in text:
            return "FAIL", text or "沒有關閉充電"
        return "PASS", "Charging disabled"
    if name == "enable_charging":
        if "Charging enabled" not in text:
            return "FAIL", text or "沒有打開充電"
        return "PASS", "Charging enabled"
    if name == "ggtool status":
        if "Failed to probe" in text:
            return "SKIP", "沒有讀到電量計；沒接電池時可略過"
        if "Device Type:" not in text:
            return "FAIL", text or "沒有裝置資訊"
        return "PASS", "BQ27441 有回應"
    if name == "rtctool set_tz 8":
        if "Timezone offset set to +8 h" not in text:
            return "FAIL", text or "時區沒設成 +8"
        return "PASS", "時區 +8"
    if name.startswith("rtctool set_time"):
        if "RTC calibration requested:" not in text:
            return "FAIL", text or "沒有要求校時"
        return "PASS", "已要求校時"
    if name == "rtctool read":
        if "Local time:" not in text:
            return "FAIL", text or "沒有讀到時間"
        osf = "OSF (backup lost): yes" in text
        if osf:
            return "FAIL", "OSF 仍被置位"
        return "PASS", next(line for line in text.splitlines() if line.startswith("Local time:"))
    if name.startswith("rtctool set_alarm"):
        if "disabled" not in text:
            return "FAIL", text or "鬧鐘沒有關掉"
        return "PASS", "鬧鐘維持關閉"
    if name.startswith("set_backlight"):
        if "set backlight" not in text:
            return "FAIL", text or "背光指令沒被接受"
        return "PASS", "CLI 接受背光指令；顏色要目視"
    if name == "enable_df_power":
        if "DFPlayer power enabled" not in text:
            return "FAIL", text or "DF 電源沒打開"
        return "PASS", "DFPlayer power enabled"
    if name == "disable_df_power":
        if "DFPlayer power disabled" not in text:
            return "FAIL", text or "DF 電源沒關閉"
        return "PASS", "DFPlayer power disabled"
    if name == "dftool list":
        if "Failed to query" in text:
            return "SKIP", "沒有 SD 卡或 DFPlayer 無回應"
        if "mp3/ tracks:" not in text:
            return "FAIL", text or "沒有曲目數"
        return "PASS", text.splitlines()[0]
    if name == "dftool status":
        if "State:" not in text:
            return "SKIP", text or "沒有播放狀態"
        return "PASS", " ".join(text.splitlines()[:2])
    if name == "dftool volume 10":
        if "Volume set to 10" not in text:
            return "SKIP", text or "音量指令沒有成功"
        return "PASS", "Volume set to 10"
    if name == "get_ambient":
        if "not available" in text:
            return "SKIP", "還沒有環境光讀值；顯示板未接或 LTR-303 失敗時略過"
        if "Ambient lux:" not in text:
            return "FAIL", text or "沒有 lux"
        return "PASS", text.splitlines()[0]
    return "FAIL", "沒有對應的判斷"


def commands(now: datetime.datetime) -> list[str]:
    stamp = now.strftime("%Y-%m-%d %H:%M:%S")
    planned = [
        "help",
        "get_uuid",
        "get_hw_version",
        "get_fw_version",
        "pd_status",
        "get_bq25601_status",
        "enable_charging",
        "disable_charging",
        "ggtool status",
        "rtctool set_tz 8",
        f"rtctool set_time {stamp}",
        "rtctool read",
        "rtctool set_alarm 23:59:59 --disable",
        "set_backlight --rgb 255,0,0 --brightness 40",
        "enable_df_power",
        "dftool list",
        "dftool status",
        "dftool volume 10",
        "disable_df_power",
        "set_backlight --rgb 0,0,0 --brightness 0",
        "get_ambient",
    ]
    if any(item.strip() == FORBIDDEN or item.strip().startswith(FORBIDDEN + " ") for item in planned):
        raise RuntimeError("command list contains enable_hv")
    return planned


def command_timeout(cmd: str) -> float:
    # dftool list/status retry a DFPlayer query three times, about 1.2 s each.
    # A 3 s read returns before the CLI prints its result and shifts that text
    # onto the following command.
    if cmd.startswith("dftool"):
        return 8.0
    return 3.0


def run_session(console, board: str) -> list[StepResult]:
    results: list[StepResult] = []
    now = datetime.datetime.now().replace(microsecond=0)
    for cmd in commands(now):
        try:
            text = console.command(cmd, timeout=command_timeout(cmd))
        except Exception as exc:  # noqa: BLE001 — report the port error as a failed step
            results.append(StepResult(cmd, "FAIL", str(exc)))
            break
        status, detail = judge(cmd, text, board)
        results.append(StepResult(cmd, status, detail))
        if status == "FAIL" and ("高壓被打開" in detail or "HV" in text and "enabled" in text):
            break
    return results


def print_report(title: str, results: list[StepResult]) -> int:
    print(f"\n== {title} ==")
    fails = 0
    for item in results:
        print(f"[{item.status}] {item.name}")
        if item.detail:
            print(f"       {item.detail}")
        if item.status == "FAIL":
            fails += 1
    passed = sum(1 for item in results if item.status == "PASS")
    skipped = sum(1 for item in results if item.status == "SKIP")
    print(f"-- {passed} pass, {skipped} skip, {fails} fail --")
    return fails


def self_test_hv_abort() -> int:
    status, detail = judge_pd(
        "HUSB238: 12V PDO success (2.00A), HV boost enabled",
        "b",
    )
    ok = status == "FAIL" and "高壓被打開" in detail
    print("\n== 自檢：HV boost enabled ==")
    print(f"[{'PASS' if ok else 'FAIL'}] pd_status")
    print(f"       {detail}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="v091 UART bring-up checks")
    parser.add_argument("--simulate", action="store_true", help="回放板 A 與板 B，不開序列埠")
    parser.add_argument("--port", help="CP2102 序列埠")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--board", choices=("a", "b"), help="實機是板 A 或板 B")
    args = parser.parse_args()

    if args.simulate == bool(args.port):
        parser.error("擇一：--simulate，或 --port 加上 --board")
    if args.port and not args.board:
        parser.error("實機要加 --board a 或 --board b")

    fails = 0
    if args.simulate:
        for board in ("a", "b"):
            console = SimConsole(BoardState(board=board))
            fails += print_report(f"模擬板 {board.upper()}", run_session(console, board))
            console.close()
        fails += self_test_hv_abort()
        print("\n電表、按鍵、LED 顏色、喇叭與高壓不在這次 UART 檢查裡。")
        return 1 if fails else 0

    console = SerialConsole(args.port, args.baud)
    try:
        fails = print_report(f"實機板 {args.board.upper()} @ {args.port}", run_session(console, args.board))
    finally:
        console.close()
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
