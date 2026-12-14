"""朝代浏览分组；人物的细分年代标签保持原样，匿名作品可独立分类。"""

GROUPS = {
    "先秦": ("先秦", "春秋", "战国", "春秋战国", "先秦（汉代编定）"),
    "秦": ("秦", "秦代"),
    "汉": ("汉", "汉代", "两汉", "西汉", "东汉"),
    "魏晋": ("魏晋", "三国", "三国魏", "三国蜀汉", "西晋", "东晋", "东晋至刘宋"),
    "南北朝": ("南北朝", "南朝宋", "南朝齐", "南朝梁", "北魏", "北周"),
    "隋": ("隋", "隋代"),
    "唐": ("唐", "唐代", "隋末唐初"),
    "五代十国": ("五代十国", "五代", "南唐"),
    "宋": ("宋", "宋代", "北宋", "南宋", "两宋", "宋末元初"),
    "辽": ("辽", "辽代"),
    "金": ("金", "金朝", "金代"),
    "元": ("元", "元代"),
    "明": ("明", "明代", "元末明初", "明末清初"),
    "清": ("清", "清代", "晚清"),
    "近现代": ("近现代", "近代", "现代", "当代", "清末民初"),
    "待考": ("待考", "未知", "不详"),
}
ALIASES = {label: group for group, labels in GROUPS.items() for label in labels}


def dynasty_group(label):
    return ALIASES.get(label, "待考")


def dynasty_labels(label):
    return GROUPS.get(ALIASES.get(label, label), (label,))


def ordered_groups(labels):
    present = {dynasty_group(label) for label in labels if label}
    return [group for group in GROUPS if group in present]
