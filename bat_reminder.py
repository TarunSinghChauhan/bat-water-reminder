"""Bat water reminder: a bat drops from the top of your screen.

Install:  pip install PyQt6
Test:     python bat_reminder.py --now
Run:      python bat_reminder.py --every 10
"""
import argparse
import math
import sys
import time
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import (QAction, QColor, QFont, QIcon, QImage, QPainter,
                         QPainterPath, QPen, QPixmap)
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon, QWidget

W, H = 520, 420
CX = 415  # horizontal position of the figure inside the window
TEXT_COLOR = "#d9d9d9"  # colour of the reminder text
# optional: your own art, saved next to this script
CUSTOM = [Path(__file__).with_name("character" + ext) for ext in (".png", ".jpg", ".jpeg")]


def load_art():
    """Load your picture and make the white area around it transparent."""
    path = next((c for c in CUSTOM if c.exists()), None)
    img = QImage(str(path)) if path else QImage()
    if img.isNull():
        return QPixmap()
    img = img.scaled(440, 560, Qt.AspectRatioMode.KeepAspectRatio,
                     Qt.TransformationMode.SmoothTransformation)
    img = img.convertToFormat(QImage.Format.Format_ARGB32)
    w, h = img.width(), img.height()
    todo = [(x, y) for x in range(w) for y in (0, h - 1)]
    todo += [(x, y) for y in range(h) for x in (0, w - 1)]
    while todo:  # spread inward from the edges, so white inside the figure stays
        x, y = todo.pop()
        if 0 <= x < w and 0 <= y < h:
            c = img.pixelColor(x, y)
            if c.alpha() and min(c.red(), c.green(), c.blue()) > 235:
                img.setPixelColor(x, y, QColor(0, 0, 0, 0))
                todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    return QPixmap.fromImage(img)


def ellipse(p, color, x, y, rx, ry):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(x, y), rx, ry)


def shape(p, color, start, *curves, edge=None):
    path = QPainterPath(QPointF(*start))
    for cx, cy, x, y in curves:
        path.quadTo(cx, cy, x, y)
    p.setPen(QPen(QColor(edge), 1) if edge else Qt.PenStyle.NoPen)
    p.setBrush(QColor(color))
    p.drawPath(path)


def draw_bat(p):
    """A small fruit bat hanging upside down. (0, 0) is where its feet grip."""
    for x in (-13, 13):                                   # feet
        p.setPen(QPen(QColor("#4a3429"), 6, cap=Qt.PenCapStyle.RoundCap))
        p.drawLine(QPointF(x, 22), QPointF(x / 4, 2))
    ellipse(p, "#8a5a3c", 0, 62, 36, 48)                  # body
    for s in (-1, 1):                                     # folded wings
        shape(p, "#5b4a63", (s * 24, 24),
              (s * 68, 58, s * 40, 122), (s * 26, 98, s * 14, 114),
              (s * 6, 90, s * 8, 76), (s * 34, 56, s * 24, 24))
    ellipse(p, "#e08a3c", 0, 94, 33, 20)                  # fluffy ruff
    for s in (-1, 1):                                     # round ears
        ellipse(p, "#6b4532", s * 24, 148, 13, 18)
        ellipse(p, "#d99a8b", s * 24, 149, 6, 10)
    ellipse(p, "#a06a47", 0, 118, 32, 29)                 # head
    for s in (-1, 1):                                     # eyes
        ellipse(p, "#1d1512", s * 13, 115, 8, 9)
        ellipse(p, "#ffffff", s * 13 - 2, 118, 2.5, 2.5)
    ellipse(p, "#2e1f19", 0, 130, 5, 4)                   # nose


def draw_swarm(p, t, strength):
    """Little bats that burst out, circle and flap. t is seconds since arrival."""
    spread = min(1.0, t / 1.2)
    for i in range(9):
        a = i * 2.4 + t * (0.7 + 0.12 * (i % 3))
        x = CX + math.cos(a) * (55 + 8 * (i % 5)) * spread
        y = 190 + math.sin(a * 1.3) * (100 + 10 * (i % 4)) * spread
        flap = math.sin(t * 16 + i) * 9
        size = 0.7 + 0.15 * (i % 3)
        p.save()
        p.setOpacity(strength)
        p.translate(x, y)
        p.scale(size, size)
        for s in (-1, 1):
            shape(p, "#000000", (0, -3), (s * 12, -14 - flap, s * 24, -flap),
                  (s * 17, 1 - flap / 2, s * 14, 6 - flap / 3), (s * 8, 1, 0, 5), edge="#8a8a8a")
            ellipse(p, "#000000", s * 3, -7, 2, 4)
        ellipse(p, "#000000", 0, 0, 5, 7)
        p.restore()


