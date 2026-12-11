"""shipped: the one road to templates/ - the owner documents' templates and what each judging model is told (templates/prompts/)."""
from taskuary import shipped


def test_every_prompt_file_reads_as_its_words_without_the_editors_last_newline():
    files = sorted((shipped.DIR / 'prompts').glob('*.md'))
    assert files
    for f in files:
        t = shipped.prompt(f.stem)
        assert t.strip() and t == f.read_text(encoding='utf-8')[:-1], f.name


def test_a_field_is_filled_and_any_other_token_is_left_as_written():
    """A field is filled where the prompt names it (the browser guard's {{thing}}), and a token the prompt teaches the model - the owner
    documents' own {{owner_first}} - is not a field of the call, so it stays word for word."""
    act = shipped.prompt('browsergate-guard', thing='browser', where='Page', where_lower='page')
    assert 'browser command' in act and '{{' not in act
    assert '{{owner_first}}' in shipped.prompt('histgen-style')
