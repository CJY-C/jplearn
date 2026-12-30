"""Rebuild the original-reading vocabulary batches on the scene chapter.

One baseline and one final resource are kept in memory as more word batches
are added. Each manuscript still compiles against its own vocabulary boundary.
"""
from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path
import subprocess
import sys

from build_content import COLLECTIONS, ROOT, encode_resource, validate
from compile_words import compile_manuscript
from reading_isolation import check_isolation
from word_chapter import digest, encoded, verify_dictionary, verify_examples, verify_primary_books

BASE = '4ac52d003206126e1fd97d2fd1364dbd87234f7c'
RESOURCE = 'Sources/LearningCore/Resources/foundation.json'
MANIFEST = 'content/manuscripts.json'
LEGACY = 'content/staging/n2-context-and-mediation-review.json'


@dataclass(frozen=True)
class BookChapter:
    name: str
    number: int
    prefix: str
    count: int
    manuscript_sha: str
    facts_sha: str
    bindings: tuple
    variants: tuple = ()

    @property
    def source(self):
        return ROOT / 'content/authoring' / (self.name + '.tsv')

    @property
    def facts(self):
        return ROOT / 'content/staging' / (self.name + '-sources.json')

    @property
    def batch(self):
        return f'content/batches/{self.number:03}-{self.name}.json'


