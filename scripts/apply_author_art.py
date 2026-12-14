"""将项目内作者意境图关联到已有内容库；不创建作者或改变作者发布状态。"""
from __future__ import annotations

import hashlib
import sys

from classical_literature.db import PROJECT_ROOT, connect, database_path

AUTHORS = [
    ("P06", "李白", "li-bai", "将进酒"),
    ("P07", "杜甫", "du-fu", "春望"),
    ("P01", "苏轼", "su-shi", "念奴娇·赤壁怀古"),
    ("school-author:fc8bf1b43a006f8ce68b17d6", "李清照", "li-qingzhao", "如梦令·常记溪亭日暮"),
    ("school-author:811b36178376f6dd06f77a6c", "白居易", "bai-juyi", "钱塘湖春行"),
    ("P08", "王维", "wang-wei", "山居秋暝"),
    ("school-author:13d8374685ec6ca533a8e215", "辛弃疾", "xin-qiji", "破阵子·为陈同甫赋壮词以寄之"),
    ("school-author:d801c1d0bb7a861a7a830f75", "陆游", "lu-you", "游山西村"),
    ("P10", "陶渊明", "tao-yuanming", "饮酒·其五"),
    ("school-author:9c0d088e44f370ef6d619d13", "屈原", "qu-yuan", "离骚"),
    ("school-author:75ee6066e858b7dafc3282c2", "杜牧", "du-mu", "山行"),
    ("school-author:199b856198c4c3995eccfeeb", "李商隐", "li-shangyin", "夜雨寄北"),
    ("school-author:e001f4d4c1c1408a2e0f1779", "刘禹锡", "liu-yuxi", "乌衣巷"),
    ("school-author:66784564d1766c51e372fe4f", "孟浩然", "meng-haoran", "春晓"),
    ("school-author:7f616bbb8c144c4477049437", "王安石", "wang-anshi", "泊船瓜洲"),
    ("P09", "欧阳修", "ouyang-xiu", "醉翁亭记"),
    ("P04", "范仲淹", "fan-zhongyan", "岳阳楼记"),
    ("P11", "韩愈", "han-yu", "早春呈水部张十八员外"),
    ("school-author:028368751e96d190a2b3fa3c", "李煜", "li-yu", "虞美人·春花秋月何时了"),
    ("school-author:e8544a56cb9a542f086dce9b", "纳兰性德", "nalan-xingde", "长相思·山一程"),
]


def apply(url: str) -> None:
    files = []
    for person_id, name, slug, work in AUTHORS:
        for kind, role in (("avatar", "portrait_primary"), ("hero", "illustration")):
            path = PROJECT_ROOT / "frontend" / "public" / "art" / "authors" / f"{slug}-{kind}.webp"
            content = path.read_bytes()
            files.append((person_id, name, slug, work, kind, role, path, hashlib.sha256(content).hexdigest()))
    with connect(url) as db:
        db.begin_import()
        for person_id, name, *_ in AUTHORS:
            row = db.execute("SELECT p.display_name FROM person p JOIN author_profile a ON a.person_id=p.id WHERE p.id=?", (person_id,)).fetchone()
            if row is None or row[0] != name:
                raise ValueError(f"作者身份不匹配：{person_id} {name}")
        existing = db.execute("SELECT count(*) FROM person_media WHERE id LIKE 'author-art:%'").fetchone()[0]
        if existing:
            raise ValueError("已存在本批图片关联；为避免覆盖，停止操作")
        db.execute("INSERT INTO source (id,name,source_kind,access_method,usage_note) VALUES (?,?,?,?,?)", ("author-art-source", "项目生成作者意境图", "generated", "local", "AI 艺术想象，非历史画像"))
        db.execute("INSERT INTO source_document (id,source_id,title,rights_status,capture_kind,checked_on) VALUES (?,?,?,?,?,?)", ("author-art-document", "author-art-source", "作者意境图生成与选图记录", "owned", "generated", "2026-10-28"))
        for person_id, name, slug, work, kind, role, path, digest in files:
            key = f"author-art:{slug}:{kind}"
            asset = key + ":asset"
            file_id = key + ":file"
            caption = f"{name}人物想象图" if kind == "avatar" else f"《{work}》意境图"
            alt = f"{name}的水墨淡彩人物想象图" if kind == "avatar" else f"以《{work}》为意境的{name}插画"
            db.execute("INSERT INTO media_asset (id,media_type,title,origin_kind,source_document_id,rights_status,attribution_text,review_status,lifecycle_status) VALUES (?,?,?,?,?,?,?,?,?)", (asset, "image", caption, "ai_generated", "author-art-document", "owned", "AI 生成的艺术想象", "approved", "active"))
            db.execute("INSERT INTO media_file (id,asset_id,variant_key,storage_key,mime_type,byte_size,sha256,status) VALUES (?,?,?,?,?,?,?,?)", (file_id, asset, "web", f"/art/authors/{path.name}", "image/webp", path.stat().st_size, digest, "ready"))
            db.execute("INSERT INTO person_media (id,person_id,asset_id,role,position,caption,alt_text,preferred_file_id,status) VALUES (?,?,?,?,?,?,?,?,?)", (key, person_id, asset, role, 0, caption, alt, file_id, "published"))
        db.commit()
    print(f"已关联 {len(files)} 张图片，作者发布状态未改变。")


if __name__ == "__main__":
    if sys.argv[1:] != ["--apply"]:
        raise SystemExit("用法：uv run python scripts/apply_author_art.py --apply")
    apply(database_path())
