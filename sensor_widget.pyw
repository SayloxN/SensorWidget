"""
SensorWidget v2 - painel leve de temperaturas/ventoinhas (PySide6)
Dados: LibreHardwareMonitor (http://localhost:8085/data.json)

- Arrastar com o botao esquerdo para mover (a posicao fica guardada)
- Botao direito: sempre por cima / tamanho / fechar
"""
import ctypes
import glob
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request
from collections import deque

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QConicalGradient, QFont, QLinearGradient, QPainter,
                           QPainterPath, QPen, QRadialGradient, QRegion)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

# ---------------- CONFIG ----------------
LHM_URL = "http://localhost:8085/data.json"
POLL_S = 1.0                 # leitura dos sensores (segundos)
W, H = 1000, 560             # tamanho base
RADIUS = 22                  # cantos redondos
TEMP_MAX = 100
BLUR = True                  # desfoque do Windows atras do painel (efeito vidro)
GLASS_ALPHA = 150            # 0-255: opacidade da tinta escura do vidro
FAN_NAMES = {"Fan #1": "CPU", "Fan #5": "CPU OPT"}
HIDE_EMPTY_MB_FANS = True
FONT = "Segoe UI Variable Display"
CFG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "widget_config.json")

TXT = QColor(235, 240, 245)
DIM = QColor(150, 160, 175)
FAINT = QColor(255, 255, 255, 22)
C1, C2, C3 = QColor(0, 170, 255), QColor(60, 235, 210), QColor(130, 240, 140)
HOT = QColor(255, 95, 95)
# ----------------------------------------


def num(v):
    if v is None:
        return None
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(v))
    return float(m.group(0).replace(",", ".")) if m else None


def uptime_str():
    try:
        s = ctypes.windll.kernel32.GetTickCount64() // 1000
    except Exception:
        s = 0
    d, s = divmod(s, 86400)
    h, s = divmod(s, 3600)
    return (f"{d}d " if d else "") + f"{h:02d}:{s // 60:02d}"


# ---------------- LHM ----------------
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
    exe = lhm_exe()
    if exe and not lhm_running():
        ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, None, os.path.dirname(exe), 7)


class Sensors:
    def __init__(self):
        self.data, self.online = {}, False
        self.lock = threading.Lock()
        threading.Thread(target=self.loop, daemon=True).start()

    def loop(self):
        while True:
            try:
                with urllib.request.urlopen(LHM_URL, timeout=2) as r:
                    tree = json.loads(r.read().decode("utf-8"))
                flat = []
                self.walk(tree, flat)
                d = self.parse(flat)
                with self.lock:
                    self.data, self.online = d, True
            except Exception:
                with self.lock:
                    self.online = False
            time.sleep(POLL_S)

    def walk(self, node, out):
        sid = node.get("SensorId")
        if sid:
            out.append({"id": sid.lower(), "text": node.get("Text", ""),
                        "type": (node.get("Type") or "").lower(), "value": num(node.get("Value"))})
        for c in node.get("Children", []):
            self.walk(c, out)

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
            "gpu_temp": f(flat, "gpu-nvidia", "temperature", "GPU Core"),
            "gpu_hot": f(flat, "gpu-nvidia", "temperature", "GPU Hot Spot"),
            "gpu_load": f(flat, "gpu-nvidia", "load", "GPU Core"),
            "gpu_power": f(flat, "gpu-nvidia", "power", "GPU Package", "GPU Power"),
            "gpu_clock": f(flat, "gpu-nvidia", "clock", "GPU Core"),
            "vram_used": f(flat, "gpu-nvidia", "smalldata", "GPU Memory Used"),
            "ram_load": f(flat, "ram", "load", "Memory"),
            "mb_temp": None, "fans": [],
        }
        clocks = [s["value"] for s in flat if "cpu" in s["id"] and s["type"] == "clock"
                  and "core #" in s["text"].lower() and s["value"]]
        d["cpu_clock"] = max(clocks) if clocks else None
        for s in flat:
            if "/lpc/" in s["id"] and s["type"] == "temperature" and s["value"]:
                d["mb_temp"] = s["value"]
                break
        for s in flat:
            if s["type"] == "fan" and s["value"] is not None and ("/lpc/" in s["id"] or "gpu" in s["id"]):
                if "/lpc/" in s["id"] and HIDE_EMPTY_MB_FANS and not s["value"]:
                    continue
                name = FAN_NAMES.get(s["text"], s["text"])
                if "gpu" in s["id"]:
                    name = "GPU " + name.replace("GPU", "").strip()
                d["fans"].append((name, s["value"]))
        return d

    def get(self):
        with self.lock:
            return dict(self.data), self.online


