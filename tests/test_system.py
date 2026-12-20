import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from backend import create_server
from corpus import build, split_poem
from generation import Corpus, generate_pantun, parse_lines


POEM = ['Daun selasih di tepi kali,', 'Bunga melati di atas batu;', 'Budi sahabat kekal di hati,', 'Susah dan senang bersama selalu.']
RECORDS = [{"id": "a", "lines": POEM, "theme": "Persahabatan", "themes": ["Persahabatan"],
            "sources": [{"file": "sample.xlsx", "sheet": "Pantun 4 Kerat", "row": 2}]}]
NEW = ['Burung tempua hinggap di dahan,', 'Bunga kemboja harum baunya;', 'Budi sahabat jadi ingatan,', 'Kekal bersama sepanjang usia.']


class FakeModel:
    model = 'test-double-not-gemma'
    backend = 'test'
    def __init__(self, outputs=None):
        self.prompts = []
        self.outputs = iter(outputs or [json.dumps({"lines": NEW})])
    def generate(self, prompt, kerat=4, starts=None):
        self.prompts.append(prompt)
        return next(self.outputs)
    def status(self):
        return {"ready": True, "message": "Test double"}


class DataTests(unittest.TestCase):
    def test_import_explicit_columns_and_duplicates(self):
        from openpyxl import Workbook
        with tempfile.TemporaryDirectory() as tmp:
            source, out = Path(tmp)/'source', Path(tmp)/'out'
            source.mkdir()
            for filename in ('one.xlsx', 'two.xlsx'):
                book = Workbook()
                sheet = book.active
                sheet.title = 'Pantun 4 Kerat'
                sheet.append(['Bil', 'Baris 1', 'Baris 2', 'Baris 3', 'Baris 4', 'Tema '])
                sheet.append([1, *POEM, 'Persahabatan'])
                sheet.append([2, 'Missing', None, 'bad', 'bad', 'x'])
                book.save(source/filename)
            book = Workbook()
            book.active.title = 'Pantun 2 Kerat'
            book.active.append(['Baris 1', 'Baris 2'])
            book.active.append(['Satu, dua,', 'Tiga, empat.'])
            book.save(source/'gurindam.xlsx')
            report = build(source, out)
            self.assertEqual(report['unique_pantun'], 1)
            self.assertEqual(report['duplicates_merged'], 1)
            records = json.loads((out/'pantun.json').read_text(encoding='utf-8'))
            self.assertEqual(len(records[0]['sources']), 2)
            self.assertEqual(sum(r['excluded_rows'] for r in report['files']), 2)

    def test_do_not_truncate_longer_verses(self):
        self.assertIsNone(split_poem('a\nb\nc\nd\ne\nf'))

    def test_retrieval_and_no_match(self):
        corpus = Corpus(RECORDS)
        self.assertEqual(corpus.search('persahabatan')[0]['id'], 'a')
        self.assertEqual(corpus.search('xyzunknown'), [])

    def test_feedback_reaches_generation_and_repair(self):
        outputs = [{"lines": ["Bunyi sama"] * 4}, {"lines": NEW}]
        model = FakeModel(map(json.dumps, outputs))
        note = "Gunakan bahasa yang lebih mudah."
        previous = "\n".join(POEM)
        result = generate_pantun(Corpus([]), model, "Sahabat", "tema", previous, 4, note)
        self.assertEqual(result["checks"]["line_count"], 4)
        self.assertEqual(len(model.prompts), 2)
        for prompt in model.prompts:
            self.assertIn(note, prompt)
            self.assertIn(POEM[0], prompt)

    def test_reference_opening_preserves_generated_meaning_and_credit(self):
        record = dict(RECORDS[0], lines=NEW[:2] + ["Sampel ketiga", "Sampel keempat"])
        first = ["Pokok tinggi di tepi paya", "Pokok tinggi di tengah paya", *NEW[2:]]
        model = FakeModel([json.dumps({"lines": first})])
        result = generate_pantun(Corpus([record]), model, "persahabatan", "tema")
        self.assertEqual(result["poem"].splitlines(), NEW)
        self.assertTrue(result["opening_from_reference"])
        self.assertEqual(result["references"][0]["id"], record["id"])

    def test_off_topic_rhyming_lines_are_retried(self):
        unrelated = ["Daun keladi di atas batu", "Bunga raya di tepi kali",
                     "Perahu kecil daripada kayu", "Air mengalir dekat titi"]
        model = FakeModel(map(json.dumps, [{"lines": unrelated}, {"lines": NEW}]))
        result = generate_pantun(Corpus([]), model, "sahabat", "tema")
        self.assertEqual(result["poem"].splitlines(), NEW)

    def test_output_validation_and_copy_retry(self):
        with self.assertRaises(ValueError):
            parse_lines('{"lines":["one", "two"]}')
        with self.assertRaises(ValueError):
            parse_lines('one\ntwo\nthree\nfour\nfive')
        result = generate_pantun(Corpus(RECORDS), FakeModel([json.dumps({'lines': POEM}), json.dumps({'lines': NEW})]), 'persahabatan', 'tema')
        self.assertEqual(result['poem'], '\n'.join(NEW))
        self.assertEqual(result['references'][0]['sources'][0]['row'], 2)


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server(port=0, model=FakeModel(), corpus=Corpus(RECORDS))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
    def post(self, data, origin=None):
        headers = {'Content-Type': 'application/json'}
        if origin:
            headers['Origin'] = origin
        req = Request(self.base+'/api/generate', json.dumps(data).encode(), headers)
        with urlopen(req) as response:
            return json.load(response)
    def test_generate_and_private_files(self):
        result = self.post({'request': 'persahabatan', 'mode': 'tema'})
        self.assertEqual(result['poem'], '\n'.join(NEW))
        for path in ('/.env', '/backend.py', '/data/pantun.json', '/../backend.py'):
            with self.assertRaises(HTTPError) as error:
                urlopen(self.base+path)
            self.assertEqual(error.exception.code, 404)
    def test_each_form_and_rhyme_repair(self):
        first = ["Daun hijau harum selasih", "Burung pipit terbang petang",
                 "Burung tempua hinggap di dahan", "Anak rusa di pohon jati"]
        last = ["Sahabat setia menabur kasih", "Sahabat jauh kembali datang",
                "Budi dijaga dalam ingatan", "Jasa tersemat di dalam hati"]
        for size in (2, 4, 6, 8):
            with self.subTest(kerat=size):
                lines = first[:size//2] + last[:size//2]
                model = FakeModel([json.dumps({"lines": lines})])
                result = generate_pantun(Corpus([]), model, "sahabat", "tema", kerat=size)
                self.assertEqual(result["poem"].splitlines(), lines)
                self.assertEqual(result["checks"]["line_count"], size)
                self.assertTrue(result["checks"]["rhyme_hint"])
                outputs = [{"lines": ["Rima tidak sepadan"] * size}, {"lines": lines}]
                model = FakeModel(map(json.dumps, outputs))
                repaired = generate_pantun(Corpus([]), model, "sahabat", "tema", kerat=size)
                self.assertEqual(repaired["poem"].splitlines(), lines)

    def test_bad_input_and_foreign_origin(self):
        for data in ({'request': ''}, {'request': 'a'*401}, {'request': 'x', 'mode': 'bad'}, [], {'request': 123}, {'request': 'x', 'kerat': 3}, {'request': 'x', 'kerat': True},
                     {'request': 'x', 'feedback': 'tanpa draf'}, {'request': 'x', 'previous': 'draf', 'feedback': 'a'*601}):
            with self.assertRaises(HTTPError) as error:
                self.post(data)
            self.assertEqual(error.exception.code, 400)
        with self.assertRaises(HTTPError) as error:
            self.post({'request': 'x'}, 'http://external.example')
        self.assertEqual(error.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
