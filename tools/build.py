#!/usr/bin/env python3
"""Build index.html and version.json from src/. Run with --help for release checks.
Replaces BUILD stamp in app.js, inlines words.json, CONTROL.md, css, and js into the template."""
import argparse,datetime,hashlib,json,os,re,sys,time
from pathlib import Path
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rd=lambda p:open(os.path.join(R,'src',p),encoding='utf-8').read()

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('version',nargs='?',default='dev')
parser.add_argument('--release-base-html',type=Path,help='verified live index.html before release')
parser.add_argument('--release-base-manifest',type=Path,help='verified matching live version.json')
parser.add_argument('--legacy-base-sha256',help='expected reviewed live HTML SHA-256, first migration only')
args=parser.parse_args()
if not args.release_base_html and (args.release_base_manifest or args.legacy_base_sha256):
    parser.error('release metadata requires --release-base-html')

def generation_of(html,manifest):
    content=html.read_bytes() if html.exists() else b''
    markers=re.findall(rb'^  const pageGeneration = ([0-9]+);$',content,re.MULTILINE)
    if not markers and manifest is None:
        return 0
    if len(markers)!=1 or manifest is None:
        raise ValueError('HTML and version.json must be provided as a matching pair')
    g=json.loads(manifest.read_text(encoding='utf-8'))['generation']
    if type(g) is not int or not 0<g<2**53 or g!=int(markers[0]):
        raise ValueError('HTML and version.json generations do not match')
    return g

try:
    local_manifest=Path(R,'version.json')
    floor=generation_of(Path(R,'index.html'),local_manifest if local_manifest.exists() else None)
    if args.release_base_html:
        live=generation_of(args.release_base_html,args.release_base_manifest)
        if live==0:
            if args.legacy_base_sha256!=hashlib.sha256(args.release_base_html.read_bytes()).hexdigest():
                raise ValueError('legacy migration requires the exact reviewed live HTML SHA-256')
        elif args.legacy_base_sha256:
            raise ValueError('legacy migration flag cannot be used for a live generation pair')
        floor=max(floor,live)
    generation=time.time_ns()//1000
    if not floor<generation<2**53:
        raise ValueError(f'new generation must be a safe integer strictly above {floor}; check the clock')
except (OSError,ValueError,TypeError,KeyError) as exc:
    parser.error(str(exc))

def md_to_html(md):
    """Minimal markdown -> HTML for CONTROL.md (headings, lists, bold, code, links, paragraphs)."""
    def inline(t):
        t=re.sub(r'&','&amp;',t); t=re.sub(r'<','&lt;',t); t=re.sub(r'>','&gt;',t)
        t=re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)',r'<a href="\2" target="_blank" rel="noreferrer">\1</a>',t)
        t=re.sub(r'\*\*([^*]+)\*\*',r'<strong>\1</strong>',t)
        t=re.sub(r'`([^`]+)`',r'<code>\1</code>',t)
        return t
    out=[]; ul=False
    def close_ul():
        nonlocal ul
        if ul: out.append('</ul>'); ul=False
    for line in md.splitlines():
        s=line.strip()
        if not s: close_ul(); continue
        m=re.match(r'^(#{1,4})\s+(.*)',s)
        if m:
            close_ul(); lv=len(m.group(1)); out.append('<h%d>%s</h%d>'%(lv,inline(m.group(2)),lv)); continue
        m=re.match(r'^[-*]\s+(.*)',s)
        if m:
            if not ul: out.append('<ul>'); ul=True
            out.append('<li>%s</li>'%inline(m.group(1))); continue
        m=re.match(r'^\d+[.、]\s*(.*)',s)
        if m:
            if not ul: out.append('<ul>'); ul=True
            out.append('<li>%s</li>'%inline(m.group(1))); continue
        if s in ('---','***'):
            close_ul(); out.append('<hr>'); continue
        close_ul(); out.append('<p>%s</p>'%inline(s))
    close_ul()
    return '\n'.join(out)

wj=rd('words.json').strip()
js=rd('app.js').replace('__WORDS__',wj)

