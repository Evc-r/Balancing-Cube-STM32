"""Perspective rendering of the mounted cube in a Z-up world."""
from math import cos, sin, radians, hypot, pi, exp
from time import monotonic

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (
    QColor, QFont, QImage, QLinearGradient, QPainter, QPen, QPolygonF,
    QRadialGradient, QTransform,
)
from PySide6.QtWidgets import QWidget

AXIS = ("#ff886d", "#52e2ba", "#8da9ff")
CENTER = Qt.AlignmentFlag.AlignCenter


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def matrix(q):
    w, x, y, z = q
    return ((1-2*(y*y+z*z), 2*(x*y+z*w), 2*(x*z-y*w)),
            (2*(x*y-z*w), 1-2*(x*x+z*z), 2*(y*z+x*w)),
            (2*(x*z+y*w), 2*(y*z-x*w), 1-2*(x*x+y*y)))


def blend(current, target, t):
    sign = -1 if dot(current, target) < 0 else 1
    q = tuple(a*(1-t) + sign*b*t for a, b in zip(current, target))
    length = hypot(*q)
    return tuple(v / length for v in q)


def gradient(top, bottom):
    paint = QLinearGradient(-220, -295, 155, 315)
    paint.setColorAt(0, QColor(top))
    paint.setColorAt(1, QColor(bottom))
    return paint


