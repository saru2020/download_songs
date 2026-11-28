"""Offline tests for download.py: YouTube Music and yt-dlp are replaced by fakes, so nothing is downloaded."""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from typing import ClassVar
from unittest import mock

from yt_dlp.utils import DownloadError
from ytmusicapi.exceptions import YTMusicError

import download

URL = 'https://music.youtube.com/playlist?list='
TWO_FOLDERS = f'## A\n- {URL}PA\n## B\n- {URL}PB\n'


def track(video_id, title=None, album=None, artists=('Singer',), duration=60, available=True):
    """A playlist entry shaped like the ones ytmusicapi's get_playlist returns."""
    return {
        'videoId': video_id,
        'title': title or f'Song {video_id}',
        'artists': [{'name': name} for name in artists],
        'album': {'name': album} if album else None,
        'duration_seconds': duration,
        'isAvailable': available,
    }


# song s2 is in both folders of TWO_FOLDERS
SHARED_SONG = {'PA': [track('s1'), track('s2')], 'PB': [track('s2'), track('s3')]}


class FakeYTMusic:
    """Serves playlists from a dict. An exception value is raised; an unknown ID raises KeyError, as ytmusicapi does."""

    def __init__(self, playlists):
        self.playlists = playlists

    def get_playlist(self, playlist_id, limit=100):
        result = self.playlists[playlist_id]
        if isinstance(result, Exception):
            raise result
        return {'title': f'Playlist {playlist_id}', 'tracks': result}


def fake_downloader(failures=None, size=1000):
    """A YoutubeDL class that writes `size` bytes instead of downloading.

    `failures` maps a video ID to how many of its attempts raise DownloadError."""
    failures = dict(failures or {})

    class FakeYoutubeDL:
        instances: ClassVar[list] = []

        def __init__(self, params):
            self.params = params
            self.calls = []
            FakeYoutubeDL.instances.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def extract_info(self, url, extra_info=None):
            self.calls.append((url, extra_info))
            video_id = url.rsplit('=', 1)[1]
            if failures.get(video_id):
                failures[video_id] -= 1
                raise DownloadError('ERROR: unable to download video data: HTTP Error 403: Forbidden')
            path = Path(self.params['paths']['home']) / f"{extra_info['file_stem']}.mp3"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'\0' * size)
            return {'requested_downloads': [{'filepath': str(path)}]}

    return FakeYoutubeDL


