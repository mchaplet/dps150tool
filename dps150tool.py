#!/usr/bin/env python3
"""
dps150tool.py - Python equivalent of dps150tool.c

Copyright (c) 2025 Sven Kreiensen
All rights reserved.

You can use this software under the terms of the MIT license
(see LICENSE.md).

Control tool for the FNIRSI DPS150PD programmable DC power supply.
"""

import argparse
import struct
import sys
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:
    print(
        "Error: pyserial is required. Install it with: pip install pyserial",
        file=sys.stderr,
    )
    sys.exit(1)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SOFTWARE_VERSION = "1.0"

HEADER_INPUT = 0xF0
HEADER_OUTPUT = 0xF1
CMD_GET = 0xA1
CMD_SET = 0xB1
CMD_XXX_176 = 0xB0
CMD_XXX_193 = 0xC1

VOLTAGE_SET = 193
CURRENT_SET = 194
VOLTAGE_CURRENT_POWER_GET = 195
OUTPUT_ENABLE = 219
MODEL_NAME = 222
HARDWARE_VERSION = 223
FIRMWARE_VERSION = 224
METERING_ENABLE = 216
OVP = 209
OCP = 210

# Known USB VID/PID pairs for FNIRSI DPS150PD
# VID 0x2E3C = FNIRSI, PID 0x5740 = virtual COM port (CDC)
DPS150_VID = 0x2E3C
DPS150_PID = 0x5740

DEFAULT_DEVICE = "/dev/ttyUSB0"

# ---------------------------------------------------------------------------
# Port discovery
# ---------------------------------------------------------------------------


def list_all_ports() -> list:
    """Return all available serial ports as ListPortInfo objects."""
    return sorted(serial.tools.list_ports.comports(), key=lambda p: p.device)


def find_dps150_ports() -> list:
    """Return ports whose VID/PID match the DPS150PD."""
    return [p for p in list_all_ports() if p.vid == DPS150_VID and p.pid == DPS150_PID]


def print_available_ports(highlight_vid: int = None, highlight_pid: int = None) -> None:
    """Print a human-readable table of all available serial ports.

    Ports matching *highlight_vid* / *highlight_pid* are marked with '***'.
    """
    ports = list_all_ports()
    if not ports:
        print("  (no serial ports found)", file=sys.stderr)
        return

    fmt = "  {mark:<4} {device:<10} {vid:<8} {pid:<8} {desc}"
    print(
        fmt.format(mark="", device="Port", vid="VID", pid="PID", desc="Description"),
        file=sys.stderr,
    )
    print("  " + "-" * 72, file=sys.stderr)
    for p in ports:
        vid_str = f"0x{p.vid:04X}" if p.vid is not None else "–"
        pid_str = f"0x{p.pid:04X}" if p.pid is not None else "–"
        is_target = p.vid == highlight_vid and p.pid == highlight_pid
        mark = "***" if is_target else ""
        desc = p.description or "–"
        if p.serial_number:
            desc += f"  [SN: {p.serial_number}]"
        print(
            fmt.format(mark=mark, device=p.device, vid=vid_str, pid=pid_str, desc=desc),
            file=sys.stderr,
        )

    if highlight_vid is not None:
        print(
            f"\n  *** = DPS150PD candidate  "
            f"(VID=0x{highlight_vid:04X} PID=0x{highlight_pid:04X})",
            file=sys.stderr,
        )


def auto_detect_device(debug: bool = False) -> str | None:
    """Return the port name of the first DPS150PD found, or None."""
    candidates = find_dps150_ports()
    if candidates:
        port = candidates[0].device
        if debug:
            print(f"[auto-detect] DPS150PD found on {port}", file=sys.stderr)
        return port
    return None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def is_bit_set(value: int, bit: int) -> bool:
    """Return True if *bit* (0-based) is set in *value*."""
    return (value & (1 << bit)) != 0


def print_printable_string(label: str, data: bytes) -> None:
    """Print only printable ASCII characters from *data*, preceded by *label*."""
    printable = "".join(chr(b) for b in data if 0x20 <= b <= 0x7E)
    print(f"{label}{printable}")


# ---------------------------------------------------------------------------
# Serial helpers
# ---------------------------------------------------------------------------


def open_serial(device: str, debug: bool = False) -> serial.Serial:
    """Open and configure the serial port at 115200 8N1.

    If the port is not found, list all available ports (highlighting any
    DPS150PD candidates) and exit with a helpful error message.
    """
    try:
        ser = serial.Serial(
            port=device,
            baudrate=115200,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.5,
        )
        return ser
    except serial.SerialException as exc:
        print(f"\nError: cannot open serial port '{device}': {exc}", file=sys.stderr)
        print("\nAvailable serial ports:", file=sys.stderr)
        print_available_ports(highlight_vid=DPS150_VID, highlight_pid=DPS150_PID)

        # Suggest the right port if we can identify one
        candidates = find_dps150_ports()
        if candidates:
            suggestion = candidates[0].device
            print(
                f"\nHint: DPS150PD detected on {suggestion}. Try:  -d {suggestion}",
                file=sys.stderr,
            )
        else:
            print(
                "\nHint: no DPS150PD detected. Check the USB cable and "
                "that the device is powered on.",
                file=sys.stderr,
            )

        sys.exit(1)


