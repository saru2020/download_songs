# Project analysis

*Read time: 1 min*

Based on `main` at [6c05ed2](https://github.com/saru2020/download_songs/tree/6c05ed2da1eeeb498776fe545ebec72deb262d97) (2026-11-13).

download_songs is a personal command-line tool that downloads curated Tamil hit playlists from YouTube Music as tagged MP3s, one folder per `##` heading in [playlists.md](../playlists.md), and stops before the library passes a size limit, 10 GB by default. It was written in two commits on 13 November 2026 and is run by hand on a Mac.

It is one Python script, [download.py](../download.py). ytmusicapi lists the playlists with clean titles, artists and albums; yt-dlp downloads the audio and, with ffmpeg, converts it to MP3 with tags and a cover. A song in several folders is stored once and hard-linked, and `library/.index.json` makes runs resumable.

The script installs, compiles and starts on Python 3.11 and 3.14. There are no tests, CI or licence at 6c05ed2. The top three risks:

1. Setup fails on Python 3.10, the minimum the README gave until this change: the required yt-dlp installs only on 3.11 or newer.
2. A heading or `--out` folder name containing `: ? * " < > | \`, or ending in a dot or space, splits a folder in two or stops the run after the first download.
3. YouTube changes and rate limits break downloads from time to time, and with unpinned dependencies and no tests, upgrades go unchecked.

Setup and usage are in the [README](../README.md); how to check a change without a full download is in [AGENTS.md](../AGENTS.md). [Detailed analysis](PROJECT_ANALYSIS_DETAILED.md).
