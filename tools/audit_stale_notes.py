#!/usr/bin/env python3
"""Audit src/words.json for pending notes that are no longer true.

Each note that mentions 待補 is compared with what the entry actually holds:

  stale_examples  the note claims a missing source example, but the entry has
                  no missing example slot
  stale_zh        the note claims a missing Chinese translation, but no example
                  is missing one

The two claims are judged independently: a row can be listed in both buckets,
and a pending translation never hides a false example-gap claim.
  legitimate      still genuinely pending, note kept as is

Exit status 1 when any stale row exists, so this can gate a build.

Usage: python3 tools/audit_stale_notes.py [--json] [--path FILE]
"""
import json, os, re, sys

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

EXAMPLE_CLAIMS = ('例句待補', '雙語例句待補')
ZH_CLAIMS = ('例句中文譯文待補', '例句中文翻譯待補')

def claims(note):
    """(claimed missing examples, claimed missing zh), each None when not stated."""
    m = re.search(r'缺 (\d+) 句來源例句(?:、(\d+) 句已收例句中文)?', note)
    ex = int(m.group(1)) if m else None
    zh = int(m.group(2)) if (m and m.group(2)) else None
    if ex is None and any(k in note for k in EXAMPLE_CLAIMS):
        ex = 1
    if zh is None and any(k in note for k in ZH_CLAIMS):
        zh = 1
    return ex, zh

def zh_missing(ex):
    return sum(1 for e in ex if not e.get('zh') or '待補' in str(e.get('zh')) or e.get('zhPending'))

def audit(path=None):
    p = path or os.path.join(R, 'src', 'words.json')
    W = json.load(open(p))
    out = {'stale_examples': [], 'stale_zh': [], 'count_mismatch': [], 'legitimate': []}
    for w in W:
        note = w.get('note') or ''
        if '待補' not in note:
            continue
        ex = w.get('examples') or []
        ex_claim, zh_claim = claims(note)
        if ex_claim is None and zh_claim is None:
            out['legitimate'].append({'id': w['id'], 'note': note, 'reason': 'no parsable claim'})
            continue
        actual_ex = max(0, 2 - len(ex))
        actual_zh = zh_missing(ex)
        rec = {'id': w['id'], 'examples': len(ex), 'claimed_missing_examples': ex_claim,
               'actual_missing_examples': actual_ex, 'claimed_missing_zh': zh_claim,
               'actual_missing_zh': actual_zh, 'note': note}
        ex_stale = bool(ex_claim) and actual_ex == 0
        zh_stale = bool(zh_claim) and actual_zh == 0
        if ex_stale:
            out['stale_examples'].append(rec)
        if zh_stale:
            out['stale_zh'].append(rec)
        if not ex_stale and not zh_stale:
            if (ex_claim is not None and ex_claim != actual_ex) or (zh_claim is not None and zh_claim != actual_zh):
                out['count_mismatch'].append(rec)
            else:
                out['legitimate'].append(rec)
    return out

if __name__ == '__main__':
    path = None
    if '--path' in sys.argv:
        path = sys.argv[sys.argv.index('--path') + 1]
    res = audit(path)
    if '--json' in sys.argv:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        for k in ('stale_examples', 'stale_zh', 'count_mismatch', 'legitimate'):
            print('%-15s %d' % (k, len(res[k])))
            if k in ('stale_examples', 'stale_zh', 'count_mismatch'):
                for r in res[k]:
                    print('   ', r['id'], '| claimed', r['claimed_missing_examples'], r['claimed_missing_zh'],
                          '| actual', r['actual_missing_examples'], r['actual_missing_zh'], '|', r['note'][:80])
    sys.exit(1 if (res['stale_examples'] or res['stale_zh']) else 0)