VOICES = BookChapter(
    'n2-voices-and-motives', 154, 'vn2y', 120,
    '1c6b212d4cd7f0e4af20c30cd20218142827b306b93a05293890f81a07e6df07',
    '522b8f905c553dc1329a0e3036375443d68a9c8e51d224d497f8600046b40e78',
    (
        ('003a', '覚', 'さ', 'vn6124'), ('004b', '足', 'あし', 'vn5101'),
        ('007a', '鳴', 'な', 'vn5229'), ('008b', '開', 'ひら', 'vn4o001'),
        ('014a', '方', 'ほう', 'vn3x003'), ('021b', '熱', 'ねつ', 'vn5962'),
        ('021b', '下', 'さ', 'vn6103'), ('028b', '隠', 'かく', 'vn6209'),
        ('029b', '流', 'なが', 'vn3z006'), ('035b', '抱', 'だ', 'vn4854'),
        ('040a', '聞き入', 'ききい', 'vn2y040'), ('052a', '聞き入れ', 'ききいれ', 'vn2y052'),
        ('074b', '思い浮', 'おもいう', 'vn2y074'), ('075a', '思い浮かべ', 'おもいうかべ', 'vn2y075'),
        ('092a', '抱', 'いだ', 'vn3u015'), ('098b', '二', 'に', 'vn5502'),
        ('117a', '寝返りを打', 'ねがえりをう', 'vn2y117'), ('117b', '寝返りを打', 'ねがえりをう', 'vn2y117'),
    ),
    (('微笑み', ['ほおえみ']), ('顔色', ['がんしょく'])),
)
TRENDS = BookChapter(
    'n2-evidence-and-trends', 155, 'vn2z', 100,
    '29e0c9ac4fcccd4f35c52e2f13bfcab2dbe6f5d737ecba7f907ed7a5e86d03f5',
    'e18c86b43a3e861134beac138556afdaaa065237d6c3416e1bceb91a274197ab',
    (
        ('005b', '読', 'よ', 'v0025'), ('021a', '市', 'し', 'vn5958'),
        ('035b', '十分', 'じゅうぶん', 'vn4o008'), ('043b', '集', 'あつ', 'vn6147'),
        ('055a', '参加者', 'さんかしゃ', 'vn3i001'), ('055a', '下回', 'したまわ', 'vn2z055'),
        ('056a', '集', 'あつ', 'vn6146'), ('059b', '含', 'ふく', 'vn2d048'),
        ('066b', '開', 'ひら', 'vn4o002'), ('067b', '引っ越', 'ひっこ', 'vn4028'),
        ('069a', '減', 'へ', 'vn6150'), ('071b', '少', 'すく', 'vn5215'),
        ('078a', '分', 'わ', 'vn3m006'), ('078a', '高い', 'たかい', 'vn4s006'),
        ('085b', '根強', 'ねづよ', 'vn2z085'), ('091a', '描', 'か', 'vn5035'),
        ('094b', '話し合', 'はなしあ', 'vn3g023'), ('100b', '話し合い', 'はなしあい', 'vn4036'),
    ),
    (('年々', ['としどし']), ('各国', ['かくこく']), ('既存', ['きぞん'])),
)
LEGENDS = BookChapter(
    'n2-tales-and-legends', 156, 'vn2lg', 100,
    'f9b4840d35867b8a1415cbf9ffebc268260eaaff3a2d67129dc6d72c6111b9e8',
    '89c61b02bf0be76cb28e12506d2deb30184d55bc2b67dc0d4913b6f372e123c0',
    (
        ('007b', '渡', 'わた', 'vn5044'), ('009a', '渡', 'わた', 'vn5234'),
        ('012b', '流', 'なが', 'vn3z006'), ('037b', '流', 'なが', 'vn3g055'),
        ('024b', '光', 'ひか', 'vn4129'), ('028a', '灯', 'とも', 'vn2lg028'),
        ('029a', '灯', 'とも', 'vn2lg029'), ('032a', '生', 'は', 'vn2n030'),
        ('034b', '市場', 'いちば', 'vn3u011'), ('037a', '建', 'た', 'vn6127'),
        ('039a', '建', 'た', 'vn6126'), ('044a', '祝', 'いわ', 'vn3l051'),
        ('045b', '描', 'えが', 'vn3p002'), ('047b', '行', 'おこな', 'vn4037'),
        ('076a', '描', 'か', 'vn5035'), ('086b', '下', 'さ', 'vn6104'),
    ),
    (
        ('旅人', ['りょじん']), ('草原', ['くさはら', 'くさわら']), ('谷間', ['たにあい']),
        ('両岸', ['りょうぎし']), ('灯る', ['とぼる']), ('灯す', ['とぼす']), ('石垣', ['いしがけ']),
        ('筆跡', ['ふであと']), ('金色', ['こんじき', 'きんしょく']), ('宝物', ['ほうもつ']),
    ),
)
COMPOUNDS = BookChapter(
    'n2-compound-actions', 157, 'vn2ca', 60,
    'aef4bcd844b7fd1555f4abf5a0f67b758fce9edeb87a84ad28acaa1cbce8cabc',
    'aaf56b49282564a3b53321cd73034c7d0ea87fc0cb183446bcfc98506ad47032',
    (
        ('001a', '運び込', 'はこびこ', 'vn2ca001'), ('002a', '運び出', 'はこびだ', 'vn2ca002'),
        ('003b', '流れ込', 'ながれこ', 'vn2ca003'), ('004a', '流れ出', 'ながれだ', 'vn2ca004'),
        ('009b', '答', 'こた', 'vn5051'), ('014b', '答え', 'こたえ', 'v0096'),
        ('015b', '重', 'かさ', 'vn3f089'), ('029a', '書き上', 'かきあ', 'vn2ca029'),
        ('032b', '思い出', 'おもいで', 'vn3a100'), ('035b', '立', 'た', 'vn4963'),
        ('045b', '妙', 'みょう', 'vn3j076'), ('055a', '市', 'し', 'vn5958'),
        ('059a', '踏み切', 'ふみき', 'vn2ca059'), ('060a', '引き受', 'ひきう', 'vn4805'),
    ),
)
MEDIA = BookChapter(
    'n2-modern-media', 158, 'vn2mm', 100,
    'c9ea890e351c32ab301e4774c1b049ac810d8a7564531924fdc93b6f3ec34a34',
    '121cb46b1b3f729a18a364736ea7698f3aef6df90bfa0c34b494e1551852f174',
    (
        ('004b', '描', 'か', 'vn5035'), ('009a', '下', 'さ', 'vn6104'),
        ('009b', '上', 'あ', 'vn6102'), ('016a', '開', 'ひら', 'vn4o002'),
        ('018a', '開', 'あ', 'v0106'), ('023a', '抜', 'ぬ', 'vn4868'),
        ('049b', '遅', 'おそ', 'v0290'), ('054a', '話', 'はなし', 'v0071'),
        ('067a', '降', 'お', 'v0307'), ('076a', '描', 'えが', 'vn3p002'),
        ('078a', '描', 'えが', 'vn3p002'), ('093b', '話', 'はな', 'v0028'),
        ('094b', '高', 'たか', 'vn4s006'), ('096b', '降', 'ふ', 'v0171'),
        ('097b', '外', 'はず', 'vn6135'),
    ),
)
KIN = BookChapter(
    'n2-kin-and-lifetimes', 159, 'vn2kl', 80,
    '2f4a5067f3f0a605c8af3eb5a496b962e47f93824cf4d6142cdbec8e130d1c4f',
    'd0c832a5ca747eec1219eb0e823209f43f7c10e16c6bc2d917decafd870e3404',
    (
        ('001a', '行', 'おこな', 'vn4037'), ('004a', '残', 'のこ', 'vn4127'),
        ('010a', '通', 'かよ', 'vn6110'), ('014b', '入', 'はい', 'v0302'),
        ('015b', '入れ', 'いれ', 'vn5022'), ('019a', '育ん', 'はぐくん', 'vn2kl019'),
        ('022b', '生まれ育', 'うまれそだ', 'vn2kl022'), ('023b', '一', 'いち', 'vn5501'),
        ('035b', '行', 'い', 'v0030'), ('051b', '訪ね', 'たずね', 'vn6173'),
        ('062a', '見え', 'みえ', 'vn6164'), ('070b', '行', 'おこな', 'vn4037'),
        ('072b', '残', 'のこ', 'vn4145'), ('074a', '行', 'い', 'v0030'),
        ('079b', '分け合', 'わけあ', 'vn2ca034'),
    ),
    (('我が家', ['わがいえ']), ('定住', ['じょうじゅう'])),
)
LANDSCAPES = BookChapter(
    'n2-wild-landscapes', 160, 'vn2wl', 110,
    '91fc097bfcd19d0410024fd326253a33e69f9864a833df0e63e9105dc9867341',
    'a31545de3d75e5a1b86427fb7cc26b047f1de090ad328ffec6a0f70681f22443',
    (
        ('001b', '覚め', 'さめ', 'vn6124'), ('006b', '続', 'つづ', 'vn5773'),
        ('011a', '上', 'あ', 'vn6101'), ('013b', '数え', 'かぞえ', 'vn5769'),
        ('014b', '見せ', 'みせ', 'v0091'), ('026b', '光', 'ひか', 'vn4129'),
        ('030a', '開', 'あ', 'v0106'), ('048a', '育', 'そだ', 'vn3h131'),
        ('060b', '渡', 'わた', 'vn5234'), ('063a', '映', 'うつ', 'vn4i151'),
        ('067b', '集', 'あつ', 'vn6146'), ('069a', '開', 'あ', 'v0304'),
        ('090a', '育', 'そだ', 'vn4114'), ('093a', '一', 'いち', 'vn5501'),
        ('094a', '集', 'あつ', 'vn6147'), ('106b', '光', 'ひかり', 'vn5796'),
        ('108b', '当てる', 'あてる', 'vn2b021'),
    ),
    (
        ('初夏', ['はつなつ']), ('風向き', ['かぜむき']), ('下山', ['げさん']),
        ('平地', ['ひらち']), ('砂丘', ['しゃきゅう']), ('川面', ['かわづら']),
        ('木の葉', ['きのは']), ('草木', ['そうもく']), ('野草', ['のぐさ']), ('草花', ['そうか']),
    ),
)
MYSTERY = BookChapter(
    'n2-mystery-and-testimony', 161, 'vn2mt', 80,
    '76e6c6d381580e6ef383d560b99929b80c77e88a6092faafad2d9612404c6163',
    'b0b908a3a310d0ab69af8e5d6a517368fff6aacf42840b4ccb166a313e582539',
    (
        ('009b', '進め', 'すすめ', 'vn6116'), ('011a', '怪しん', 'あやしん', 'vn2mt011'),
        ('011b', '怪し', 'あやし', 'vn2mt011'), ('011b', '話', 'はなし', 'v0071'),
        ('016a', '確かめ', 'たしかめ', 'vn6162'), ('021b', '続', 'つづ', 'vn5773'),
        ('022a', '受', 'う', 'vn4o007'), ('032a', '示', 'しめ', 'vn3a073'),
        ('033b', '閉じ', 'とじ', 'vn3a001'), ('038b', '話し', 'はなし', 'v0028'),
        ('039a', '受', 'う', 'vn3g011'), ('043b', '答え', 'こたえ', 'vn5051'),
        ('048a', '感じ', 'かんじ', 'vn3a125'), ('059a', '受', 'う', 'vn3g011'),
        ('062a', '集', 'あつ', 'vn6146'), ('066a', '進め', 'すすめ', 'vn6116'),
        ('077b', '立', 'た', 'vn4963'),
    ),
    (('見え隠れ', ['みえがくれ']),),
)
TONE = BookChapter(
    'n2-descriptive-voice', 162, 'vn2dv', 100,
    '49205d07ddfb90d2a3d4a99fc986f4121de58d06feca8c693002fc2f5b6f829b',
    '559fd53db64f2c08898c3e2f87d3767057b99c8377aa79ef98c80c540f71665b',
    (
        ('001a', '鳴', 'な', 'vn5229'), ('004a', '答え', 'こたえ', 'vn5051'),
        ('006b', '揺', 'ゆ', 'vn3b109'), ('008b', '下', 'さ', 'vn6104'),
        ('014b', '変え', 'かえ', 'vn6192'), ('025b', '残', 'のこ', 'vn4145'),
        ('028a', '来', 'こ', 'v0031'), ('034b', '始', 'はじ', 'v0104'),
        ('040b', '描', 'えが', 'vn3p002'), ('045b', '来', 'き', 'v0031'),
        ('050b', '答え', 'こたえ', 'v0096'), ('078a', '示', 'しめ', 'vn3a073'),
        ('091b', '光', 'ひか', 'vn4129'), ('100b', '流れ', 'ながれ', 'vn3ab009'),
    ),
    (
        ('ぎこちない', ['ぎごちない']), ('軽やか', ['かるやか']), ('奥深い', ['おくぶかい']),
        ('心地良い', ['ここちいい']), ('刻々', ['こくこく']),
    ),
)
HOME = BookChapter(
    'n2-food-and-home', 163, 'vn2fh', 100,
    '04614fbfb172bc2d60aab153dc2cc3e59ef18981ca8220a8305d2e560e661532',
    '6c9327a5663ac7874049f1d67d36a7a828504634f1a612e1cfff13b7fb7e0a82',
    (
        ('002a', '混ぜ', 'まぜ', 'vn3e018'), ('007b', '入れ', 'いれ', 'vn5022'),
        ('024a', '煮立', 'にた', 'vn2fh024'), ('025a', '煮込ん', 'にこん', 'vn2fh025'),
        ('029a', '細', 'ほそ', 'vn5218'), ('056b', '減', 'へ', 'vn6150'),
        ('071b', '集', 'あつ', 'vn6146'), ('077b', '温め', 'あたため', 'vn4811'),
        ('079a', '下', 'さ', 'vn6103'), ('081a', '開', 'あ', 'v0304'),
        ('081b', '開', 'あ', 'v0106'), ('083a', '止', 'と', 'v0319'),
        ('087a', '足', 'あし', 'vn5101'), ('087a', '止', 'と', 'v0320'),
        ('091b', '集', 'あつ', 'vn6147'), ('092a', '出', 'だ', 'vn5027'),
    ),
    (
        ('小豆', ['しょうず']), ('鰹節', ['かつぶし']), ('煮汁', ['にしる']),
        ('油揚げ', ['あぶらげ']), ('家並み', ['やなみ']), ('外壁', ['そとかべ']), ('和紙', ['わがみ']),
    ),
)
MOVES = BookChapter(
    'n2-movement-and-gesture', 164, 'vn2mg', 105,
    '2daf4604566cdc6997d4d6ac8b2c2320167d0d66a46dec9c9638d458f8d29f42',
    '603b3c146652d650d8b52c9826f6f4a1a978c79fd73ac88a7919d6b5f2305b5e',
    (
        ('011a', '足', 'あし', 'vn5101'), ('014b', '立て', 'たて', 'vn4962'),
        ('029b', '受け止め', 'うけとめ', 'vn2i108'), ('038a', '下げ', 'さげ', 'vn6104'),
        ('038b', '終え', 'おえ', 'vn5775'), ('048b', '足', 'あし', 'vn5101'),
        ('050b', '話', 'はなし', 'v0071'), ('059a', '向い', 'むい', 'vn6204'),
        ('062a', '吐き出し', 'はきだし', 'vn2mg062'), ('067b', '出し', 'だし', 'vn5027'),
        ('072b', '始まっ', 'はじまっ', 'v0104'), ('076b', '開い', 'あい', 'v0106'),
        ('084b', '上がっ', 'あがっ', 'vn6101'), ('092a', '何', 'なん', 'v0024'),
        ('101a', '行き交う', 'いきかう', 'vn2mg101'),
    ),
    (
        ('入り込む', ['いりこむ']), ('傾げる', ['かたげる']),
        ('束ねる', ['つかねる']), ('行き交う', ['ゆきかう']),
    ),
)
LITERATURE = BookChapter(
    'n2-literature-and-arts', 165, 'vn2la', 105,
    '967517e54a99464f2e1f08e6da9dbe1d8b26fd1621dd44dab5d2ec68b43a9367',
    'dbdd95650390bb1c9ca73de7dfee658430d0dd61a253f93549af03f6289c192d',
    (
        ('006b', '会', 'かい', 'vn4i177'), ('008a', '載っ', 'のっ', 'vn3k011'),
        ('008b', '広げ', 'ひろげ', 'vn3i013'), ('012b', '開く', 'ひらく', 'vn4o001'),
        ('013b', '見比べ', 'みくらべ', 'vn2mg054'), ('017b', '載せ', 'のせ', 'vn3g051'),
        ('023b', '開い', 'ひらい', 'vn4o001'), ('032b', '話', 'はなし', 'v0071'),
        ('045a', '混じ', 'まじ', 'vn2q024'), ('058a', '答え', 'こたえ', 'vn5051'),
        ('059a', '強め', 'つよめ', 'vn4j074'), ('063b', '引', 'ひ', 'vn5s002'),
        ('076a', '重ね', 'かさね', 'vn3f089'), ('080a', '決まっ', 'きまっ', 'vn6155'),
        ('090a', '着替え', 'きがえ', 'vn4906'), ('095b', '歌っ', 'うたっ', 'vn5041'),
    ),
    (('別名', ['べつみょう']), ('同名', ['どうみょう']), ('彩色', ['さいしょく'])),
)
CIVIC = BookChapter(
    'n2-public-and-working-life', 166, 'vn2pl', 105,
    '3693efa2b402ffd0ff40fb7f4a6d45a3186b81d8cbc25e6f1808760d062a5e07',
    'bf702c08773614a82e329e08e72938f78d563721d02cce855fc64cec795bc0e1',
    (
        ('003a', '集まっ', 'あつまっ', 'vn6146'), ('008a', '市', 'し', 'vn5958'),
        ('013a', '開い', 'ひらい', 'vn4o002'), ('016a', '高まっ', 'たかまっ', 'vn3f085'),
        ('019b', '続い', 'つづい', 'vn5773'), ('025b', '分か', 'わか', 'v0101'),
        ('032b', '表', 'ひょう', 'vn4o006'), ('036b', '広がっ', 'ひろがっ', 'vn3k002'),
        ('059a', '集', 'あつ', 'vn6147'), ('059b', '増やし', 'ふやし', 'vn6149'),
        ('060a', '分か', 'わか', 'vn3m006'), ('061b', '話', 'はなし', 'v0071'),
        ('074b', '遅れ', 'おくれ', 'vn4005'), ('087a', '下がっ', 'さがっ', 'vn6103'),
        ('098b', '開い', 'ひらい', 'vn4o002'), ('104a', '上がっ', 'あがっ', 'vn6101'),
    ),
    (('通達', ['つうだつ']), ('品目', ['しなめ'])),
)
BONDS = BookChapter(
    'n2-relationships-and-emotion', 167, 'vn2re', 105,
    '0b5cfd6d01bb79ecfc8f22f2e4e0644f909168d2f3b49b1c4588fabde270bb56',
    'fff7a6986e0e06c0191bc4aa293aeeb2fd03b7eec6b54d26e7adc465fd97febc',
    (
        ('007a', '深め', 'ふかめ', 'vn4j073'), ('048a', '描い', 'えがい', 'vn3p002'),
        ('057b', '上げ', 'あげ', 'vn6102'), ('065b', '当て', 'あて', 'vn3l026'),
        ('066a', '受け', 'うけ', 'vn3g011'), ('066b', '受け', 'うけ', 'vn3g011'),
        ('074b', '覚ま', 'さま', 'vn4905'), ('079a', '抱い', 'いだい', 'vn3u015'),
        ('079b', '生ん', 'うん', 'vn2c019'), ('084b', '伝わっ', 'つたわっ', 'vn6167'),
        ('091a', '悔い', 'くい', 'vn2re091'), ('092a', '悔い', 'くい', 'vn2re092'),
        ('102b', '願っ', 'ねがっ', 'vn3k058'), ('104a', '場', 'ば', 'vn3m017'),
        ('104a', '和ん', 'なごん', 'vn2re104'), ('105a', 'お風呂', 'おふろ', 'vn5146'),
    ),
    (('願望', ['がんもう']), ('嫌気', ['いやき'])),
)
CHAPTERS = (VOICES, TRENDS, LEGENDS, COMPOUNDS, MEDIA, KIN, LANDSCAPES, MYSTERY, TONE, HOME, MOVES, LITERATURE, CIVIC, BONDS)


