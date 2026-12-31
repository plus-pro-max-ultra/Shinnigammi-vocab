#!/usr/bin/env python3
"""Apply a reviewed example-backfill chunk to src/words.json.

Usage:
  python3 tools/apply_example_chunk.py CHUNK.tsv [--replace REPL.tsv]
                                     [--translations TRANS.tsv]
                                     [--version vX.YY --log "changelog text"]
                                     [--dry-run]

CHUNK.tsv rows:      <entry-id>\t<Japanese sentence>\t<Traditional Chinese translation>
REPL.tsv rows:       <entry-id>#<example-index>\t<Japanese sentence>\t<Traditional Chinese translation>
                     replaces a sourced (Tatoeba) example with an original one, used when
                     republishing the sourced sentence would need attribution the site does
                     not carry; the old text and tid are dropped from the bank
TRANS.tsv rows:      <entry-id>#<example-index>\t<Chinese translation>
                     fills a Chinese translation on an example that already exists

Validation, all fatal:
- every row has three fields and every id exists
- the entry is still short of two examples before the row is applied
- the sentence and its translation are new (NFKC/case-folded, punctuation stripped,
  compared against every existing text/zh/en in the bank and against this chunk)
- a Japanese sentence ends with 。 and contains the entry's word, or for verbs and
  i-adjectives its stem (太い -> 太く, 引き出す -> 引き出)
- a German sentence ends with . ! or ? (ignoring a closing quote) and contains the
  entry's word ignoring case, trailing punctuation and article, so plural forms and a
  sentence-initial noun pass (die Salzkartoffel -> Salzkartoffeln, Ciao. -> Ciao)
- a German template phrase that still holds a placeholder (... or …) is checked for
  sentence shape only: the row itself is reviewed by a human
- a translation row points at an example whose zh is still the 待補 placeholder

After applying, each touched entry's note is cleaned with strip_gap() from
tools/harvest_tatoeba.py, which removes every pending-example gap shape; a
translation-pending claim is dropped only when the entry now has translations for
all of its examples. The run fails if any touched entry keeps a 待補 note.

--version also inserts a release line into the src/app.js changelog, so the
release itself is reproducible: apply the chunk, then run tools/build.py VERSION.
"""
import json, re, sys, unicodedata
from pathlib import Path

R = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(R / 'tools'))
from harvest_tatoeba import strip_gap

ZH_CLAIM = re.compile(r'(?:第二句)?例句中文(?:譯文|翻譯)待補（[^）]*）')
ZH_PLACEHOLDER = '待補'
GAP_CLAIMS = ('例句待補', '雙語例句待補', '例句中文譯文待補', '例句中文翻譯待補')

def norm(s):
    s = unicodedata.normalize('NFKC', s).casefold()
    return re.sub(r'[^\wー]', '', s)

def stem_of(entry):
    word, pos = entry['word'], entry.get('pos') or ''
    if '動詞' in pos and word[-1] in 'るうくすむぶつぐぬ':
        return word[:-1]
    if 'い形容詞' in pos and word.endswith('い'):
        return word[:-1]
    if word.endswith('なる'):
        return word[:-1]      # honorific/idiomatic なる forms: ご覧になる -> ご覧にな(ります)
    return word

ART = re.compile(r'^(?:der|die|das|den|dem|des|ein|eine|einen|einem|einer)\s+', re.I)
CLOSERS = '\u00bb\u201c\u201d"\'\u2019 '
PLACEHOLDER = ('...', '\u2026')

def sentence_ok(entry, sentence):
    """True when the sentence is a usable example for this entry, per language."""
    if entry.get('lang') == 'de':
        if sentence.rstrip(CLOSERS)[-1:] not in '.!?':
            return False
        word = entry['word']
        if any(p in word for p in PLACEHOLDER):
            return True          # template phrase: only the shape is machine-checkable
        low = sentence.casefold()
        if word.casefold() in low:
            return True
        core = ART.sub('', word).rstrip('.!?').strip().casefold()
        return bool(core) and core in low
    if not sentence.endswith('。'):
        return False
    return entry['word'] in sentence or stem_of(entry) in sentence

def tidy(n):
    """Normalise the punctuation a removed clause can leave behind."""
    n = re.sub(r'^[；;，,。]\s*', '', n)
    n = re.sub(r'。{2,}', '。', n)
    n = re.sub(r'。([；;])', r'\1', n)
    n = re.sub(r'[；;]{2,}', '；', n)
    n = re.sub(r'[；;]\s*。', '。', n)
    n = re.sub(r'\s*[；;]\s*$', '', n)
    return n.strip()

def clean_note(entry):
    """Clean an entry's pending note against what the entry now holds.

    An example-gap claim is removed only when the entry really has both example
    slots filled, so a translation-only update keeps a claim that is still true.
    A translation claim is removed only when every example carries a checked
    translation. Everything else in the note is left as it was.
    """
    note = entry.get('note') or ''
    if not note:
        return ''
    ex = entry.get('examples') or []
    all_tr = all(x.get('zh') and ZH_PLACEHOLDER not in str(x.get('zh')) and not x.get('zhPending') for x in ex)
    n = ZH_CLAIM.sub('', note) if all_tr else note
    if len(ex) >= 2:
        n, _ = strip_gap(n)
    return tidy(n)

