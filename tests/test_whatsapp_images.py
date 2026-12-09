"""A photo on WhatsApp is the message.

The bridge downloaded voice notes and nothing else, so a screenshot arrived as its caption -
or, with no caption, as nothing at all. "on my laptop. words look weird" reached triage as a
sentence about nothing, with the picture of the broken words dropped on the floor, and was
filed as no task (the owner, 2026-08-31).

Telegram already did this properly: the picture is attached to the message AND handed to triage
as something the model can see. This is WhatsApp catching up.
"""
import base64
import json
import unittest
from pathlib import Path
from tempfile import mkdtemp
from unittest import mock

from taskuary import messengers
from taskuary.store import MemoryStore

PNG = base64.b64decode(  # 1x1 png - small, real, and a type the vision path accepts
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==')


def _store():
    s = MemoryStore()
    cid = s.get_connector_by_type('whatsapp')['ConnectorId']
    s.save_connector({'ConnectorId': cid, 'Active': 1}, 'o')
    # WhatsApp has no catch-all - a paired account sees every chat its owner is in - so the
    # chat this test feeds is named, the way a real install names one (2026-09-17)
    s.save_source({'Channel': 'whatsapp', 'Address': '155@s.whatsapp.net', 'ConnectorId': cid, 'Active': 1}, 'o')
    return s, s.get_connector_by_type('whatsapp', with_secret=True)


def _photo(tmp, name='shot.png') -> str:
    p = Path(tmp) / name
    p.write_bytes(PNG)
    return str(p)


def _poll(s, c, msg, **kw):
    feed = {'seq': 9, 'messages': [{'seq': 9, 'jid': '155@s.whatsapp.net', 'ts': 1755700000, **msg}]}
    with mock.patch.object(messengers, '_wa', lambda c_, p, body=None: feed):
        return messengers.poll_whatsapp(s, c, s.list_sources(), llm=None, **kw)


class APhotoArrivesTests(unittest.TestCase):
    def test_a_photo_with_no_caption_is_no_longer_dropped(self):
        s, c = _store()
        n = _poll(s, c, {'id': 'p1', 'name': 'Sam', 'text': '', 'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        rows = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")
        self.assertEqual((n, len(rows)), (1, 1))
        self.assertEqual(rows[0]['BodyText'], '(no text - see the attachment)')

    def test_the_picture_is_attached_to_the_message(self):
        s, c = _store()
        _poll(s, c, {'id': 'p2', 'name': 'Sam', 'text': 'words look weird',
                     'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        mid = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]['MessageId']
        atts = s.list_attachments(mid)
        self.assertEqual(len(atts), 1)
        self.assertEqual(atts[0]['ContentType'], 'image/png')

    def test_the_agent_is_given_the_picture_by_its_id(self):
        """A photo sent alone read "(no text - see the attachment)" and read_message listed no attachment under it: a chat's photo is
        stored inline, and inline was hidden as an email's signature logo is - so the agent asked the owner to upload what was kept."""
        from taskuary import agenttools, mailsearch
        s, c = _store()
        _poll(s, c, {'id': 'p10', 'name': 'Erin Blake', 'text': '', 'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        m = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]
        atts = mailsearch.message(s, m['MessageId'])['attachments']
        self.assertEqual([a['name'] for a in atts], ['shot.png'])
        # ...and that id opens it: the file itself handed into the task's files, where a CLI agent looks at a picture
        with mock.patch('taskuary.outputs.take_in', lambda tid, paths: [f'kept/{Path(p).name}' for p in paths]):
            out = agenttools.call(s, m.get('TaskId'), 'read_attachment', {'id': atts[0]['id']}, {})
        self.assertIn('the file itself is among this task\'s files now: kept/', str(out))

    def test_an_emails_inline_logo_is_still_not_listed_as_a_file(self):
        from taskuary import mailfiles
        self.assertTrue(mailfiles.chrome({'Inline': 1}, {'Channel': 'email'}))
        self.assertFalse(mailfiles.chrome({'Inline': 1}, {'Channel': 'telegram'}))
        self.assertFalse(mailfiles.chrome({'Inline': 0}, {'Channel': 'email'}))

    def test_triage_is_handed_the_picture_to_look_at(self):
        """The whole point: the classifier SEES the screenshot, instead of ruling on a caption."""
        s, c = _store()
        seen = {}
        with mock.patch('taskuary.ingest.ingest_message', side_effect=lambda store, msg, **kw: (
                seen.update(msg), {'status': 'created', 'message_id': None})[1]) as ing:
            _poll(s, c, {'id': 'p3', 'name': 'Sam', 'text': 'words look weird',
                         'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        self.assertTrue(ing.called)
        self.assertEqual(len(seen['images']), 1)
        self.assertEqual(seen['images'][0][0], 'image/png')

    def test_a_caption_is_still_the_body(self):
        s, c = _store()
        _poll(s, c, {'id': 'p4', 'name': 'Sam', 'text': 'words look weird',
                     'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        self.assertEqual(s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]['BodyText'],
                         'words look weird')

    def test_a_picture_the_bridge_could_not_write_does_not_lose_the_message(self):
        s, c = _store()
        n = _poll(s, c, {'id': 'p5', 'name': 'Sam', 'text': 'look at this', 'image': 'C:/gone/nope.png'})
        rows = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")
        # ...and it says the picture was there and could not be read, rather than a sentence with a hole in it
        self.assertEqual((n, rows[0]['BodyText']),
                         (1, 'look at this\n\n[A picture in this message could not be read - open the chat in WhatsApp to see it.]'))
        self.assertEqual(s.list_attachments(rows[0]['MessageId']), [])

    def test_a_picture_alone_that_could_not_be_read_never_says_see_the_attachment(self):
        """No caption and the bridge's file gone: it landed as "(no text - see the attachment)" with no attachment - untrue."""
        s, c = _store()
        _poll(s, c, {'id': 'p8', 'name': 'Sam', 'text': '', 'image': 'C:/gone/nope.png'})
        row = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]
        self.assertNotIn('see the attachment', row['BodyText'])
        self.assertIn('picture in this message could not be read', row['BodyText'])

    def test_a_voice_note_the_bridge_could_not_write_still_arrives(self):
        s, c = _store()
        self.assertEqual(_poll(s, c, {'id': 'p9', 'name': 'Sam', 'text': '', 'audio': 'C:/gone/note.ogg'}), 1)
        self.assertIn('voice note in this message could not be read', s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]['BodyText'])

    def test_vision_switched_off_still_files_the_attachment(self):
        """Settings → vision off means the model does not look; it does not mean we throw the
        picture away."""
        s, c = _store()
        s.set_setting('vision_enabled', '0', 'o')
        _poll(s, c, {'id': 'p6', 'name': 'Sam', 'text': 'look', 'image': _photo(mkdtemp()), 'imageMime': 'image/png'})
        mid = s._rows("SELECT * FROM message WHERE Channel='whatsapp'")[0]['MessageId']
        self.assertEqual(len(s.list_attachments(mid)), 1)

    def test_a_message_with_neither_words_nor_media_is_still_nothing(self):
        s, c = _store()
        self.assertEqual(_poll(s, c, {'id': 'p7', 'name': 'Sam', 'text': ''}), 0)


if __name__ == '__main__':
    unittest.main()
