"""纯年份运算。采用天文年编号；0对外展示为公元前1年。"""
from __future__ import annotations


def format_year(year):
    if year is None:
        return "年代未知"
    return str(year) + "年" if year > 0 else f"公元前{1 - year}年"


def age_at_year(birth, death, year):
    if death and death.get("year_max") is not None and year > death["year_max"]:
        return {"state": "deceased", "label": "已故", "age": None, "age_range": None}
    if birth and birth.get("year_min") is not None and year < birth["year_min"]:
        return {"state": "not_born", "label": "尚未出生", "age": None, "age_range": None}
    if not birth or birth.get("year_min") is None or birth.get("year_max") is None:
        return {"state": "unknown", "label": "出生年未知", "age": None, "age_range": None}
    if year < birth["year_max"]:
        return {"state": "birth_year_uncertain", "label": "可能尚未出生", "age": None, "age_range": None}
    low, high = year - birth["year_max"], year - birth["year_min"]
    age = low if low == high else None
    age_label = f"约{age}岁" if age is not None else f"约{low}—{high}岁"
    if death and death.get("year_min") is not None and year >= death["year_min"]:
        label = "本年去世，具体时点未知" if death["year_min"] == death["year_max"] else "可能已故，年份存疑"
        return {"state": "death_year_uncertain", "label": label, "age": age, "age_range": [low, high]}
    if not death or death.get("year_min") is None:
        return {"state": "lifespan_unknown", "label": f"{age_label}；生存状态未知",
                "age": age, "age_range": [low, high]}
    return {"state": "alive", "label": age_label, "age": age, "age_range": [low, high]}
