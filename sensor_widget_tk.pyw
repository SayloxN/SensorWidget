"""
SensorWidget - painel leve de temperaturas/ventoinhas
Dados: LibreHardwareMonitor (servidor web em http://localhost:8085/data.json)
Sem dependencias extra: so Python + tkinter (ja vem com o Python).

Botao direito no painel -> menu (sempre por cima, tamanho, fechar).
Arrastar com o botao esquerdo para mover. A posicao fica guardada.
"""
import ctypes
import glob
import json
import subprocess
import math
import os
import re
import threading
import time
import tkinter as tk
import urllib.request
from collections import deque

# ---------------- CONFIG ----------------
LHM_URL = "http://localhost:8085/data.json"
UPDATE_MS = 1000          # refresh do ecra
W, H = 1024, 600          # tamanho base (igual ao SensorPanel antigo)
FAN_NAMES = {"Fan #1": "CPU", "Fan #5": "CPU OPT"}   # renomeia aqui as ventoinhas
HIDE_EMPTY_MB_FANS = True                          # esconde headers da motherboard a 0 RPM
TEMP_MAX = 100            # escala dos mostradores de temperatura
FONT = "Bahnschrift"      # fonte condensada do Windows (parecida com o speedtest)
CFG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "widget_config.json")

BG = "#101114"
PANEL = "#16181d"
RING = "#262a3d"
TXT = "#e6edf3"
DIM = "#7d8590"
C1 = (0, 180, 255)        # azul (inicio do gradiente)
C2 = (63, 240, 200)       # ciano/verde agua
C3 = (120, 240, 140)      # verde (fim)
HOT = (255, 90, 90)       # vermelho quando passa de 85 C
# ----------------------------------------


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def grad(t):
    t = max(0.0, min(1.0, t))
    return lerp(C1, C2, t / 0.5) if t < 0.5 else lerp(C2, C3, (t - 0.5) / 0.5)


def hexc(c):
    return "#%02x%02x%02x" % c


def num(v):
    if v is None:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v))
    return float(m.group(0).replace(",", ".")) if m else None


def uptime_str():
    ms = ctypes.windll.kernel32.GetTickCount64()
    s = ms // 1000
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    m, _ = divmod(s, 60)
    return (f"{d}d " if d else "") + f"{h:02d}:{m:02d}"


def lhm_exe():
    base = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages")
    hits = glob.glob(os.path.join(base, "LibreHardwareMonitor*", "LibreHardwareMonitor.exe"))
    hits += glob.glob(r"C:\Program Files*\LibreHardwareMonitor*\LibreHardwareMonitor.exe")
    return hits[0] if hits else None


def lhm_running():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq LibreHardwareMonitor.exe", "/NH"],
                             capture_output=True, text=True, creationflags=0x08000000).stdout
        return "LibreHardwareMonitor.exe" in out
    except Exception:
        return True


def start_lhm():
    """abre o LHM como admin (pede UAC) se nao estiver a correr"""
    exe = lhm_exe()
    if exe and not lhm_running():
        ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, None, os.path.dirname(exe), 7)


