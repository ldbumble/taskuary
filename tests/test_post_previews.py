"""Reading queued social copy must never create a second approvable card."""
import json
from unittest.mock import patch

from taskuary import cardqueue


def unit(*names):
    rows = [dict(ReviewId=i, Status='pending', DraftText=json.dumps(
        dict(action='run_tool', type=name, text=f'body {i}', title=f'title {i}', connector_id=87)))
        for i, name in names]
    return dict(rows=rows, rids=[r['ReviewId'] for r in rows])


def previews(units, queued):
    with patch.object(cardqueue, 'state', return_value=dict(units=units, queued=queued)):
        return cardqueue.post_previews(None, 7, 1)


def test_three_networks_show_copy_only_and_keep_queue_order():
    units = [unit((1, 'linkedin_post')), unit((2, 'reddit_post')), unit((3, 'x_post'))]
    result = previews(units, {2, 3})
    assert [d['name'] for d in result] == ['LinkedIn', 'Reddit', 'X']
    assert result[1] == dict(id=2, name='Reddit', title='title 2', text='body 2')
    assert not previews(units, set())
    units[1]['rows'][0]['Status'] = 'rejected'
    assert not previews(units, {2, 3})


def test_native_tabs_keep_their_approvals_and_preview_only_adjacent_posts():
    tabs = unit((1, 'linkedin_post'), (2, 'x_post'))
    assert not previews([tabs], set())
    assert [d['name'] for d in previews([tabs, unit((3, 'reddit_post'))], {3})] == ['LinkedIn / X', 'Reddit']
    assert not previews([tabs, unit((3, 'email')), unit((4, 'reddit_post'))], {3, 4})