# ---------------- vidro do Windows ----------------
class ACCENT(ctypes.Structure):
    _fields_ = [("AccentState", ctypes.c_int), ("AccentFlags", ctypes.c_int),
                ("GradientColor", ctypes.c_uint), ("AnimationId", ctypes.c_int)]


class WCAD(ctypes.Structure):
    _fields_ = [("Attribute", ctypes.c_int), ("Data", ctypes.c_void_p), ("SizeOfData", ctypes.c_size_t)]


def enable_blur(hwnd):
    try:
        accent = ACCENT(3, 0, 0, 0)  # 3 = ACCENT_ENABLE_BLURBEHIND (sem lag ao arrastar)
        data = WCAD(19, ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p), ctypes.sizeof(accent))
        ctypes.windll.user32.SetWindowCompositionAttribute(int(hwnd), ctypes.byref(data))
    except Exception:
        pass


# ---------------- PAINEL ----------------
class Smooth:
    """valor animado: aproxima-se do alvo com easing"""
    def __init__(self):
        self.v, self.t = None, None

    def set(self, t):
        self.t = t
        if self.v is None:
            self.v = t

    def step(self, k=0.12):
        if self.v is None or self.t is None:
            return False
        dv = self.t - self.v
        if abs(dv) < 0.02:
            self.v = self.t
            return False
        self.v += dv * k
        return True


