"""Two ground interactions, synchronized by the machine's monotonic clock."""
import math
import random
import time
from PyQt5.QtCore import QPointF, Qt
from PyQt5.QtGui import QColor, QPen
from pet_flight import smooth, mix

KINDS = ("luck_test", "sit_close")


def busy(p, peer):
    return (not peer or p.dragging or p.wasd_control or p.ride_token
            or peer.extra.get("wasd_control") or peer.extra.get("ride_token")
            or peer.state in ("drag", "manual", "passenger", "duo_flight"))


def request(p, peer, kind):
    if busy(p, peer):
        p.say("先放开鼠标、退出手动控制和同乘再试吧。")
        return
    if p.link:
        p.link.send_event("story_request", p.partner, {"kind": kind})


def receive(p, peer, event, data):
    if event == "story_stop":
        if getattr(p, "story", None) and p.story["start"] == data.get("start"):
            stop(p, False)
        return True
    if event not in ("story_request", "story_start"):
        return False
    kind = data.get("kind")
    if kind not in KINDS or busy(p, peer):
        return True
    if not p.leader and event == "story_request":
        p._prepare_motion()
        p.active_screen_idx = p._clamp_screen_idx(peer.screen)
        lo, hi = p._min_pos_x(), p._max_pos_x()
        x = max(lo, min(hi, p.pos_x))
        center = peer.center_x - p.win_w / 2
        quiet = kind == "sit_close"
        gap = (p.sprite_size + peer.sprite_size) * (.32 if quiet else .40)
        side = -1 if x < center else 1
        if not lo <= center + side * gap <= hi:
            side *= -1
        target = max(lo, min(hi, center + side * gap))
        edge = lo if side < 0 else hi
        if quiet and abs(edge-target) < p.sprite_size and abs((lo+hi-edge)-center) > gap+p.sprite_size:
            side *= -1
            edge = lo if side < 0 else hi
            target = center + side*gap
        corner = edge if quiet else x
        approach = min(5., abs(corner-x)/p.sprite_size)
        run = abs(edge-target) if not quiet and random.random() < .40 else 0
        data = dict(kind=kind, start=time.monotonic(), origin=x, target=target,
                    side=side, edge=edge, gap=abs(center-target),
                    approach=approach, corner=corner,
                    arrive=approach+(1.9 if quiet else .2) + min(7., abs(target-corner)/(p.sprite_size*.65)),
                    chase=min(5., run/p.sprite_size) if run > p.sprite_size*.5 else 0.)
        if not p.link.send_event("story_start", p.partner, data):
            return True
    elif not (p.leader and event == "story_start"):
        return True
    p._prepare_motion()
    p.pos_y = p._floor_pos_y()
    p.raincloud_life = 0.
    p.story = dict(data, step=-1, pose=None)
    tick(p, peer)
    return True


def stop(p, notify=True):
    d, p.story = p.story, None
    if p.state == d["pose"] and not p.dragging and not p.wasd_control:
        p._set_state("idle")
        p.next_auto_action = random.uniform(5, 10)
        p.bubble_life = 0
    if d["kind"] == "sit_close" and p.state != "cry":
        p.raincloud_life = 0
    if notify and p.link:
        p.link.send_event("story_stop", p.partner, {"start": d["start"]})


