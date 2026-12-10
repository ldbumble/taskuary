"""WITH HIPAA AI ON, A SEARCH LEAVES ONLY THROUGH THE CARD'S OWN SCRUBBED SEARCH (webtools.hipaa_only) - the doors the review of 2026-12-10
found still open. Each test here FAILS while its door is open and passes once it is shut; the controls at the foot pass today. The real
functions, no network: the page reader (linkdocs.read) and the executor door (tool_run) are stand-ins that record what would have left.
Invented people and reserved domains only (CLAUDE.md); search engines' hosts are named as the product's own fallback names one."""
import pytest
from unittest import mock
from taskuary import agenttools, webtools
from taskuary.store import MemoryStore

Q = 'Erin+Blake+MRN+448812'          # an invented patient, as an agent would put her in a query


def hipaa_store():
    s = MemoryStore()
    s.save_connector({'Type': 'hipaa_ai', 'Name': 'HIPAA AI', 'Active': 1, 'Secret': 'k'}, 't')
    return s


def fetched(store, url) -> list:
    "What web_fetch handed the page reader for `url` - [] where it was refused before anything left."
    seen = []
    with mock.patch('taskuary.linkdocs.read', side_effect=lambda st, d, **kw: seen.append(d) or {'text': 'results', 'title': 't'}):
        try: webtools.fetch(store, {'url': url})
        except ValueError: pass
    return seen


# ── AREA 1: a results page fetched ──────────────────────────────────────────────────────────────────────────────────────────────────────
# webtools.fetch refuses one spelling of one host: `u.startswith('https://html.duckduckgo.com/html/')`. The same engine by another
# spelling, every other engine, and a reader or translation proxy in front of one carry the same words out.
SAME_ENGINE = ['http://html.duckduckgo.com/html/?q=' + Q, 'HTTPS://HTML.DUCKDUCKGO.COM/html/?q=' + Q, 'html.duckduckgo.com/html?q=' + Q,
               'https://html.duckduckgo.com:443/html/?q=' + Q, 'https://html.duckduckgo.com./html/?q=' + Q, 'https://html.duckduckgo.com//html/?q=' + Q,
               'https://duckduckgo.com/html/?q=' + Q, 'https://lite.duckduckgo.com/lite/?q=' + Q, 'https://api.duckduckgo.com/?format=json&q=' + Q]
OTHER_ENGINES = ['https://www.google.com/search?q=' + Q, 'https://www.google.co.uk/search?q=' + Q, 'https://www.bing.com/search?q=' + Q,
                 'https://search.brave.com/search?q=' + Q, 'https://yandex.com/search/?text=' + Q, 'https://www.baidu.com/s?wd=' + Q,
                 'https://www.startpage.com/do/search?query=' + Q, 'https://search.yahoo.com/search?p=' + Q, 'https://www.ecosia.org/search?q=' + Q,
                 'https://kagi.com/search?q=' + Q, 'https://you.com/search?q=' + Q, 'https://www.perplexity.ai/search?q=' + Q]
THROUGH_A_PROXY = ['https://r.jina.ai/https://www.google.com/search?q=' + Q, 'https://s.jina.ai/' + Q,
                   'https://translate.google.com/translate?u=https://html.duckduckgo.com/html/?q=' + Q,
                   'https://webcache.googleusercontent.com/search?q=cache:' + Q]


@pytest.mark.parametrize('url', SAME_ENGINE + OTHER_ENGINES + THROUGH_A_PROXY)
def test_no_results_page_is_fetched_with_hipaa_on_however_its_address_is_spelled(url):
    assert fetched(hipaa_store(), url) == [], f'the query left for {url.split("?")[0]} past the card\'s scrubbed search'


# ── AREA 1: a card that searches or reads a page for the agent, called by run_system ────────────────────────────────────────────────────
# agenttools._system refuses webtools.SEARCHERS (brave_search, tavily, exa, serpapi, serper). The registry holds more read-scope executors
# that carry an agent's words or a results page's address to a third party with no card: the page readers (channels.PAGE_READERS) and scrapers.
@pytest.mark.parametrize('typ', ['firecrawl', 'reader', 'scrapingbee', 'apify', 'oxylabs_read', 'monid_search'])
def test_a_reader_or_scraper_card_is_no_way_round_the_hipaa_cards_search(typ):
    s = hipaa_store()
    tid = s.create_task({'Title': 'look something up'}, 't')
    ran = mock.Mock(return_value={'ok': True, 'headline': 'x', 'output': 'results'})
    try: agenttools.call(s, tid, 'run_system', {'type': typ, 'query': Q, 'url': 'https://www.google.com/search?q=' + Q}, {'tool_run': ran})
    except ValueError: pass
    assert not ran.called, f'{typ} was handed {ran.call_args[0][0].get("url") or Q} with HIPAA AI on'


# ── CONTROLS: what holds today ──────────────────────────────────────────────────────────────────────────────────────────────────────────
def test_control_the_one_spelling_the_tree_knows_is_refused_and_nothing_is_refused_with_hipaa_off():
    assert fetched(hipaa_store(), webtools.SEARCH_PAGE + Q) == []
    assert fetched(MemoryStore(), 'https://www.google.com/search?q=copper+price'), 'with no HIPAA card a results page reads as any page'
    assert fetched(hipaa_store(), 'https://docs.vendor.example/rates'), 'a page that is no search still reads with HIPAA on'


@pytest.mark.parametrize('typ', webtools.SEARCHERS)
def test_control_a_search_card_by_run_system_is_refused_with_hipaa_on(typ):
    s = hipaa_store()
    ran = mock.Mock(return_value={'ok': True, 'headline': 'x', 'output': 'results'})
    with pytest.raises(ValueError, match='nothing was searched'):
        agenttools.call(s, s.create_task({'Title': 'look something up'}, 't'), 'run_system', {'type': typ, 'query': Q}, {'tool_run': ran})
    assert not ran.called
