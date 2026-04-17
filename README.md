# DPS150 Control Tool – `dps150tool`

## 1. Purpose

`dps150tool` is a minimalistic command-line utility designed to control and monitor the **FNIRSI DPS150PD** programmable DC power supply. It is intentionally kept very simple:

> Each execution of the tool sends exactly **one command** to the power supply.

This makes it ideal for usage in **custom shell scripts**, automated testing, or remote control setups where reliability and predictability are key.

It allows users to:
- Set voltage and current
- Enable or disable output
- Configure protection settings
- Query output state or device information

Two implementations are provided:

| File | Language | Platforms |
|------|----------|-----------|
| `dps150tool.c` | C (POSIX) | Linux, Unix-like |
| `dps150tool.py` | Python 3 | Linux, Windows, macOS |

---

## 2. Supported Device

This tool supports the **FNIRSI DPS150PD**, a compact, fully programmable DC bench power supply from the Chinese manufacturer **FNIRSI**.

Key features of the DPS150PD include:
- Output up to **30V / 5A** with a resolution of **10mV / 1mA**
- Total output power up to **150W**, depending on the power input
- **Compact and portable** form factor, ideal for small workbenches or mobile setups
- USB-C interface for digital control and firmware updates
- Advanced features like:
  - **Sequential output**
  - **Voltage/current sweep and scan**
  - **Real-time monitoring**
  - **Curve recording**
  - **Preset management** with 6 user-defined profiles for fast switching
- IPS display rotatable by 90°, allowing comfortable viewing angles

**Note:**  
The maximum achievable output power depends on the connected input source.  
The included power adapter delivers **20V / 5A (100W)**.  
For full 150W performance, an external power supply with **30V via USB-PD or 5.5×2.5mm DC plug** is required.

The device exposes a USB CDC serial interface with the following USB identifiers:

| Field | Value |
|-------|-------|
| VID   | `0x2E3C` (FNIRSI) |
| PID   | `0x5740` |

The Python version uses these identifiers to **auto-detect** the device automatically.

---

## 3. Supported Platforms

| Implementation | Linux | Windows | macOS |
|----------------|-------|---------|-------|
| `dps150tool.c` | ✅ | ❌ | Untested |
| `dps150tool.py` | ✅ | ✅ | ✅ |

The C version is written in portable C using POSIX APIs for serial communication and requires a Unix-like environment.  
The Python version uses `pyserial` and runs on any platform where Python 3.9+ is available.

---

## 4. Installation

### C version

```bash
git clone https://github.com/svenk123/dps150tool.git
cd dps150tool
make
```

The compiled binary will be named `dps150tool`.

### Python version

```bash
git clone https://github.com/svenk123/dps150tool.git
cd dps150tool
pip install pyserial
```

Python 3.9 or later is required.

---

## 5. Connecting the Power Supply

1. Use a **USB-A to USB-C** cable to connect the DPS150PD to your PC.
2. Once plugged in, the OS will register a virtual serial port:
   - **Linux:** typically `/dev/ttyUSB0` or `/dev/ttyACM0`
   - **Windows:** typically `COMx` (e.g. `COM15`) — check Device Manager
   - **macOS:** typically `/dev/tty.usbserial-XXXXXX`

### Linux – serial port permissions

Ensure your user has permission to access the serial device:

```bash
sudo usermod -aG dialout $USER
```

Then log out and back in for the change to take effect.

### Identifying the port (Python version)

The Python version can automatically detect the DPS150PD by its USB VID/PID
(`0x2E3C:0x5740`) and select the correct port without any manual configuration.

To list all available ports and highlight the DPS150PD:

```bash
python dps150tool.py --list-ports
```

Example output:

```
Available serial ports:
       Port       VID      PID      Description
  ------------------------------------------------------------------------
       COM13      0x0483   0x3754   STMicroelectronics STLink Virtual COM Port
  ***  COM15      0x2E3C   0x5740   USB Serial Device  [SN: 145D78B34055]
       COM3       –        –        Intel(R) Active Management Technology - SOL

  *** = DPS150PD candidate  (VID=0x2E3C PID=0x5740)
```

If `-d` is not specified, the Python script will auto-detect the device.
If detection fails, it will print the port table above along with a corrective hint.

---

## 6. Command-Line Options

Both implementations share the same set of options:

| Option | Long form (Python only) | Description |
|--------|------------------------|-------------|
| `-d <device>` | `--device` | Serial device. Python: auto-detected if omitted; C: default `/dev/ttyUSB0` |
| `-u <voltage>` | `--voltage` | Set output voltage (0.0 – 30.0 V) |
| `-i <current>` | `--current` | Set output current (0.0 – 5.0 A) |
| `-x 0\|1` | `--ovp` | Disable (0) or enable (1) Over Voltage Protection |
| `-y 0\|1` | `--ocp` | Disable (0) or enable (1) Over Current Protection |
| `-o 0\|1` | `--output` | Turn output OFF (0) or ON (1) |
| `-U` | `--get-voltage` | Read and display current output voltage |
| `-I` | `--get-current` | Read and display current output current |
| `-P` | `--get-power` | Read and display current output power |
| `-V` | `--get-info` | Read and display device info (model, hardware, firmware version) |
| `-z` | `--no-disconnect` | Do not send disconnect command before closing the port |
| `-v` | `--debug` | Enable debug output (raw bytes) |
| *(n/a)* | `--list-ports` | List all serial ports, highlight DPS150PD candidates, then exit |

---

## 7. Example Usage

The examples below use the Python script. Replace `python dps150tool.py` with
`./dps150tool` when using the C binary.

**Set voltage to 12 V and enable output:**
```bash
python dps150tool.py -u 12.0 -o 1
```

**Set voltage and current, enable output, and activate OVP:**
```bash
python dps150tool.py -u 5.0 -i 1.0 -x 1 -o 1
```

**Query output voltage and current:**
```bash
python dps150tool.py -U -I
```

**Query voltage, current and power at once:**
```bash
python dps150tool.py -U -I -P
```

**Display device information:**
```bash
python dps150tool.py -V
```

**Specify a port explicitly (Linux):**
```bash
python dps150tool.py -d /dev/ttyUSB1 -u 3.3 -o 1
```

**Specify a port explicitly (Windows):**
```bash
python dps150tool.py -d COM15 -u 3.3 -o 1
```

**List all available serial ports:**
```bash
python dps150tool.py --list-ports
```

**Skip disconnect command (useful for scripting):**
```bash
python dps150tool.py -u 5.0 -z
```

**Debug mode – print raw bytes:**
```bash
python dps150tool.py -V -v
```
