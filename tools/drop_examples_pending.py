#!/usr/bin/env python3
"""Drop the inert examplesPending key where it no longer matches the data.

Usage:
  python3 tools/drop_examples_pending.py [--dry-run] [--version vX.YY --log "changelog text"]

examplesPending is legacy metadata from the first backfill pass: it recorded how
many example slots an entry was still waiting for. Nothing in the app or in
tools/ reads it, and where it survives it disagrees with the entry, which by now
has all of its examples. This script removes the key from every entry whose
stored value differs from the number of missing example slots and leaves alone
any entry whose value is still accurate. It never touches example text,
translations or notes.

Run tools/build.py VERSION afterwards, exactly like the example chunks.
"""
import json, sys
from pathlib import Path

R = Path(__file__).resolve().parent.parent

def missing(entry):
    return max(0, 2 - len(entry.get('examples') or []))

def main(argv):
    args = argv[1:]
    dry = '--dry-run' in args
    version = logline = None
    if '--version' in args:
        version = args[args.index('--version') + 1]
    if '--log' in args:
        logline = args[args.index('--log') + 1]
    if (version is None) != (logline is None):
        print('--version and --log must be given together', file=sys.stderr)
        return 2

    words_path = R / 'src' / 'words.json'
    bank = json.loads(words_path.read_text())
    dropped = []
    for e in bank:
        if 'examplesPending' not in e:
            continue
        if e['examplesPending'] == missing(e):
            continue
        dropped.append((e['id'], e.pop('examplesPending'), missing(e)))
    if not dropped:
        print('nothing to do: every examplesPending value matches the data')
        return 0

    if version:
        app = (R / 'src' / 'app.js').read_text()
        marker = '    R1 = [\n'
        assert app.count(marker) == 1, 'changelog anchor not found once'
        assert version not in app, 'version already present'
        line = '      ' + json.dumps(dict(v=version, d='12/31', items=[logline]), ensure_ascii=False) + ',\n'
        (R / 'src' / 'app.js').write_text(app.replace(marker, marker + line, 1))

    if not dry:
        words_path.write_text(json.dumps(bank, ensure_ascii=False, indent=1) + '\n')
    print('dropped %d%s: %s' % (len(dropped), ' (dry run)' if dry else '',
          ', '.join('%s=%d (missing %d)' % d for d in dropped)))
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv))
