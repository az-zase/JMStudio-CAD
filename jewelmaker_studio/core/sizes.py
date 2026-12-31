import math

SYSTEMS = (("RU", "Россия (диаметр, мм)"), ("EU", "Европа, ISO 8653 (длина окружности, мм)"),
           ("US", "США"), ("UK", "Великобритания"), ("JP", "Япония"))
_UK = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def to_diameter(system, value):
    if system == "RU":
        return float(value)
    if system == "EU":
        return value / math.pi
    if system == "US":
        return 11.63 + 0.8128 * value
    if system == "UK":
        return (37.8 + 1.25 * (value - 1)) / math.pi
    if system == "JP":
        return 13.0 + (value - 1) / 3.0
    raise ValueError(system)


def from_diameter(system, d):
    return {"RU": d, "EU": d * math.pi, "US": (d - 11.63) / 0.8128,
            "UK": (d * math.pi - 37.8) / 1.25 + 1, "JP": (d - 13.0) * 3 + 1}[system]


def uk_letter(value):
    k = round(value * 2) / 2
    if k < 1 or k > 26.5:
        return "-"
    return _UK[int(k) - 1] + ("½" if k % 1 else "")


def summary(d):
    return (f"RU {d:.2f}  EU {from_diameter('EU', d):.1f}  US {from_diameter('US', d):.2f}  "
            f"UK {uk_letter(from_diameter('UK', d))}  JP {from_diameter('JP', d):.1f}")
