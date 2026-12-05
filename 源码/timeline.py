"""Continuous transitions shared by live controls and the cinematic preview."""

import math


def approach(current, goal, speed, dt):
    return goal + (current - goal) * math.exp(-speed * dt)


class Timeline:
    def __init__(self):
        self.mode = "tree"
        self.time = 0.
        self.age = 5.
        self.angle = -.08
        self.growth = 1.
        self.scatter = self.focus = self.flare = self.gift = self.star_pulse = 0.
        self.energy = 0.
        self.firework = 5.
        self.photo = 0
        self.is_show = False
        self.show_time = 0.
        self.chapter = 0

    def select(self, mode):
        if self.mode == mode:
            return False
        self.age = 0.
        self.mode = mode
        if mode == "burst":
            self.flare = 1.
        if mode == "tree":
            self.star_pulse = .93
        if mode == "intro":
            self.growth = 0.
            self.gift = 1.
        return True

    def begin(self):
        self.is_show = True
        self.show_time = 0.
        self.chapter = 0
        self.select("intro")

    def cancel(self):
        self.is_show = False
        if self.mode == "intro":
            self.select("tree")

    def update(self, dt, rotation=0.):
        self.time += dt
        self.age += dt
        self.firework += dt
        events = []
        if self.is_show:
            self.show_time += dt
            chapters = ((4.8, "tree", "chime"), (9.1, "burst", "burst"), (12.4, "focus", "narrate"),
                        (17.7, "focus", "next"), (22.0, "tree", "finale"))
            while self.chapter < len(chapters) and self.show_time >= chapters[self.chapter][0]:
                _, mode, cue = chapters[self.chapter]
                self.select(mode)
                events.append(cue)
                if cue == "finale":
                    self.firework = 0.
                self.chapter += 1
            if self.show_time >= 26.0:
                self.is_show = False
        self.angle += dt * (.22 if self.mode == "tree" else .15) + rotation
        self.scatter = approach(self.scatter, float(self.mode in ("burst", "focus")), 3.05, dt)
        self.focus = approach(self.focus, float(self.mode == "focus"), 4.1, dt)
        self.flare = approach(self.flare, 0., 1.95, dt)
        self.star_pulse = approach(self.star_pulse, 0., 1.5, dt)
        self.energy = .5 + .5*math.sin(self.time*2.5)
        if self.mode == "intro":
            reveal = max(0., min(1., (self.age-.85)/3.30))
            self.growth = reveal*reveal*(3-2*reveal)
            self.gift = 1. - max(0., min(1., (self.age-.71)/.86))
            self.flare = max(self.flare, math.exp(-((self.age-1.15)/.30)**2)*.70)
            self.star_pulse = math.exp(-((self.age-4.06)/.35)**2)
        else:
            self.growth = approach(self.growth, 1., 3.1, dt)
            self.gift = approach(self.gift, 0., 6.8, dt)
        return events
