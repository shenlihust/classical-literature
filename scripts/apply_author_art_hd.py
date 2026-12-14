"""验证高清文件后，事务切换已有作者媒体；保留旧版本供回退。"""
import hashlib
import json
import sys

from apply_author_art import AUTHORS

from classical_literature.db import PROJECT_ROOT, connect


def main():
    thumbnails = sys.argv[1:] == ["--thumbnails"]
    if sys.argv[1:] and not thumbnails:
        raise ValueError("仅支持 --thumbnails 或无参数")
    manifest = "thumbnail-manifest.json" if thumbnails else "hd-manifest.json"
    kinds = ("avatar",) if thumbnails else ("avatar", "hero")
    variant = "thumb384" if thumbnails else "hd"
    records = json.loads((PROJECT_ROOT / "assets/author-art" / manifest).read_text())
    expected = {f"{slug}-{kind}" for _, _, slug, _ in AUTHORS for kind in kinds}
    assert len(records) == len(expected) and {r["stem"] for r in records} == expected
    for record in records:
        content = (PROJECT_ROOT / "frontend/public/art/authors" / record["filename"]).read_bytes()
        assert len(content) == record["byte_size"]
        assert hashlib.sha256(content).hexdigest() == record["sha256"]
        assert record["pixel_verified"]
    by_stem = {r["stem"]: r for r in records}
    with connect() as db:
        db.begin_import()
        target = tuple(db.execute("SELECT current_database(),current_schema()").fetchone())
        assert target == ("classical_literature", "public"), target
        for person_id, name, slug, _ in AUTHORS:
            assert db.execute("SELECT display_name FROM person WHERE id=?", (person_id,)).fetchone()[0] == name
            for kind in kinds:
                key = f"author-art:{slug}:{kind}"
                old = db.execute("SELECT person_id,asset_id FROM person_media WHERE id=?", (key,)).fetchone()
                assert old and tuple(old) == (person_id, key + ":asset")
                record = by_stem[f"{slug}-{kind}"]
                file_id = key + ":" + variant + ":" + record["sha256"][:12]
                db.execute(
                    "INSERT INTO media_file "
                    "(id,asset_id,variant_key,storage_key,mime_type,width,height,byte_size,sha256,transform_spec,status) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT (id) DO NOTHING",
                    (file_id, key + ":asset", variant + "-" + record["sha256"][:12],
                     "/art/authors/" + record["filename"], "image/webp", record["width"],
                     record["height"], record["byte_size"], record["sha256"],
                     json.dumps({"lossless": True, "resize": 384 if thumbnails else False,
                                 "source": "selected PNG"}), "ready"),
                )
                db.execute("UPDATE person_media SET preferred_file_id=? WHERE id=?", (file_id, key))
                stored = db.execute(
                    "SELECT f.sha256,f.width,f.height FROM person_media m "
                    "JOIN media_file f ON f.id=m.preferred_file_id WHERE m.id=?", (key,),
                ).fetchone()
                assert tuple(stored) == (record["sha256"], record["width"], record["height"])
        db.commit()
    print(f"已切换并回读验证 {len(records)} 张 {variant} 图片；旧媒体版本保留。")


if __name__ == "__main__":
    main()
