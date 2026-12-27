"""Motion shared by the desktop pets. All distances are Qt logical pixels."""
import math
import random
import uuid

from PyQt5.QtCore import Qt, QPointF

AIR = ("flight", "landing", "duo_flight", "passenger")
MOTION = AIR + ("manual",)
KEYS = {Qt.Key_A: "a", Qt.Key_D: "d", Qt.Key_W: "w", Qt.Key_S: "s"}


def mix(a, b, t):
    return a + (b - a) * t


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


class FlightMixin:
    def _init_flight(self, leader):
        self.leader = leader
        self.partner = "shion" if leader else "tenshi"
        self.flight_enabled = bool(self.cfg.get("flight_enabled", True))
        self.wasd_control = bool(self.cfg.get("wasd_control", False))
        self.wasd_keys = set()
        self.manual_moving = False
        self.walk_target_x = None
        self.ride_token = None
        self.ride_wait = 0
        self.ride_missed = 0
        self.sky_delay = random.uniform(14, 32)
        self.duo_image = None

    def _air_frame(self):
        if self.state == "duo_flight":
            return "duo_flight"
        if self.state in ("flight", "landing") or (
                self.state == "manual" and self.pos_y < self._floor_pos_y() - 0.5):
            return "ride_blink" if self.is_blinking else "ride"
        if self.leader and self.state == "peek_edge" and "peek_blink" in self.cache_left:
            return "peek_blink" if self.is_blinking else "peek_edge"
        return None

    def _leave_ride(self):
        if self.ride_token:
            token, self.ride_token = self.ride_token, None
            self.ride_wait = 0
            if getattr(self, 'link', None):
                self.link.send_event("ride_end", self.partner, {"id": token})

    def _before_state(self, state):
        if self.ride_wait and state != 'duo_flight':
            self._leave_ride()
        if self.ride_token and self.state in ("duo_flight", "passenger") and self.state != state:
            self._leave_ride()
        if state != "manual" and self.state == "manual":
            self.wasd_keys.clear()
            self.manual_moving = False

    def _prepare_motion(self):
        self._exit_peek()
        self.walk_target_x = self.walk_on_arrive = None
        self.walk_together_peer = False
        self.vx = self.vy = 0.
        self.idle_since_interact = 0.
        self.bubble_life = 0.
        self.wasd_keys.clear()
        self.manual_moving = False
        self.sky_delay = random.uniform(35, 65)
        self.particles.clear()
        if self.leader:
            self.sword_aura_life = self.raincloud_life = self.dizzy_stars_life = 0.

    def _land(self):
        self._leave_ride()
        self.wasd_keys.clear()
        self.manual_moving = False
        self.landing_y = self.pos_y
        dy = self._floor_pos_y() - self.pos_y
        if dy > 1:
            self._set_state("landing", max(.35, min(2., dy / 510.)))
        else:
            self._touch_down()

    def _touch_down(self):
        self.pos_y = self._floor_pos_y()
        self._set_state("manual" if self.wasd_control else
                        "watch" if self.pomo_mode == "focus" else "idle", 0.)
        self.next_auto_action = random.uniform(6., 10.)

    def _set_wasd_control(self, checked):
        self.wasd_control = checked
        self.wasd_keys.clear()
        self.manual_moving = False
        if checked:
            if not self.dragging and self.state != "fall":
                self._prepare_motion()
                self._set_state("manual", 0.)
            self.say("手动控制开启，W 起飞，S 下降，A / D 左右移动。" if self.flight_enabled
                     else "地面手动控制开启，A / D 左右走。", duration=2.6)
        else:
            if self.state == "manual":
                self._land()
            self.say("手动控制已关闭。", duration=1.8)

    def _flight_option(self, attr, checked):
        if attr == "wasd_control":
            self._set_wasd_control(checked)
        elif attr == "flight_enabled" and not checked:
            self._leave_ride()
            if self.state in MOTION:
                self._land()

    def _motion_key(self, event):
        key = event.key()
        if key == Qt.Key_M:
            if not event.isAutoRepeat():
                self._toggle_opt("wasd_control", not self.wasd_control)
        elif self.wasd_control and key in KEYS:
            if not self.dragging and not event.isAutoRepeat():
                if self.state == "landing" and not self.flight_enabled:
                    return True
                if self.state != "manual":
                    self._prepare_motion()
                    self._set_state("manual", 0.)
                self.wasd_keys.add(KEYS[key])
                self.idle_since_interact = 0
        else:
            return False
        event.accept()
        return True

    def keyReleaseEvent(self, event):
        if event.key() in KEYS and self.wasd_control:
            if not event.isAutoRepeat():
                self.wasd_keys.discard(KEYS[event.key()])
            event.accept()
            return
        super().keyReleaseEvent(event)

    def focusOutEvent(self, event):
        self.wasd_keys.clear()
        self.manual_moving = False
        super().focusOutEvent(event)

    def _move_manual(self, dt):
        dx = int("d" in self.wasd_keys) - int("a" in self.wasd_keys)
        dy = (int("s" in self.wasd_keys) - int("w" in self.wasd_keys)) if self.flight_enabled else 0
        distance = max(210, self.sprite_size * 1.25) * dt / max(1., math.hypot(dx, dy))
        self.pos_x = max(self._min_pos_x(), min(self._max_pos_x(), self.pos_x + dx * distance))
        top = self._screen_avail(self.active_screen_idx).top() - self.pad_top + (self.sprite_size * .12 if self.leader else 16)
        floor = self._floor_pos_y()
        self.pos_y = min(floor, max(top, self.pos_y + dy * distance)) if self.flight_enabled else floor
        if dx:
            self.facing_right = dx > 0
        self.manual_moving = bool(dx)
        if self.pos_y < floor - .5:
            return self._hover(dx)
        if dx:
            self.walk_phase += dt * 10.5
            return -abs(math.sin(self.walk_phase)) * 2.4, dx * 1.6
        return 0., 0.

    def _hover(self, direction):
        t = self.global_time
        bob = (2.6 if self.leader else 5.0) * math.sin(t * 2.7)
        return bob - 4., direction * 2.6 + math.sin(t * 1.75) * 1.2

    def do_flight(self):
        if not self.flight_enabled or "ride" not in self.cache_left:
            self.say("先在右键菜单开启「允许飞行」吧。")
            return
        if not self.dragging and self.state not in ("duo_flight", "passenger"):
            self._start_path(False)

    def _start_path(self, shared):
        self._prepare_motion()
        self.origin = self.pos_x, self.pos_y
        self.travel = 1 if self.pos_x < (self._min_pos_x() + self._max_pos_x()) / 2 else -1
        self.trip_height = random.uniform(.68, .90)
        self._set_state("duo_flight" if shared else "flight", 14. if shared else 11.)

    def _path(self):
        floor = self._floor_pos_y()
        top = min(floor, self._screen_avail(self.active_screen_idx).top())
        lo, hi = self._min_pos_x(), max(self._min_pos_x(), self._max_pos_x())
        x0, y0 = self.origin
        t = min(1., self.state_time / self.state_duration)
        if self.state == "duo_flight":
            # Smooth ascent, a complete ellipse, then land on the original spot.
            mid = (hi + lo) / 2
            a = self.travel * .44 * (hi - lo)
            h = floor - top
            if t < .18:
                x = mix(x0, mid - a, smooth(t / .18))
                y = mix(y0, top + .43*h, smooth(t / .18))
            elif t < .82:
                theta = math.tau * smooth((t - .18) / .64)
                x = mid - a * math.cos(theta)
                y = top + h * (.43 - .36 * math.sin(theta))
            else:
                x = mix(mid - a, x0, smooth((t - .82) / .18))
                y = mix(top + .43*h, floor, smooth((t - .82) / .18))
        else:
            x = mix(x0, mix(lo, hi, .92 if self.travel > 0 else .08), smooth(t))
            rise = smooth(t / .28) * smooth((1 - t) / .28)
            y = mix(mix(y0, floor, t), floor - (floor - top) *
                    (self.trip_height + .07 * math.sin(t * math.tau * 2)), rise)
            self.facing_right = self.travel > 0
        direction = max(-1., min(1., (x - self.pos_x) * .7))
        self.pos_x, self.pos_y = max(lo, min(hi, x)), min(floor, max(top, y))
        if t >= 1.:
            self._touch_down()
        return self._hover(direction)


    def _flight_clock(self, dt):
        if self.ride_wait:
            self.ride_wait = max(0., self.ride_wait - dt)
            if not self.ride_wait:
                self._leave_ride()
                self.say("没接上，等一下再试试吧。")
            return
        if self.state in ("passenger", "duo_flight"):
            # A lost UDP packet or a closed companion must never strand an invisible pet.
            peer = self.link.get_peer(self.partner) if self.link else None
            if peer and peer.extra.get("ride_token") == self.ride_token:
                self.ride_missed = 0.
            else:
                self.ride_missed += dt
                if self.ride_missed > 2.5:
                    self._land()
            return
        if self.dragging or self.pomo_mode or self.state not in ("watch", "idle", "walk"):
            return
        if self.wasd_control:
            if self.state == "idle":
                self._set_state("manual")
            return
        if self.flight_enabled and self.auto_walk and not self.smoke_render:
            self.sky_delay -= dt
            if self.sky_delay <= 0 and self.state == "idle" and self.walk_target_x is None:
                self.do_flight()

    def _motion_step(self, dt):
        if self.state == "manual":
            return self._move_manual(dt)
        if self.state in ("flight", "duo_flight"):
            return self._path()
        if self.state == "passenger":
            if self.state_time >= self.state_duration:
                self._land()
            return 0., 0.
        t = self.state_time / self.state_duration
        self.pos_y = mix(self.landing_y, self._floor_pos_y(), smooth(t))
        if t >= 1.:
            self._touch_down()
        return self._hover(0.)

    def _request_ride(self, peer):
        if self.ride_token or self.dragging:
            return
        if not (self.flight_enabled and peer.extra.get("flight_enabled")):
            self.say("两个人都开启「允许飞行」才能一起兜风哦。")
            return
        self.ride_token = uuid.uuid4().hex
        self.ride_wait = 2.
        self.ride_missed = 0.
        self.link.send_event("ride_offer", self.partner, {"id": self.ride_token})

    def _ride_event(self, kind, payload):
        if kind not in ("ride_offer", "ride_ok", "ride_end"):
            return False
        token = payload.get("id")
        if not token or not self.link:
            return True
        if kind == "ride_offer" and not self.leader:
            if self.flight_enabled and not self.dragging and not self.ride_token:
                self._prepare_motion()
                self.ride_token = token
                self.ride_missed = 0.
                self._set_state("passenger", 18.)
            self.link.send_event("ride_ok" if token == self.ride_token else "ride_end",
                                 self.partner, {"id": token})
        elif token == self.ride_token:
            if kind == "ride_ok" and self.leader and self.ride_wait:
                self.ride_wait = 0.
                if self.flight_enabled and not self.dragging:
                    self._start_path(True)
                else:
                    self._leave_ride()
            elif kind == "ride_end":
                self.ride_token = None
                self.ride_wait = 0.
                if self.state in ("duo_flight", "passenger"):
                    self._land()
        return True

    def _paint_motion(self, p, name, fx, fy):
        if self.state == "passenger":
            # Both characters are drawn on a single keystone in the leader's window.
            return True
        s = self.sprite_size
        if self.state == "duo_flight":
            size = round(s * 1.36)
            if self.duo_image is None or self.duo_image.width() != size:
                self.duo_image = self.raw_pixmaps[name].scaled(
                    size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.save()
            p.translate(self.win_w * .5 + fx, self.sprite_ground_offset + self.bob_y + fy)
            p.rotate(self.angle_deg * .65)
            p.drawPixmap(QPointF(-size * .5, -size * (486. / 512.)), self.duo_image)
            p.restore()
            return True
        if self.state != "peek_edge" or not self.leader:
            return False
        # Tenshi stands on a level keystone. The stone adds height below
        # her boots, so match the hat-to-boot height to the idle sprite.
        left = self.peek_side == "left"
        side = -1 if left else 1
        pm = self.peek_frames[name, left] if (name, left) in self.peek_frames else (
            self.cache_right[name] if left else self.cache_left[name])
        reveal = smooth(self.peek_progress)
        offset = side * pm.width() * .45 * (1.0 - reveal)
        x = (0 if left else self.win_w - pm.width()) + offset
        rise = pm.height() - s
        y = self.pad_top - rise + self.bob_y * .75 + fy
        p.drawPixmap(QPointF(x, y), pm)
        if self.bubble_life > 0 and self.bubble_text and reveal > .7:
            self._draw_bubble(p, fx + side * (self.win_w * .5 - s * .29), fy - rise)
        return True