# ---------------- LEITURA DOS SENSORES ----------------
class Sensors:
    def __init__(self):
        self.data = {}
        self.online = False
        self.lock = threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                with urllib.request.urlopen(LHM_URL, timeout=2) as r:
                    tree = json.loads(r.read().decode("utf-8"))
                flat = []
                self.walk(tree, "", flat)
                with self.lock:
                    self.data = self.parse(flat)
                    self.online = True
            except Exception:
                with self.lock:
                    self.online = False
            time.sleep(UPDATE_MS / 1000)

    def walk(self, node, hw, out):
        sid = node.get("SensorId")
        hwid = node.get("HardwareId") or hw
        if sid:
            out.append({
                "id": sid.lower(),
                "hw": (hwid or "").lower(),
                "text": node.get("Text", ""),
                "type": (node.get("Type") or "").lower(),
                "value": num(node.get("Value")),
            })
        for c in node.get("Children", []):
            self.walk(c, hwid, out)

    @staticmethod
    def find(flat, path_has, typ, *names):
        for n in names:
            for s in flat:
                if path_has in s["id"] and s["type"] == typ and s["text"].lower() == n.lower():
                    return s["value"]
        return None

    def parse(self, flat):
        f = self.find
        d = {
            "cpu_temp": f(flat, "cpu", "temperature", "CPU Package", "Core (Tctl/Tdie)", "Core Max"),
            "cpu_load": f(flat, "cpu", "load", "CPU Total"),
            "cpu_power": f(flat, "cpu", "power", "CPU Package"),
            "cpu_clock": None,
            "gpu_temp": f(flat, "gpu-nvidia", "temperature", "GPU Core"),
            "gpu_hot": f(flat, "gpu-nvidia", "temperature", "GPU Hot Spot"),
            "gpu_load": f(flat, "gpu-nvidia", "load", "GPU Core"),
            "gpu_power": f(flat, "gpu-nvidia", "power", "GPU Package", "GPU Power"),
            "gpu_clock": f(flat, "gpu-nvidia", "clock", "GPU Core"),
            "vram_used": f(flat, "gpu-nvidia", "smalldata", "GPU Memory Used"),
            "ram_load": f(flat, "ram", "load", "Memory"),
            "mb_temp": None,
            "fans": [],
        }
        clocks = [s["value"] for s in flat if "cpu" in s["id"] and s["type"] == "clock"
                  and "core #" in s["text"].lower() and s["value"]]
        d["cpu_clock"] = max(clocks) if clocks else None

        # motherboard (chip ITE / Nuvoton = "/lpc/")
        for s in flat:
            if "/lpc/" in s["id"] and s["type"] == "temperature" and s["value"] and s["value"] > 0:
                d["mb_temp"] = s["value"]
                break
        for s in flat:
            if s["type"] == "fan" and s["value"] is not None:
                if "/lpc/" in s["id"] or "gpu" in s["id"]:
                    name = FAN_NAMES.get(s["text"], s["text"])
                    if "/lpc/" in s["id"] and HIDE_EMPTY_MB_FANS and not s["value"]:
                        continue
                    if "gpu" in s["id"]:
                        name = "GPU " + name.replace("GPU", "").strip()
                    d["fans"].append((name, s["value"]))
        return d

    def get(self):
        with self.lock:
            return dict(self.data), self.online


