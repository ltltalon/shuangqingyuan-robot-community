"""Rough axonometric massing guide (no text) for the system-overview image.
World: u along the cabinet wall (screen up-left), v into the community (screen up-right), z up. Metres."""
from PIL import Image, ImageDraw

W, H = 1536, 1024
K = 64            # px per metre
A, B, ZV = 0.707, 0.707 * 0.766, 0.643
X0, Y0 = 700, 930
img = Image.new("RGB", (W, H), "#FFFFFF")
d = ImageDraw.Draw(img)


def P(u, v, z=0):
    return (X0 + (v - u) * A * K, Y0 - (u + v) * B * K - z * ZV * K)


def poly(pts, fill, outline="#8f8b95"):
    d.polygon([P(*p) for p in pts], fill=fill, outline=outline)


def box(u0, u1, v0, v1, z0, z1, top, left, right):
    """left = face looking along -v (lower-left on screen), right = face looking along -u (lower-right)."""
    poly([(u0, v0, z1), (u1, v0, z1), (u1, v1, z1), (u0, v1, z1)], top)
    poly([(u0, v0, z0), (u1, v0, z0), (u1, v0, z1), (u0, v0, z1)], left)
    poly([(u0, v0, z0), (u0, v1, z0), (u0, v1, z1), (u0, v0, z1)], right)


def rect_on_v(u0, u1, z0, z1, v, fill):
    poly([(u0, v, z0), (u1, v, z0), (u1, v, z1), (u0, v, z1)], fill, "#6e6a72")


def person(u, v, h=1.7):
    x, y = P(u, v, 0)
    hh = h * ZV * K
    d.ellipse([x - 6, y - hh - 7, x + 6, y - hh + 5], fill="#9a969c")
    d.rounded_rectangle([x - 9, y - hh + 5, x + 9, y], radius=7, fill="#b9b5bd")


# ground plates
poly([(-3, -2.6, 0), (9, -2.6, 0), (9, 11.5, 0), (-3, 11.5, 0)], "#f1f0f2", "#f1f0f2")
poly([(-3, -2.6, 0), (9, -2.6, 0), (9, -1.1, 0), (-3, -1.1, 0)], "#cfcdd2", "#cfcdd2")      # street
poly([(-3, -1.1, 0), (9, -1.1, 0), (9, 0, 0), (-3, 0, 0)], "#e4e2e8", "#e4e2e8")            # sidewalk
poly([(0, 0.5, 0), (6, 0.5, 0), (6, 4, 0), (0, 4, 0)], "#efe8f3", "#c8b7d2")                # robot yard
poly([(2, 4, 0), (4, 4, 0), (4, 7, 0), (2, 7, 0)], "#d8d6dc", "#d8d6dc")                    # community road
for u0 in (2.07, 2.79, 3.47):                                                                # docking bays
    poly([(u0 - 0.1, 0.55, 0), (u0 + 0.7, 0.55, 0), (u0 + 0.7, 1.9, 0), (u0 - 0.1, 1.9, 0)], "#efe8f3", "#8a4fa3")
# far to near
box(-1, 8, 7, 10.5, 0, 6.2, "#e9e7ec", "#f6f5f7", "#dedce2")                                # building
rect_on_v(1.8, 3.2, 0, 2.3, 7, "#cfc9d6")                                                   # entrance
rect_on_v(4.2, 5.2, 0, 6.2, 7, "#bdb6c6")                                                   # lift shaft
rect_on_v(4.3, 5.1, 3.1, 4.2, 7, "#f3eef5")                                                 # lift car
rect_on_v(5.2, 8, 3.1, 5.9, 7, "#fbfafb")                                                   # corridor cut, 2nd floor
rect_on_v(6.6, 7.4, 3.1, 5.2, 7, "#8a7a94")                                                 # apartment door
box(4.35, 5.0, 7.05, 7.55, 3.1, 4.18, "#d9c9e3", "#f3eef5", "#c8b7d2")                      # robot in lift
box(6.0, 6.5, 7.05, 7.6, 3.1, 4.18, "#d9c9e3", "#f3eef5", "#c8b7d2")                        # robot at the door
person(7.2, 7.2)
box(2.5, 3.0, 5.0, 5.55, 0, 1.08, "#d9c9e3", "#f3eef5", "#c8b7d2")                          # robot on the road
box(6, 6.25, 0.5, 4.2, 0, 1.9, "#f4f3f5", "#e7e5ea", "#dcdae0")                             # east wall
for i in range(4):                                                                          # charging row
    box(5.35, 5.95, 1.0 + 0.75 * i, 1.5 + 0.75 * i, 0, 1.08, "#d9c9e3", "#f3eef5", "#c8b7d2")
for u0 in (2.07, 2.79):                                                                     # docked robots
    box(u0, u0 + 0.5, 0.6, 1.2, 0, 1.08, "#d9c9e3", "#f3eef5", "#c8b7d2")
box(0, 6, 0, 0.5, 0, 2.2, "#ffffff", "#f1f0f3", "#e1dfe5")                                  # cabinet wall
for u0 in (2.07, 2.79, 3.47):
    rect_on_v(u0, u0 + 0.56, 0.25, 1.1, 0, "#6f6a78" if u0 < 3 else "#d8d4dd")
for u0 in (0.9, 4.9):
    rect_on_v(u0, u0 + 0.4, 1.2, 1.6, 0, "#3b1f4a")                                         # locker screens
box(-0.2, 6.2, -0.5, 0.9, 2.25, 2.32, "#e8e0ee", "#d2cbd9", "#c4bccc")                      # canopy
box(-3, 0, -0.05, 0.05, 0, 1.4, "#dddae1", "#ece9ef", "#cfcbd5")                            # fence, near end
box(6.25, 9, -0.05, 0.05, 0, 1.4, "#dddae1", "#ece9ef", "#cfcbd5")                          # fence, far end
person(2.4, -0.9)       # courier at opening 1
person(5.2, -0.9)       # resident at the right locker wing
box(0.4, 1.2, -1.0, -0.65, 0, 0.55, "#c9c5cc", "#e6e3ea", "#b9b5bd")                        # scooter
img.save("iso_guide.png")
print("ok")
