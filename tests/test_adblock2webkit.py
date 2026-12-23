# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Minison434
"""Tests of adblock2webkit.py and validate.py as they behave. No network."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, 'adblock2webkit.py')
VALIDATE = os.path.join(ROOT, 'validate.py')
LIST = os.path.join(HERE, 'list-example.txt')

# hard-coded allow rules that the script appends to every output
ALLOW_RULES = 9


def convert(budget, *inputs):
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, 'rules.json')
        subprocess.run([sys.executable, SCRIPT, out, str(budget)] + list(inputs),
                       check=True, capture_output=True)
        with open(out) as f:
            rules = json.load(f)
        check = subprocess.run([sys.executable, VALIDATE, out],
                               check=True, capture_output=True, text=True)
    return rules, check.stdout


class ConvertTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rules, cls.check = convert(20000, LIST)
        cls.list_rules = cls.rules[:-ALLOW_RULES]

    def triggers(self, action, needle):
        return [r['trigger'] for r in self.list_rules
                if r['action']['type'] == action
                and needle in r['trigger']['url-filter'].replace('\\', '')]

    def one(self, needle, action='block'):
        found = self.triggers(action, needle)
        self.assertEqual(len(found), 1, needle)
        return found[0]

    def test_validator_accepts(self):
        self.assertEqual(self.check.strip(), '%d rules, bad 0' % len(self.rules))

    def test_domain_block(self):
        rx = self.one('ads.example.com')['url-filter']
        self.assertTrue(re.search(rx, 'https://ads.example.com/x.js'))
        self.assertTrue(re.search(rx, 'http://cdn.ads.example.com:8080/x'))
        self.assertFalse(re.search(rx, 'https://ads.example.community/'))
        self.assertFalse(re.search(rx, 'https://example.org/ads.example.com/'))

    def test_exceptions(self):
        t = self.one('allowed.js', 'ignore-previous-rules')
        self.assertEqual(t['resource-type'], ['script'])
        self.one('logo.png', 'ignore-previous-rules')
        self.assertEqual(self.triggers('block', 'allowed.js'), [])

    def test_third_and_first_party(self):
        self.assertEqual(self.one('tracker.example.net')['load-type'], ['third-party'])
        self.assertEqual(self.one('own.example.net')['load-type'], ['first-party'])

    def test_resource_types(self):
        self.assertEqual(self.one('banner-example')['resource-type'], ['image'])
        self.assertEqual(self.one('xhr.example.com')['resource-type'], ['raw'])
        self.assertEqual(self.one('style.example.com')['resource-type'],
                         ['font', 'media', 'style-sheet'])
        self.assertEqual(self.one('frame.example.com')['resource-type'], ['document'])

    def test_domain_option(self):
        t = self.one('js.example.org')
        self.assertEqual(t['if-domain'], ['*example.com'])
        # the negated domain is lost when a positive one is present
        self.assertNotIn('unless-domain', t)

    def test_anchors_and_case(self):
        self.assertTrue(self.one('start.example.org')['url-filter'].startswith('^https://'))
        self.assertTrue(self.one('gif-example')['url-filter'].endswith('$'))
        self.assertTrue(self.one('AdX')['url-filter-is-case-sensitive'])

    def test_unsupported_rules_are_dropped(self):
        filters = [r['trigger']['url-filter'].replace('\\', '')
                   for r in self.list_rules]
        text = ' '.join(filters)
        self.assertIn('ads.example.com', text)
        for name in ('csp', 'redirect', 'allow', 'unknown', 'ws', 'notimg',
                     'notxhr', 'wild'):
            self.assertNotIn(name + '.example.com', text)
        self.assertNotIn('[0-9]', text)

    def test_element_hiding(self):
        css = [r for r in self.list_rules if r['action']['type'] == 'css-display-none']
        generic = [r for r in css if 'if-domain' not in r['trigger']]
        specific = [r for r in css if 'if-domain' in r['trigger']]
        self.assertEqual(generic[0]['action']['selector'],
                         '.example-ad, div[data-example="ad"]')
        self.assertEqual(len(specific), 1)
        self.assertEqual(specific[0]['trigger']['if-domain'],
                         ['*example.com', '*example.org'])
        self.assertEqual(specific[0]['action']['selector'], '.example-sidebar')
        text = json.dumps(css)
        for bad in ('negated-only', ':has', '+js'):
            self.assertNotIn(bad, text)

    def test_order_and_duplicates(self):
        kinds = [r['action']['type'] for r in self.rules]
        first_exception = kinds.index('ignore-previous-rules')
        self.assertEqual(set(kinds[first_exception:]), {'ignore-previous-rules'})
        keys = [json.dumps(r, sort_keys=True) for r in self.rules]
        self.assertEqual(len(keys), len(set(keys)))


class BudgetTest(unittest.TestCase):
    def write(self, lines):
        tmp = tempfile.NamedTemporaryFile('w', suffix='.list', delete=False)
        self.addCleanup(os.unlink, tmp.name)
        with tmp:
            tmp.write('\n'.join(lines) + '\n')
        return tmp.name

    @staticmethod
    def domain_blocks(rules):
        return [r for r in rules[:-ALLOW_RULES]
                if r['action']['type'] == 'block'
                and r['trigger']['url-filter'].startswith('^https?://')]

    def test_budget_limits_total_and_keeps_first_rules(self):
        path = self.write('||d%d.example.com^' % i for i in range(50))
        rules, _ = convert(ALLOW_RULES + 10, path)
        self.assertEqual(len(rules), ALLOW_RULES + 10)
        kept = self.domain_blocks(rules)
        self.assertEqual(len(kept), 10)
        self.assertIn('d0\\.', kept[0]['trigger']['url-filter'])

    def test_domain_blocks_are_capped_at_3000(self):
        path = self.write('||d%d.example.com^' % i for i in range(3100))
        rules, _ = convert(1000000, path)
        self.assertEqual(len(self.domain_blocks(rules)), 3000)

    def test_domain_blocks_are_cut_first(self):
        path = self.write(['||d%d.example.com^' % i for i in range(20)]
                          + ['s%d.example.org##.x%d' % (i, i) for i in range(20)])
        rules, _ = convert(ALLOW_RULES + 20, path)
        self.assertEqual(self.domain_blocks(rules), [])

    def test_exceptions_are_not_limited_by_small_budget(self):
        path = self.write('@@||e%d.example.com^' % i for i in range(30))
        rules, _ = convert(5, path)
        self.assertEqual(len(rules), 30 + ALLOW_RULES)


if __name__ == '__main__':
    unittest.main()