def close_serial(
    ser: serial.Serial, disconnect: bool = True, debug: bool = False
) -> None:
    """Optionally send the disconnect command, then close the port."""
    if disconnect:
        send_command(ser, HEADER_OUTPUT, CMD_XXX_193, 0, b"", debug=debug)
    ser.close()


# ---------------------------------------------------------------------------
# Protocol
# ---------------------------------------------------------------------------


def send_command(
    ser: serial.Serial,
    c1: int,
    c2: int,
    c3: int,
    payload: bytes = b"",
    debug: bool = False,
) -> None:
    """Build and send a framed command.

    Frame layout:
        [c1] [c2] [c3] [len] [payload...] [checksum]
    where checksum = (c3 + len + sum(payload)) & 0xFF.
    """
    payload = bytes(payload)
    length = len(payload)
    checksum = (c3 + length + sum(payload)) & 0xFF

    frame = bytes([c1, c2, c3, length]) + payload + bytes([checksum])

    if debug:
        print("Sending: " + " ".join(f"{b:02X}" for b in frame))

    ser.write(frame)
    time.sleep(0.05)  # 50 ms – mirrors usleep(50000) in C


# ---------------------------------------------------------------------------
# High-level commands
# ---------------------------------------------------------------------------


def set_float_value(
    ser: serial.Serial, type_byte: int, value: float, debug: bool = False
) -> None:
    """Send a 4-byte little-endian IEEE-754 float value."""
    data = struct.pack("<f", value)
    send_command(ser, HEADER_OUTPUT, CMD_SET, type_byte, data, debug=debug)


def set_byte_value(
    ser: serial.Serial, type_byte: int, value: int, debug: bool = False
) -> None:
    """Send a single byte value."""
    send_command(ser, HEADER_OUTPUT, CMD_SET, type_byte, bytes([value]), debug=debug)


def enable_output(ser: serial.Serial, debug: bool = False) -> None:
    set_byte_value(ser, OUTPUT_ENABLE, 1, debug=debug)


def disable_output(ser: serial.Serial, debug: bool = False) -> None:
    set_byte_value(ser, OUTPUT_ENABLE, 0, debug=debug)


def set_ovp(ser: serial.Serial, state: int, debug: bool = False) -> None:
    set_byte_value(ser, OVP, state, debug=debug)


def set_ocp(ser: serial.Serial, state: int, debug: bool = False) -> None:
    set_byte_value(ser, OCP, state, debug=debug)


def get_model_name(ser: serial.Serial, debug: bool = False) -> None:
    send_command(ser, HEADER_OUTPUT, CMD_GET, MODEL_NAME, b"", debug=debug)


def get_hardware_version(ser: serial.Serial, debug: bool = False) -> None:
    send_command(ser, HEADER_OUTPUT, CMD_GET, HARDWARE_VERSION, b"", debug=debug)


def get_firmware_version(ser: serial.Serial, debug: bool = False) -> None:
    send_command(ser, HEADER_OUTPUT, CMD_GET, FIRMWARE_VERSION, b"", debug=debug)


def init_device(ser: serial.Serial, debug: bool = False) -> None:
    """Initialise communication with the power supply."""
    baudrate_index = 4  # 115200 baud
    send_command(ser, HEADER_OUTPUT, CMD_XXX_193, 0, bytes([1]), debug=debug)
    send_command(
        ser, HEADER_OUTPUT, CMD_XXX_176, 0, bytes([baudrate_index]), debug=debug
    )


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------


