"""Folder and library names with characters yt-dlp replaces, checked against yt-dlp's real path logic offline."""

import io
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest import mock

from yt_dlp import YoutubeDL

import download

URL = 'https://music.youtube.com/playlist?list='
# song s2 is in both folders
PLAYLISTS = {'PO': ['s2'], 'PM': ['s1', 's2']}


class FakeYTMusic:
    def get_playlist(self, playlist_id, limit=100):
        return {'title': f'Playlist {playlist_id}', 'tracks': [
            {'videoId': video_id, 'title': f'Song {video_id}', 'artists': [], 'album': None,
             'duration_seconds': 60, 'isAvailable': True} for video_id in PLAYLISTS[playlist_id]]}


class PathFaithfulYoutubeDL:
    """Writes a small file where yt-dlp, given download.py's path options, saves the MP3. Downloads nothing."""

    def __init__(self, params):
        self.ydl = YoutubeDL({'quiet': True, **{key: params[key] for key in ('paths', 'outtmpl', 'windowsfilenames')}})

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.ydl.close()

    def extract_info(self, url, extra_info=None):
        info = {'id': url.rsplit('=', 1)[1], 'title': 'raw video title', 'ext': 'mp3', **extra_info}
        path = Path(self.ydl.prepare_filename(info))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'\0' * 1000)
        return {'requested_downloads': [{'filepath': str(path)}]}


class FolderNamesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.doc = self.root / 'playlists.md'
        self.doc.write_text(f'## Other\n- {URL}PO\n## Moods: Tamil\n- {URL}PM\n', encoding='utf-8')

    def run_main(self, out):
        argv = ['download.py', '--doc', str(self.doc), '--out', str(out)]
        output = io.StringIO()
        with ExitStack() as stack:
            stack.enter_context(mock.patch.object(download, 'YTMusic', return_value=FakeYTMusic()))
            stack.enter_context(mock.patch.object(download, 'YoutubeDL', PathFaithfulYoutubeDL))
            stack.enter_context(mock.patch.object(download.shutil, 'which', return_value='ffmpeg'))
            stack.enter_context(mock.patch.object(sys, 'argv', argv))
            stack.enter_context(redirect_stdout(output))
            download.main()
        return output.getvalue()

    def files(self):
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob('*.mp3'))

    def test_headings_are_named_like_the_folders_yt_dlp_writes(self):
        self.doc.write_text(''.join(f'## {name}\n- {URL}P{n}\n' for n, name in enumerate(
            ['Moods: Tamil', 'Hits?', 'Hits by A.R.R.', 'Old <"best"> | new *', 'AC\\DC', "90's tamil hits"])),
            encoding='utf-8')
        self.assertEqual(list(download.read_folders(self.doc)), [
            'Moods# Tamil', 'Hits#', 'Hits by A.R.R#', 'Old ##best## # new #', 'AC#DC', "90's tamil hits"])

    def test_a_heading_with_a_colon_keeps_its_songs_in_one_folder(self):
        output = self.run_main(self.root / 'library')
        self.assertIn('Done: 2 new tracks, 1 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(self.files(), ['library/Moods# Tamil/Song s1.mp3', 'library/Moods# Tamil/Song s2.mp3',
                                        'library/Other/Song s2.mp3'])
        output = self.run_main(self.root / 'library')
        self.assertIn('Done: 0 new tracks, 0 hard-linked duplicates, 0 failed.', output)
        self.assertEqual(len(self.files()), 3)

    def test_a_library_path_with_a_colon_is_used_as_yt_dlp_writes_it(self):
        output = self.run_main(self.root / 'My: Music' / 'library')
        self.assertIn(f'Done: 2 new tracks, 1 hard-linked duplicates, 0 failed. Library: 0.00 of 10 GB in '
                      f'{self.root / "My# Music" / "library"}', output)
        self.assertEqual(self.files(), ['My# Music/library/Moods# Tamil/Song s1.mp3',
                                        'My# Music/library/Moods# Tamil/Song s2.mp3',
                                        'My# Music/library/Other/Song s2.mp3'])
