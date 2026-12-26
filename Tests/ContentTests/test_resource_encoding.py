import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_content import encode_resource


class CourseEncodingTests(unittest.TestCase):
    def test_record_boundaries_do_not_depend_on_the_text_or_nested_arrays(self):
        pack = dict(version='0.22.0', title='日语阅读', empty=[], items=[
            dict(id='a', text='一行\n二行', detail=[dict(text='",{}[]'), None]),
            dict(id='b', text='むかし、昔。', seen=False, order=2),
        ])
        raw = encode_resource(pack)
        self.assertEqual(json.loads(raw), pack)
        self.assertIn('日语阅读'.encode(), raw)
        self.assertEqual([json.loads(line.rstrip(b',')) for line in raw.split(b'\n')
                          if line.startswith(b'{"id":')], pack['items'])
        pack['items'][0]['text'] = '新版'
        changed = encode_resource(pack)
        self.assertEqual(sum(a != b for a, b in zip(raw.splitlines(), changed.splitlines())), 1)
        self.assertEqual(encode_resource(json.loads(changed)), changed)
