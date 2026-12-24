import math
import random
import tkinter as tk
from tkinter import font as tkfont

WIDTH, HEIGHT = 960, 640
NIGHT_TOP, NIGHT_BOTTOM = "#04070f", "#16264f"
GOLD_A, GOLD_B = "#ffd85e", "#ffb030"
CREAM = "#f7f3e6"
SNOW_COLORS = ("#ffffff", "#dbe7ff", "#a9c4ff", "#fff3c4")

TITLE = "Καλόν Χριστούγεννον"
SUBTITLE = "κι Καλόν Νέον Χρόνον"
CHEER = "Χρόνια Πολλά!"
TRANSLIT = "Kalon Christougennon ki Kalon Neon Chronon"

root = tk.Tk()
root.title("Χριστουγεννιάτικη Κάρτα")
root.resizable(False, False)
root.configure(bg=NIGHT_TOP)

canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=NIGHT_TOP,
                   highlightthickness=0)
canvas.pack()

families = set(tkfont.families(root))


def pick(names, default="Helvetica"):
    for name in names:
        if name in families:
            return name
    return default


SERIF = pick(["Georgia", "Palatino Linotype", "DejaVu Serif",
              "Times New Roman"])
SANS = pick(["DejaVu Sans", "Verdana", "Tahoma"])


def hex_to_rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def blend(c1, c2, t):
    t = max(0.0, min(1.0, t))
    a, b = hex_to_rgb(c1), hex_to_rgb(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# ---------------- background gradient ----------------
for y in range(0, HEIGHT, 4):
    canvas.create_rectangle(0, y, WIDTH, y + 4,
                            fill=blend(NIGHT_TOP, NIGHT_BOTTOM, y / HEIGHT),
                            outline="")

# ---------------- twinkling stars ----------------
stars = []
for _ in range(110):
    x = random.uniform(0, WIDTH)
    y = random.uniform(0, HEIGHT * 0.55)
    r = random.uniform(0.6, 1.8)
    item = canvas.create_oval(x - r, y - r, x + r, y + r,
                              fill="#ffffff", outline="")
    stars.append({"id": item, "bright": "#ffffff",
                  "dim": "#48598a", "on": True})


# ---------------- helper: star polygon ----------------
def star_points(cx, cy, r_out, r_in, n=5):
    pts = []
    for i in range(2 * n):
        r = r_out if i % 2 == 0 else r_in
        angle = -math.pi / 2 + i * math.pi / n
        pts.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return [c for p in pts for c in p]


# ---------------- Christmas tree ----------------
TREE_CX, TREE_BASE, TREE_H = 205, 575, 330
TREE_W = TREE_H * 0.66
FOLIAGE_BOTTOM = TREE_BASE - TREE_H * 0.14
TIER_COLORS = ("#0f6b3a", "#0d5a32", "#0a4a29")
ORNAMENT_COLORS = ("#e63946", "#ffd166", "#4cc9f0", "#f7f3e6", "#ff8fab")

canvas.create_rectangle(TREE_CX - 16, FOLIAGE_BOTTOM,
                        TREE_CX + 16, TREE_BASE,
                        fill="#5c3a1a", outline="")

step = (FOLIAGE_BOTTOM - (TREE_BASE - TREE_H)) / 3.0
for i in range(3):
    top = TREE_BASE - TREE_H + i * step * 0.85
    bottom = min(FOLIAGE_BOTTOM, TREE_BASE - TREE_H + (i + 1) * step * 1.05)
    half = (TREE_W / 2) * (0.60 + 0.22 * i)
    canvas.create_polygon(TREE_CX, top,
                          TREE_CX - half, bottom,
                          TREE_CX + half, bottom,
                          fill=TIER_COLORS[i], outline="#0b3d22")
    for _ in range(6):
        f = random.uniform(0.15, 0.85)
        y = top + (bottom - top) * f
        hw = half * f * 0.8
        x = TREE_CX + random.uniform(-hw, hw)
        rr = random.uniform(3.5, 5.5)
        canvas.create_oval(x - rr, y - rr, x + rr, y + rr,
                           fill=random.choice(ORNAMENT_COLORS), outline="")

canvas.create_polygon(star_points(TREE_CX, TREE_BASE - TREE_H - 6, 20, 8),
                      fill=GOLD_A, outline=GOLD_B, width=2)

# ---------------- falling snow ----------------
snow = []
for _ in range(160):
    r = random.uniform(1.2, 3.6)
    s = {
        "x": random.uniform(0, WIDTH),
        "y": random.uniform(-HEIGHT, HEIGHT),
        "r": r,
        "vy": random.uniform(0.6, 2.4),
        "vx": random.uniform(-0.5, 0.5),
        "phase": random.uniform(0, 6.28),
    }
    s["id"] = canvas.create_oval(s["x"] - r, s["y"] - r,
                                 s["x"] + r, s["y"] + r,
                                 fill=random.choice(SNOW_COLORS), outline="")
    snow.append(s)

# ---------------- greeting text ----------------
TEXT_X = 630

canvas.create_text(TEXT_X + 3, 253, text=TITLE,
                   font=(SERIF, 40, "bold"), fill="#000000")
title_id = canvas.create_text(TEXT_X, 250, text=TITLE,
                              font=(SERIF, 40, "bold"), fill=GOLD_A)

canvas.create_text(TEXT_X + 3, 315, text=SUBTITLE,
                   font=(SERIF, 32, "bold"), fill="#000000")
canvas.create_text(TEXT_X, 312, text=SUBTITLE,
                   font=(SERIF, 32, "bold"), fill=CREAM)

canvas.create_text(TEXT_X, 374, text=CHEER,
                   font=(SANS, 18, "bold"), fill="#ff8fab")

canvas.create_text(TEXT_X, 408, text=TRANSLIT,
                   font=(SANS, 12, "italic"), fill="#9fb2d8")

# ---------------- animation ----------------
frame = 0


def animate():
    global frame
    frame += 1

    for s in snow:
        s["y"] += s["vy"]
        s["x"] += s["vx"] + 0.45 * math.sin((frame + s["phase"]) / 38.0)
        if s["y"] - s["r"] > HEIGHT:
            s["y"] = -s["r"]
            s["x"] = random.uniform(0, WIDTH)
        if s["x"] < -12:
            s["x"] = WIDTH + 12
        elif s["x"] > WIDTH + 12:
            s["x"] = -12
        canvas.coords(s["id"], s["x"] - s["r"], s["y"] - s["r"],
                      s["x"] + s["r"], s["y"] + s["r"])

    for st in random.sample(stars, 12):
        st["on"] = not st["on"]
        canvas.itemconfigure(st["id"],
                             fill=st["bright"] if st["on"] else st["dim"])

    t = (math.sin(frame / 18.0) + 1) / 2
    canvas.itemconfigure(title_id, fill=blend(GOLD_A, GOLD_B, t))

    root.after(30, animate)


animate()
root.mainloop()
