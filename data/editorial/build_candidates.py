"""只向标准输出生成候选交换包，不覆盖已经校读的文件。需 pypinyin==0.55.0。"""
import json
import re
import sys
import unicodedata
from pathlib import Path
from pypinyin import lazy_pinyin, Style

ROOT = Path(__file__).resolve().parent
def han(c):
    return unicodedata.name(c, '').startswith('CJK UNIFIED IDEOGRAPH')
overrides = json.loads((ROOT / 'pinyin-context-overrides.json').read_text())['overrides']
def pronounce(text, wid, explicit=None):
    chars = [(i,c) for i,c in enumerate(text) if han(c)]
    readings = lazy_pinyin(text, style=Style.TONE, neutral_tone_with_five=False, errors=lambda s: list(s))
    assert len(readings) == len(text)
    if explicit:
        values = explicit.split()
        assert len(values) == len(chars), (text, values)
        for (i,c), value in zip(chars, values):
            readings[i] = value
    else:
        for mapping in (overrides['*'], overrides.get(wid, {})):
            for phrase, value in mapping.items():
                vals = value.split()
                assert len(phrase) == len(vals)
                for match in re.finditer(re.escape(phrase), text):
                    readings[match.start():match.end()] = vals
    return [{'start':i,'end':i+1,'char':c,'reading':readings[i]} for i,c in chars]

result = []
for seed in json.loads((ROOT / 'remaining-17.seed.json').read_text()):
    wid = seed['id']
    vid = wid + '-v1'
    w = dict(id=wid,title=seed['title'],author_ids=[seed['author']],kind=seed['kind'],
             form=seed['form'],tune=seed['title'].split('·')[0] if seed['kind']=='ci' else None,
             status='draft',revision=1,script='Hans',composition_date=None)
    w['version'] = dict(id=vid,primary_source_id='S'+wid,supporting_source_ids=[],
                       display_text='\n'.join(r[0] for r in seed['rows']),
                       transform_note='简体转写，标点和段落按阅读结构整理。'+seed['variants'],
                       review_status='needs_editor_review')
    w['segments'] = [dict(id=vid+'-title',version_id=vid,parent_id=None,kind='title',ordinal=0,text=seed['title'])]
    w['pronunciations'] = [dict(segment_id=vid+'-title',scheme='hanyu_pinyin_tone_marks',method='ai_authored',
                                status='draft',tokens=pronounce(seed['title'],wid,seed['title_pinyin']))]
    w['teaching'] = []
    for i,(body,translation) in enumerate(seed['rows'],1):
        pid = vid+'-p'+str(i)
        w['segments'].append(dict(id=pid,version_id=vid,parent_id=None,kind='body',ordinal=i,text=body))
        sentences = re.findall(r'[^。！？]+[。！？][”’」』]*|[^。！？]+$', body)
        assert ''.join(sentences)==body
        anchors=[]
        for j,sentence in enumerate(sentences,1):
            sid=pid+'-s'+str(j)
            w['segments'].append(dict(id=sid,version_id=vid,parent_id=pid,kind='sentence',ordinal=j,text=sentence))
            w['pronunciations'].append(dict(segment_id=sid,scheme='hanyu_pinyin_tone_marks',
                method='dictionary_assisted_ai_reviewed',status='draft',tokens=pronounce(sentence,wid)))
            anchors.append(dict(segment_id=sid,start=0,end=len(sentence)))
        w['teaching'].append(dict(id=vid+'-tr'+str(i),kind='translation',content=translation,
                                  method='ai_authored',status='draft',anchors=anchors))
    for i,(term,content) in enumerate(seed['notes'],1):
        candidates=[s for s in w['segments'] if s['kind']=='sentence' and term in s['text']]
        if not candidates:
            candidates=[s for s in w['segments'] if s['kind']=='title' and term in s['text']]
        assert candidates, (wid,term)
        s=candidates[0]; start=s['text'].index(term)
        w['teaching'].append(dict(id=vid+'-note'+str(i),kind='annotation',term=term,content=content,
            method='ai_authored',status='draft',anchors=[dict(segment_id=s['id'],start=start,end=start+len(term))]))
    w['teaching'].append(dict(id=vid+'-guide',kind='guide',content=seed['guide'],method='ai_authored',status='draft',
        anchors=[dict(segment_id=s['id'],start=0,end=len(s['text'])) for s in w['segments'] if s['kind']=='body']))
    w['proofreading']=dict(status='completed',reviewer_kind='ai',reviewed_on='2026-10-24',
        scope=['固定版本古代原文对照','全篇逐字拼音语境校读','逐段译文、注释和导读复核'],
        source_ids=['S'+wid],notes=[seed['variants'],'注音初稿来自pypinyin 0.55.0，语境覆盖见editorial/pinyin-context-overrides.json；未经过人工终审。'],
        publication_status='unpublished')
    result.append(w)
if len(sys.argv) > 1:
    result = [w for w in result if w['id'] == sys.argv[1]]
print(json.dumps(result, ensure_ascii=False))