def main(argv):
    args = argv[1:]
    if not args:
        print(__doc__)
        return 2
    chunk_path = args[0]
    trans_path = repl_path = version = logline = None
    dry = '--dry-run' in args
    if '--replace' in args:
        repl_path = args[args.index('--replace') + 1]
    if '--translations' in args:
        trans_path = args[args.index('--translations') + 1]
    if '--version' in args:
        version = args[args.index('--version') + 1]
    if '--log' in args:
        logline = args[args.index('--log') + 1]
    if (version is None) != (logline is None):
        print('--version and --log must be given together', file=sys.stderr)
        return 2

    words_path = R / 'src' / 'words.json'
    bank = json.loads(words_path.read_text())
    by = {w['id']: w for w in bank}
    prior = {norm(e.get(k, '')) for w in bank for e in w.get('examples', []) for k in ('text', 'zh', 'en')}

    replaced, dropped, ex_touched = [], [], []
    if repl_path:
        rrows = [l.split('\t') for l in Path(repl_path).read_text().splitlines() if l.strip()]
        assert all(len(r) == 3 for r in rrows), 'replacement rows must have three fields'
        for key, jp, zh in rrows:
            eid, idx = key.split('#')
            assert eid in by, key
            e = by[eid]
            ex = e['examples'][int(idx)]
            assert ex.get('src') == 'tatoeba' or ex.get('tid'), key + ' is not a sourced example'
            assert sentence_ok(e, jp), (key, jp)
            dropped.append({'entry': key, 'old_text': ex['text'], 'old_tid': ex.get('tid')})
            prior.discard(norm(ex.get('text', '')))
            prior.discard(norm(ex.get('zh', '')))
            for k in ('text', 'zh', 'en'):
                if ex.get(k):
                    dropped[-1].setdefault('old_' + k, ex[k])
            e['examples'][int(idx)] = {'text': jp, 'zh': zh}
            for s2 in (jp, zh):
                n2 = norm(s2)
                assert n2 and n2 not in prior, (key, s2)
                prior.add(n2)
            replaced.append(key)
            ex_touched.append(eid)

    rows = [l.split('\t') for l in Path(chunk_path).read_text().splitlines() if l.strip()]
    assert all(len(r) == 3 for r in rows), 'chunk rows must have three fields'
    added, touched = set(), []
    for eid, jp, zh in rows:
        assert eid in by, eid
        e = by[eid]
        if eid not in touched:
            touched.append(eid)
        ex_touched.append(eid)
        ex = e.setdefault('examples', [])
        assert len(ex) < 2, eid + ' already has two examples'
        for s in (jp, zh):
            n = norm(s)
            assert n and n not in prior and n not in added, (eid, s)
            added.add(n)
        assert sentence_ok(e, jp), (eid, jp)
        ex.append({'text': jp, 'zh': zh})

    translated = 0
    if trans_path:
        trows = [l.split('\t') for l in Path(trans_path).read_text().splitlines() if l.strip()]
        assert all(len(r) == 2 for r in trows), 'translation rows must have two fields'
        for key, zh in trows:
            eid, idx = key.split('#')
            assert eid in by, key
            e = by[eid]
            if eid not in touched:
                touched.append(eid)
            ex = e['examples'][int(idx)]
            assert ZH_PLACEHOLDER in str(ex.get('zh', '')), key + ' is not pending'
            assert norm(zh) not in prior and norm(zh) not in added, key
            added.add(norm(zh))
            ex['zh'] = zh
            ex['zhPending'] = False
            translated += 1

    # an entry that received an example must end the chunk with both slots filled; a
    # translation-only row is exempt because it fills no example slot
    short = sorted({eid for eid in ex_touched if len(by[eid].get('examples') or []) != 2})
    assert not short, 'chunk leaves these entries short of two examples: ' + ', '.join(short)

    cleaned = 0
    for eid in touched:
        e = by[eid]
        if ZH_PLACEHOLDER not in (e.get('note') or ''):
            continue
        before = e.get('note') or ''
        had_gap_claim = any(k in before for k in GAP_CLAIMS) or '句來源例句' in before
        n = clean_note(e)
        if len(e.get('examples') or []) >= 2:
            # both slots are filled, so no example or translation claim may survive
            assert not any(k in n for k in GAP_CLAIMS) and '句來源例句' not in n, (eid, n)
        elif had_gap_claim:
            # the entry still lacks an example, so its claim has to survive the update
            assert any(k in n for k in GAP_CLAIMS) or '句來源例句' in n, (eid, 'example-gap claim dropped: ' + n)
        if all(x.get('zh') and ZH_PLACEHOLDER not in str(x.get('zh')) and not x.get('zhPending')
               for x in (e.get('examples') or [])):
            assert '例句中文譯文待補' not in n and '例句中文翻譯待補' not in n, (eid, n)
        if n:
            e['note'] = n
        else:
            e.pop('note', None)
        cleaned += 1

    if version:
        app = (R / 'src' / 'app.js').read_text()
        marker = '    R1 = [\n'
        assert app.count(marker) == 1, 'changelog anchor not found once'
        assert version not in app, 'version already present'
        line = '      ' + json.dumps(dict(v=version, d='12/31', items=[logline]), ensure_ascii=False) + ',\n'
        (R / 'src' / 'app.js').write_text(app.replace(marker, marker + line, 1))

    if not dry:
        words_path.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + '\n')
    print('rows %d, entries %d, translations %d, notes cleaned %d, replaced %d%s'
          % (len(rows), len(touched), translated, cleaned, len(replaced), ' (dry run)' if dry else ''))
    if replaced:
        print('replaced sourced examples: ' + ', '.join(replaced))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv))
