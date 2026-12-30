import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import check_n2_books as books
import check_n2_scene as scene
from audit_curriculum import audit


class ReadingVocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = json.loads((ROOT / books.VOICES.batch).read_bytes())
        cls.facts = json.loads(books.VOICES.facts.read_bytes())['entries']
        cls.previous = json.loads(books.previous(books.RESOURCE))

    def test_add_only_new_roots_and_preserve_in_flight_reviews(self):
        result = books.check_prior_changes()
        pack = json.loads(books.expected()[0])
        for key in ['items', 'exercises', 'sentences', 'lessons']:
            prior = self.previous[key]
            self.assertEqual(pack[key][:len(prior)], prior)
        for key in ['readings', 'learningRules', 'introModules', 'references']:
            self.assertEqual(pack[key], self.previous[key])
        self.assertEqual(result['previousAssessments'], 96)
        self.assertEqual(result['contexts'], result['newRoots'] * 2)
        self.assertEqual(result['newRoots'], len(pack['items']) - len(self.previous['items']))
        report = audit(pack, json.loads(books.previous('content/syllabus.json')),
                       json.loads(books.previous('content/reference/openjlpt-grammar.json')))
        self.assertFalse(report['errors'] or report['wordContextGaps'])
        n2 = report['stages'][-1]
        self.assertEqual(n2['actual'], dict(words=1134 + result['newRoots'], lessons=353 + result['lessons'],
                                           knowledgePoints=140, readings=140, assessments=32))
        self.assertEqual(n2['grammarPatterns'], dict(covered=123, required=123, missing=[]))
        self.assertEqual(n2['deficits'].get('words', 0), max(1366 - result['newRoots'], 0))
        with self.assertRaisesRegex(AssertionError, 'Book vocabulary'):
            scene.check_prior_changes(books.previous(books.RESOURCE))

    def test_all_voices_cards_have_two_distinct_contexts_and_scored_second_examples(self):
        self.assertEqual(len(self.batch['lessons']), 24)
        self.assertEqual(len(self.facts), 120)
        self.assertEqual(len({f['dictionaryEntry']['entryID'] for f in self.facts}), 120)
        for card, exercise in zip(self.batch['items'], self.batch['exercises']):
            self.assertEqual(card['exampleSentenceIDs'], ['s' + card['id'] + suffix for suffix in 'ab'])
            self.assertEqual(exercise['sentenceID'], card['exampleSentenceIDs'][1])
            self.assertNotIn('openjlpt', card['sourceIDs'])
            self.assertEqual(len(set(exercise['choices'])), 3)
        for field in ['answerIndex', 'sentenceID']:
            batch = copy.deepcopy(self.batch)
            q = batch['exercises'][0]
            q[field] = (q[field] + 1) % 3 if field == 'answerIndex' else 'svn2y001a'
            with self.subTest(field=field), self.assertRaises(AssertionError):
                books.verify_links(books.VOICES, batch, self.previous)

    def test_physical_and_abstract_actions_must_keep_their_sense(self):
        for key, form, field, wrong in [
            ('003a', '覚', 'reading', 'おぼ'), ('007a', '鳴', 'itemID', 'vn4956'),
            ('014a', '方', 'reading', 'かた'), ('021b', '熱', 'itemID', 'vn5207'),
            ('035b', '抱', 'reading', 'いだ'), ('092a', '抱', 'itemID', 'vn4854'),
            ('052a', '聞き入れ', 'reading', 'ききい'), ('075a', '思い浮かべ', 'reading', 'おもいう'),
            ('117a', '寝返りを打', 'reading', 'ねがえりをだ')
        ]:
            batch = copy.deepcopy(self.batch)
            s = next(s for s in batch['sentences'] if s['id'] == 'svn2y' + key)
            next(p for p in s['segments'] if p['text'] == form)[field] = wrong
            with self.subTest(key=key), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.VOICES, batch, self.previous)

    def test_dictionary_search_keys_are_not_reading_answers(self):
        for word, alias in [('堅苦しい', 'かたぐるしい'), ('懸念', 'けんねん')]:
            items = copy.deepcopy(self.batch['items'])
            next(i for i in items if i['text'] == word)['acceptedReadings'] = [alias]
            with self.subTest(word=word), self.assertRaisesRegex(AssertionError, 'Unverified reading'):
                books.verify_dictionary(items, self.facts, self.previous['items'],
                                        prefix='vn2y', count=120, allowed_misc=set())

    def test_trends_keep_verb_endings_separate_from_adverbs_and_related_forms(self):
        batch = json.loads((ROOT / books.TRENDS.batch).read_bytes())
        segments = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(segments), 200)
        invitation = segments['svn2z005b']
        self.assertEqual(''.join(s['text'] for s in invitation), '見出しだけでなく全文を読もう。')
        self.assertEqual([s['itemID'] for s in invitation if s['itemID']], ['vn3m004', 'vn2z005', 'v0025'])
        for suffix, form, other in [
            ('043b', '集', 'vn6146'), ('056a', '集', 'vn6147'),
            ('066b', '開', 'v0304'), ('078a', '高い', 'v0041'),
            ('094b', '話し合', 'vn4036'), ('100b', '話し合い', 'vn3g023')
        ]:
            segment = next(p for p in segments['svn2z' + suffix] if p['text'] == form)
            original = segment['itemID']
            segment['itemID'] = other
            with self.subTest(suffix=suffix), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.TRENDS, batch, self.previous)
            segment['itemID'] = original

    def test_trends_review_contrasts_preserve_both_sides(self):
        batch = json.loads((ROOT / books.TRENDS.batch).read_bytes())
        cards = {i['text']: i for i in batch['items']}
        self.assertEqual(len(cards), 100)
        for left, right in [('前述', '後述'), ('示唆', '実証'), ('半数', '半減'),
                            ('倍増', '急増'), ('各国', '両国'), ('前年', '例年')]:
            self.assertNotEqual(cards[left]['id'], cards[right]['id'])
            self.assertNotEqual(cards[left]['meaning'], cards[right]['meaning'])
        self.assertEqual(cards['両国']['reading'], 'りょうこく')
        self.assertNotIn('りょうごく', cards['両国'].get('acceptedReadings', []))

    def test_legend_scene_pairs_cannot_swap_homographs_or_verb_owners(self):
        batch = json.loads((ROOT / books.LEGENDS.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(examples), 200)
        for left, right, form in [
            ('007b', '009a', '渡'), ('012b', '037b', '流'), ('028a', '029a', '灯'),
            ('037a', '039a', '建'), ('045b', '076a', '描')
        ]:
            a, b = (next(p for p in examples['svn2lg' + suffix] if p['text'] == form)
                    for suffix in (left, right))
            self.assertNotEqual(a['itemID'], b['itemID'])
            a['itemID'], b['itemID'] = b['itemID'], a['itemID']
            with self.subTest(form=form), self.assertRaises(AssertionError):
                books.verify_links(books.LEGENDS, batch, self.previous)
            a['itemID'], b['itemID'] = b['itemID'], a['itemID']

    def test_legend_accepted_readings_are_restricted_to_the_selected_sense(self):
        batch = json.loads((ROOT / books.LEGENDS.batch).read_bytes())
        facts = json.loads(books.LEGENDS.facts.read_bytes())['entries']
        self.assertEqual(len(batch['lessons']), 20)
        for word, reading in [('旅人', 'たびと'), ('道連れ', 'みちずれ'), ('月夜', 'げつや')]:
            cards = copy.deepcopy(batch['items'])
            next(item for item in cards if item['text'] == word)['acceptedReadings'] = [reading]
            with self.subTest(word=word), self.assertRaisesRegex(AssertionError, 'Unverified reading'):
                books.verify_dictionary(cards, facts, self.previous['items'],
                                        prefix='vn2lg', count=100, allowed_misc=set())

    def test_action_pairs_teach_the_direction_or_result_in_a_single_unit(self):
        batch = json.loads((ROOT / books.COMPOUNDS.batch).read_bytes())
        items = {c['id']: c for c in batch['items']}
        groups = [[items[key]['text'] for key in lesson['itemIDs']] for lesson in batch['lessons']]
        self.assertEqual(groups[0], ['運び込む', '運び出す', '流れ込む', '流れ出す', '逃げ込む'])
        for group, ending in zip(groups[1:], ['込む', '出す', '出す', '上がる', '上げる', '合う',
                                              '合う', '回る', '取る', '掛ける', '切る'], strict=True):
            self.assertTrue(all(word.endswith(ending) for word in group), group)
        for card, exercise in zip(items.values(), batch['exercises'], strict=True):
            self.assertEqual(exercise['targetID'], card['id'])
            self.assertEqual(exercise['sentenceID'], card['exampleSentenceIDs'][1])
            self.assertEqual(exercise['choices'][exercise['answerIndex']], card['meaning'])
            self.assertEqual(len(set(exercise['choices'])), 3)

    def test_every_compound_example_marks_the_inflected_verb_not_just_its_first_half(self):
        batch = json.loads((ROOT / books.COMPOUNDS.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(examples), 120)
        for item in batch['items']:
            word = item['text']
            # These twelve groups contain only godan verbs and the two ichidan endings below.
            drop = 2 if word.endswith(('上げる', '掛ける')) else 1
            forms = {(word, item['reading']), (word[:-drop], item['reading'][:-drop])}
            for sid in item['exampleSentenceIDs']:
                links = [(s['text'], s['reading']) for s in examples[sid] if s['itemID'] == item['id']]
                self.assertEqual(len(links), 1)
                self.assertIn(links[0], forms, sid)

    def test_media_readings_match_full_katakana_targets_in_both_examples(self):
        from word_links import kana

        batch = json.loads((ROOT / books.MEDIA.batch).read_bytes())
        sentences = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(batch['items']), 100)
        for word in batch['items']:
            self.assertRegex(word['text'], r'^[ァ-ヺー]+$')
            self.assertEqual(word['reading'], kana(word['text']))
            for sid in word['exampleSentenceIDs']:
                katakana = [p for p in sentences[sid] if any('ァ' <= c <= 'ヺ' for c in p['text'])]
                for part in katakana:
                    self.assertEqual(part['reading'], kana(part['text']), sid)
                    self.assertTrue(part['itemID'], sid)
                targets = [p for p in katakana if p['itemID'] == word['id']]
                self.assertEqual([(p['text'], p['reading']) for p in targets],
                                 [(word['text'], word['reading'])], sid)
        bread = next(p for p in sentences['svn2mm075a'] if p['text'] == 'パン')
        self.assertEqual((bread['itemID'], bread['reading']), ('v0227', 'ぱん'))

    def test_media_examples_do_not_swap_readings_for_events_or_motion(self):
        batch = json.loads((ROOT / books.MEDIA.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for left, right, form in [('016a', '018a', '開'), ('067a', '096b', '降'),
                                  ('004b', '078a', '描'), ('054a', '093b', '話')]:
            a, b = (next(p for p in examples['svn2mm' + suffix] if p['text'] == form)
                    for suffix in (left, right))
            self.assertNotEqual(a['itemID'], b['itemID'])
            original = a['reading']
            a['reading'] = b['reading']
            with self.subTest(form=form), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.MEDIA, batch, self.previous)
            a['reading'] = original

    def test_kin_examples_preserve_dictionary_forms_and_their_inflected_readings(self):
        batch = json.loads((ROOT / books.KIN.batch).read_bytes())
        stems = {
            '育む': ('育ん', 'はぐくん'), '生まれ育つ': ('生まれ育', 'うまれそだ'),
            '年老いる': ('年老い', 'としおい'), '愛し合う': ('愛し合', 'あいしあ'),
            '寄り添う': ('寄り添', 'よりそ'), '迎え入れる': ('迎え入れ', 'むかえいれ'),
            '移り住む': ('移り住ん', 'うつりすん'),
        }
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        observed = set()
        self.assertEqual(len(batch['items']), 80)
        for word in batch['items']:
            full = word['text'], word['reading']
            for sid in word['exampleSentenceIDs']:
                links = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == word['id']]
                self.assertEqual(len(links), 1)
                if links[0] != full:
                    self.assertEqual(links[0], stems[word['text']], sid)
                    observed.add(word['text'])
        self.assertEqual(observed, set(stems))

    def test_kin_identical_written_verbs_cannot_trade_lookup_owners(self):
        batch = json.loads((ROOT / books.KIN.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for a, b, surface in [('001a', '035b', '行'), ('074a', '070b', '行'), ('004a', '072b', '残')]:
            first, second = (next(p for p in examples['svn2kl' + suffix] if p['text'] == surface)
                             for suffix in (a, b))
            owner = first['itemID']
            first['itemID'] = second['itemID']
            with self.subTest(example=a), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.KIN, batch, self.previous)
            first['itemID'] = owner

    def test_landscape_verb_changes_stay_with_the_same_card(self):
        batch = json.loads((ROOT / books.LANDSCAPES.batch).read_bytes())
        # Past forms with ん cannot be checked by prefix alone.
        forms = {
            '吹き込む': ('吹き込ん', 'ふきこん'),
            '吹き飛ぶ': ('吹き飛ん', 'ふきとん'),
        }
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        observed = set()
        self.assertEqual(len(batch['items']), 110)
        for item in batch['items']:
            full = item['text'], item['reading']
            for sid in item['exampleSentenceIDs']:
                targets = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(len(targets), 1)
                if targets[0] != full:
                    stem = forms.get(item['text'], (item['text'][:-1], item['reading'][:-1]))
                    self.assertEqual(targets[0], stem, sid)
                    observed.add(item['text'])
        self.assertEqual(len(observed), 17)
        self.assertTrue(set(forms).issubset(observed))

    def test_landscape_nouns_and_verbs_keep_different_readings_of_light(self):
        batch = json.loads((ROOT / books.LANDSCAPES.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        noun, verb = (next(p for p in examples['svn2wl' + suffix] if p['text'] == '光')
                      for suffix in ('106b', '026b'))
        self.assertEqual((noun['reading'], verb['reading']), ('ひかり', 'ひか'))
        verb.update(noun)
        with self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
            books.verify_links(books.LANDSCAPES, batch, self.previous)

    def test_mystery_uses_the_reported_action_and_preserves_its_dictionary_target(self):
        batch = json.loads((ROOT / books.MYSTERY.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(batch['items']), 80)
        for item in batch['items']:
            full = item['text'], item['reading']
            forms = {full}
            if item['text'] == '怪しむ':
                forms.update({('怪しん', 'あやしん'), ('怪し', 'あやし')})
            elif '动词' in item['partOfSpeech'] and '名词' not in item['partOfSpeech']:
                forms.add((item['text'][:-1], item['reading'][:-1]))
            for sid in item['exampleSentenceIDs']:
                targets = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(len(targets), 1)
                self.assertIn(targets[0], forms, sid)

    def test_mystery_rejects_noun_links_for_answering_and_feeling(self):
        batch = json.loads((ROOT / books.MYSTERY.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for suffix, surface, noun in [('043b', '答え', 'v0096'), ('048a', '感じ', 'vn3g056')]:
            part = next(p for p in examples['svn2mt' + suffix] if p['text'] == surface)
            owner = part['itemID']
            part['itemID'] = noun
            with self.subTest(surface=surface), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.MYSTERY, batch, self.previous)
            part['itemID'] = owner

    def test_descriptive_words_preserve_all_repeated_sounds_and_kana_only_targets(self):
        batch = json.loads((ROOT / books.TONE.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(batch['items']), 100)
        self.assertEqual(len(examples), 200)
        readings = {item['text']: item['reading'] for item in batch['items']}
        for word, reading in [('弱々しい', 'よわよわしい'), ('青々', 'あおあお'),
                              ('深々', 'ふかぶか'), ('刻々', 'こっこく')]:
            self.assertEqual(readings[word], reading)
        for item in batch['items']:
            for sid in item['exampleSentenceIDs']:
                parts = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(parts, [(item['text'], item['reading'])], sid)

    def test_kuru_cannot_use_its_past_stem_before_nai(self):
        batch = json.loads((ROOT / books.TONE.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        negative, past = (next(p for p in examples['svn2dv' + suffix] if p['text'] == '来')
                          for suffix in ('028a', '045b'))
        self.assertEqual(negative['itemID'], past['itemID'])
        self.assertEqual((negative['reading'], past['reading']), ('こ', 'き'))
        negative['reading'] = past['reading']
        with self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
            books.verify_links(books.TONE, batch, self.previous)

    def test_food_readings_keep_the_full_compound_or_correct_inflection(self):
        batch = json.loads((ROOT / books.HOME.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        stems = {
            '切り分ける': ('切り分け', 'きりわけ'), '混ぜ合わせる': ('混ぜ合わせ', 'まぜあわせ'),
            '掻き混ぜる': ('掻き混ぜ', 'かきまぜ'), '煮立つ': ('煮立', 'にた'),
            '煮込む': ('煮込ん', 'にこん'), '煮詰める': ('煮詰め', 'につめ'),
            '飲み干す': ('飲み干', 'のみほ'), '住まう': ('住ま', 'すま'),
        }
        observed = set()
        self.assertEqual(len(batch['items']), 100)
        for item in batch['items']:
            for sid in item['exampleSentenceIDs']:
                targets = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(len(targets), 1)
                if targets[0] != (item['text'], item['reading']):
                    self.assertEqual(targets[0], stems[item['text']], sid)
                    observed.add(item['text'])
        self.assertEqual(observed, set(stems))

    def test_home_verbs_cannot_exchange_transitive_and_intransitive_owners(self):
        batch = json.loads((ROOT / books.HOME.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for a, b, surface in [('081a', '081b', '開'), ('083a', '087a', '止'), ('071b', '091b', '集')]:
            first, second = (next(p for p in examples['svn2fh' + suffix] if p['text'] == surface)
                             for suffix in (a, b))
            owner = first['itemID']
            first['itemID'] = second['itemID']
            with self.subTest(example=a), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.HOME, batch, self.previous)
            first['itemID'] = owner

    def test_movement_cards_preserve_the_reading_of_each_inflected_stem(self):
        batch = json.loads((ROOT / books.MOVES.batch).read_bytes())
        self.assertEqual(len(batch['items']), 105)
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        self.assertEqual(len(examples), 210)
        past_stem = dict(zip('うるつくぐむぶす', 'っっっいいんんし'))
        for item in batch['items']:
            word, reading = item['text'], item['reading']
            suffix = '' if item['partOfSpeech'].startswith('一段') else past_stem[word[-1]]
            allowed = [(word, reading), (word[:-1] + suffix, reading[:-1] + suffix)]
            for sid in item['exampleSentenceIDs']:
                targets = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(len(targets), 1, sid)
                self.assertIn(targets[0], allowed, sid)

    def test_movement_context_rejects_isolated_reading_of_counter_and_open_window(self):
        batch = json.loads((ROOT / books.MOVES.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for suffix, surface, wrong in [('092a', '何', 'なに'), ('076b', '開い', 'ひらい')]:
            part = next(p for p in examples['svn2mg' + suffix] if p['text'] == surface)
            correct = part['reading']
            part['reading'] = wrong
            with self.subTest(suffix=suffix), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.MOVES, batch, self.previous)
            part['reading'] = correct

    def test_literature_cards_match_the_selected_sense_and_test_the_second_context(self):
        chapter = books.LITERATURE
        batch = json.loads((ROOT / chapter.batch).read_bytes())
        selected = {f['word']: f['selectedSenses'] for f in json.loads(chapter.facts.read_bytes())['entries']}
        for word, sense in [('手記', 2), ('連作', 3), ('訳注', 2), ('収録', 2), ('洋画', 2)]:
            self.assertEqual(selected[word], [sense])
        self.assertEqual(len(batch['items']), 105)
        self.assertEqual(len(batch['sentences']), 210)
        for item, exercise in zip(batch['items'], batch['exercises'], strict=True):
            expected = ['s' + item['id'] + suffix for suffix in 'ab']
            self.assertEqual(item['exampleSentenceIDs'], expected)
            self.assertEqual(exercise['sentenceID'], expected[1])

    def test_open_book_cannot_use_the_window_reading_or_its_card(self):
        batch = json.loads((ROOT / books.LITERATURE.batch).read_bytes())
        sentence = next(s for s in batch['sentences'] if s['id'] == 'svn2la023b')
        stem = next(p for p in sentence['segments'] if p['text'] == '開い')
        for field, wrong in [('reading', 'あい'), ('itemID', 'v0106')]:
            original = stem[field]
            stem[field] = wrong
            with self.subTest(field=field), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.LITERATURE, batch, self.previous)
            stem[field] = original

    def test_civic_terms_keep_commercial_and_workplace_senses(self):
        chapter = books.CIVIC
        batch = json.loads((ROOT / chapter.batch).read_bytes())
        entries = {f['word']: f for f in json.loads(chapter.facts.read_bytes())['entries']}
        self.assertEqual(len(entries), 105)
        for word in ('税率', 'シフト', 'シェア'):
            self.assertEqual(entries[word]['selectedSenses'], [2])
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for n in range(96, 106):
            item = batch['items'][n - 1]
            for sid in item['exampleSentenceIDs']:
                parts = [(p['text'], p['reading']) for p in examples[sid] if p['itemID'] == item['id']]
                self.assertEqual(parts, [(item['text'], item['reading'])], sid)

    def test_civic_city_cannot_be_a_market_and_staff_increase_needs_an_object(self):
        batch = json.loads((ROOT / books.CIVIC.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for suffix, surface, wrong in [('008a', '市', 'vn3n041'), ('059b', '増やし', 'vn6148')]:
            part = next(p for p in examples['svn2pl' + suffix] if p['text'] == surface)
            correct = part['itemID']
            part['itemID'] = wrong
            with self.subTest(suffix=suffix), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.CIVIC, batch, self.previous)
            part['itemID'] = correct

    def test_regret_noun_and_inflected_verb_do_not_share_one_review_target(self):
        batch = json.loads((ROOT / books.BONDS.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        noun, verb = (next(p for p in examples['svn2re' + suffix] if p['text'] == '悔い')
                      for suffix in ('091a', '092a'))
        self.assertEqual(noun['reading'], verb['reading'])
        self.assertNotEqual(noun['itemID'], verb['itemID'])
        verb['itemID'] = noun['itemID']
        with self.assertRaises(AssertionError):
            books.verify_links(books.BONDS, batch, self.previous)

    def test_emotions_use_figurative_senses_for_portrayal_and_hatred(self):
        batch = json.loads((ROOT / books.BONDS.batch).read_bytes())
        examples = {s['id']: s['segments'] for s in batch['sentences']}
        for suffix, surface, incorrect in [('048a', '描い', 'vn5035'), ('079a', '抱い', 'vn4854')]:
            part = next(p for p in examples['svn2re' + suffix] if p['text'] == surface)
            original = part['itemID']
            part['itemID'] = incorrect
            with self.subTest(surface=surface), self.assertRaisesRegex(AssertionError, 'Unexpected reading or sense'):
                books.verify_links(books.BONDS, batch, self.previous)
            part['itemID'] = original
