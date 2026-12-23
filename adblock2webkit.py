#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Minison434
"""EasyList / RU AdList (ABP syntax) -> WebKit content blocker JSON.
usage: adblock2webkit.py out.json budget in1.txt in2.txt ...
"""
import sys, re, json, collections

OUT = sys.argv[1]
BUDGET = int(sys.argv[2])
INPUTS = sys.argv[3:]

TYPES = {
    'script': 'script', 'image': 'image', 'stylesheet': 'style-sheet', 'font': 'font',
    'media': 'media', 'xmlhttprequest': 'raw', 'subdocument': 'document', 'popup': 'popup',
}
IGNORE_OPTS = {'important', 'ping', 'other', 'object', 'object-subrequest', 'websocket', 'xhr'}
BAD_OPTS = ('csp', 'redirect', 'rewrite', 'removeparam', 'queryprune', 'badfilter', 'replace',
            'generichide', 'elemhide', 'specifichide', 'genericblock', 'urlblock', 'jsinject',
            'content', 'document', 'all', 'cname', 'denyallow', 'header', 'permissions',
            'to', 'from', 'method', 'ctag', 'popunder', 'empty', 'mp4', 'inline-script',
            'inline-font', 'webrtc', 'domain-case', 'app', 'network')

ascii_re = re.compile(r'^[\x21-\x7e]+$')
STAR_PREFIX = '^https?://([^/]*\\.)?'


def norm_domain(d):
    d = d.strip().lower()
    if not d or '*' in d or '/' in d or ':' in d:
        return None
    try:
        d = d.encode('idna').decode('ascii')
    except Exception:
        return None
    if not re.match(r'^[a-z0-9.-]+$', d) or d.startswith('.') or d.endswith('.'):
        return None
    return d


def pattern_to_regex(p):
    """returns regex or None. pure domain anchor returned as such."""
    if not ascii_re.match(p):
        return None
    if p.startswith('/') and p.endswith('/') and len(p) > 2:
        return None
    pre = ''
    if p.startswith('||'):
        pre = STAR_PREFIX
        p = p[2:]
    elif p.startswith('|'):
        pre = '^'
        p = p[1:]
    post = ''
    if p.endswith('|'):
        post = '$'
        p = p[:-1]
    if '|' in p:
        return None
    # domain-only: ||host^ or ||host^|  etc
    if not p:
        return None
    out = []
    n = len(p)
    for i, c in enumerate(p):
        if c == '*':
            out.append('.*')
        elif c == '^':
            if i == n - 1 and pre == STAR_PREFIX and out and not re.search(r'[/?]', ''.join(out)):
                out.append('[:/?]')
            elif i == n - 1:
                out.append('[^a-zA-Z0-9_.%-]')
            else:
                out.append('[^a-zA-Z0-9_.%-]')
        elif c in '.?+()[]{}\\$':
            out.append('\\' + c)
        else:
            out.append(c)
    body = ''.join(out)
    if not pre:
        # unanchored: strip leading/trailing .*
        while body.startswith('.*'):
            body = body[2:]
        if len(body) < 4:
            return None
    while body.endswith('.*'):
        body = body[:-2]
    if pre == STAR_PREFIX and body.startswith('.*'):
        return None
    if not body:
        return None
    r = pre + body + post
    # collapse '.*' pairs
    r = r.replace('.*.*', '.*')
    return r


def parse_net(line):
    exc = False
    if line.startswith('@@'):
        exc = True
        line = line[2:]
    opts = ''
    pat = line
    if not (line.startswith('/') and line.endswith('/')):
        i = line.rfind('$')
        if i != -1 and not re.search(r'\$[^$]*[/*]', line[i:i + 1]):
            cand = line[i + 1:]
            if re.match(r'^[a-zA-Z0-9_~,=|.\-*:/ ]+$', cand) and ('=' in cand or re.match(r'^[a-z0-9~_,-]+$', cand)):
                pat, opts = line[:i], cand
    rx = pattern_to_regex(pat)
    if rx is None:
        return None
    trig = {'url-filter': rx}
    types = []
    load = None
    if_dom, un_dom = [], []
    case = False
    if opts:
        for o in opts.split(','):
            o = o.strip()
            neg = o.startswith('~')
            k = o[1:] if neg else o
            name, _, val = k.partition('=')
            if name in ('third-party', '3p'):
                load = ['first-party'] if neg else ['third-party']
            elif name in ('first-party', '1p'):
                load = ['third-party'] if neg else ['first-party']
            elif name == 'domain':
                for d in val.split('|'):
                    dn = d.startswith('~')
                    nd = norm_domain(d[1:] if dn else d)
                    if nd is None:
                        if not dn:
                            return None
                        continue
                    (un_dom if dn else if_dom).append('*' + nd)
            elif name == 'match-case':
                case = True
            elif name in TYPES:
                if neg:
                    return None
                types.append(TYPES[name])
            elif name in IGNORE_OPTS:
                if neg or name in ('websocket', 'object', 'object-subrequest', 'ping', 'other', 'xhr'):
                    if name == 'xhr':
                        if neg:
                            return None
                        types.append('raw')
                        continue
                    # type we cannot express: skip rule if it's the only constraint, else drop type
                    if name in ('websocket', 'object', 'object-subrequest', 'ping', 'other'):
                        return None
                continue
            else:
                return None
    if types:
        trig['resource-type'] = sorted(set(types))
    if load:
        trig['load-type'] = load
    if if_dom:
        trig['if-domain'] = sorted(set(if_dom))
    elif un_dom:
        trig['unless-domain'] = sorted(set(un_dom))
    if case:
        trig['url-filter-is-case-sensitive'] = True
    return exc, trig


