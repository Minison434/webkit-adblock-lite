#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Minison434
"""Rough sanity check of a WebKit content blocker JSON file.
usage: validate.py rules.json
"""
import json, re, sys
rules = json.load(open(sys.argv[1]))
bad = 0
for r in rules:
    u = r['trigger']['url-filter']
    try:
        re.compile(u)
    except re.error as e:
        bad += 1; print('re', u, e)
    if '|' in u or '(?' in u or '\\d' in u or '\\w' in u or '\\s' in u or '{' in u or not u.isascii():
        bad += 1; print('unsupported', u)
    if 'if-domain' in r['trigger'] and 'unless-domain' in r['trigger']:
        bad += 1; print('both domain', r)
    if r['action']['type'] == 'css-display-none' and not r['action'].get('selector'):
        bad += 1; print('nosel')
print(len(rules), 'rules, bad', bad)