class Widget(QWidget):
    def __init__(self):
        super().__init__()
        self.cfg = self.load_cfg()
        self.scale = self.cfg.get("scale", 1.0)
        self.setWindowTitle("SensorWidget")
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.cfg.get("topmost", True):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.apply_geometry()

        self.sensors = Sensors()
        self.vals = {k: Smooth() for k in ("cpu_temp", "gpu_temp", "cpu_load", "gpu_load")}
        self.hist_cpu = deque([0.0] * 60, maxlen=60)
        self.hist_gpu = deque([0.0] * 60, maxlen=60)
        self.d, self.online = {}, False
        self._drag = None

        self.poll = QTimer(self, timeout=self.on_poll)
        self.poll.start(int(POLL_S * 1000))
        self.anim = QTimer(self, timeout=self.on_anim)   # so corre enquanto ha animacao
        self.anim.setInterval(16)
        QTimer.singleShot(4000, self.check_lhm)
        self.on_poll()

    # ---- janela ----
    def load_cfg(self):
        try:
            with open(CFG_FILE, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def save_cfg(self):
        self.cfg.update({"x": self.x(), "y": self.y(), "scale": self.scale,
                         "topmost": bool(self.windowFlags() & Qt.WindowStaysOnTopHint)})
        try:
            with open(CFG_FILE, "w", encoding="utf-8") as fh:
                json.dump(self.cfg, fh, indent=2)
        except Exception:
            pass

    def apply_geometry(self):
        self.setFixedSize(int(W * self.scale), int(H * self.scale))
        self.move(self.cfg.get("x", 100), self.cfg.get("y", 100))
        r = int(RADIUS * self.scale)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, self.width(), self.height()), r, r)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def showEvent(self, e):
        if BLUR and sys.platform == "win32":
            enable_blur(self.winId())
        super().showEvent(e)

    def check_lhm(self):
        if not self.online:
            threading.Thread(target=start_lhm, daemon=True).start()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._drag = None
            self.save_cfg()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        m.setStyleSheet("QMenu{background:#1b1e24;color:#e6edf3;border:1px solid #333;border-radius:8px;padding:4px}"
                        "QMenu::item{padding:6px 18px;border-radius:5px}QMenu::item:selected{background:#2b6cb0}")
        top = QAction("Sempre por cima", m, checkable=True,
                      checked=bool(self.windowFlags() & Qt.WindowStaysOnTopHint))
        top.triggered.connect(self.toggle_top)
        m.addAction(top)
        sm = m.addMenu("Tamanho")
        for s in (0.6, 0.75, 1.0, 1.25):
            a = sm.addAction(f"{int(s * 100)}%")
            a.triggered.connect(lambda _=False, s=s: self.set_scale(s))
        m.addSeparator()
        m.addAction("Fechar", self.close)
        m.exec(e.globalPos())

    def toggle_top(self, on):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()
        self.save_cfg()

    def set_scale(self, s):
        self.scale = s
        self.save_cfg()
        self.apply_geometry()
        self.update()

    def closeEvent(self, e):
        self.save_cfg()
        QApplication.quit()

    # ---- dados / animacao ----
    def on_poll(self):
        self.d, self.online = self.sensors.get()
        for k, sm in self.vals.items():
            v = self.d.get(k)
            if v is not None:
                sm.set(v)
        self.hist_cpu.append(self.d.get("cpu_load") or 0)
        self.hist_gpu.append(self.d.get("gpu_load") or 0)
        if not self.anim.isActive():
            self.anim.start()
        self.update()

    def on_anim(self):
        moving = False
        for sm in self.vals.values():
            moving |= sm.step()
        self.update()
        if not moving:
            self.anim.stop()   # parado = zero CPU

    # ---- desenho ----
    def mkfont(self, size, weight=QFont.Normal):
        f = QFont(FONT)
        f.setPixelSize(max(6, int(size * self.scale)))
        f.setWeight(weight)
        return f

    def text(self, p, x, y, w, h, t, size, color=TXT, align=Qt.AlignCenter, weight=QFont.Normal):
        p.setFont(self.mkfont(size, weight))
        p.setPen(color)
        s = self.scale
        p.drawText(QRectF(x * s, y * s, w * s, h * s), align, t)

    def paintEvent(self, _):
        s = self.scale
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)

        # vidro
        r = RADIUS * s
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        bg = QLinearGradient(0, 0, 0, self.height())
        bg.setColorAt(0, QColor(28, 32, 40, GLASS_ALPHA))
        bg.setColorAt(1, QColor(12, 14, 18, min(255, GLASS_ALPHA + 40)))
        p.setPen(QPen(QColor(255, 255, 255, 40), 1))
        p.setBrush(bg)
        p.drawRoundedRect(rect, r, r)
        shine = QLinearGradient(0, 0, 0, self.height() * 0.35)
        shine.setColorAt(0, QColor(255, 255, 255, 18))
        shine.setColorAt(1, QColor(255, 255, 255, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(shine)
        p.drawRoundedRect(rect, r, r)

        d = self.d
        # topo
        self.text(p, 32, 18, 400, 60, time.strftime("%H:%M"), 46, TXT, Qt.AlignLeft | Qt.AlignVCenter, QFont.Light)
        self.text(p, 34, 74, 400, 20, time.strftime("%d/%m/%Y") + "   ·   uptime " + uptime_str(),
                  12, DIM, Qt.AlignLeft | Qt.AlignVCenter)
        ok = self.online
        p.setBrush(C3 if ok else HOT)
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF((W - 150) * s, 36 * s), 3.5 * s, 3.5 * s)
        self.text(p, W - 142, 26, 120, 20, "online" if ok else "LHM offline", 12, DIM,
                  Qt.AlignLeft | Qt.AlignVCenter)
        ram = d.get("ram_load") or 0
        self.text(p, W - 260, 56, 60, 20, "RAM", 12, DIM, Qt.AlignLeft | Qt.AlignVCenter)
        self.text(p, W - 260, 56, 228, 20, f"{ram:.0f}%", 12, TXT, Qt.AlignRight | Qt.AlignVCenter)
        self.pill(p, W - 260, 80, 228, 5, ram / 100)

        # mostradores
        cpu_sub = (f"{self.vals['cpu_load'].v or 0:.0f}%   ·   {(d.get('cpu_clock') or 0) / 1000:.2f} GHz"
                   f"   ·   {d.get('cpu_power') or 0:.0f} W")
        gpu_sub = (f"{self.vals['gpu_load'].v or 0:.0f}%   ·   {(d.get('gpu_clock') or 0):.0f} MHz"
                   f"   ·   {d.get('gpu_power') or 0:.0f} W")
        self.gauge(p, 205, 285, 140, self.vals["cpu_temp"].v, "CPU", cpu_sub)
        self.gauge(p, W - 205, 285, 140, self.vals["gpu_temp"].v, "GPU", gpu_sub)

        # centro
        cx = W / 2
        self.text(p, cx - 110, 128, 220, 16, "CARGA · 60s", 10, DIM, weight=QFont.DemiBold)
        self.spark(p, cx - 110, 150, 220, 90, self.hist_cpu, C1)
        self.spark(p, cx - 110, 150, 220, 90, self.hist_gpu, C3)
        self.dot_label(p, cx - 60, 252, C1, "CPU")
        self.dot_label(p, cx + 20, 252, C3, "GPU")
        rows = [("Motherboard", d.get("mb_temp"), "°C"), ("GPU hotspot", d.get("gpu_hot"), "°C"),
                ("VRAM", (d.get("vram_used") or 0) / 1024 if d.get("vram_used") else None, "GB")]
        for i, (k, v, u) in enumerate(rows):
            y = 290 + i * 30
            self.text(p, cx - 110, y, 220, 22, k, 13, DIM, Qt.AlignLeft | Qt.AlignVCenter)
            val = "--" if v is None else (f"{v:.1f} {u}" if u == "GB" else f"{v:.0f} {u}")
            self.text(p, cx - 110, y, 220, 22, val, 13, TXT, Qt.AlignRight | Qt.AlignVCenter, QFont.DemiBold)

        # ventoinhas
        p.setPen(QPen(FAINT, 1))
        p.drawLine(QPointF(32 * s, 455 * s), QPointF((W - 32) * s, 455 * s))
        self.text(p, 32, 466, 200, 18, "VENTOINHAS", 10, DIM, Qt.AlignLeft | Qt.AlignVCenter, QFont.DemiBold)
        fans = (d.get("fans") or [])[:4]
        if not fans:
            self.text(p, 0, 495, W, 30, "sem dados de ventoinhas", 12, DIM)
        colw = (W - 64 - 3 * 24) / 4
        for i, (name, rpm) in enumerate(fans):
            x = 32 + i * (colw + 24)
            c = TXT if rpm else DIM
            self.text(p, x, 492, colw, 20, name, 13, c, Qt.AlignLeft | Qt.AlignVCenter)
            self.text(p, x, 492, colw, 20, f"{rpm:.0f} rpm", 13, c, Qt.AlignRight | Qt.AlignVCenter, QFont.DemiBold)
            self.pill(p, x, 518, colw, 5, rpm / 2500 if rpm else 0)
        p.end()

    def dot_label(self, p, x, y, color, t):
        s = self.scale
        p.setPen(Qt.NoPen)
        p.setBrush(color)
        p.drawEllipse(QPointF(x * s, (y + 8) * s), 3 * s, 3 * s)
        self.text(p, x + 8, y, 50, 16, t, 11, DIM, Qt.AlignLeft | Qt.AlignVCenter)

    def pill(self, p, x, y, w, h, frac):
        s = self.scale
        frac = max(0.0, min(1.0, frac or 0))
        p.setPen(Qt.NoPen)
        p.setBrush(FAINT)
        p.drawRoundedRect(QRectF(x * s, y * s, w * s, h * s), h * s / 2, h * s / 2)
        if frac > 0:
            g = QLinearGradient(x * s, 0, (x + w) * s, 0)
            g.setColorAt(0, C1)
            g.setColorAt(0.5, C2)
            g.setColorAt(1, C3)
            p.setBrush(g)
            p.drawRoundedRect(QRectF(x * s, y * s, max(h, w * frac) * s, h * s), h * s / 2, h * s / 2)

    def spark(self, p, x, y, w, h, data, color):
        s = self.scale
        n = len(data)
        pts = [QPointF((x + w * i / (n - 1)) * s, (y + h - h * min(100, v) / 100) * s) for i, v in enumerate(data)]
        path = QPainterPath(pts[0])
        for a, b in zip(pts, pts[1:]):
            mx = (a.x() + b.x()) / 2
            path.cubicTo(QPointF(mx, a.y()), QPointF(mx, b.y()), b)
        fill = QPainterPath(path)
        fill.lineTo((x + w) * s, (y + h) * s)
        fill.lineTo(x * s, (y + h) * s)
        fill.closeSubpath()
        g = QLinearGradient(0, y * s, 0, (y + h) * s)
        c = QColor(color)
        c.setAlpha(60)
        g.setColorAt(0, c)
        c.setAlpha(0)
        g.setColorAt(1, c)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawPath(fill)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(color, 1.6 * s))
        p.drawPath(path)

    def gauge(self, p, cx, cy, r, value, label, sub):
        s = self.scale
        start, sweep = 225.0, 270.0
        width = 14
        frac = 0.0 if value is None else max(0.0, min(1.0, value / TEMP_MAX))
        hot = value is not None and value >= 85
        box = QRectF((cx - r) * s, (cy - r) * s, 2 * r * s, 2 * r * s)

        # pista
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(FAINT, width * s, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(box, int(-45 * 16), int(sweep * 16))
        # valor com gradiente
        if frac > 0.001:
            cg = QConicalGradient(cx * s, cy * s, start)
            if hot:
                cg.setColorAt(0, HOT)
                cg.setColorAt(1, HOT)
            else:
                cg.setColorAt(0.0, C1)
                cg.setColorAt(0.4, C2)
                cg.setColorAt(0.75, C3)
                cg.setColorAt(1.0, C1)
            p.setPen(QPen(cg, width * s, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(box, int(start * 16), int(-sweep * frac * 16))

        # escala
        for k in range(0, 11):
            a = math.radians(start - sweep * k / 10)
            r1 = r - width - (8 if k % 5 == 0 else 5)
            r0 = r - width - 2
            on = value is not None and k / 10 <= frac
            col = QColor(255, 255, 255, 170 if on else 50)
            p.setPen(QPen(col, (1.6 if k % 5 == 0 else 1) * s, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF((cx + r0 * math.cos(a)) * s, (cy - r0 * math.sin(a)) * s),
                       QPointF((cx + r1 * math.cos(a)) * s, (cy - r1 * math.sin(a)) * s))
            if k % 2 == 0:
                rl = r - width - 24
                self.text(p, cx + rl * math.cos(a) - 15, cy - rl * math.sin(a) - 8, 30, 16, str(k * 10), 10,
                          QColor(255, 255, 255, 190 if on else 80))

        # ponteiro (poligono afilado, anti-aliased, com brilho)
        a = math.radians(start - sweep * frac)
        ux, uy = math.cos(a), -math.sin(a)
        nx, ny = -uy, ux
        tip = r - width - 30
        base = 20
        poly = [QPointF((cx + ux * base + nx * 3.2) * s, (cy + uy * base + ny * 3.2) * s),
                QPointF((cx + ux * tip) * s, (cy + uy * tip) * s),
                QPointF((cx + ux * base - nx * 3.2) * s, (cy + uy * base - ny * 3.2) * s)]
        path = QPainterPath(poly[0])
        path.lineTo(poly[1])
        path.lineTo(poly[2])
        path.closeSubpath()
        glow = QColor(HOT if hot else C2)
        glow.setAlpha(60)
        p.setPen(QPen(glow, 6 * s, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        mid = QPointF((poly[0].x() + poly[2].x()) / 2, (poly[0].y() + poly[2].y()) / 2)
        ng = QLinearGradient(mid, poly[1])
        ng.setColorAt(0, QColor(255, 255, 255, 40))
        ng.setColorAt(1, QColor(255, 255, 255, 255))
        p.setPen(Qt.NoPen)
        p.setBrush(ng)
        p.drawPath(path)
        hub = QRadialGradient(cx * s, cy * s, 14 * s)
        hub.setColorAt(0, QColor(255, 255, 255, 60))
        hub.setColorAt(1, QColor(255, 255, 255, 0))
        p.setBrush(hub)
        p.drawEllipse(QPointF(cx * s, cy * s), 14 * s, 14 * s)

        # valor
        val = "--" if value is None else f"{value:.0f}"
        self.text(p, cx - 100, cy + 28, 200, 70, val, 54, HOT if hot else TXT, weight=QFont.Light)
        self.text(p, cx - 100, cy + 94, 200, 20, f"{label}  ·  °C", 13, C2, weight=QFont.DemiBold)
        self.text(p, cx - 160, cy + 122, 320, 20, sub, 12, DIM)


if __name__ == "__main__":
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
    app = QApplication(sys.argv)
    w = Widget()
    w.show()
    sys.exit(app.exec())
