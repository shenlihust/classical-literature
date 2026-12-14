import json

from classical_literature.reading_pinyin import PHRASES_FILE, readings


def test_classical_context_overrides_and_unicode_offsets():
    phrases = json.loads(PHRASES_FILE.read_text())['phrases']
    for text, expected in [('羽扇纶巾', ['yǔ', 'shàn', 'guān', 'jīn']),
                           ('兴来每独往', ['xìng', 'lái', 'měi', 'dú', 'wǎng']),
                           ('天姥', ['tiān', 'mǔ']),
                           ('佛狸祠下', ['bì', 'lí', 'cí', 'xià']),
                           ('自牧归荑', ['zì', 'mù', 'kuì', 'tí'])]:
        assert readings(text, phrases) == expected
    text = '𠀀，天姥。'
    result = readings(text, phrases)
    assert len(result) == len(text)
    assert result[1:] == ['，', 'tiān', 'mǔ', '。']
