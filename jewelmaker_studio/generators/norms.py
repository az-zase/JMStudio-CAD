import numpy as np

_D = (1.0, 1.5, 2.0, 3.0, 4.0, 5.0, 6.5, 8.0, 10.0, 12.0, 15.0, 20.0)
_PRONG = (.45, .50, .60, .70, .80, .85, .95, 1.10, 1.30, 1.50, 1.80, 2.20)
_ABOVE = (.50, .60, .75, .90, 1.00, 1.10, 1.25, 1.45, 1.70, 1.95, 2.30, 2.80)

PRONG_MIN = .45
CORE_MIN = .45
NOTCH_MAX = 25.0
GAP_MIN = .15
BEZEL_MIN = .45
HOLE_MIN = .40


def prong_d(d, count=4):
    v = float(np.interp(d, _D, _PRONG))
    return round(max(PRONG_MIN, v * (.85 if count >= 6 else 1.0)), 2)


def above(d):
    return round(float(np.interp(d, _D, _ABOVE)), 2)


def shared_d(d):
    return round(float(np.interp(d, (1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0), (.65, .82, .90, 1.0, 1.1, 1.25, 1.40))), 2)


def bead_d(d):
    return round(float(np.clip(.28 * d, .40, .50)) if d <= 2 else float(np.clip(.25 * d, .50, .90)), 2)


def rail(d):
    return round(float(np.clip(.3 * d, .50, 1.00)), 2)


def bezel_wall(d):
    return round(float(np.interp(d, (1, 3, 6, 12), (.45, .50, .60, .80))), 2)


def prong_count(cut, d):
    return {"PEAR": 5, "MARQUISE": 6 if d >= 4 else 4, "HEART": 5, "TRILLION": 3, "TRILLIANT": 3, "TRIANGLE": 3, "HEXAGON": 6,
            "OVAL": 4, "EMERALD": 4, "BAGUETTE": 4}.get(cut, 4)


def recommend(fix, cut, size, crown, count=None):
    d = float(min(size))
    n = count or prong_count(cut, d)
    out = {"hole": 45.0, "clearance": .03, "bite": 25.0}

    def body(pd):
        return min(400.0, round(100 * max(above(d) - .44 * pd, .3 * above(d)) / max(crown, .05)))
    if fix in ("PRONG", "PAIRS"):
        pd = prong_d(d, n) * (.72 if fix == "PAIRS" else 1)
        out.update(count=n, prong_d=round(max(PRONG_MIN, pd), 2), above=body(pd), above_add=0.0, tip=88.0)
    elif fix == "SHARED":
        out.update(prong_d=shared_d(d), bite=22.0, above=body(shared_d(d)), above_add=0.0, tip=88.0)
    elif fix == "BEZEL":
        out.update(wall=bezel_wall(d), ledge=round(min(.12 * d, .8), 2), above=70.0)
    elif fix == "PAVE":
        out.update(prong_d=bead_d(d), hole=60.0)
    elif fix == "CHANNEL":
        out.update(wall=rail(d), above=70.0, hole=50.0)
    return out


def prong_notes(d_stone, d_prong, radial, bite, high, notch, count=4, shared=False):
    out = []
    want = shared_d(d_stone) if shared else prong_d(d_stone, count)
    if d_prong < PRONG_MIN:
        out.append(f"Крапан {d_prong:.2f} мм тоньше {PRONG_MIN} мм: может не пролиться и быстро сотрётся")
    elif d_prong < want * .75:
        out.append(f"Крапан {d_prong:.2f} мм тонковат для камня {d_stone:.1f} мм: обычно около {want:.2f}")
    if bite < .1:
        out.append("Крапаны заходят на камень меньше чем на 0.1 мм: удержание ненадёжно")
    if notch == "FULL":
        if bite > radial * .5:
            out.append(f"Посадка съедает {100 * bite / radial:.0f} % крапана: он сломается при закрепке, держите до 25-30 %")
        elif radial - bite * (2 if shared else 1) < CORE_MIN and d_stone >= 1.5:
            out.append(f"После посадки в крапане остаётся {radial - bite * (2 if shared else 1):.2f} мм металла, желательно от {CORE_MIN}")
    if high < above(d_stone) * .55:
        out.append(f"Крапаны низкие: {high:.2f} мм над рундистом, для обжатия обычно нужно около {above(d_stone):.2f}")
    return out