class Reminder(QWidget):
    def __init__(self, message, stay):
        super().__init__()
        self.message, self.drop = message, 0.0
        self.art = load_art()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self.resize(W, H)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        self.anim = QVariantAnimation(self, duration=1100)
        self.anim.valueChanged.connect(self._step)
        self.anim.finished.connect(self._finished)
        self.timeout = QTimer(self, singleShot=True, interval=stay * 1000)
        self.timeout.timeout.connect(self.leave)
        self.leaving = False
        self.born = time.monotonic()
        self.flapper = QTimer(self, interval=30)
        self.flapper.timeout.connect(self.update)

    def _step(self, value):
        self.drop = value
        self.update()

    def _finished(self):
        if self.leaving:
            self.hide()
            self.flapper.stop()

    def _play(self, start, end, curve):
        self.anim.stop()
        self.anim.setStartValue(float(start))
        self.anim.setEndValue(float(end))
        self.anim.setEasingCurve(curve)
        self.anim.start()

    def arrive(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.right() - W + 1, area.top())
        self.leaving = False
        self.born = time.monotonic()
        self.flapper.start()
        self.show()
        self.raise_()
        self._play(0, 1, QEasingCurve.Type.OutBack)
        self.timeout.start()

    def leave(self):
        self.leaving = True
        self.timeout.stop()
        self._play(self.drop, 0, QEasingCurve.Type.InCubic)

    def mousePressEvent(self, _):
        self.leave()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        feet = -240 + 340 * self.drop
        p.setPen(QPen(QColor("#b9c0cc"), 2))
        p.drawLine(QPointF(CX, 0), QPointF(CX, feet))

        draw_swarm(p, time.monotonic() - self.born, max(0.0, min(1.0, self.drop)))

        p.save()
        p.translate(CX, feet)
        if self.art.isNull():
            p.scale(1.25, 1.25)
            draw_bat(p)
        else:
            img = self.art.scaled(220, 280, Qt.AspectRatioMode.KeepAspectRatio,
                                  Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(-img.width() // 2, 0, img)
        p.restore()

        p.setOpacity(max(0.0, min(1.0, self.drop)))
        card = QRectF(20, 150, 270, 100)
        p.setPen(QPen(QColor("#6e6e6e"), 2))
        p.setBrush(QColor("#0d0d0d"))
        p.drawRoundedRect(card, 14, 14)
        p.setPen(QColor(TEXT_COLOR))
        p.setFont(QFont(self.font().family(), 15, QFont.Weight.Bold))
        p.drawText(card.adjusted(16, 10, -16, -30),
                   Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, self.message)
        p.setPen(QColor("#8c8c8c"))
        p.setFont(QFont(self.font().family(), 10))
        p.drawText(card.adjusted(16, 66, -16, -8), Qt.AlignmentFlag.AlignVCenter,
                   "Click to dismiss")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=float, default=10, help="minutes between reminders")
    ap.add_argument("--stay", type=int, default=15, help="seconds on screen")
    ap.add_argument("--message", default="Hey tech nerd, it's time to drink water!")
    ap.add_argument("--now", action="store_true", help="show one immediately")
    args = ap.parse_args()
    if args.every <= 0 or args.stay <= 0:
        ap.error("--every and --stay must be greater than 0")

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    win = Reminder(args.message, args.stay)

    icon = QPixmap(64, 64)
    icon.fill(Qt.GlobalColor.transparent)
    p = QPainter(icon)
    ellipse(p, "#8a8a8a", 32, 32, 22, 22)
    p.end()
    tray = QSystemTrayIcon(QIcon(icon))
    menu = QMenu()
    for label, slot in (("Remind me now", win.arrive), ("Quit", app.quit)):
        action = QAction(label, menu)
        action.triggered.connect(slot)
        menu.addAction(action)
    tray.setContextMenu(menu)
    tray.show()

    timer = QTimer(interval=int(args.every * 60_000))
    timer.timeout.connect(win.arrive)
    timer.start()
    if args.now:
        win.arrive()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()