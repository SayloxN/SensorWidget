# SensorWidget

A lightweight desktop panel for Windows that shows your PC's temperatures, load, power, RAM and fan speeds. Free, open source and uses almost no CPU.

🇵🇹 [Versão em português](README.pt.md)

![SensorWidget](screenshots/widget.png)

![SensorWidget under load](screenshots/widget-load.png)

## What it shows

- **CPU** — temperature (gauge), load, clock, power
- **GPU** — temperature (gauge), load, clock, power, hotspot, VRAM used
- **RAM** usage
- **Motherboard** temperature
- **Fans** — up to 4, in RPM
- Load graph for the last 60 seconds (CPU and GPU)
- Clock, date and uptime
- Gauges turn red above 85 °C

The panel has a glass (blur) effect, can be dragged anywhere on the screen and remembers its position and size.

## Two versions

| File | Needs | Notes |
|---|---|---|
| `sensor_widget.pyw` | Python + PySide6 | Main version. Glass effect, smooth animations, rounded corners. |
| `sensor_widget_tk.pyw` | Python only | Simpler version using tkinter (comes with Python). No extra installs. |

Use whichever you prefer — both read the same data.

## How it works

The widget doesn't read the hardware itself. It reads the sensors from **[LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor)** (free and open source), through its built-in web server at `http://localhost:8085/data.json`. So LibreHardwareMonitor has to be running in the background.

---

## Installation

### 1. Install Python

Download Python 3 from [python.org](https://www.python.org/downloads/windows/).
During the install, tick **"Add python.exe to PATH"**.

### 2. Install LibreHardwareMonitor

Either download it from the [releases page](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases) and extract it to a folder, or install it from a terminal:

```powershell
winget install --id LibreHardwareMonitor.LibreHardwareMonitor -e
```

### 3. Set up LibreHardwareMonitor

1. Open **LibreHardwareMonitor as administrator** (right click → *Run as administrator*). Without admin it can't read most sensors.
2. If it asks to install the **PawnIO** driver, accept — it's needed for CPU/motherboard sensors.
3. In the **Options** menu, turn on:
   - **Start Minimized**
   - **Minimize To Tray**
   - **Run On Windows Startup**
4. Go to **Options → Remote Web Server → Run**.

To check it's working, open <http://localhost:8085/data.json> in your browser. You should see a page full of sensor data.

### 4. Download SensorWidget

Click **Code → Download ZIP** at the top of this page and extract it, or:

```powershell
git clone https://github.com/SayloxN/SensorWidget.git
```

### 5. Install PySide6 (main version only)

Open a terminal in the SensorWidget folder and run:

```powershell
pip install -r requirements.txt
```

Skip this step if you're only using `sensor_widget_tk.pyw`.

### 6. Run it

Double-click `sensor_widget.pyw` (or `sensor_widget_tk.pyw`).

`.pyw` files run without opening a console window. If double-clicking doesn't work, run it from a terminal:

```powershell
pythonw sensor_widget.pyw
```

If LibreHardwareMonitor isn't running, the panel shows **"LHM offline"** and after a few seconds tries to open it for you (it will ask for admin permission).

### 7. Start with Windows (optional)

1. Press **Win + R**, type `shell:startup` and press Enter. A folder opens.
2. In another window, right click `sensor_widget.pyw` → **Show more options → Create shortcut**.
3. Move that shortcut into the Startup folder.

---

## Using it

- **Left click + drag** — move the panel. The position is saved.
- **Right click** — menu:
  - *Sempre por cima* — always on top
  - *Tamanho* — size (60%, 75%, 100%, 125%)
  - *Fechar* — close

The settings are saved in `widget_config.json`, next to the script (created automatically).

## Customising

Open the `.pyw` file in any text editor. Everything you'd want to change is in the `CONFIG` block at the top:

```python
POLL_S = 1.0                 # how often the sensors are read (seconds)
TEMP_MAX = 100               # max of the temperature gauges
BLUR = True                  # glass effect behind the panel
GLASS_ALPHA = 150            # 0-255, how dark the glass is
FAN_NAMES = {"Fan #1": "CPU", "Fan #5": "CPU OPT"}   # rename fans
HIDE_EMPTY_MB_FANS = True    # hide motherboard fan headers at 0 RPM
```

**Renaming fans:** open <http://localhost:8085/data.json> (or the LibreHardwareMonitor window), find the fan names your motherboard reports (`Fan #1`, `Fan #2`, ...) and add them to `FAN_NAMES`.

Colours (`C1`, `C2`, `C3`, `HOT`) and font are in the same block.

## Known limitations

- **Windows only** (uses Windows APIs for the glass effect and uptime).
- **GPU data is read from NVIDIA cards only.** AMD and Intel GPUs will show `--`. Changing `"gpu-nvidia"` in the `parse()` function to `"gpu-amd"` should work for AMD cards (not tested).
- Shows up to 4 fans.
- The interface text is in Portuguese (*VENTOINHAS* = fans, *CARGA* = load).
- Sensor names vary between motherboards and CPUs. If something shows `--`, check the name in LibreHardwareMonitor and adjust `parse()`.

## Troubleshooting

| Problem | Fix |
|---|---|
| "LHM offline" | LibreHardwareMonitor isn't running or the web server is off. Open it as admin and turn on *Options → Remote Web Server → Run*. |
| CPU temperature `--` | LibreHardwareMonitor isn't running as admin, or PawnIO isn't installed. |
| Nothing happens on double-click | Python isn't in PATH, or PySide6 isn't installed. Run `pythonw sensor_widget.pyw` in a terminal to see the error (or `python sensor_widget.pyw`). |
| Panel is off-screen | Delete `widget_config.json` and open it again. |
| Port 8085 is used by something else | Change the port in LibreHardwareMonitor and in `LHM_URL` at the top of the script. |

## License

[MIT](LICENSE) — free to use, change and share.

Sensor data by [LibreHardwareMonitor](https://github.com/LibreHardwareMonitor/LibreHardwareMonitor).