# ---------------- PAINEL ----------------
class Widget:
    def __init__(self):
        self.cfg = self.load_cfg()
        self.scale = self.cfg.get("scale", 1.0)
        self.root = tk.Tk()
        self.root.title("SensorWidget")
        self.root.overrideredirect(True)
        self.root.configure(bg=BG)
        self.root.attributes("-topmost", self.cfg.get("topmost", True))
        self.apply_geometry()

        self.cv = tk.Canvas(self.root, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.drag_start)
        self.cv.bind("<B1-Motion>", self.drag_move)
        self.cv.bind("<ButtonRelease-1>", lambda e: self.save_cfg())
        self.cv.bind("<Button-3>", self.menu)

        self.sensors = Sensors()
        self.root.after(4000, self.check_lhm)
        self.hist_cpu = deque([0] * 60, maxlen=60)
        self.hist_gpu = deque([0] * 60, maxlen=60)
        self.tick()
        self.root.mainloop()

    def check_lhm(self):
        if not self.sensors.get()[1]:
            threading.Thread(target=start_lhm, daemon=True).start()

    # ---- config / janela ----
    def load_cfg(self):
        try:
            with open(CFG_FILE, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def save_cfg(self):
        self.cfg.update({"x": self.root.winfo_x(), "y": self.root.winfo_y(),
                         "scale": self.scale, "topmost": bool(self.root.attributes("-topmost"))})
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as fh:
                json.dump(self.cfg, fh, indent=2)
        except Exception:
            pass

    def apply_geometry(self):
        x, y = self.cfg.get("x", 100), self.cfg.get("y", 100)
        self.root.geometry(f"{int(W * self.scale)}x{int(H * self.scale)}+{x}+{y}")

    def drag_start(self, e):
        self._dx, self._dy = e.x, e.y

    def drag_move(self, e):
        self.root.geometry(f"+{self.root.winfo_x() + e.x - self._dx}+{self.root.winfo_y() + e.y - self._dy}")

    def menu(self, e):
        m = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TXT, activebackground="#1f6feb")
        top = bool(self.root.attributes("-topmost"))
        m.add_command(label=("✓ " if top else "   ") + "Sempre por cima", command=self.toggle_top)
        sm = tk.Menu(m, tearoff=0, bg=PANEL, fg=TXT)
        for s in (0.6, 0.75, 1.0, 1.25):
            sm.add_command(label=f"{int(s * 100)}%", command=lambda s=s: self.set_scale(s))
        m.add_cascade(label="   Tamanho", menu=sm)
        m.add_separator()
        m.add_command(label="   Fechar", command=self.close)
        m.tk_popup(e.x_root, e.y_root)

    def toggle_top(self):
        self.root.attributes("-topmost", not self.root.attributes("-topmost"))
        self.save_cfg()

    def set_scale(self, s):
        self.scale = s
        self.apply_geometry()
        self.save_cfg()

    def close(self):
        self.save_cfg()
        self.root.destroy()

    # ---- desenho ----
    def S(self, v):
        return v * self.scale

    def F(self, size, weight="normal"):
        return (FONT, max(6, int(size * self.scale)), weight)

    def text(self, x, y, t, size, color=TXT, anchor="center", weight="normal", font=None):
        self.cv.create_text(self.S(x), self.S(y), text=t, fill=color, anchor=anchor,
                            font=(font or FONT, max(6, int(size * self.scale)), weight))

    def rect(self, x1, y1, x2, y2, color, outline=""):
        self.cv.create_rectangle(self.S(x1), self.S(y1), self.S(x2), self.S(y2), fill=color, outline=outline)

    def bar(self, x, y, w, h, frac, hot=False):
        frac = 0 if frac is None else max(0.0, min(1.0, frac))
        self.rect(x, y, x + w, y + h, RING)
        segs = int(w * frac / 4)
        for i in range(segs):
            c = HOT if hot else grad(i / max(1, w / 4))
            self.rect(x + i * 4, y, x + i * 4 + 3, y + h, hexc(c))

    def gauge(self, cx, cy, r, value, vmax, label, unit, sub):
        """mostrador estilo speedtest: arco 270 graus com gradiente + ponteiro"""
        start, sweep, steps = 225, 270, 90
        width = r * 0.16
        box = (self.S(cx - r), self.S(cy - r), self.S(cx + r), self.S(cy + r))
        self.cv.create_arc(*box, start=start - sweep, extent=sweep, style="arc",
                           outline=RING, width=self.S(width))
        frac = 0 if value is None else max(0.0, min(1.0, value / vmax))
        hot = value is not None and value >= 85
        n = int(steps * frac)
        for i in range(n):
            a0 = start - sweep * i / steps
            c = HOT if hot else grad(i / steps)
            self.cv.create_arc(*box, start=a0 - sweep / steps - 0.6, extent=sweep / steps + 0.6,
                               style="arc", outline=hexc(c), width=self.S(width))
        # marcas da escala
        for k in range(0, 11):
            v = vmax * k / 10
            ang = math.radians(start - sweep * k / 10)
            rr = r - width * 1.6
            tx, ty = cx + rr * math.cos(ang), cy - rr * math.sin(ang)
            if k % 2 == 0:
                self.text(tx, ty, f"{int(v)}", 11, TXT if v <= (value or 0) else DIM, weight="bold")
        # ponteiro
        ang = math.radians(start - sweep * frac)
        for i in range(12):
            t0, t1 = 0.18 + i * 0.05, 0.18 + (i + 1) * 0.05
            g = int(70 + 185 * i / 11)
            self.cv.create_line(self.S(cx + r * t0 * math.cos(ang)), self.S(cy - r * t0 * math.sin(ang)),
                                self.S(cx + r * t1 * math.cos(ang)), self.S(cy - r * t1 * math.sin(ang)),
                                fill=hexc((g, g, g)), width=self.S(2 + i * 0.5), capstyle="round")
        # valor
        val = "--" if value is None else f"{value:.0f}"
        self.text(cx, cy + r * 0.62, val, 44, hexc(HOT) if hot else TXT, font="Bahnschrift Light")
        self.text(cx, cy + r * 0.92, f"{label}  ·  {unit}", 12, hexc(C2))
        self.text(cx, cy + r * 1.12, sub, 11, DIM)

    def spark(self, x, y, w, h, data, color):
        pts = []
        n = len(data)
        for i, v in enumerate(data):
            pts += [self.S(x + w * i / (n - 1)), self.S(y + h - h * min(100, v or 0) / 100)]
        self.cv.create_line(*pts, fill=color, width=self.S(1.5), smooth=True)

    def tick(self):
        d, online = self.sensors.get()
        self.hist_cpu.append(d.get("cpu_load") or 0)
        self.hist_gpu.append(d.get("gpu_load") or 0)
        cv = self.cv
        cv.delete("all")
        self.rect(0, 0, W, H, BG)
        self.rect(8, 8, W - 8, H - 8, PANEL, outline="#23262e")

        # topo: relogio + uptime + estado
        self.text(30, 52, time.strftime("%H:%M:%S"), 40, TXT, anchor="w", font="Bahnschrift Light")
        self.text(32, 88, time.strftime("%d/%m/%Y") + "   ·   uptime " + uptime_str(), 11, DIM, anchor="w")
        st = "● LHM online" if online else "● LHM offline - abre o LibreHardwareMonitor"
        self.text(W - 30, 40, st, 10, hexc(C3) if online else hexc(HOT), anchor="e")
        self.text(W - 30, 66, "RAM", 10, DIM, anchor="e")
        self.bar(W - 230, 80, 200, 8, (d.get("ram_load") or 0) / 100)
        self.text(W - 236, 84, f"{(d.get('ram_load') or 0):.0f}%", 10, TXT, anchor="e")

        # mostradores
        cl = d.get("cpu_clock")
        gc = d.get("gpu_clock")
        self.gauge(230, 285, 150, d.get("cpu_temp"), TEMP_MAX, "CPU", "°C",
                   f"{(d.get('cpu_load') or 0):.0f}% carga   {cl or 0:.0f} MHz   {(d.get('cpu_power') or 0):.0f} W")
        self.gauge(W - 230, 285, 150, d.get("gpu_temp"), TEMP_MAX, "GPU", "°C",
                   f"{(d.get('gpu_load') or 0):.0f}% carga   {gc or 0:.0f} MHz   {(d.get('gpu_power') or 0):.0f} W")

        # centro: grafico de carga + extras
        mx = W / 2
        self.text(mx, 150, "CARGA 60s", 10, DIM)
        self.rect(mx - 110, 165, mx + 110, 265, "#121318", outline="#23262e")
        self.spark(mx - 108, 167, 216, 96, self.hist_cpu, hexc(C1))
        self.spark(mx - 108, 167, 216, 96, self.hist_gpu, hexc(C3))
        self.text(mx - 60, 278, "CPU", 9, hexc(C1))
        self.text(mx + 60, 278, "GPU", 9, hexc(C3))
        rows = [("Motherboard", d.get("mb_temp"), "°C"),
                ("GPU hotspot", d.get("gpu_hot"), "°C"),
                ("VRAM", (d.get("vram_used") or 0) / 1024 if d.get("vram_used") else None, "GB")]
        for i, (k, v, u) in enumerate(rows):
            yy = 310 + i * 26
            self.text(mx - 105, yy, k, 11, DIM, anchor="w")
            self.text(mx + 105, yy, "--" if v is None else (f"{v:.1f} {u}" if u == "GB" else f"{v:.0f} {u}"),
                      12, TXT, anchor="e")

        # ventoinhas
        self.rect(24, 470, W - 24, 472, "#23262e")
        self.text(30, 490, "VENTOINHAS", 10, DIM, anchor="w")
        fans = d.get("fans") or []
        if not fans:
            self.text(W / 2, 535, "sem dados de ventoinhas (instala o PawnIO / abre o LHM)", 11, DIM)
        cols = 4
        for i, (name, rpm) in enumerate(fans[:8]):
            col, row = i % cols, i // cols
            x = 30 + col * ((W - 60) / cols)
            y = 512 + row * 40
            self.text(x, y, name, 10, TXT if rpm else DIM, anchor="w")
            self.text(x + 200, y, f"{rpm:.0f} RPM", 10, TXT if rpm else DIM, anchor="e")
            self.bar(x, y + 10, 200, 6, rpm / 2500 if rpm else 0)

        self.root.after(UPDATE_MS, self.tick)


if __name__ == "__main__":
    Widget()
