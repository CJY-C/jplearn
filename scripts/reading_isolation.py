"""Compare held-out Japanese text across both sentence and paragraph boundaries."""
import re


def text(sentence):
    return ''.join(s['text'] for s in sentence['segments'])


def fragments(body):
    body = re.sub(r'\s+', '', body)
    return (body[i:i+20] for i in range(len(body)-19))


def check_isolation(original_sentences, original_readings, g, r, expected_count=89):
    # Include joins between text blocks even at paragraph boundaries.
    def passages(sentences, articles):
        for article in articles:
            yield ''.join(text(sentences[sid]) for sid in article['sentenceIDs'])

    protected = [a for a in original_readings if a.get('purpose') == 'assessment']
    assert len(protected) == expected_count
    sentences = {s['id']: s for s in r['sentences']}
    bodies = list(passages(sentences, r['readings']))
    heldout = set()
    for body in passages(original_sentences, protected):
        heldout.update(fragments(body))
    for body in [text(s) for s in g['sentences']] + bodies:
        assert heldout.isdisjoint(fragments(body)), 'Old assessment fragment reused'
    # Index the two small new assessments, then stream all older material.
    unseen = set()
    for article, body in zip(r['readings'], bodies):
        if article['purpose'] == 'assessment':
            assert unseen.isdisjoint(fragments(body)), 'Assessment pair overlaps'
            unseen.update(fragments(body))
    for sentence in [*original_sentences.values(), *g['sentences']]:
        assert unseen.isdisjoint(fragments(text(sentence))), 'Assessment leaked into a sentence'
    for body in passages(original_sentences, original_readings):
        assert unseen.isdisjoint(fragments(body)), 'Assessment leaked into a previous passage'
    for article, body in zip(r['readings'], bodies):
        if article['purpose'] == 'practice':
            assert unseen.isdisjoint(fragments(body)), 'Assessment leaked into practice'
    return len(protected)
