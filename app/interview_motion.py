"""Small interruptible Tk color and level transitions. No nested event loop."""

import time


def blend(start, end, t):
    f = max(0.0, min(t, 1.0))
    return "#" + "".join(
        f"{round(int(start[i : i + 2], 16) * (1 - f) + int(end[i : i + 2], 16) * f):02x}"
        for i in (1, 3, 5)
    )


class Tween:
    def __init__(self, widget):
        self.widget = widget
        self.handle = None

    def stop(self):
        if self.handle is not None:
            self.widget.after_cancel(self.handle)
            self.handle = None

    def run(self, duration, draw):
        self.stop()
        begin = time.monotonic()

        def tick():
            self.handle = None
            f = min(1.0, max(0.0, (time.monotonic() - begin) * 1000 / duration))
            draw(1 - (1 - f) ** 3)
            if f < 1:
                self.handle = self.widget.after(16, tick)

        tick()

    def fade(self, source, target, apply, duration=155):
        self.run(duration, lambda f: apply(blend(source, target, f)))