class ReadFoldersTest(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            doc = Path(tmp) / 'playlists.md'
            doc.write_text(text, encoding='utf-8')
            return download.read_folders(doc)

    def test_headings_become_folders_with_the_playlists_linked_under_them(self):
        folders = self.parse(
            '# Tamil hits playlists\n'
            f'An intro that links {URL}INTRO\n'
            '## ARR hits\n'
            f'- [Presenting A.R.Rahman]({URL}RDCLAK5uy_a1) - 70 songs\n'
            '### only a label\n'
            f'- [More]({URL}PL-a2&si=x) - 10 songs\n'
            '## No links\n'
            'nothing to download here\n'
            "## 90's tamil hits\n"
            f'- [90s]({URL}RD_90)\n'
            '# More Tamil playlists (not downloaded)\n'
            f'- [Skipped]({URL}SKIPPED)\n'
            '### Moods\n'
            f'- [Skipped too]({URL}SKIPPED2)\n')
        self.assertEqual(folders, {'ARR hits': ['RDCLAK5uy_a1', 'PL-a2'], "90's tamil hits": ['RD_90']})

    def test_a_later_level_two_heading_is_read_again(self):
        folders = self.parse(f'## A\n- {URL}P1\n# Not downloaded\n- {URL}P2\n## B\n- {URL}P3\n')
        self.assertEqual(folders, {'A': ['P1'], 'B': ['P3']})

    def test_a_repeated_heading_collects_the_links_of_both(self):
        folders = self.parse(f'## A\n- {URL}P1\n## B\n- {URL}P2\n## A\n- {URL}P3\n')
        self.assertEqual(folders, {'A': ['P1', 'P3'], 'B': ['P2']})


class ListTracksTest(unittest.TestCase):
    def list_tracks(self, folders, playlists):
        output = io.StringIO()
        with mock.patch.object(download, 'YTMusic', return_value=FakeYTMusic(playlists)), redirect_stdout(output):
            return download.list_tracks(folders), output.getvalue()

    def test_keeps_playable_tracks_with_their_youtube_music_metadata(self):
        tracks, _ = self.list_tracks({'A': ['P1', 'P2']}, {
            'P1': [
                track('v1', 'Senthoora', 'Bogan (Original Motion Picture Soundtrack)',
                      ('D. Imman', 'Lakshmi Menon'), 245),
                track('v2', available=False),
                {**track('v3'), 'videoId': None},
            ],
            'P2': [
                track('v1', 'Senthoora (another upload)'),
                track('v4', 'Kannazhaga', 'Moonu (Motion Picture Soundtrack)', artists=(), duration=None),
            ],
        })
        self.assertEqual(tracks, {'A': [
            {'id': 'v1', 'title': 'Senthoora', 'artist': 'D. Imman, Lakshmi Menon', 'album': 'Bogan', 'duration': 245},
            {'id': 'v4', 'title': 'Kannazhaga', 'artist': None, 'album': 'Moonu', 'duration': None},
        ]})

    def test_a_playlist_that_fails_to_load_is_skipped(self):
        tracks, output = self.list_tracks({'A': ['GONE', 'BROKEN', 'P1']}, {
            'BROKEN': YTMusicError('Server returned HTTP 500'),
            'P1': [track('v1')],
        })
        self.assertEqual([t['id'] for t in tracks['A']], ['v1'])
        self.assertIn('A: could not load playlist GONE, skipping it', output)
        self.assertIn('A: could not load playlist BROKEN, skipping it', output)


class InterleaveTest(unittest.TestCase):
    def test_takes_one_track_from_each_folder_in_turn(self):
        queue = download.interleave({'A': [1, 2, 3], 'B': [4], 'C': [5, 6]})
        self.assertEqual(queue, [('A', 1), ('B', 4), ('C', 5), ('A', 2), ('C', 6), ('A', 3)])

    def test_no_folders_give_an_empty_queue(self):
        self.assertEqual(download.interleave({}), [])


class FileStemTest(unittest.TestCase):
    def test_adds_the_album(self):
        self.assertEqual(download.file_stem({'title': 'Senthoora', 'album': 'Bogan'}), 'Senthoora - Bogan')

    def test_leaves_out_an_album_the_title_already_contains(self):
        self.assertEqual(download.file_stem({'title': 'Why This Kolaveri Di', 'album': 'why this kolaveri di'}),
                         'Why This Kolaveri Di')
        self.assertEqual(download.file_stem({'title': 'Vaathi Coming (From "Master")', 'album': 'Master'}),
                         'Vaathi Coming (From "Master")')

    def test_without_an_album_the_title_is_the_name(self):
        self.assertEqual(download.file_stem({'title': 'Kutti Story', 'album': None}), 'Kutti Story')

    def test_cuts_long_names_without_leaving_a_separator(self):
        self.assertEqual(download.file_stem({'title': 'x' * 68, 'album': 'Album'}), 'x' * 68)

    def test_a_cut_tamil_name_stays_under_255_bytes(self):
        stem = download.file_stem({'title': 'தமிழ்' * 30, 'album': None})
        self.assertEqual(len(stem), download.MAX_NAME_CHARS)
        self.assertLessEqual(len(f'{stem}.f251.webm.part'.encode()), 255)


class EstimateBytesTest(unittest.TestCase):
    def test_duration_times_bitrate_plus_room_for_cover_and_tags(self):
        self.assertEqual(download.estimate_bytes({'duration': 180}, 192), 180 * 192_000 // 8 + 256 * 1024)

    def test_an_unknown_duration_counts_as_ten_minutes(self):
        self.assertEqual(download.estimate_bytes({'duration': None}, 128), 600 * 128_000 // 8 + 256 * 1024)


class DiskUsageTest(unittest.TestCase):
    def test_counts_hard_linked_files_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'A').mkdir()
            (root / 'B').mkdir()
            (root / 'A' / 'song.mp3').write_bytes(b'\0' * 100)
            os.link(root / 'A' / 'song.mp3', root / 'B' / 'song.mp3')
            (root / 'B' / 'other.mp3').write_bytes(b'\0' * 50)
            self.assertEqual(download.disk_usage(root), 150)

    def test_a_missing_library_uses_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(download.disk_usage(Path(tmp) / 'library'), 0)


class SaveIndexTest(unittest.TestCase):
    def test_writes_readable_json_and_leaves_no_temporary_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / '.index.json'
            path.write_text('{"old": []}', encoding='utf-8')
            index = {'v1': ['ARR hits/Senthoora - Bogan.mp3', 'தமிழ்/பாடல்.mp3']}
            download.save_index(path, index)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), index)
            self.assertIn('பாடல்', path.read_text(encoding='utf-8'))
            self.assertEqual(os.listdir(tmp), ['.index.json'])


class MainTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.doc = Path(tmp.name) / 'playlists.md'
        self.out = Path(tmp.name) / 'library'

    def run_main(self, *args, playlists, downloader=None, ffmpeg='ffmpeg'):
        argv = ['download.py', '--doc', str(self.doc), '--out', str(self.out), *args]
        output = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(download, 'YTMusic', return_value=FakeYTMusic(playlists)))
            stack.enter_context(mock.patch.object(download, 'YoutubeDL', downloader or fake_downloader()))
            stack.enter_context(mock.patch.object(download.shutil, 'which', return_value=ffmpeg))
            stack.enter_context(mock.patch.object(sys, 'argv', argv))
            stack.enter_context(redirect_stdout(output))
            download.main()
        return output.getvalue()

    def files(self):
        return sorted(p.relative_to(self.out).as_posix() for p in self.out.rglob('*') if p.is_file())

    def test_a_dry_run_plans_downloads_and_links_without_creating_anything(self):
        self.doc.write_text(TWO_FOLDERS, encoding='utf-8')
        downloader = fake_downloader()
        output = self.run_main('--dry-run', playlists=SHARED_SONG, downloader=downloader, ffmpeg=None)
        self.assertIn('4 tracks queued', output)
        self.assertIn('Plan: 3 new tracks, 1 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(downloader.instances, [])
        self.assertFalse(self.out.exists())

    def test_a_song_in_two_folders_is_downloaded_once_and_hard_linked(self):
        self.doc.write_text(TWO_FOLDERS, encoding='utf-8')
        downloader = fake_downloader()
        output = self.run_main(playlists=SHARED_SONG, downloader=downloader)
        self.assertIn('Done: 3 new tracks, 1 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(self.files(),
                         ['.index.json', 'A/Song s1.mp3', 'A/Song s2.mp3', 'B/Song s2.mp3', 'B/Song s3.mp3'])
        self.assertEqual((self.out / 'A' / 'Song s2.mp3').stat().st_ino, (self.out / 'B' / 'Song s2.mp3').stat().st_ino)
        self.assertEqual(json.loads((self.out / '.index.json').read_text(encoding='utf-8')), {
            's1': ['A/Song s1.mp3'], 's2': ['B/Song s2.mp3', 'A/Song s2.mp3'], 's3': ['B/Song s3.mp3']})
        self.assertEqual(sum(len(session.calls) for session in downloader.instances), 3)

    def test_a_second_run_finds_everything_in_place(self):
        self.doc.write_text(TWO_FOLDERS, encoding='utf-8')
        self.run_main(playlists=SHARED_SONG)
        downloader = fake_downloader()
        output = self.run_main(playlists=SHARED_SONG, downloader=downloader)
        self.assertIn('Done: 0 new tracks, 0 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(downloader.instances, [])

    def test_a_deleted_copy_is_linked_back_from_the_other_folder(self):
        self.doc.write_text(TWO_FOLDERS, encoding='utf-8')
        self.run_main(playlists=SHARED_SONG)
        (self.out / 'A' / 'Song s2.mp3').unlink()
        output = self.run_main(playlists=SHARED_SONG)
        self.assertIn('Done: 0 new tracks, 1 hard-linked duplicates, 0 failed.', output)
        self.assertTrue((self.out / 'A' / 'Song s2.mp3').is_file())
        index = json.loads((self.out / '.index.json').read_text(encoding='utf-8'))
        self.assertEqual(index['s2'], ['B/Song s2.mp3', 'A/Song s2.mp3'])

    def test_a_folder_added_later_links_songs_already_downloaded(self):
        playlists = {'PA': [track('s1'), track('s2')], 'PB': [track('s2')]}
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        self.run_main(playlists=playlists)
        self.doc.write_text(TWO_FOLDERS, encoding='utf-8')
        downloader = fake_downloader()
        output = self.run_main(playlists=playlists, downloader=downloader)
        self.assertIn('[2/3] B / Song s2.mp3  (linked, no extra space)', output)
        self.assertIn('Done: 0 new tracks, 1 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(downloader.instances, [])
        index = json.loads((self.out / '.index.json').read_text(encoding='utf-8'))
        self.assertEqual(index['s2'], ['A/Song s2.mp3', 'B/Song s2.mp3'])

    def test_stops_before_a_download_that_would_pass_the_size_limit(self):
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        playlists = {'PA': [track('s1', duration=1), track('s2', duration=1), track('s3', duration=1)]}
        # each estimate is 278,144 bytes at 128 kbps and each fake download writes 300,000 bytes
        output = self.run_main('--bitrate', '128', '--max-gb', '0.0007', playlists=playlists,
                               downloader=fake_downloader(size=300_000))
        self.assertIn('Stopping: the next track would take the library past 0.0007 GB (1 queued tracks left).', output)
        self.assertIn('Done: 2 new tracks, 0 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(self.files(), ['.index.json', 'A/Song s1.mp3', 'A/Song s2.mp3'])

    def test_a_failed_download_is_retried_on_a_new_session(self):
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        downloader = fake_downloader(failures={'s1': 1})
        output = self.run_main(playlists={'PA': [track('s1')]}, downloader=downloader)
        self.assertIn('[1/1] retrying A / Song s1 on a new YouTube session', output)
        self.assertIn('Done: 1 new tracks, 0 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(len(downloader.instances), 2)

    def test_a_song_that_fails_twice_is_left_for_the_next_run(self):
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        playlists = {'PA': [track('s1'), track('s2')]}
        output = self.run_main(playlists=playlists, downloader=fake_downloader(failures={'s1': 2}))
        self.assertIn('[1/2] failed: A / Song s1', output)
        self.assertIn('Done: 1 new tracks, 0 hard-linked duplicates, 1 failed.', output)
        self.assertIn('Rerun to retry the failed tracks.', output)
        output = self.run_main(playlists=playlists)
        self.assertIn('Done: 1 new tracks, 0 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(self.files(), ['.index.json', 'A/Song s1.mp3', 'A/Song s2.mp3'])

    def test_stops_after_ten_failed_songs_in_a_row(self):
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        ids = [f's{i}' for i in range(12)]
        downloader = fake_downloader(failures=dict.fromkeys(ids, 2))
        output = self.run_main(playlists={'PA': [track(i) for i in ids]}, downloader=downloader)
        self.assertIn('Too many failures in a row, YouTube is probably rate-limiting. Rerun later to resume.', output)
        self.assertIn('Done: 0 new tracks, 0 hard-linked duplicates, 10 failed.', output)
        self.assertEqual(sum(len(session.calls) for session in downloader.instances), 20)

    def test_youtube_music_names_and_tags_reach_yt_dlp(self):
        self.doc.write_text(f'## Imman hits\n- {URL}PA\n', encoding='utf-8')
        playlists = {'PA': [
            track('v1', 'Senthoora', 'Bogan (Original Motion Picture Soundtrack)', ('D. Imman', 'Lakshmi Menon'))]}
        downloader = fake_downloader()
        self.run_main('--bitrate', '320', playlists=playlists, downloader=downloader)
        (session,) = downloader.instances
        self.assertEqual(session.calls, [('https://www.youtube.com/watch?v=v1', {
            'file_stem': 'Senthoora - Bogan', 'meta_title': 'Senthoora',
            'meta_artist': 'D. Imman, Lakshmi Menon', 'meta_album': 'Bogan'})])
        library = self.out.resolve()
        self.assertEqual(session.params['paths'], {'home': str(library / 'Imman hits'), 'temp': str(library / '.tmp')})
        audio = next(p for p in session.params['postprocessors'] if p['key'] == 'FFmpegExtractAudio')
        self.assertEqual(audio['preferredquality'], '320')
        self.assertTrue((self.out / 'Imman hits' / 'Senthoora - Bogan.mp3').is_file())

    def test_needs_ffmpeg_unless_it_is_a_dry_run(self):
        self.doc.write_text(f'## A\n- {URL}PA\n', encoding='utf-8')
        with self.assertRaises(SystemExit) as stop:
            self.run_main(playlists={'PA': [track('s1')]}, ffmpeg=None)
        self.assertEqual(str(stop.exception), 'ffmpeg not found, install it first (brew install ffmpeg)')
