"""Run under tests/ alongside test_backups.py. Uses only the synthetic pytest home."""
from unittest.mock import patch
import pytest
from taskuary import backups
from tests.test_backups import _home


def test_upgrade_snapshot_does_not_suppress_attachment_backup(tmp_path):
    db, cx = _home(tmp_path)
    try:
        snapshot = backups.before_open(str(db), 'fixture', tmp_path)
        assert snapshot and snapshot.is_file()
        mirrored = tmp_path / 'backups' / 'attachments' / '12' / 'budget.xlsx'
        assert backups.due(tmp_path) or (mirrored.exists() and mirrored.read_bytes() == b'x' * 10)
    finally:
        cx.close()


def test_failed_attachment_copy_stays_due_for_retry(tmp_path):
    db, cx = _home(tmp_path)
    try:
        with patch.object(backups, 'mirror', side_effect=OSError('synthetic attachment copy failure')):
            try:
                backups.make(str(db), tmp_path)
            except OSError:
                pass
        assert backups.due(tmp_path)
    finally:
        cx.close()


def test_bad_attachment_does_not_starve_later_files(tmp_path):
    from datetime import datetime, timedelta
    from shutil import copy2
    db, cx = _home(tmp_path)
    try:
        folder = tmp_path / 'attachments' / '12'
        bad = folder / 'budget.xlsx'
        healthy = folder / 'second.txt'
        healthy.write_bytes(b'available')
        target = tmp_path / 'backups' / healthy.relative_to(tmp_path)
        def copy_one(src, dest, *args, **kwargs):
            if src == bad:
                raise PermissionError('synthetic unreadable file')
            return copy2(src, dest, *args, **kwargs)
        with patch.object(backups.shutil, 'copy2', side_effect=copy_one):
            for i in range(2):
                day = datetime(2026, 12, 1) + timedelta(days=i)
                try:
                    backups.make(str(db), tmp_path, now=day)
                except PermissionError:
                    pass
        assert target.is_file() and target.read_bytes() == b'available'
    finally:
        cx.close()


def test_rotation_keeps_last_complete_backup_after_db_only_upgrades(tmp_path):
    import os
    db, cx = _home(tmp_path)
    try:
        full = backups.make(str(db), tmp_path)
        os.utime(full, (1000000, 1000000))
        (tmp_path / 'attachments' / '12' / 'recent.txt').write_bytes(b'new')
        cx.execute('CREATE TABLE fixture_files (relative_path TEXT)')
        cx.execute("INSERT INTO fixture_files VALUES ('attachments/12/recent.txt')")
        cx.commit()
        for i in range(backups.KEEP):
            assert backups.before_open(str(db), f'fixture-{i}', tmp_path)
        import sqlite3
        from contextlib import closing
        snapshots = list((tmp_path / 'backups').glob('taskuary-*.db'))
        assert snapshots
        for snapshot in snapshots:
            if snapshot == full:
                return
            with closing(sqlite3.connect(snapshot)) as restored:
                name, = restored.execute('SELECT relative_path FROM fixture_files').fetchone()
            attachment = tmp_path / 'backups' / name
            if attachment.exists() and attachment.read_bytes() == b'new':
                return
        pytest.fail('No complete recovery point remains for the synthetic file records')
    finally:
        cx.close()


def test_failed_scan_retains_latest_database_then_clean_restore(tmp_path):
    import sqlite3
    import shutil
    from contextlib import closing
    db, cx = _home(tmp_path)
    target = tmp_path / 'backups'
    rescue = target / 'incomplete-database.db'
    def unreadable(root, onerror):
        onerror(PermissionError('synthetic scan failure'))
        return iter(())
    with closing(cx), patch.object(backups.os, 'walk', unreadable):
        for i in range(2):
            cx.execute('UPDATE task SET Title=?', (str(i),))
            cx.commit()
            with pytest.raises(PermissionError): backups.make(str(db), tmp_path)
            assert backups.due(tmp_path) and rescue.exists()
            with closing(sqlite3.connect(rescue)) as c:
                assert c.execute('SELECT Title FROM task').fetchone() == (str(i),)
    (tmp_path / 'attachments/12/budget.partial').write_bytes(b'a distinct attachment')
    full = backups.make(str(db), tmp_path)
    assert not backups.due(tmp_path) and not rescue.exists()
    dest = tmp_path / 'restore'
    shutil.copytree(target / 'attachments', dest / 'attachments')
    shutil.copy2(full, dest / 'taskuary.db')
    with closing(sqlite3.connect(dest / 'taskuary.db')) as c:
        assert c.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert c.execute('SELECT Title FROM task').fetchone() == ('1',)
    assert (dest / 'attachments/12/budget.xlsx').read_bytes() == b'x' * 10
    assert (dest / 'attachments/12/budget.partial').read_bytes() == b'a distinct attachment'
