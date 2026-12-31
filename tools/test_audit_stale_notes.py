#!/usr/bin/env python3
"""Self-test for the pending-note helpers: strip_gap() and the stale-note audit.

Run: python3 tools/test_audit_stale_notes.py

Part 1 exercises strip_gap() directly on every pending-note shape that exists in
src/words.json, including the de-506 split-clause case where an independent
translation-pending clause has to survive.
Part 2 exercises the audit classifier on fixtures.
Part 3 enumerates every distinct pending-note shape in the live file and fails if
a note is neither strippable nor a documented translation-only shape.
"""
import json, os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audit_stale_notes import audit
from harvest_tatoeba import strip_gap

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- part 1: strip
# Every shape below appears in src/words.json (ids in brackets).
STRIP_CASES = [
    ('numeric gap [例句待補：缺 N 句]',
     '例句待補：缺 2 句來源例句；不編造（列入每日檢查回補）', ''),
    ('second-example numeric gap [第二句例句待補：缺 N 句]',
     '第二句例句待補：缺 1 句來源例句；不編造（列入每日檢查回補）', ''),
    ('daily-check gap form [列入日常檢查回補]',
     '第二句例句待補：缺 1 句來源例句；列入日常檢查回補。', ''),
    ('duplicate-removal gap form [原第二句與第一句重複]',
     '第二句例句待補：原第二句與第一句重複（已移除），缺 1 句來源例句；不編造（列入每日檢查回補）', ''),
    ('combined example/translation form [例句／中文待補]',
     '例句／中文待補：缺 0 句來源例句、1 句已收例句中文；不編造，後續查核回補。', ''),
    ('second bilingual example [de-504]',
     '第二句雙語例句待補（來源不足；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）', ''),
    ('bilingual example, source short [de-624 de-762 de-793]',
     '雙語例句待補（來源不足；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）', ''),
    ('bilingual example, source short, mid-note [de-812]',
     '複數未見於來源，待補。雙語例句待補（來源句不足；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）。暫存資料無課程資訊，暫放 Lektion 1「其他重要詞彙」，未對照課本核實，可待取得課本資料後調整。',
     '複數未見於來源，待補。暫存資料無課程資訊，暫放 Lektion 1「其他重要詞彙」，未對照課本核實，可待取得課本資料後調整。'),
    ('bilingual example, unreliable translation [de-815]',
     '依暫存區提交複數「Rouladen」收錄原形。雙語例句待補（現有來源句譯文不可靠，不採用；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）。暫存資料無課程資訊，暫放 Lektion 1「其他重要詞彙」，未對照課本核實，可待取得課本資料後調整。',
     '依暫存區提交複數「Rouladen」收錄原形。暫存資料無課程資訊，暫放 Lektion 1「其他重要詞彙」，未對照課本核實，可待取得課本資料後調整。'),
    ('split clause: example claim in front of a translation claim [de-506]',
     '第二句例句待補；例句中文翻譯待補（來源句無中文譯文，不編造；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）',
     '例句中文翻譯待補（來源句無中文譯文，不編造；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）'),
    ('dangling 第二句； residue [jp-531]',
     '第二句；第二句例句待補：缺 1 句來源例句；不編造（列入每日檢查回補）', ''),
    ('gap clause after a meaning note',
     '行く・来る 的謙讓語，描述自己的移動；第二句例句待補：缺 1 句來源例句；不編造（列入每日檢查回補）',
     '行く・来る 的謙讓語，描述自己的移動'),
    ('translation-only note stays untouched',
     '例句中文翻譯待補（來源句無中文譯文，不編造；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）', None),
    ('translation-only note after a meaning note stays untouched',
     '也寫作 蕎麦；與「旁邊」的 そば（側）同音；例句中文譯文待補', None),
]

# --------------------------------------------------------------- part 2: audit
GAP = '例句待補：缺 %d 句來源例句；不編造（列入每日檢查回補）'
GAP_DAILY = '第二句例句待補：缺 1 句來源例句；列入日常檢查回補。'
ZH_NOTE = '例句中文譯文待補（tatoeba 來源句尚無中文譯文，不編造）'
BILINGUAL = '第二句雙語例句待補（來源不足；依 MM 2026-10-29「例句可後補但單字先更新」指示先收錄）'
COMBO = '例句／中文待補：缺 0 句來源例句、1 句已收例句中文；不編造，後續查核回補。'
ZH_OK = '好。'
ZH_PENDING = '待補（來源無已核對直接中文譯文）'

def ex(zh=ZH_OK):
    e = {'text': 'これはテストです。', 'zh': zh}
    if zh == ZH_PENDING:
        e['zhPending'] = True
    return e

