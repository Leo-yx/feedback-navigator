"""Offline release checks. These do not prove an agent follows the instructions."""
import json
import re
import unittest
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]

class Markup(HTMLParser):
    def __init__(self, data):
        super().__init__()
        self.tags = []
        self.feed(data)

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

class PackageTest(unittest.TestCase):
    def test_skill_identity_and_version(self):
        data = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
        self.assertTrue(data.startswith('---\n'))
        _, metadata, body = data.split('---', 2)
        self.assertRegex(metadata, r'(?m)^name: feedback-navigator$')
        self.assertRegex(metadata, r'(?m)^metadata:\n  version: "1\.0\.0"$')
        description = re.search(r'^description: (.+)$', metadata, re.M)[1]
        self.assertTrue(2 < len(description) <= 1024)
        self.assertIn('此 Skill 从不提交', body)

    def test_local_links(self):
        docs = [ROOT / 'SKILL.md', ROOT / 'README.md', *ROOT.glob('references/*.md')]
        for doc in docs:
            for target in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf-8')):
                if '://' not in target:
                    path = (doc.parent / target).resolve()
                    self.assertTrue(path.is_relative_to(ROOT))
                    self.assertTrue(path.is_file(), (doc.name, target))

    def test_registry_fields_and_unique_ids(self):
        registry = json.loads((ROOT/'references/registry.json').read_text(encoding='utf-8'))
        self.assertEqual(registry['schema_version'], 1)
        seen = set()
        fields = {'id','institution','scope','channel','kind','entry','source','evidence',
                  'checked_on','categories','login','recipient_anonymity','notes'}
        for row in registry['channels']:
            self.assertEqual(set(row), fields)
            self.assertNotIn(row['id'], seen)
            seen.add(row['id'])
            self.assertGreater(len(row['categories']), 0)
            date.fromisoformat(row['checked_on'])
            self.assertIn(row['evidence'], {'official-guide','public-entry'})
            self.assertIn(row['login'], {'required','not-applicable','unknown'})
            self.assertEqual(row['recipient_anonymity'], 'unknown')
        self.assertGreaterEqual(len(seen), 3)

    def test_seed_urls_and_public_phone(self):
        rows = json.loads((ROOT/'references/registry.json').read_text(encoding='utf-8'))['channels']
        hosts = {'xhaxqyg.ouc.edu.cn','wservice.ouc.edu.cn','www.tsinghua.edu.cn','www.qingdao.gov.cn'}
        for row in rows:
            self.assertIn(row['kind'], {'web','official-guide','phone'})
            if row['kind'] == 'phone':
                self.assertEqual(row['entry'], '12345')
            for link in [row['source']] + ([] if row['kind'] == 'phone' else [row['entry']]):
                url = urlsplit(link)
                self.assertEqual(url.scheme, 'https')
                self.assertIn(url.hostname, hosts)
                self.assertFalse(url.username or url.password or url.query or url.fragment)

    def test_mock_has_no_network_or_submit_markup(self):
        tags = Markup((ROOT/'examples/mock-feedback.html').read_text(encoding='utf-8')).tags
        self.assertTrue({'label','input','textarea'}.issubset({t for t,a in tags}))
        deny = {'script','form','button','iframe','link','img','object','embed','a'}
        for tag, attrs in tags:
            self.assertNotIn(tag, deny)
            self.assertFalse(set(attrs).intersection({'src','action','formaction','href'}))
            self.assertFalse(any(k.startswith('on') for k in attrs))
            self.assertNotIn(attrs.get('type'), {'submit','image','file','password'})
        policy = next(a['content'] for t,a in tags if a.get('http-equiv') == 'Content-Security-Policy')
        self.assertIn("default-src 'none'", policy)
        self.assertIn("form-action 'none'", policy)