@lru_cache(maxsize=None)
def previous(path):
    return subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)


def verify_links(chapter, batch, pack):
    n = chapter.count
    verify_examples(batch, pack, count=n, lesson_count=(n + 4) // 5)
    groups = [lesson['itemIDs'] for lesson in batch['lessons']]
    assert all(lesson['readingID'] is None for lesson in batch['lessons'])
    assert groups == [[i['id'] for i in batch['items'][start:start+5]] for start in range(0, n, 5)]
    examples = {s['id']: s['segments'] for s in batch['sentences']}
    for suffix, surface, reading, owner in chapter.bindings:
        sid = 's' + chapter.prefix + suffix
        seen = [(p['reading'], p['itemID']) for p in examples[sid] if p['text'] == surface]
        assert seen == [(reading, owner)], ('Unexpected reading or sense', sid, surface, seen)
    assert {i['text']: i['acceptedReadings'] for i in batch['items'] if i.get('acceptedReadings')} == dict(chapter.variants)
    check_isolation({s['id']: s for s in pack['sentences']}, pack['readings'], batch,
                    dict(sentences=[], readings=[]), expected_count=96)


@lru_cache(maxsize=1)
def reconstruct(fingerprints):
    assert fingerprints == tuple((c.manuscript_sha, c.facts_sha) for c in CHAPTERS)
    baseline = previous(RESOURCE)
    assert digest(baseline) == '3e0d3f8fabd99a00bcf62aa7e4f63809866f75b2caccfe4137cf130a26830020'
    pack = json.loads(baseline)
    manifest = json.loads(previous(MANIFEST))
    files = {}
    for chapter in CHAPTERS:
        batch = compile_manuscript(chapter.source, pack)
        facts = json.loads(chapter.facts.read_bytes())['entries']
        verify_dictionary(batch['items'], facts, pack['items'], prefix=chapter.prefix,
                          count=chapter.count, allowed_misc=set())
        for item, fact in zip(batch['items'], facts):
            assert item['level'] == 'N2' and item['text'] == fact['word'] and item['reading'] == fact['reading']
            assert set(item['sourceIDs']) == {'projectopen', 'jmdict'}
        verify_links(chapter, batch, pack)
        files[chapter.batch] = encoded(batch)
        for key in COLLECTIONS:
            pack[key] += batch.get(key, [])
        prior = manifest['entries'][-1]
        assert prior['kind'] == 'word'
        manifest['vocabularySnapshots'].append(dict(throughSource=prior['source'], wordSourcesThrough=prior['source']))
        manifest['entries'].append(dict(kind='word', source=chapter.source.name, batch=Path(chapter.batch).name))
    validate(pack)
    runtime = encode_resource(pack)
    legacy = json.loads(previous(LEGACY))
    legacy['runtimeResourceSHA256'] = digest(runtime)
    files.update({MANIFEST: encoded(manifest), LEGACY: encoded(legacy)})
    return runtime, files


def expected():
    return reconstruct(tuple((digest(c.source.read_bytes()), digest(c.facts.read_bytes())) for c in CHAPTERS))


def check_prior_changes(resource=None):
    runtime, files = expected()
    actual = (ROOT / RESOURCE).read_bytes() if resource is None else resource
    assert actual == runtime, 'Book vocabulary, Scene, Commerce, Roles, School chapter or prior course differs from reconstruction'
    for path, data in files.items():
        assert (ROOT / path).read_bytes() == data, ('Historical content changed', path)
    roots = sum(c.count for c in CHAPTERS)
    return dict(newRoots=roots, contexts=2 * roots, lessons=sum((c.count + 4) // 5 for c in CHAPTERS),
                previousAssessments=96, runtimeSHA256=digest(runtime))


if __name__ == '__main__':
    print(check_prior_changes())
    if len(sys.argv) == 2:
        for chapter in CHAPTERS:
            print(chapter.name, verify_primary_books(Path(sys.argv[1]), json.loads(chapter.facts.read_bytes()), chapter.count))