def face(axis, sign):
    image = QImage(768, 768, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#0d131b"))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(1.2, 1.2)
    p.translate(320, 320)
    color = QColor(AXIS[axis])
    if sign < 0:
        color = color.darker(120)

    def style(fill, stroke=None, width=1):
        p.setBrush(QColor(fill) if isinstance(fill, str) else fill)
        p.setPen(QPen(QColor(stroke), width) if stroke else Qt.PenStyle.NoPen)

    def disk(radius, fill, stroke=None, width=1, x=0, y=0):
        style(fill, stroke, width)
        p.drawEllipse(QPointF(x, y), radius, radius)

    style(gradient("#c4ced6", "#414e5d"), "#0b1016", 5)
    p.drawRoundedRect(QRectF(-318, -318, 636, 636), 21, 21)
    style(gradient("#465668" if axis == 2 else "#344353", "#16212d"), "#111a24", 4)
    p.drawRoundedRect(QRectF(-307, -307, 614, 614), 18, 18)
    style(gradient("#1d2835", "#111a23"), "#697986", 2)
    p.drawRoundedRect(QRectF(-284, -284, 568, 568), 76, 76)
    for _ in range(4):
        disk(24, "#0b131c", "#647080", 2, 259, 259)
        disk(16, gradient("#c3d0d9", "#707b89"), None, 1, 259, 259)
        style("#15202c")
        p.drawPolygon(QPolygonF([QPointF(259+8*cos(i*pi/3), 259+8*sin(i*pi/3)) for i in range(6)]))
        style(color)
        p.drawRoundedRect(QRectF(-45, -300, 90, 7), 3, 3)
        p.rotate(90)
    disk(267, gradient("#0a101a", "#53606c"), "#101720", 4)
    disk(254, "#0c141e", "#7f90a0", 2)
    disk(243, gradient(color.lighter(123), color.darker(136)), "#060c14", 4)
    disk(220, gradient("#485968", "#202c39"), color.darker(165), 5)
    disk(205, "#101924", "#6e7b86", 2)
    for i in range(36):
        style(color if i % 3 == 0 else "#697681")
        p.drawRect(QRectF(-1.6, -214, 3.2, 6))
        p.rotate(10)
    for _ in range(6):
        style(gradient("#697c8a", "#253240"), "#83909a", 2)
        p.drawPolygon(QPolygonF([QPointF(-47,-203), QPointF(27,-203), QPointF(57,-77),
                                  QPointF(-9,-77)]))
        style("#263545")
        p.drawRoundedRect(QRectF(-16,-185,19,59), 8, 8)
        disk(9, "#1b2935", "#9eacb4", 2, -8, -167)
        p.rotate(60)
    disk(110, gradient("#82929d", "#354552"), "#060d15", 4)
    disk(94, "#1a2633", "#b4c1cb", 2)
    disk(79, gradient("#283848","#111c28"), color, 3)
    p.setPen(color)
    font = QFont("Segoe UI")
    font.setBold(True)
    font.setPixelSize(72)
    p.setFont(font)
    p.drawText(QRectF(-80,-60,160,112), CENTER, ("+" if sign == 1 else "−") + "XYZ"[axis])
    p.end()
    return image


class CubeView(QWidget):
    def __init__(self):
        super().__init__()
        self.textures = {(i,s): face(i,s) for i in range(3) for s in (-1,1)}
        self.current = self.target = (1,0,0,0)
        self.last = monotonic()
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self.setMinimumSize(375, 345)
        self.reset_camera()

    def reset_camera(self):
        self.az, self.el, self.zoom = 0, 14, 1.0
        self.update()

    def mousePressEvent(self, event):
        self.drag = event.position()
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag is None:
            return
        delta = event.position() - self.drag
        self.drag = event.position()
        self.az -= delta.x()*0.45
        self.el = min(87, max(-87, self.el + delta.y()*0.42))
        self.update()

    def mouseReleaseEvent(self, event):
        self.drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def wheelEvent(self, event):
        self.zoom = min(1.5, max(0.62, self.zoom * 1.1**(event.angleDelta().y()/120)))
        self.update()

    def animate(self):
        now = monotonic()
        t = 1 - exp(-max(0, now-self.last)/0.055)
        self.last = now
        if abs(dot(self.current, self.target)) < 1-1e-10:
            self.current = blend(self.current, self.target, t)
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        # On narrow windows center the model below the balance indicator.
        top = max(84, 244 - max(0, w/2 - 245)*.66)
        bottom = h - 48
        cx, cy = w/2, (top+bottom)/2
        scale = min(w*.235, (bottom-top)/3.55)*self.zoom
        az, el = radians(self.az), radians(self.el)
        right = (cos(az), sin(az), 0)
        up = (-sin(az)*sin(el), cos(az)*sin(el), cos(el))
        eye = (sin(az)*cos(el), -cos(az)*cos(el), sin(el))

        def project(v):
            k = scale*10 / (10-dot(eye, v))
            return QPointF(cx+k*dot(right, v), cy-k*dot(up, v))

        bg = QRadialGradient(cx, cy, max(w,h)*.67)
        bg.setColorAt(0, QColor("#233244"))
        bg.setColorAt(1, QColor("#0e151f"))
        p.fillRect(self.rect(), bg)
        p.setPen(QPen(QColor(120,156,188,34), 1))
        if self.el > 0:
            for index in range(-10,11):
                for dim in (0,1):
                    ends = [(index/2,t,-1.78) if dim else (t,index/2,-1.78) for t in (-5,5)]
                    p.drawLine(*(project(x) for x in ends))
            fade = QRadialGradient(cx, cy+scale*.7, scale*3.65)
            fade.setColorAt(0, QColor(14,21,31,0))
            fade.setColorAt(.56, QColor(14,21,31,55))
            fade.setColorAt(1, QColor("#0e151f"))
            p.fillRect(self.rect(), fade)
            for radius in (1.75,1.82,2.4):
                p.setPen(QPen(QColor(139,175,203,51 if radius < 2 else 25), 1.2))
                p.drawPolygon(QPolygonF([project((radius*cos(i*pi/90),radius*sin(i*pi/90),-1.78))
                                          for i in range(180)]))
            p.save()
            shadow = QRadialGradient(0,0,1)
            shadow.setColorAt(0,QColor(0,0,0,190))
            shadow.setColorAt(1,QColor(0,0,0,0))
            p.translate(project((0,0,-1.78)))
            p.scale(scale*1.64, scale*.7)
            p.setBrush(shadow)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(),1,1)
            p.restore()

        axes = matrix(self.current)
        # Supersample foreshortened faces to reduce shimmer during slow turns.
        radius = int(scale*1.8)+3
        factor = 2 if radius <= 420 else 1
        size = 2*radius*factor
        layer = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
        layer.fill(0)
        raster = QPainter(layer)
        raster.setRenderHints(p.renderHints())
        source = QPolygonF([QPointF(0,0),QPointF(768,0),QPointF(768,768),QPointF(0,768)])
        for i, normal in enumerate(axes):
            view = dot(eye,normal)
            if abs(view) <= .10001:
                continue
            sign = 1 if view > 0 else -1
            j,k = ((1,2),(0,2),(0,1))[i]
            u = (-sign if i == 1 else sign)
            corners = QPolygonF([project(tuple(sign*n + u*a*x + b*y for n,x,y in
                                     zip(normal,axes[j],axes[k])))
                                 for a,b in ((-1,1),(1,1),(1,-1),(-1,-1))])
            transform = QTransform()
            dst = QPolygonF([factor*(c-QPointF(cx-radius,cy-radius)) for c in corners])
            if QTransform.quadToQuad(source,dst,transform):
                raster.setTransform(transform)
                raster.drawImage(0,0,self.textures[i,sign])
        raster.end()
        p.drawImage(QRectF(cx-radius,cy-radius,2*radius,2*radius),layer)

        origin = QPointF(73,h-73)
        p.setFont(QFont("Segoe UI",10,QFont.Weight.DemiBold))
        for i in sorted(range(3), key=lambda j: dot(eye, axes[j])):
            v = axes[i]
            d = QPointF(dot(right,v),-dot(up,v))
            color = QColor(AXIS[i])
            p.setPen(QPen(color,2.5))
            p.drawLine(origin, origin+36*d)
            p.setBrush(color)
            p.drawEllipse(origin+36*d,2.5,2.5)
            end = origin+51*d
            p.drawText(QRectF(end.x()-12,end.y()-12,24,24), CENTER, "XYZ"[i])
        p.end()