# Guard: no lesson may ship the old English-only zh pointer, and any lesson this build ADDS
# (an id absent from the base HTML) must carry real Traditional Chinese in its sections,
# grammar card and practice answers. Lessons already published are not re-gated, so a
# baseline rebuild of main still reproduces the live bytes.
# Limitation: _zh_run is a shape check, not a language detector. A Japanese sentence with a long
# unbroken kanji run can still pass it. Every answer is read individually by the preparing agent
# and again by the reviewer before release; that dual read is the real guarantee.
_POINTER = '\u672c\u8ab2\u7528\u82f1\u6587\u8b1b\u89e3'
def _is_han(c): return 0x3400 <= ord(c) <= 0x9fff
def _cjk(s): return sum(1 for c in (s or '') if _is_han(c))
def _zh_run(s):
    best = cur = 0
    for c in (s or ''):
        if _is_han(c):
            cur += 1
            if cur > best: best = cur
        else:
            cur = 0
    return best
def check_zh(lessons, base_html=''):
    for l in lessons:
        for s in l.get('sections') or []:
            assert _POINTER not in (s.get('zh') or ''), str(l.get('id')) + ': English-only zh pointer in a section'
        for g in l.get('grammar') or []:
            assert _POINTER not in (g.get('zh') or ''), str(l.get('id')) + ': English-only zh pointer in the grammar card'
    if base_html is None:
        return
    for l in lessons:
        if base_html and ('"' + str(l.get('id')) + '"') in base_html:
            continue
        for i, s in enumerate(l.get('sections') or []):
            if len((s.get('en') or '').strip()) >= 40:
                assert _cjk(s.get('zh')) >= 20, str(l.get('id')) + ': section %d needs a full Chinese explanation' % i
        for g in l.get('grammar') or []:
            if len((g.get('note') or '').strip()) >= 40:
                _card = (g.get('zh') or '') + (g.get('note') or '') + (g.get('point') or '')
                assert _cjk(_card) >= 20 or _zh_run(_card) >= 20, str(l.get('id')) + ': grammar card needs a full Chinese note'
        for i, p in enumerate(l.get('practice') or []):
            assert _zh_run(p.get('a')) >= 4, str(l.get('id')) + ': practice answer %d needs a Chinese explanation, not just Japanese or a label' % i
_base_path = args.release_base_html if args.release_base_html else os.path.join(R, 'index.html')
_base_html = open(_base_path, encoding='utf-8').read() if os.path.exists(_base_path) else None
if _base_html is None:
    print('note: no base HTML in this tree, skipping the per-lesson Chinese completeness check')
check_zh(json.loads(rd('lessons.json')), _base_html)
js=js.replace('__LESSONS__',rd('lessons.json').strip())
import json as _json
_w=_json.loads(wj)
# Data validation: duplicate examples within an entry are fatal (a repeated
# sentence must not satisfy the two-example requirement); incomplete entries
# without a 待補 note are warnings.
_dup=[]; _incomplete=[]
for _e in _w:
    _ex=_e.get('examples') or []
    _texts=[(_x.get('text') or '').strip() for _x in _ex]
    if len(_texts)!=len(set(_texts)):
        _dup.append(_e.get('id'))
    if len(_ex)<2 and '待補' not in (_e.get('note') or ''):
        _incomplete.append(_e.get('id'))
if _dup:
    print('FATAL: duplicate example sentences in entries:',', '.join(_dup)); sys.exit(1)
if _incomplete:
    print('WARN: <2 examples without 待補 note:',', '.join(_incomplete))
os.makedirs(os.path.join(R,'data'),exist_ok=True)
open(os.path.join(R,'data','german-pool.json'),'w',encoding='utf-8').write(_json.dumps([x for x in _w if x.get('lang')=='de'],ensure_ascii=False,indent=1))
now=datetime.datetime.fromtimestamp(generation//1000000,datetime.timezone(datetime.timedelta(hours=8)))
stamp=args.version+' '+now.strftime('%m%d-%H%M')
js=js.replace('__GENERATION__',str(generation))
js=js.replace('__BUILD__',stamp)
out=rd('tpl_head.txt')+rd('style.css')+rd('tpl_mid.txt')+js.replace('</script','<\\/script')+rd('tpl_tail.txt')
open(os.path.join(R,'index.html'),'w',encoding='utf-8').write(out)
local_manifest.write_text(json.dumps({'generation':generation},separators=(',',':'))+'\n',encoding='utf-8')
print('built',stamp,len(out),'generation',generation)
