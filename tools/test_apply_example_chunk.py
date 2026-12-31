#!/usr/bin/env python3
"""Self-test for the chunk tool: note cleaning and sentence rules.

Run: python3 tools/test_apply_example_chunk.py

The mixed-note cases are what a translation-only row runs into: an entry that
still lacks an example and whose note also claims a missing translation. The
example claim has to survive that update, because it is still true; only the
translation claim may go. A chunk row that fills both slots removes both.
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from apply_example_chunk import clean_note, sentence_ok

GAP_NUM = '第二句例句待補：缺 1 句來源例句；不編造（列入每日檢查回補）'
GAP_SHORT = '第二句例句待補'
ZH = ('例句中文翻譯待補（來源句無中文譯文，不編造；依 MM 2026-10-29'
      '「例句可後補但單字先更新」指示先收錄）')
ZH_OK = '我已經做完。'
TEXT = 'Ich habe das gemacht.'

def entry(note, examples):
    return {'id': 'x', 'lang': 'de', 'word': 'machen', 'note': note, 'examples': examples}

def ex(zh=None, pending=False):
    e = {'text': TEXT}
    if zh is not None:
        e['zh'] = zh
    if pending:
        e['zhPending'] = True
    return e

def c_variant_a():
    n = clean_note(entry(GAP_NUM + '；' + ZH, [ex(ZH_OK)]))
    assert '缺 1 句來源例句' in n, n
    assert '例句中文翻譯待補' not in n, n
    assert '例句待補' in n, n

def c_variant_b():
    n = clean_note(entry(GAP_SHORT + '；' + ZH, [ex(ZH_OK)]))
    assert '例句待補' in n, n
    assert '例句中文翻譯待補' not in n, n

def c_translation_still_pending():
    n = clean_note(entry(GAP_NUM + '；' + ZH, [ex('待補', pending=True)]))
    assert '缺 1 句來源例句' in n, n
    assert '例句中文翻譯待補' in n, n

def c_both_slots_filled():
    n = clean_note(entry(GAP_NUM + '；' + ZH, [ex(ZH_OK), ex(ZH_OK)]))
    assert '例句待補' not in n and '缺 1 句來源例句' not in n, n
    assert '例句中文翻譯待補' not in n, n

def c_meaning_note_kept():
    n = clean_note(entry('名詞・する動詞；特指在家喝酒。' + GAP_NUM, [ex(ZH_OK), ex(ZH_OK)]))
    assert n == '名詞・する動詞；特指在家喝酒。', n

def c_plural_note_kept():
    n = clean_note(entry('複數未見於來源，待補。' + GAP_NUM, [ex(ZH_OK), ex(ZH_OK)]))
    assert n == '複數未見於來源，待補。', n

def c_punctuation():
    n = clean_note(entry('依暫存區提交複數。' + ZH, [ex(ZH_OK), ex(ZH_OK)]))
    assert '。。' not in n and not n.startswith('。'), n
    assert n == '依暫存區提交複數。', n

def s_german_plural():
    assert sentence_ok({'lang': 'de', 'word': 'die Salzkartoffel'},
                       'Zu Hause machen wir die Salzkartoffeln immer mit Petersilie.')

def s_german_citation():
    assert sentence_ok({'lang': 'de', 'word': 'Ciao.'}, 'Ciao, bis morgen!')

def s_german_lowercase_entry():
    assert sentence_ok({'lang': 'de', 'word': 'zum Wohl'}, 'Er hob das Glas und sagte: «Zum Wohl!»')

def s_german_template():
    assert sentence_ok({'lang': 'de', 'word': 'Das ist Herr/Frau ...'}, 'Das ist Herr Weber, mein Nachbar.')

def s_german_needs_punctuation():
    assert not sentence_ok({'lang': 'de', 'word': 'das Seminar'}, 'Das Seminar beginnt um zehn')

def s_german_wrong_word():
    assert not sentence_ok({'lang': 'de', 'word': 'die Handynummer'}, 'Ich habe die Nummer verloren.')

def s_japanese_unchanged():
    assert sentence_ok({'lang': 'jp', 'word': '炊飯器', 'pos': '名詞'}, '朝、炊飯器のスイッチを入れてから顔を洗う。')
    assert not sentence_ok({'lang': 'jp', 'word': '炊飯器', 'pos': '名詞'}, '朝、スイッチを入れる')
    assert sentence_ok({'lang': 'jp', 'word': '太い', 'pos': 'い形容詞'}, 'この道は太くて歩きにくい。')

CASES = [
    ('variant A: numeric second-example claim plus translation claim, translation filled', c_variant_a),
    ('variant B: short second-sentence claim plus translation claim, translation filled', c_variant_b),
    ('translation still pending: both claims stay', c_translation_still_pending),
    ('both slots filled: both claims go', c_both_slots_filled),
    ('a meaning note survives the cleanup', c_meaning_note_kept),
    ('a plural-pending note survives the cleanup', c_plural_note_kept),
    ('no punctuation debris after a removed clause', c_punctuation),
    ('German: plural form satisfies an article entry', s_german_plural),
    ('German: citation form with a full stop', s_german_citation),
    ('German: sentence-initial capital matches a lowercase entry', s_german_lowercase_entry),
    ('German: template phrase with a placeholder', s_german_template),
    ('German: a missing final punctuation fails', s_german_needs_punctuation),
    ('German: a sentence without the entry word fails', s_german_wrong_word),
    ('Japanese: the 。 and stem rules are unchanged', s_japanese_unchanged),
]

def main():
    fails = 0
    for name, fn in CASES:
        try:
            fn()
            print('PASS ' + name)
        except AssertionError as e:
            fails += 1
            print('FAIL ' + name + ' -> ' + repr(e))
    print('%d/%d PASS' % (len(CASES) - fails, len(CASES)))
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
