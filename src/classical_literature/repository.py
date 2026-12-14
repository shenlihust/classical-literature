"""网页只查询规范化关系表。原始payload、底本摘录与导入错误不在返回字段中。"""
from __future__ import annotations

import json
import math
import re

from .dynasties import ALIASES, dynasty_group, dynasty_labels, ordered_groups
from .timeline import age_at_year, format_year

KIND_LABELS = {"poem": "诗", "ci": "词", "prose": "古文"}


class Catalog:
    def __init__(self, db, *, preview=False):
        self.db = db
        self.preview = preview

    def visible(self, alias):
        if self.preview:
            return f"{alias}.status IN ('draft','reviewing','published')"
        return f"{alias}.status='published'"

    def work_condition(self, alias="w", version="v"):
        return self.visible(alias) + " AND " + self.visible(version)

    def visible_authorship(self, alias):
        # 传统署名可有独立审核状态；旧署名无此关系时保留原有行为。
        return f"""{alias}.role='author' AND NOT EXISTS (
            SELECT 1 FROM person_work_relation ar WHERE ar.work_id={alias}.work_id
            AND ar.person_id={alias}.person_id AND ar.relation='traditional_author'
            AND NOT ({self.visible('ar')}))"""

    def author_refs(self, work_id):
        return [dict(r) for r in self.db.execute(f"""SELECT p.id,p.display_name,p.dynasty
            FROM work_authorship a JOIN person p ON p.id=a.person_id
            WHERE a.work_id=? AND {self.visible('p')} AND {self.visible_authorship('a')}
            ORDER BY a.display_order""", (work_id,))]

    def work_summary(self, row):
        w = dict(row)
        w["authors"] = self.author_refs(w["id"])
        w["kind_label"] = KIND_LABELS[w["kind"]]
        metadata = {r["dimension"]: r["name"] for r in self.db.execute("""SELECT t.dimension,t.name
            FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
            WHERE wt.work_id=? AND t.dimension IN ('dynasty','attribution')""", (w["id"],))}
        w["dynasty_group"] = metadata.get("dynasty") or dynasty_group(
            w["authors"][0]["dynasty"] if w["authors"] else None)
        attribution = metadata.get("attribution", "佚名")
        compiler = self.db.execute("""SELECT 1 FROM work_authorship a JOIN person p ON p.id=a.person_id
            WHERE a.work_id=? AND a.role='compiler' AND p.display_name=?""", (w['id'], attribution)).fetchone()
        w["attribution_label"] = (w['authors'][0]['display_name'] if compiler and w['authors']
                                  else '署名待核' if compiler else attribution)
        return w

    def filters(self, kind=""):
        kind_clause = " AND w.kind IN ('poem','ci')" if kind == "poetry" else ""
        kind_args = []
        if kind in KIND_LABELS:
            kind_clause = " AND w.kind=?"
            kind_args = [kind]
        forms = [r[0] for r in self.db.execute(f"""SELECT DISTINCT t.name FROM taxonomy_term t
            JOIN work_term wt ON wt.term_id=t.id JOIN work w ON w.id=wt.work_id
            JOIN work_version v ON v.id=w.preferred_version_id
            WHERE {self.work_condition()}{kind_clause} AND t.dimension='form'
            ORDER BY t.name""", kind_args)]
        dynasties = [r[0] for r in self.db.execute(f"""SELECT p.dynasty FROM person p
            JOIN author_profile a ON a.person_id=p.id
            LEFT JOIN historical_date b ON b.id=p.birth_date_id
            WHERE {self.visible('p')} AND {self.visible('a')}
            GROUP BY p.dynasty ORDER BY min(b.year_min) NULLS LAST""")]
        work_dynasties = [r[0] for r in self.db.execute(f"""SELECT t.name
            FROM taxonomy_term t JOIN work_term wt ON wt.term_id=t.id
            JOIN work w ON w.id=wt.work_id JOIN work_version v ON v.id=w.preferred_version_id
            WHERE t.dimension='dynasty' AND {self.work_condition()}{kind_clause}
            UNION SELECT p.dynasty FROM person p JOIN work_authorship a ON a.person_id=p.id
            JOIN work w ON w.id=a.work_id JOIN work_version v ON v.id=w.preferred_version_id
            WHERE {self.work_condition()}{kind_clause} AND {self.visible('p')} AND {self.visible_authorship('a')}
            AND NOT EXISTS (SELECT 1 FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
                            WHERE wt.work_id=w.id AND t.dimension='dynasty')""",
            kind_args * 2)]
        authors = [dict(r) for r in self.db.execute(f"""SELECT p.id,p.display_name,p.dynasty
            FROM person p JOIN author_profile a ON a.person_id=p.id
            LEFT JOIN historical_date b ON b.id=p.birth_date_id
            WHERE {self.visible('p')} AND {self.visible('a')}
            AND EXISTS (SELECT 1 FROM work_authorship wa
                        JOIN work w ON w.id=wa.work_id
                        JOIN work_version v ON v.id=w.preferred_version_id
                        WHERE wa.person_id=p.id AND {self.work_condition()}{kind_clause} AND {self.visible_authorship('wa')})
            ORDER BY b.year_min,p.id""", kind_args)]
        textbooks = [dict(r) for r in self.db.execute(f"""SELECT DISTINCT tv.id,tv.stage,tv.grade,
            tv.volume,tv.publisher,tv.edition_note FROM textbook_volume tv
            JOIN textbook_work tw ON tw.textbook_volume_id=tv.id
            JOIN work w ON w.id=tw.work_id JOIN work_version v ON v.id=w.preferred_version_id
            WHERE tw.work_version_id=v.id AND tw.review_status='published'
            AND {self.work_condition()}
            ORDER BY tv.grade NULLS LAST,tv.volume,tv.id""")]
        return {"forms": forms, "dynasties": dynasties,
                "authors": authors,
                "textbooks": textbooks,
                "dynasty_groups": ordered_groups(work_dynasties),
                "author_dynasty_groups": ordered_groups(dynasties)}

    def works(self, *, q="", kind="", form="", author="", dynasty="", textbook="", page=1, page_size=8):
        clauses = [self.work_condition()]
        args = []
        if q:
            clauses.append(f"""(strpos(lower(w.display_title),lower(?))>0
                OR strpos(lower(v.display_text),lower(?))>0 OR EXISTS (
                SELECT 1 FROM work_authorship wa JOIN person_name pn ON pn.person_id=wa.person_id
                JOIN person p ON p.id=pn.person_id
                WHERE wa.work_id=w.id AND {self.visible('p')} AND {self.visible_authorship('wa')} AND strpos(lower(pn.name),lower(?))>0))""")
            args.extend([q, q, q])
        if kind == "poetry":
            clauses.append("w.kind IN ('poem','ci')")
        elif kind in KIND_LABELS:
            clauses.append("w.kind=?")
            args.append(kind)
        if form:
            clauses.append("""EXISTS (SELECT 1 FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
                WHERE wt.work_id=w.id AND t.dimension='form' AND (t.name=? OR t.aliases=?))""")
            args.extend([form, form])
        if author:
            clauses.append(f"""EXISTS (SELECT 1 FROM work_authorship a
                JOIN person ap ON ap.id=a.person_id
                WHERE a.work_id=w.id AND a.person_id=? AND {self.visible('ap')}
                AND {self.visible_authorship('a')})""")
            args.append(author)
        if textbook:
            match = re.fullmatch(r'grade:([1-9]):(.+)', textbook)
            senior = re.fullmatch(r'senior:(.+)', textbook)
            if match or senior:
                clauses.append("""EXISTS (SELECT 1 FROM textbook_work tw
                    JOIN textbook_volume tv ON tv.id=tw.textbook_volume_id
                    WHERE tw.work_id=w.id AND tw.work_version_id=v.id
                    AND tw.review_status='published' AND tv.volume=? AND """
                    + ("tv.grade=?)" if match else "tv.stage='senior')"))
                args.append(match.group(2) if match else senior.group(1))
                if match:
                    args.append(int(match.group(1)))
            else:
                clauses.append("""EXISTS (SELECT 1 FROM textbook_work tw
                    WHERE tw.work_id=w.id AND tw.work_version_id=v.id
                    AND tw.textbook_volume_id=? AND tw.review_status='published')""")
                args.append(textbook)
        if dynasty:
            labels = dynasty_labels(dynasty)
            placeholders = ",".join("?" for _ in labels)
            clauses.append(f"""(EXISTS (SELECT 1 FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
                WHERE wt.work_id=w.id AND t.dimension='dynasty' AND t.name=?)
                OR (NOT EXISTS (SELECT 1 FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
                    WHERE wt.work_id=w.id AND t.dimension='dynasty')
                    AND EXISTS (SELECT 1 FROM work_authorship a JOIN person p ON p.id=a.person_id
                    WHERE a.work_id=w.id AND {self.visible('p')} AND {self.visible_authorship('a')} AND p.dynasty IN ({placeholders}))))""")
            args.extend([ALIASES.get(dynasty, dynasty), *labels])
        where = " AND ".join(clauses)
        total = self.db.execute(f"""SELECT count(*) FROM work w JOIN work_version v
            ON v.id=w.preferred_version_id WHERE {where}""", args).fetchone()[0]
        rows = self.db.execute(f"""SELECT w.id,w.display_title,w.kind,
            (SELECT s.text FROM segment s JOIN segment parent ON parent.id=s.parent_segment_id
             WHERE s.work_version_id=v.id AND s.kind='sentence'
             ORDER BY parent.ordinal,s.ordinal LIMIT 1) AS excerpt,
            (SELECT t.name FROM work_term wt JOIN taxonomy_term t ON t.id=wt.term_id
             WHERE wt.work_id=w.id AND t.dimension='form' LIMIT 1) AS form
            FROM work w JOIN work_version v ON v.id=w.preferred_version_id
            WHERE {where} ORDER BY w.id LIMIT ? OFFSET ?""", [*args, page_size, (page - 1) * page_size]).fetchall()
        return {"items": [self.work_summary(r) for r in rows], "total": total, "page": page,
                "pages": max(1, math.ceil(total / page_size)), "page_size": page_size}

    def citations(self, sql, args):
        # 内部调用传入固定SQL；只返回读者需要的出处与定位。
        return [dict(r) for r in self.db.execute(sql, args)]

    def work(self, wid):
        row = self.db.execute(f"""SELECT w.id,w.display_title,w.kind,w.status,
            v.id AS version_id,v.display_text,v.transform_note
            FROM work w JOIN work_version v ON v.id=w.preferred_version_id
            WHERE w.id=? AND {self.work_condition()}""", (wid,)).fetchone()
        if row is None:
            return None
        work = self.work_summary(row)
        work["textbooks"] = self.citations("""SELECT t.id,v.stage,v.grade,v.volume,
            v.publisher,v.edition_note,v.source_url,t.section_name,t.printed_page,t.selection_note
            FROM textbook_work t JOIN textbook_volume v ON v.id=t.textbook_volume_id
            WHERE t.work_id=? AND t.work_version_id=? AND t.review_status='published'
            ORDER BY v.stage,v.grade,v.volume,t.printed_page,t.id""", (wid, row["version_id"]))
        work["quotes"] = self.citations(f"""SELECT q.id,q.text,q.selection_note
            FROM work_quote q WHERE q.work_version_id=? AND {self.visible('q')} ORDER BY q.id""",
            (row["version_id"],))
        for quote in work["quotes"]:
            quote["anchors"] = self.citations("""SELECT segment_id,start_offset,end_offset
                FROM work_quote_anchor WHERE quote_id=? ORDER BY sequence""", (quote["id"],))
        segments = [dict(s) for s in self.db.execute(
            """SELECT id,parent_segment_id,kind,ordinal,text FROM segment
            WHERE work_version_id=? ORDER BY ordinal,id""", (row["version_id"],))]
        pron_visibility = "" if self.preview else " AND status='published'"
        tokens = {}
        for r in self.db.execute(f"""SELECT p.segment_id,p.start_offset,p.end_offset,
            p.character,p.reading,p.method FROM pronunciation p JOIN segment s ON s.id=p.segment_id
            WHERE s.work_version_id=? {'' if self.preview else "AND p.status='published'"}
            ORDER BY p.start_offset""", (row["version_id"],)):
            tokens.setdefault(r["segment_id"], []).append(dict(r))
        work['pronunciation_methods'] = sorted({p['method'] for values in tokens.values() for p in values})
        teaching = [dict(t) for t in self.db.execute(
            f"""SELECT id,kind,term,content,method FROM teaching_content
            WHERE work_version_id=?{pron_visibility} ORDER BY id""", (row["version_id"],))]
        teaching.sort(key=lambda t: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", t["id"])])
        annotations = [t for t in teaching if t["kind"] == "annotation"]
        for t in teaching:
            t["sources"] = self.citations("""SELECT d.title,d.url,c.locator,d.license_note,d.rights_status,d.version,
                d.metadata_json::json->>'attribution' AS attribution,
                d.metadata_json::json->>'license_url' AS license_url
                FROM teaching_evidence e JOIN citation c ON c.id=e.citation_id
                JOIN source_document d ON d.id=c.source_document_id
                WHERE e.teaching_content_id=? ORDER BY d.id""", (t["id"],))
            t["anchors"] = [dict(a) for a in self.db.execute(
                """SELECT segment_id,start_offset,end_offset FROM teaching_anchor
                   WHERE teaching_content_id=? ORDER BY sequence""", (t["id"],))]
        note_spans = {}
        ordinals = {s['id']: s['ordinal'] for s in segments}
        segment_order = {s['id']: (ordinals.get(s['parent_segment_id'], -1), s['ordinal']) for s in segments}
        annotations.sort(key=lambda t: min(((*segment_order.get(a['segment_id'], (0, 0)), a['start_offset']) for a in t['anchors']), default=(0, 0, 0)))
        for note in annotations:
            for a in note["anchors"]:
                note_spans.setdefault(a["segment_id"], []).append((a, note["id"]))
        for s in segments:
            readings = {p["start_offset"]: p["reading"] for p in tokens.get(s["id"], [])}
            s["units"] = [
                {"char": char, "reading": readings.get(i), "index": i,
                 "notes": [nid for a, nid in note_spans.get(s["id"], [])
                           if a["start_offset"] <= i < a["end_offset"]]}
                for i, char in enumerate(s["text"])
            ]
        roots = sorted([s for s in segments if s["parent_segment_id"] is None and s["kind"] != "title"],
                       key=lambda s: s["ordinal"])
        sentence_roots = {s['id']: s['parent_segment_id'] for s in segments if s['parent_segment_id']}
        full_translations = [t for t in teaching if t['kind'] == 'translation' and
                             len({sentence_roots.get(a['segment_id'], a['segment_id'])
                                  for a in t['anchors']}) > 1]
        full_translation_ids = {t['id'] for t in full_translations}
        for root in roots:
            root["sentences"] = sorted([s for s in segments if s["parent_segment_id"] == root["id"]],
                                       key=lambda s: s["ordinal"])
            ids = {s["id"] for s in root["sentences"]}
            root["translations"] = [t for t in teaching if t["kind"] == "translation"
                                    and t['id'] not in full_translation_ids
                                    and any(a["segment_id"] in ids for a in t["anchors"])]
        work.update(paragraphs=roots, title_segment=next(s for s in segments if s["kind"] == "title"),
                    annotations=annotations, guides=[t for t in teaching if t["kind"] == "guide"],
                    backgrounds=[t for t in teaching if t["kind"] == "background"],
                    appreciations=[t for t in teaching if t["kind"] == "appreciation"],
                    full_translations=full_translations)
        work["sources"] = self.citations("""SELECT DISTINCT d.id,d.title,d.url,c.locator
            FROM work_version_source ws JOIN citation c ON c.id=ws.citation_id
            JOIN source_document d ON d.id=c.source_document_id
            WHERE ws.work_version_id=? ORDER BY d.id,c.locator""", (row["version_id"],))
        reading_sources = {(source['url'], source['title'], source['version']): source
                           for t in teaching for source in t['sources']
                           if source.get('rights_status') == 'open_license'}
        work['reading_sources'] = list(reading_sources.values())
        work["media"] = self.media("work_media", "work_id", wid)
        contexts = self.life_contexts(work_id=wid)
        work["life_context"] = contexts[0] if contexts else None
        work["related_people"] = self.citations(f"""SELECT p.id,p.display_name,r.relation,r.note,
            d.title,d.url,c.locator FROM person_work_relation r JOIN person p ON p.id=r.person_id
            JOIN citation c ON c.id=r.citation_id JOIN source_document d ON d.id=c.source_document_id
            WHERE r.work_id=? AND {self.visible('r')} AND {self.visible('p')} ORDER BY p.id""", (wid,))
        return work

    def life_contexts(self, *, work_id=None, person_id=None):
        conditions = [self.visible("lc"), self.visible("p"), self.work_condition()]
        args = []
        if work_id is not None:
            conditions.append("lc.work_id=?")
            args.append(work_id)
        if person_id is not None:
            conditions.append("lc.person_id=?")
            args.append(person_id)
        rows = self.citations(f"""SELECT lc.*,w.display_title,p.display_name AS author_name
            FROM work_life_context lc JOIN work w ON w.id=lc.work_id
            JOIN work_version v ON v.id=w.preferred_version_id JOIN person p ON p.id=lc.person_id
            WHERE {' AND '.join(conditions)} ORDER BY lc.year_min NULLS LAST,lc.work_id""", args)
        for r in rows:
            r["sources"] = self.citations("""SELECT d.title,d.url,c.locator FROM work_life_evidence le
                JOIN citation c ON c.id=le.citation_id JOIN source_document d ON d.id=c.source_document_id
                WHERE le.work_id=? ORDER BY d.id""", (r["work_id"],))
            r["events"] = self.citations(f"""SELECT e.id,e.title,d.year_min,d.year_max,le.relation,le.note
                FROM work_life_event le JOIN event e ON e.id=le.event_id
                JOIN historical_date d ON d.id=e.start_date_id
                WHERE le.work_id=? AND {self.visible('e')} ORDER BY d.year_min,e.id""", (r["work_id"],))
        return rows

    def media(self, table, owner_field, owner):
        # 预留多图查询；真实资源与位置都可用才返回。不给占位图片构造虚假URL。
        rows = self.db.execute(f"""SELECT m.id,m.role,m.position,m.caption,m.alt_text,
            m.focal_x,m.focal_y,a.origin_kind,a.attribution_text,f.id AS file_id,f.storage_key
            FROM {table} m JOIN media_asset a ON a.id=m.asset_id
            JOIN media_file f ON f.id=m.preferred_file_id AND f.asset_id=a.id
            WHERE m.{owner_field}=? AND m.status='published' AND a.lifecycle_status='active'
              AND a.review_status='approved' AND a.rights_status IN ('public_domain','licensed','owned')
              AND f.status='ready' ORDER BY m.position,m.id""", (owner,))
        result = []
        for row in rows:
            item = dict(row)
            key = item.pop("storage_key")
            item["url"] = key if key and re.fullmatch(r"/art/authors/[a-z0-9-]+\.webp", key) else None
            result.append(item)
        return result

    def authors(self, q="", dynasty=""):
        labels = dynasty_labels(dynasty)
        dynasty_clause = "" if not dynasty else " AND p.dynasty IN (" + ",".join("?" for _ in labels) + ")"
        rows = self.db.execute(f"""SELECT p.id,p.display_name,p.name_pinyin,p.dynasty,
            b.year_min AS birth_min,b.year_max AS birth_max,b.certainty AS birth_certainty,
            d.year_min AS death_min,d.year_max AS death_max,a.biography,
            (SELECT count(*) FROM work_authorship wa JOIN work w ON w.id=wa.work_id
             JOIN work_version v ON v.id=w.preferred_version_id
             WHERE wa.person_id=p.id AND {self.work_condition()} AND {self.visible_authorship('wa')}) AS work_count
            FROM person p JOIN author_profile a ON a.person_id=p.id
            LEFT JOIN historical_date b ON b.id=p.birth_date_id
            LEFT JOIN historical_date d ON d.id=p.death_date_id
            WHERE {self.visible('p')} AND {self.visible('a')}
            AND (?='' OR EXISTS (SELECT 1 FROM person_name n WHERE n.person_id=p.id
                                 AND strpos(lower(n.name),lower(?))>0))
            {dynasty_clause}
            ORDER BY b.year_min,p.id""", (q, q, *labels) if dynasty else (q, q)).fetchall()
        authors = [dict(r) for r in rows]
        for author in authors:
            author["media"] = self.media("person_media", "person_id", author["id"])
        return authors

    def person(self, pid, *, author_only=False):
        row = self.db.execute(f"""SELECT p.id,p.display_name,p.name_pinyin,p.dynasty,p.birth_date_id,
            p.death_date_id,p.review_note,a.biography,a.style_summary,a.style_method
            FROM person p LEFT JOIN author_profile a ON a.person_id=p.id
            WHERE p.id=? AND {self.visible('p')}
            AND (a.person_id IS NULL OR {self.visible('a')})""", (pid,)).fetchone()
        if row is None or (author_only and row["biography"] is None):
            return None
        p = dict(row)
        p["is_author"] = row["biography"] is not None
        for kind in ("birth", "death"):
            r = self.db.execute("""SELECT original_text,year_min,year_max,precision,certainty
                FROM historical_date WHERE id=?""", (p.pop(kind + "_date_id"),)).fetchone()
            p[kind] = dict(r) if r else None
        p["names"] = [dict(r) for r in self.db.execute(
            "SELECT name,kind FROM person_name WHERE person_id=? AND kind!='display' ORDER BY kind,name", (pid,))]
        p["facts"] = self.citations("""SELECT f.field_key,f.value_text,f.stance,f.editor_note,
            d.title,d.url,c.locator FROM person_fact_evidence f JOIN citation c ON c.id=f.citation_id
            JOIN source_document d ON d.id=c.source_document_id WHERE f.person_id=? ORDER BY f.id""", (pid,))
        for fact in p["facts"]:
            value = json.loads(fact["value_text"])
            fact["display_value"] = "—".join(str(v) for v in value) if isinstance(value, list) else str(value)
        if not p["is_author"]:
            biography = next((f for f in p["facts"] if f["field_key"] == "biography"), None)
            p["biography"] = biography["display_value"] if biography else None
            p["facts"] = [f for f in p["facts"] if f["field_key"] != "biography"]
        p["related_works"] = self.citations(f"""SELECT w.id,w.display_title,r.relation,r.note,
            d.title,d.url,c.locator FROM person_work_relation r JOIN work w ON w.id=r.work_id
            JOIN work_version v ON v.id=w.preferred_version_id
            JOIN citation c ON c.id=r.citation_id JOIN source_document d ON d.id=c.source_document_id
            WHERE r.person_id=? AND {self.visible('r')} AND {self.work_condition()} ORDER BY w.id""", (pid,))
        p["events"] = self.citations(f"""SELECT e.id,e.title,e.description,d.year_min,d.year_max,d.precision
            FROM event e JOIN event_person ep ON ep.event_id=e.id
            JOIN historical_date d ON d.id=e.start_date_id
            WHERE ep.person_id=? AND {self.visible('e')} ORDER BY d.year_min,e.id""", (pid,))
        p["creations"] = self.life_contexts(person_id=pid)
        for e in p["events"]:
            e["places"] = self.citations("""SELECT p.id,p.historical_name,p.modern_label
                FROM event_place ep JOIN place p ON p.id=ep.place_id
                WHERE ep.event_id=? ORDER BY p.id""", (e["id"],))
            e["sources"] = self.citations("""SELECT d.title,d.url,c.locator FROM event_evidence ee
                JOIN citation c ON c.id=ee.citation_id JOIN source_document d ON d.id=c.source_document_id
                WHERE ee.event_id=? ORDER BY d.id""", (e["id"],))
            e["works"] = [dict(r) for r in self.db.execute(f"""SELECT w.id,w.display_title FROM event_work ew
                JOIN work w ON w.id=ew.work_id JOIN work_version v ON v.id=w.preferred_version_id
                WHERE ew.event_id=? AND {self.work_condition()}""", (e["id"],))]
            for w in e["works"]:
                w["relation"] = "composition"
                w["note"] = "已收录的创作事件"
            for creation in p["creations"]:
                link = next((x for x in creation["events"] if x["id"] == e["id"]), None)
                if link:
                    item = {"id": creation["work_id"], "display_title": creation["display_title"],
                            "relation": link["relation"], "note": link["note"]}
                    previous = next((w for w in e["works"] if w["id"] == item["id"]), None)
                    if previous is not None:
                        previous.update(item)
                    else:
                        e["works"].append(item)
        p["sources"] = self.citations("""SELECT d.title,d.url,c.locator FROM person_evidence e
            JOIN citation c ON c.id=e.citation_id JOIN source_document d ON d.id=c.source_document_id
            WHERE e.person_id=? ORDER BY d.id""", (pid,))
        # 作者页需呈现全部收录作品，不能把列表页的每页上限当作作者总量。
        count = self.works(author=pid, page_size=1)["total"]
        p["works"] = self.works(author=pid, page_size=max(1, count))["items"]
        p["catalog_entries"] = self.citations(f"""SELECT e.id,e.ordinal,e.title,e.section,e.text_state,
            e.editorial_note,e.work_id,d.title AS source_title,d.url
            FROM author_catalog_entry e JOIN source_document d ON d.id=e.source_document_id
            WHERE e.person_id=? AND {self.visible('e')} ORDER BY e.ordinal,e.id""", (pid,))
        p["relations"] = [dict(r) for r in self.db.execute(f"""SELECT r.id,r.from_person_id,
            r.to_person_id,t.name,t.inverse_label,t.directed,p1.display_name AS from_name,
            p2.display_name AS to_name FROM person_relation r
            JOIN relation_type t ON t.id=r.type_id JOIN person p1 ON p1.id=r.from_person_id
            JOIN person p2 ON p2.id=r.to_person_id
            WHERE (r.from_person_id=? OR r.to_person_id=?) AND {self.visible('r')}
            AND {self.visible('p1')} AND {self.visible('p2')} ORDER BY r.id""", (pid, pid))]
        for rel in p["relations"]:
            rel["sources"] = self.citations("""SELECT d.title,d.url,c.locator FROM relation_evidence e
                JOIN citation c ON c.id=e.citation_id JOIN source_document d ON d.id=c.source_document_id
                WHERE e.relation_id=? ORDER BY d.id""", (rel["id"],))
        p["media"] = self.media("person_media", "person_id", pid)
        return p

    def comparison(self, ids, *, year=1057, mode="year", age=20):
        rows = []
        for pid in ids:
            person = self.person(pid, author_only=True)
            if person is None:
                continue
            birth = person["birth"]
            target = year
            if mode == "age":
                target = birth["year_min"] + age if birth and birth["year_min"] is not None else None
            status = age_at_year(person["birth"], person["death"], target) if target is not None else {
                "state": "unknown", "label": "出生年未知", "age": None, "age_range": None
            }
            uncertain = bool(person["facts"]) or (birth and birth["certainty"] not in ("year_only", "confirmed"))
            rows.append({"id": pid, "name": person["display_name"], "birth": person["birth"],
                         "death": person["death"], "year": target,
                         "year_label": format_year(target), **status, "date_uncertain": bool(uncertain),
                         "events": [e for e in person["events"] if target is not None
                                    and e["year_min"] <= target <= e["year_max"]],
                         "creations": [c for c in person["creations"] if target is not None
                                       and c["year_min"] is not None
                                       and c["year_min"] <= target <= c["year_max"]]})
        return {"mode": mode, "year": year, "age": age, "items": rows,
                "age_policy": "按采用生卒年份计算约龄，不是精确周岁或虚岁。"}
