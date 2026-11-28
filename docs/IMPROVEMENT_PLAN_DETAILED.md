# Improvement plan (detailed)

*Read time: 10 mins*

For `main` at [6c05ed2](https://github.com/saru2020/download_songs/tree/6c05ed2da1eeeb498776fe545ebec72deb262d97) (2026-11-13), written on 2026-11-28. Short version: [IMPROVEMENT_PLAN.md](IMPROVEMENT_PLAN.md). Evidence: [detailed analysis](PROJECT_ANALYSIS_DETAILED.md).

There is no P0 item: no secret, vulnerable project dependency or unsafe pattern was found. Priorities run from P1 (high value) to P3 (long term). Four items have pull requests and one is done in the same change as this plan. The README is edited by IMP-01, IMP-02 and IMP-03 on different lines, so the changes merge in any order; once IMP-04 is on `main`, CI runs the tests that IMP-01 and IMP-03 add.

## Fixes

### IMP-01, P1: Use the folder names yt-dlp writes to

- Problem and evidence: with `windowsfilenames` on (`download.py:125`), yt-dlp turns `: ? * " < > | \` and a final dot or space anywhere in the output path into `#`. `download.py` keeps the raw heading for hard links and for its "already in this folder" check, so in an offline run with yt-dlp's own path code a heading "Moods: Tamil" produced two folders, `Moods# Tamil` with the downloads and `Moods: Tamil` with the links, and the next run linked every downloaded song again. An `--out` path with a colon stopped the run after the first download with a `ValueError` from `relative_to` (`download.py:226`), with the file written outside the library. None of the 14 headings is affected today, but 12 playlist titles in `playlists.md` have a colon, and the doc suggests adding a heading for a playlist. See [Risks and known issues](PROJECT_ANALYSIS_DETAILED.md#risks-and-known-issues).
- Proposed change: pass headings and the library path through yt-dlp's own `sanitize_path(..., force=True)`, the function `windowsfilenames` applies, so both sides use the same names; say so in the README.
- Benefit: any heading works, and folder names stay valid on FAT and exFAT drives.
- Effort: S. Risk: low; the 14 current headings do not change.
- Dependencies: none.
- Acceptance criteria: `tests/test_folder_names.py` passes (on `main` two of its tests fail and the third stops with the `ValueError`); a heading with a colon gives one folder, and a second run downloads and links nothing.
- Status: Addressed in [#4](https://github.com/saru2020/download_songs/pull/4).

### IMP-06, P2: Copy where the drive has no hard links

- Problem and evidence: `os.link` (`download.py:181`) failed with `OSError` 45 (operation not supported) on an exFAT disk image, so a run with `--out` on a USB stick or SD card ends at the first song shared by two folders. The README documents this and suggests downloading to the Mac first.
- Proposed change: when `os.link` raises `OSError`, copy the file instead, after checking that the copy fits under `--max-gb`, and count it in the usage.
- Benefit: a library can be built straight on a phone card or stick.
- Effort: S. Risk: low; copies use space, which the size check then counts.
- Dependencies: IMP-03, for tests of the main loop.
- Acceptance criteria: with `os.link` patched to raise `OSError(45)`, a song in two folders ends up as two files, the summary counts both sizes, and the README troubleshooting line is updated.
- Status: Proposed.

### IMP-07, P3: Close a failed YouTube session straight away

- Problem and evidence: after a `DownloadError`, the instance is removed from `downloaders` (`download.py:212`) but stays in the `ExitStack` (`download.py:205`), so it is closed only when the run ends. In a test against two local HTTP servers, 20 failed sessions kept 20 connections open until they were closed.
- Proposed change: close the failed instance when it is dropped, so only working sessions stay open.
- Benefit: no connections held open for the rest of a long run.
- Effort: S. Risk: low.
- Dependencies: IMP-03.
- Acceptance criteria: a test sees the failed instance closed before the retry starts, and all instances closed after Ctrl+C.
- Status: Proposed.

### IMP-08, P3: Skip a playlist that fails to load for network reasons

- Problem and evidence: `list_tracks()` catches `KeyError` and `YTMusicError` only (`download.py:66`). ytmusicapi sends requests without catching `requests` exceptions and parses the reply with `json.loads`, so a timeout, a dropped connection or a non-JSON reply ends the whole run with a traceback before any download.
- Proposed change: also catch `requests.RequestException` and `ValueError` for each playlist and report them as "could not load playlist", as for a missing one.
- Benefit: one flaky request costs one playlist for one run instead of the run.
- Effort: S. Risk: low; the next run loads the playlist again.
- Dependencies: IMP-03.
- Acceptance criteria: a test whose fake raises `requests.exceptions.ReadTimeout` for one playlist still lists the others.
- Status: Proposed.

### IMP-12, P3: Cut file names by bytes

- Problem and evidence: `file_stem()` cuts names at 70 characters (`download.py:109`), which keeps Tamil names (3 bytes per character, 210 bytes) well under 255 bytes, but 70 four-byte characters such as emoji make a 280-byte name before the extension. APFS accepted a 285-byte name ending in `.webm` in a test; ext4 and most Linux file systems would not.
- Proposed change: also cut the UTF-8 form to 210 bytes, the size of 70 Tamil characters, on a character boundary.
- Benefit: names stay valid if the library is built or copied on Linux.
- Effort: S. Risk: low.
- Dependencies: IMP-03.
- Acceptance criteria: a test with a title of 70 emoji gets a name of at most 210 bytes in UTF-8.
- Status: Proposed.

## Enhancements

### IMP-09, P3: Write the release year, or no date

- Problem and evidence: yt-dlp's `FFmpegMetadata` fills the date tag from the video's `upload_date`; in an offline check with made-up video data, uploaded on 2019-07-04 for a 1995 release, it wrote 20190704. Songs from films released before YouTube started in 2005, such as those in the 90's folder, can only carry a later year.
- Proposed change: either set `meta_date` to the album's year, from the `year` field that ytmusicapi's `get_album()` reads from the album page (playlist tracks carry the album ID), or leave the date tag out.
- Benefit: music apps sort and group by the real year.
- Effort: M for the album year (one more YouTube Music request per album, best cached in `.index.json` or a side file); S to leave the date out. Risk: low.
- Dependencies: IMP-03.
- Acceptance criteria: `ffprobe` shows the film's year, or no date, on a new download.
- Status: Proposed. The README describes the current behaviour since IMP-02.

## Testing

### IMP-03, P1: Offline tests

- Problem and evidence: there are no tests (AGENTS.md line 31), and the only checks are a dry run and a small real run, both of which need YouTube.
- Proposed change: `unittest` tests with fakes for ytmusicapi and yt-dlp, run with `python -m unittest`, covering the doc parser, track listing, the queue, file names, the size estimate, disk usage, index writes and the main loop (dry run, hard links, resume, size limit, retry, stop after ten failures).
- Benefit: a change or a dependency upgrade can be checked in under a second without touching YouTube.
- Effort: M. Risk: none; no runtime file changes.
- Dependencies: none.
- Acceptance criteria: 28 tests pass on Python 3.11 and 3.14 with the network denied; each of 14 deliberate faults in `download.py` makes at least one test fail.
- Status: Addressed in [#3](https://github.com/saru2020/download_songs/pull/3).

## Security

### IMP-05, P2: Keep audio out of this public repository

- Problem and evidence: `.gitignore` covers `library/` and `library-192k/` only. The README says to move `library/` aside before redoing it at another bitrate, so a library moved to `library-320k/` or `library-old/`, or MP3s saved anywhere else in the folder, show up as untracked files, one `git add` away from publishing copyrighted audio.
- Proposed change: ignore `library-*/` instead of `library-192k/`, and `*.mp3`.
- Benefit: audio cannot be committed by accident.
- Effort: S. Risk: none; no tracked file matches the new patterns.
- Dependencies: none.
- Acceptance criteria: `git check-ignore` matches `library-320k/A/x.mp3`, `library-old/.index.json` and `songs/A/x.mp3`, and no tracked file.
- Status: Addressed in [#1](https://github.com/saru2020/download_songs/pull/1).

## Developer experience

### IMP-04, P2: Run the checks in CI

- Problem and evidence: `main` at 6c05ed2 has no workflows, so nothing checks a change.
- Proposed change: a GitHub Actions workflow on pull requests and pushes to `main`, on `ubuntu-24.04` with Python 3.11 (the oldest the required yt-dlp supports) and 3.14: install `requirements.txt`, compile `download.py`, run `--help`, and run the tests once they exist. Read-only token, 10-minute timeout, superseded runs cancelled.
- Benefit: broken installs and failing tests show up on the pull request.
- Effort: S. Risk: none; the workflow deploys nothing and needs no secrets.
- Dependencies: none. Because `unittest` exits with status 5 when it finds no tests on Python 3.12 and newer, the test step runs only once `tests/test_*.py` exists, that is with IMP-01 or IMP-03.
- Acceptance criteria: actionlint passes, and the workflow passes on the branch and with IMP-01 and IMP-03 merged.
- Status: Addressed in [#2](https://github.com/saru2020/download_songs/pull/2).

### IMP-11, P3: Record a set of versions known to work

- Problem and evidence: `requirements.txt` has lower bounds only, and the README's fix for YouTube changes is `pip install -U`. When an upgrade breaks something there is no record of the last set that worked.
- Proposed change: keep a `pip freeze` of a working environment (for example `requirements-lock.txt`) next to `requirements.txt`, refreshed after a successful run, and say in the README which to use when.
- Benefit: a quick way back to a working set.
- Effort: S. Risk: low; the lock goes stale fast, because yt-dlp must follow YouTube, so it is a fallback rather than the default.
- Dependencies: none.
- Acceptance criteria: a fresh venv from the lock file reproduces the recorded versions.
- Status: Proposed.

## Upgrades

### IMP-10, P3: Move to Node.js 24 or 26 and follow yt-dlp's Python minimum

- Problem and evidence: the Mac runs Node.js 22.15.0, which reaches end of life on 2027-04-30; yt-dlp needs Node.js 22 or newer, or Deno 2.3 or newer. yt-dlp stopped supporting Python 3.10 with release 2026.10.26, weeks after 3.10's end of life on 2026-10-01, and Python 3.11's end of life is 2027-10-31. ffmpeg is 8.1.1, and 9.1.0 is out.
- Proposed change: before April 2027, `nvm install 24` (or 26, both LTS) and `nvm alias default 24`, or `brew install deno`; when yt-dlp drops Python 3.11, raise the README's minimum and the CI matrix with it; `brew upgrade ffmpeg`. No code change is expected: yt-dlp already passes `--permission` instead of `--experimental-permission` to Node.js 23.5 and newer.
- Benefit: supported runtimes with security fixes.
- Effort: S. Risk: low; check with the offline tests and a small real run.
- Dependencies: IMP-03 and IMP-04.
- Acceptance criteria: `node --version` reports 24 or newer, or Deno is on `PATH`; the README and CI name the Python version yt-dlp supports.
- Status: Proposed.

## Infrastructure

Nothing to plan: the tool is run by hand on a Mac, and the repository deploys nothing.

## Documentation

### IMP-02, P1: Correct the README

- Problem and evidence: three statements do not match the code. "Python 3.10 or newer" (README, Requirements), while `pip install -r requirements.txt` fails on 3.10.20; a `# ` line "ends the downloadable part" (README, Choosing playlists), while it only ends the current folder and a later `##` heading is read again (`download.py:50`); and each MP3 has a "year" (README, Library layout), while the date tag is the YouTube upload date.
- Proposed change: correct the three statements, and add a Documentation section that links these documents.
- Benefit: setup works on the first try, and the playlist format and tags are described as they behave.
- Effort: S. Risk: none.
- Dependencies: none.
- Acceptance criteria: the README names Python 3.11, describes `# ` lines and the date tag as above, and links the four documents.
- Status: Addressed in the same change as this plan.

### IMP-13, P3: Bring AGENTS.md up to date

- Problem and evidence: AGENTS.md says there is no test suite (line 31), which IMP-03 changes, and its environment section lists yt-dlp 2026.10.26 and ytmusicapi 1.12.3. None of these changes edit it.
- Proposed change: once IMP-03 is merged, point "Verifying a change" at `python -m unittest` and refresh the versions.
- Benefit: the handover notes stay accurate.
- Effort: S. Risk: none.
- Dependencies: IMP-03.
- Acceptance criteria: AGENTS.md mentions the tests and how to run them.
- Status: Proposed.

### IMP-14, P3: Decide on a licence

- Problem and evidence: the repository is public and has no licence, so by default others have no right to reuse the code; the README says it is meant for personal use.
- Proposed change: a decision rather than a code change: either add a licence for the code (the playlists and any audio are not covered by it), or state in the README that no licence is granted.
- Benefit: clear terms for anyone who finds the repository.
- Effort: S. Risk: none.
- Dependencies: none.
- Acceptance criteria: a `LICENSE` file or a README sentence.
- Status: Proposed.

## Open issues

No issues were open on 2026-11-28, and none had ever been opened. No pull requests had been opened before that day.

## Suggested order

- Quick wins, with pull requests or done here: IMP-01, IMP-02, IMP-03, IMP-04 and IMP-05, in any order.
- Next: IMP-06, IMP-08, IMP-07 and IMP-13.
- Later: IMP-10 (before April 2027), IMP-09, IMP-11, IMP-12 and IMP-14.