SEL_BAD = re.compile(r'[{}\\]|/\*|\+js|:-abp|:has-text|:xpath|:matches|:contains|:style|:remove|:upward|:min-text')


def sel_ok(s):
    s = s.strip()
    if not s or not ascii_re.match(s.replace(' ', '')):
        return False
    if SEL_BAD.search(s):
        return False
    t = re.sub(r'"[^"]*"|\'[^\']*\'', '""', s)
    if ':' in t or t.count('[') != t.count(']') or t.count('"') % 2:
        return False
    if t[0] in '+>~,' or t[-1] in '+>~,':
        return False
    if t.count('(') or t.count(')'):
        return False
    return True


def main():
    block_dom, block_other = [], []
    exc_rules = []
    generic_sel = []
    dom_sel = collections.defaultdict(list)
    seen = set()
    for fn in INPUTS:
        for line in open(fn, encoding='utf-8', errors='ignore'):
            line = line.strip()
            if not line or line[0] in '![':
                continue
            if '#' in line and re.search(r'#[@?$%]?#', line):
                m = re.match(r'^([^#]*)##(.+)$', line)
                if not m:
                    continue
                doms, sel = m.group(1), m.group(2)
                if '#?#' in line or '#@#' in line or '#$#' in line:
                    continue
                if not sel_ok(sel):
                    continue
                if not doms:
                    generic_sel.append(sel)
                else:
                    pos = []
                    for d in doms.split(','):
                        if d.startswith('~'):
                            continue
                        nd = norm_domain(d)
                        if nd:
                            pos.append(nd)
                    if pos:
                        for d in pos:
                            dom_sel[d].append(sel)
                continue
            r = parse_net(line)
            if not r:
                continue
            exc, trig = r
            key = (exc, json.dumps(trig, sort_keys=True))
            if key in seen:
                continue
            seen.add(key)
            if exc:
                exc_rules.append({'trigger': trig, 'action': {'type': 'ignore-previous-rules'}})
            else:
                rule = {'trigger': trig, 'action': {'type': 'block'}}
                (block_dom if trig['url-filter'].startswith(STAR_PREFIX) else block_other).append(rule)

    # cosmetic
    cosm = []
    gs = list(dict.fromkeys(generic_sel))
    for i in range(0, len(gs), 500):
        cosm.append({'trigger': {'url-filter': '.*'},
                     'action': {'type': 'css-display-none', 'selector': ', '.join(gs[i:i + 500])}})
    dom_rules = []
    # group domains having identical selector sets to cut rule count
    grp = collections.defaultdict(list)
    for d, sels in dom_sel.items():
        grp[tuple(dict.fromkeys(sels))].append(d)
    for sels, ds in grp.items():
        for i in range(0, len(sels), 500):
            chunk = sels[i:i + 500]
            for j in range(0, len(ds), 100):
                dom_rules.append({'trigger': {'url-filter': '.*', 'if-domain': ['*' + d for d in sorted(ds[j:j + 100])]},
                                  'action': {'type': 'css-display-none', 'selector': ', '.join(chunk)}})

    # whitelist, always last
    wl = []
    for d in ('youtube.com', 'googlevideo.com', 'ytimg.com', 'google.com', 'youtube-nocookie.com'):
        wl.append({'trigger': {'url-filter': '.*', 'if-domain': ['*' + d], 'resource-type': ['media', 'raw']},
                   'action': {'type': 'ignore-previous-rules'}})
    for d in ('youtube.com', 'googlevideo.com', 'ytimg.com', 'ggpht.com'):
        wl.append({'trigger': {'url-filter': '^https?://([^/]*\\.)?' + d.replace('.', '\\.') + '[:/]'},
                   'action': {'type': 'ignore-previous-rules'}})

    stats = dict(block_dom=len(block_dom), block_other=len(block_other), exc=len(exc_rules),
                 generic_css=len(cosm), dom_css=len(dom_rules))
    room = BUDGET - len(wl) - len(cosm)
    exc_keep = exc_rules[:min(len(exc_rules), 4000)]
    room -= len(exc_keep)
    bd = block_dom[:max(0, min(room - len(bo_all := block_other) - len(dom_rules), 3000))]
    room -= len(bd)
    bo = block_other[:max(room, 0)]
    room -= len(bo)
    dr = dom_rules[:max(room, 0)]
    # ignore-previous-rules only applies to earlier rules: order block, css, exceptions, whitelist
    rules = bd + bo + cosm + dr + exc_keep + wl
    json.dump(rules, open(OUT, 'w'), separators=(',', ':'))
    stats.update(total=len(rules), kept_block=len(bd) + len(bo), kept_dom_css=len(dr))
    print(stats)


main()
