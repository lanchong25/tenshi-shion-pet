"""Layered key animation for the shared keystone and Tenshi's lifted poses."""
import math
from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

sin = math.sin


def drag_pose(t):
    """Hold poses long enough to read. Return to a relaxed pose after each gesture."""
    if t < .32:
        return 0
    phase = (t - .32) % 3.6
    for limit, index in ((.40, 1), (1.32, 3), (1.78, 2), (2.58, 3),
                         (2.94, 0), (3.24, 1)):
        if phase < limit:
            return index
    return 3


def _wind(t, side):
    # Two curls respond at different rates. Drop the tips when docking.
    lag = .135 * side
    lift = min(1., max(0., min((t-lag)/1.35, (14.-t+lag)/1.55)))
    lift *= lift * (3.-2.*lift)
    wave = sin(4.35*t - side*1.07) + .32*sin(8.35*t + side*1.6)
    breeze = (1.92 + .78*wave + .33*sin(1.4*t - lag)) * lift
    level = max(0, min(3, int(breeze + .5)))
    # Follow-through between drawn key poses. The pivot remains under the hairline.
    turn = (breeze-level)*8. + 2.1*sin(t*5.-side) + 1.5*sin(t*2.7)
    return (0, 1, 3, 2)[level], turn if not side else -turn


def _expressions(t):
    # A double blink, two call-and-response beats and a shared laugh near the turn.
    def during(*beats):
        return any(start <= t < start+duration for start,duration in beats)
    return (
        (during((.76,.16),(2.86,.15),(3.13,.12),(5.22,.18),(6.79,.49),
                (9.36,.16),(11.72,.16),(13.22,.18)),
         during((1.14,.82),(3.76,.62),(6.54,1.06),(9.98,.9),(12.5,.51))),
        (during((1.53,.17),(3.91,.16),(5.79,.13),(6.05,.15),(7.03,.57),
                (8.93,.17),(10.69,.18),(12.6,.17)),
         during((0.,.63),(1.35,.79),(3.1,1.52),(5.31,.55),(6.87,1.2),
                (9.72,1.7),(12.35,.8),(13.59,.41)))
    )


class Breeze:
    def __init__(self, folder):
        self.folder = folder
        self.layers = None
        self.sample_width = 0
        self.filtered = {}
        self.extra = {}
        self.size = 0

    def drag(self, index, size, mirrored, fallback):
        if size != self.size:
            self.size = size
            self.extra.clear()
        key = (index, mirrored)
        if key not in self.extra:
            source = QPixmap(str(self.folder / ('laugh.png' if index == 2 else 'paws.png')))
            if source.isNull():
                return fallback
            layer = source.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if mirrored:
                layer = QPixmap.fromImage(layer.toImage().mirrored(True, False))
            self.extra[key] = layer
        return self.extra[key]

    def load(self):
        if self.layers is None:
            names = ['body'] + [person+part for person in ('ten', 'shi')
                                for part in ('', 'Blink', 'Smile', '0', '1', '2', '3')]
            self.layers = {name: QPixmap(str(self.folder / (name+'.png'))) for name in names}
            if any(pm.isNull() or pm.width()!=620 or pm.height()!=600 for pm in self.layers.values()):
                self.layers = {}
            else:
                # In the 620x600 source, the resting smile is at (261,173)
                # and the open mouth at (261,165). Register before scaling,
                # so even the smallest size fully covers the resting line.
                talking = self.layers['ten'].copy()
                painter = QPainter(talking)
                painter.drawPixmap(0, 8, self.layers.pop('tenSmile'))
                painter.end()
                self.layers['tenTalking'] = talking
        return bool(self.layers)

    @staticmethod
    def _fire(p, t):
        # Anchor the flame to the tip, not the foreground characters.
        p.save()
        p.setPen(Qt.NoPen)
        glow = QRadialGradient(QPointF(262,383),55.)
        glow.setColorAt(0., QColor(255,250,137,int(160 + 52*sin(12*t))))
        glow.setColorAt(.4, QColor(255,128,25,85))
        glow.setColorAt(1., QColor(255,65,0,0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(262,383),55.,50.)
        for i in range(8):
            u = (t*(1.4+.13*(i%4)) + i*.38197) % 1.
            x = 262 + (-1 if i%2 else 1) * u * (31+7*(i%3)) + 7*sin(8*u+i)
            y = 389 - (64 + i%4*10)*u
            p.setBrush(QColor(255, 208 if i%2 else 135, 55, int(250*(1-u*u))))
            p.drawEllipse(QPointF(x,y),2.5*(1-u)+.7,4.5*(1-u)+1)
        path=QPainterPath(QPointF(262,390))
        path.cubicTo(238+10*sin(11*t),365,301+10*sin(t*10),346,264,310+9*sin(t*12))
        p.setPen(QPen(QColor(255,246,155,206),3.4,Qt.SolidLine,Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.restore()

    def paint(self, p, pet, fx, fy):
        if not self.load():
            return False
        # Prefilter once per display size so fine contours don't flicker when rotating.
        unit = pet.sprite_size * 1.36 / 600.
        width = min(620, round(620 * unit * p.device().devicePixelRatioF() * 1.2))
        if width != self.sample_width:
            self.filtered = {name: pix.scaledToWidth(width, Qt.SmoothTransformation)
                             for name, pix in self.layers.items()}
            self.sample_width = width

        def draw(name, x=0, y=0):
            layer = self.filtered[name]
            p.drawPixmap(QRectF(-x, -y, 620., 600.), layer, QRectF(layer.rect()))

        t = pet.state_time % 14.
        p.save()
        p.translate(pet.win_w*.5 + fx, pet.sprite_ground_offset + pet.bob_y + fy)
        p.rotate(pet.angle_deg*.65)
        p.scale(unit, unit)
        p.translate(-310.,-579.)
        expressions = _expressions(t)
        for i, (name,x,y) in enumerate((('ten',192,165),('shi',477,205))):
            cel,angle = _wind(t,i)
            p.save()
            p.translate(x,y)
            p.rotate(angle)
            draw(name + str(cel), x, y)
            p.restore()
        draw('body')
        for i,(name,x,y) in enumerate((('ten',263,182),('shi',417,231))):
            blink,smile = expressions[i]
            # Heads hinge at the neck. Hands and boots stay planted on the moving stone.
            laugh = max(0.,1.-abs(t-7.18)*1.55)
            nod = 1.35*sin(t*3.9+i*1.8) + laugh*2.7*sin(17*t+i)
            tilt = 1.9*sin(t*2.35-i*2.) + (1-2*i)*(1.3*sin(t*1.32)+2.55*laugh)
            p.save()
            p.translate(x,y+nod)
            p.rotate(tilt-pet.angle_deg*.24)
            draw('tenTalking' if name == 'ten' and smile else name, x, y)
            if blink:
                draw(name + 'Blink', x, y)
            if smile and name == 'shi':
                draw(name + 'Smile', x, y)
            p.restore()
        self._fire(p,t)
        p.restore()
        return True