AUDIT_CASES = [
    ('example gap, no examples yet', [ex()], GAP % 1, 'legitimate'),
    ('example gap, two translated examples', [ex(), ex()], GAP % 1, 'stale_examples'),
    ('daily-check gap form, two translated examples', [ex(), ex()], GAP_DAILY, 'stale_examples'),
    ('bilingual claim, second example exists but has no zh', [ex(), ex(ZH_PENDING)], BILINGUAL, 'stale_examples'),
    ('zh claim, one example still untranslated', [ex(), ex(ZH_PENDING)], ZH_NOTE, 'legitimate'),
    ('zh claim, every example translated', [ex(), ex()], ZH_NOTE, 'stale_zh'),
    ('combined claim, one example untranslated', [ex(), ex(ZH_PENDING)], COMBO, 'legitimate'),
    ('combined claim, every example translated', [ex(), ex()], COMBO, 'stale_zh'),
    ('gap count understated but entry still short', [], GAP % 1, 'count_mismatch'),
]

# ---------------------------------------------------- part 3: live enumeration
TRANSLATION_ONLY = re.compile(r'例句中文(?:譯文|翻譯)待補')
# a note can carry a data gap that is not about examples: the source gives no plural
PLURAL_ONLY = re.compile(r'複數未見於來源，待補')
DOCUMENTED_NOT_STRIPPABLE = 'translation-pending clause (describes a missing Chinese translation, not a missing example)'
DOCUMENTED_PLURAL = 'plural-pending clause (the source gives no plural, not a missing example)'

def part3(path):
    W = json.load(open(path))
    shapes = {}
    problems = []
    for w in W:
        note = w.get('note') or ''
        if '待補' not in note:
            continue
        out, removed = strip_gap(note)
        key = (removed > 0, bool(TRANSLATION_ONLY.search(note)), bool(PLURAL_ONLY.search(note)))
        shapes[key] = shapes.get(key, 0) + 1
        if removed == 0 and not TRANSLATION_ONLY.search(note) and not PLURAL_ONLY.search(note):
            problems.append((w['id'], note))
        if removed and TRANSLATION_ONLY.search(note) and TRANSLATION_ONLY.search(out) is None:
            problems.append((w['id'], 'translation clause was lost: ' + note))
    print('   strippable notes: %d' % sum(v for k, v in shapes.items() if k[0] and not k[1] and not k[2]))
    print('   strippable and keeping a translation clause: %d' % sum(v for k, v in shapes.items() if k[0] and k[1]))
    print('   %s: %d' % (DOCUMENTED_NOT_STRIPPABLE, sum(v for k, v in shapes.items() if not k[0] and k[1])))
    print('   %s: %d' % (DOCUMENTED_PLURAL, sum(v for k, v in shapes.items() if k[2])))
    print('   uncovered shapes: %d' % len(problems))
    for pid, note in problems[:10]:
        print('   !', pid, note[:110])
    return not problems

def main():
    fails = 0
    print('part 1: strip_gap()')
    for name, note, want in STRIP_CASES:
        out, removed = strip_gap(note)
        if want is None:
            ok = removed == 0 and out == note
            shown = 'untouched' if ok else repr(out)
        else:
            ok = out == want and removed > 0
            shown = repr(out) if not ok else 'stripped'
        fails += 0 if ok else 1
        print('%s %s -> %s' % ('PASS' if ok else 'FAIL', name, shown))
    print('part 2: audit classifier')
    for i, (name, examples, note, want) in enumerate(AUDIT_CASES):
        W = [{'id': 't-%02d' % i, 'note': note, 'examples': examples}]
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(W, f, ensure_ascii=False)
            path = f.name
        try:
            res = audit(path)
        finally:
            os.unlink(path)
        got = [k for k in ('stale_examples', 'stale_zh', 'count_mismatch', 'legitimate') if res[k]]
        ok = want in got
        fails += 0 if ok else 1
        print('%s %s -> %s (want %s)' % ('PASS' if ok else 'FAIL', name, got, want))
    print('part 3: every pending-note shape in src/words.json')
    words = os.path.join(R, 'src', 'words.json')
    if os.path.exists(words):
        ok = part3(words)
        fails += 0 if ok else 1
        print('%s live enumeration' % ('PASS' if ok else 'FAIL'))
    else:
        print('SKIP no src/words.json next to tools/')
    total = len(STRIP_CASES) + len(AUDIT_CASES) + 1
    print('%d/%d PASS' % (total - fails, total))
    return 1 if fails else 0

if __name__ == '__main__':
    sys.exit(main())