def tick(p, peer):
    d = getattr(p, "story", None)
    if not d:
        return
    if busy(p, peer) or (d["pose"] and d["pose"] != p.state):
        stop(p)
        return
    age = time.monotonic() - d["start"]
    t = age - d["arrive"]
    quiet = d["kind"] == "sit_close"
    chase = d["chase"]
    if t >= (13 if quiet else 13.6 + chase):
        stop(p, False)
        return
    p.idle_since_interact = 0
    leader = p.leader
    p.facing_right = (d["side"] > 0) == leader
    pose = "sit_smug" if leader else "sit_beg"
    if not leader:
        delay = d["approach"] + (1.9 if quiet else .2)
        x = d["target"]
        if age < d["approach"]:
            pose = "walk"
            x = mix(d["origin"], d["corner"], smooth(age/d["approach"]))
            p.facing_right = d["corner"] > d["origin"]
        elif age < delay:
            x = d["corner"]
            if quiet:
                p.raincloud_life = delay-age+.5
        elif t < 0:
            pose = "walk"
            x = mix(d["corner"], x, smooth((age-delay)/(d["arrive"]-delay)))
            p.facing_right = d["target"] > d["corner"]
        elif not quiet and t >= 7.4:
            pose = "happy"
            if chase:
                x = mix(x, d["edge"], smooth((t-7.4)/chase))
                if t < 7.4 + chase:
                    pose = "walk"
                    p.facing_right = d["side"] > 0
        p.walk_dir = 1 if p.facing_right else -1
        p.pos_x = x
        p.move(round(x), round(p.pos_y))
    if leader and not quiet and 3.3 <= t < 7.4:
        pose = "sword_pose"
    if quiet and t >= 7.8:
        pose = "sleep"
    if pose != d["pose"]:
        p._set_state(pose, 60)
        d["pose"] = pose
    if quiet:
        lines = [(0, False, "……我待在这里也没关系吗？", 2.9),
                 (3.1, True, "你都坐下了还问什么？", 2.7),
                 (6, False, "嘿嘿。", 1.6)]
    else:
        lines = [(0, False, "你真的不怕我把你的好运吸光吗？", 3.1),
                 (3.3, True, "那就试试看啊，本小姐倒想知道你能吸走多少。", 3.7),
                 (7.5+chase, False, "……怎么反而捡到钱了？", 2.9),
                 (10.6+chase, True, "哼哼，知道天人的厉害了吧！", 2.9)]
    for i, (at, speaker, line, duration) in enumerate(lines):
        if t >= at and i > d["step"]:
            d["step"] = i
            if leader == speaker:
                p.say(line, duration=duration)
                if not quiet and i == 2:
                    p.coins += 1
                    p._save_config()
                    p._spawn_sparkles(8)
                if not quiet and i == 3:
                    p._spawn_sparkles(6)


def paint(p, q):
    d = getattr(p, "story", None)
    if not d or d["kind"] != "luck_test":
        return
    t = time.monotonic() - d["start"] - d["arrive"]
    if not 2.9 <= t < 7.5+d["chase"]:
        return
    s, sign = p.sprite_size, d["side"]
    q.save()
    q.translate(p.win_w/2, p.sprite_ground_offset)
    q.setPen(Qt.NoPen)
    if t < 6.4:
        for i in range(12):
            u = smooth((t-2.9-i*.052)/2.2)
            if (u >= .5) != p.leader:
                continue
            r = s*(.036+.012*math.sin(i))*(1-smooth((t-5.85)/.55))
            x = sign*d["gap"]*((1 if p.leader else 0)-u)
            y = -s*(.83+.12*math.sin(math.pi*u)+.043*math.sin(5*t+i))
            q.setBrush(QColor(42, 28, 65, 155))
            q.drawEllipse(QPointF(x,y), r,r)
    if not p.leader and t >= 6.25:
        fall = min(1., (t-6.25)/1.15)
        ahead = (1-smooth((t-7.4)/d["chase"])) if d["chase"] else 0
        x = sign*s*(.52*ahead*fall-.31*(1-fall))
        y = -s*(.06+.94*(1-fall*fall)+.08*abs(math.sin(10*(t-7.4)))*ahead)
        q.translate(x,y)
        q.rotate(sign*t*420)
        q.setPen(QPen(QColor("#995019"), max(1.,s*.009)))
        q.setBrush(QColor("#ffca36"))
        q.drawEllipse(QPointF(),s*.058,s*.058)
        q.setBrush(QColor("#fff6ad"))
        q.drawRoundedRect(-2,-6,4,12,2,2)
    q.restore()