def receive_response(
    ser: serial.Serial, response_type: int, debug: bool = False
) -> None:
    """Read and parse one response frame from the device."""
    raw = ser.read(1024)

    if not raw:
        return

    buffer = list(raw)
    bytes_read = len(buffer)

    if debug:
        print("Received:")
        for b in buffer:
            if 0x20 <= b <= 0x7E:
                print(f"  {b:02X} ({b:03d}) '{chr(b)}'")
            else:
                print(f"  {b:02X} ({b:03d}) '?'")
        print()

    if bytes_read > 6 and buffer[0] == HEADER_INPUT and buffer[1] == CMD_GET:
        cmd_type = buffer[2]
        payload_len = buffer[3]
        payload = bytes(buffer[4 : 4 + payload_len])

        if cmd_type == VOLTAGE_SET:
            (value,) = struct.unpack_from("<f", payload, 0)
            print(f"Output Voltage: {value:.2f} V")

        elif cmd_type == CURRENT_SET:
            (value,) = struct.unpack_from("<f", payload, 0)
            print(f"Output Current: {value:.2f} A")

        elif cmd_type == VOLTAGE_CURRENT_POWER_GET:
            if is_bit_set(response_type, 0):
                (value,) = struct.unpack_from("<f", payload, 0)
                print(f"Output Voltage: {value:.2f} V")
            if is_bit_set(response_type, 1):
                (value,) = struct.unpack_from("<f", payload, 4)
                print(f"Output Current: {value:.3f} A")
            if is_bit_set(response_type, 2):
                (value,) = struct.unpack_from("<f", payload, 8)
                print(f"Output Power: {value:.2f} W")

        elif cmd_type == MODEL_NAME:
            print_printable_string("Device Model: ", payload)

        elif cmd_type == HARDWARE_VERSION:
            print_printable_string("Hardware Version: ", payload)

        elif cmd_type == FIRMWARE_VERSION:
            print_printable_string("Firmware Version: ", payload)

        else:
            print("Unknown response")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=f"dps150tool v{SOFTWARE_VERSION} – Control the FNIRSI DPS150PD power supply.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  Set 12 V and enable output:\n"
            "    %(prog)s -u 12.0 -o 1\n\n"
            "  Query voltage and current:\n"
            "    %(prog)s -U -I\n\n"
            "  Display device info:\n"
            "    %(prog)s -V\n\n"
            "  List available serial ports:\n"
            "    %(prog)s --list-ports\n"
        ),
    )
    parser.add_argument(
        "-d",
        "--device",
        default=None,
        metavar="DEVICE",
        help=f"Serial device (default: auto-detect DPS150PD, "
        f"fallback: {DEFAULT_DEVICE})",
    )
    parser.add_argument(
        "-u",
        "--voltage",
        type=float,
        default=-1.0,
        metavar="VOLTAGE",
        help="Set output voltage (V)",
    )
    parser.add_argument(
        "-i",
        "--current",
        type=float,
        default=-1.0,
        metavar="CURRENT",
        help="Set output current (A)",
    )
    parser.add_argument(
        "-x",
        "--ovp",
        type=int,
        default=-1,
        choices=[0, 1],
        help="Enable (1) / disable (0) Over Voltage Protection",
    )
    parser.add_argument(
        "-y",
        "--ocp",
        type=int,
        default=-1,
        choices=[0, 1],
        help="Enable (1) / disable (0) Over Current Protection",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=int,
        default=-1,
        choices=[0, 1],
        help="Turn output OFF (0) or ON (1)",
    )
    parser.add_argument(
        "-U",
        "--get-voltage",
        action="store_true",
        help="Read and display output voltage",
    )
    parser.add_argument(
        "-I",
        "--get-current",
        action="store_true",
        help="Read and display output current",
    )
    parser.add_argument(
        "-P", "--get-power", action="store_true", help="Read and display output power"
    )
    parser.add_argument(
        "-V",
        "--get-info",
        action="store_true",
        help="Read and display device info (model, hardware, firmware)",
    )
    parser.add_argument(
        "-z",
        "--no-disconnect",
        action="store_true",
        help="Do NOT send disconnect command before closing the port",
    )
    parser.add_argument(
        "-v", "--debug", action="store_true", help="Enable debug output (raw bytes)"
    )
    parser.add_argument(
        "--list-ports",
        action="store_true",
        help="List all available serial ports and exit",
    )
    return parser


def main() -> int:
    parser = build_parser()

    # Show usage when called without arguments (mirrors C behaviour)
    if len(sys.argv) == 1:
        parser.print_usage(sys.stderr)
        return 1

    args = parser.parse_args()
    debug = args.debug

    # --list-ports: just enumerate and exit
    if args.list_ports:
        print("Available serial ports:", file=sys.stderr)
        print_available_ports(highlight_vid=DPS150_VID, highlight_pid=DPS150_PID)
        return 0

    # Resolve device: explicit > auto-detect > fallback default
    device = args.device
    if device is None:
        detected = auto_detect_device(debug=debug)
        if detected:
            print(f"[auto-detect] Using DPS150PD on {detected}", file=sys.stderr)
            device = detected
        else:
            device = DEFAULT_DEVICE

    ser = open_serial(device, debug=debug)

    init_device(ser, debug=debug)

    # --- SET operations ---
    if args.voltage >= 0.0:
        set_float_value(ser, VOLTAGE_SET, args.voltage, debug=debug)
    if args.current >= 0.0:
        set_float_value(ser, CURRENT_SET, args.current, debug=debug)
    if args.output == 1:
        enable_output(ser, debug=debug)
    elif args.output == 0:
        disable_output(ser, debug=debug)
    if args.ovp >= 0:
        set_ovp(ser, args.ovp, debug=debug)
    if args.ocp >= 0:
        set_ocp(ser, args.ocp, debug=debug)

    # --- GET operations ---
    response_type = (
        (1 if args.get_voltage else 0)
        | (2 if args.get_current else 0)
        | (4 if args.get_power else 0)
    )
    if response_type:
        receive_response(ser, response_type, debug=debug)

    if args.get_info:
        get_model_name(ser, debug=debug)
        receive_response(ser, 7, debug=debug)
        get_hardware_version(ser, debug=debug)
        receive_response(ser, 7, debug=debug)
        get_firmware_version(ser, debug=debug)
        receive_response(ser, 7, debug=debug)

    close_serial(ser, disconnect=not args.no_disconnect, debug=debug)
    return 0


if __name__ == "__main__":
    sys.exit(main())
