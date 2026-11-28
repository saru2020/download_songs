# Project analysis (detailed)

*Read time: 12 mins*

Based on `main` at [6c05ed2](https://github.com/saru2020/download_songs/tree/6c05ed2da1eeeb498776fe545ebec72deb262d97) (2026-11-13), analysed on 2026-11-28. Short version: [PROJECT_ANALYSIS.md](PROJECT_ANALYSIS.md).

## Purpose and current status

download_songs downloads curated Tamil hit playlists from YouTube Music as tagged MP3 files into a local library, one folder per category (ARR hits, Yuvan hits, 90's tamil hits and so on), and stops before the library passes a size limit. It is a personal tool, run by hand on a Mac; the README notes that downloading from YouTube is against its Terms of Service.

The repository was created on 2026-11-13 and has two commits from that evening: `fc130c4` added the playlist doc and the downloader, `6c05ed2` added the retry on a new YouTube session and dropped the album from file names when the title already contains it. It holds six files: `download.py` (239 lines), `playlists.md`, `README.md`, `AGENTS.md`, `requirements.txt` and `.gitignore`. There is no licence, and no issue or pull request had been opened before 2026-11-28.

[playlists.md](../playlists.md) has 14 folders backed by 21 playlist links, plus 41 links listed but not downloaded. [AGENTS.md](../AGENTS.md) records the state on 2026-11-13: an end-to-end test (download, hard links, size stop, resume, retry, tags, cover), dry runs of 1063 queued tracks (868 unique songs, about 6.0 GB at 192 kbps and 9.9 GB at 320 kbps) and a first full run stopped after 43 songs. Not verified: those figures need YouTube Music and YouTube, which were not contacted for this analysis.

## Tech stack

| Component | In use | Latest on 2026-11-28 | End of life |
|-|-|-|-|
| Python | the README asked for 3.10 or newer until this change, but the requirements install on 3.11 and newer only; 3.14 on the Mac (AGENTS.md) | 3.15.2; 3.14.10 and 3.11.18 in their lines | 3.10 on 2026-10-01 (passed), 3.11 on 2027-10-31, 3.14 on 2030-10-31 |
| yt-dlp (`yt-dlp[default]`) | `>=2026.10.26` in `requirements.txt`; 2026.10.26 in the Mac's `.venv` (AGENTS.md); 2026.11.23 in a fresh install | 2026.11.23, which needs Python 3.11 or newer | n/a |
| yt-dlp-ejs (JavaScript challenge solver, through `yt-dlp[default]`) | 0.8.0 | 0.8.0 | n/a |
| ytmusicapi | `>=1.12.3`; 1.12.3 in the Mac's `.venv`; 1.12.4 in a fresh install | 1.12.4 | n/a |
| Main transitive packages: mutagen, requests, urllib3, websockets, brotli, pycryptodomex, certifi | 1.48.1, 2.34.2, 2.8.0, 17.4, 1.2.1, 3.24.2, 2026.11.20 | the same | n/a |
| ffmpeg | the system's: Homebrew 8.1.1 on the Mac | 9.1.0 (2026-11-20) | none set |
| JavaScript runtime | Node.js 22.15.0 from nvm on the Mac; yt-dlp accepts Node.js 22.0.0 or newer, or Deno 2.3.0 or newer | Node.js 22.23.5 in the 22 line; 24 and 26 are the newer LTS lines | Node.js 22 on 2027-04-30 |

Python package versions come from the PyPI JSON API, and the Python, Node.js and ffmpeg releases and end-of-life dates from endoflife.date, all on 2026-11-28; the JavaScript runtime minimums come from yt-dlp's `utils/_jsruntime.py`. `requirements.txt` sets lower bounds only and there is no lockfile, so every install takes the newest releases; the README's advice after a YouTube change is `pip install -U "yt-dlp[default]" ytmusicapi`.

## Architecture

### Components and directory map

```
.
├── download.py        the downloader, one module with nine functions
├── playlists.md       the playlists, grouped under ## headings; also the downloader's config
├── requirements.txt   yt-dlp[default] and ytmusicapi, lower bounds only
├── README.md          setup, usage, playlist format, library layout, troubleshooting
├── AGENTS.md          status, how to verify a change, design decisions, known traps
└── .gitignore         .venv/, library/, library-192k/, __pycache__/, .DS_Store
```

A run creates `library/` (or the `--out` folder): one folder per heading, `.index.json` and `.tmp/` for partial downloads.

### Entry point

`python download.py [--doc PATH] [--out PATH] [--max-gb N] [--bitrate {128,192,256,320}] [--dry-run]` runs `main()` (`download.py:145`). Without `--dry-run` it stops at once if `ffmpeg` is not on `PATH` (`download.py:154`).

### Data flow

1. `read_folders()` (`download.py:42`) maps each `## heading` of the doc to the playlist IDs (`list=<id>`) on the lines under it. A line starting with `# ` closes the current folder until the next `##` heading; `###` lines are ignored, so their links stay in the folder above.
2. `list_tracks()` (`download.py:57`) loads each playlist with ytmusicapi (`get_playlist(limit=None)`), keeps tracks that are available and have a video ID, and takes title, artists, album (without a "(Original) Motion Picture Soundtrack" suffix) and duration. Songs are de-duplicated within a folder; a playlist that raises `KeyError` or `YTMusicError` is skipped.
3. `interleave()` (`download.py:84`) takes song 1 of every folder, then song 2 and so on, so a size cap trims every folder a little.
4. `main()` walks the queue. A song already in this folder is skipped; one in another folder is hard-linked (`download.py:181`); otherwise its size is estimated (duration times bitrate, plus 256 KB for cover and tags) and the run stops if it would pass the cap (`download.py:189`). The song is downloaded by yt-dlp with the YouTube Music names and tags passed in as `extra_info`, retried once on a new YouTube session (`download.py:203`), and recorded in `.index.json`. Ten failures in a row end the run.
5. `make_downloader()` (`download.py:118`) configures the yt-dlp instance that `main()` keeps for each folder: best audio, the WebP thumbnail converted to a square JPEG, `FFmpegExtractAudio` to MP3 at `--bitrate`, `FFmpegMetadata` with the `meta_*` overrides, `EmbedThumbnail`, `windowsfilenames`, a 5 to 10 second sleep before each download, and Deno or Node.js for YouTube's player JavaScript.

```mermaid
flowchart LR
    doc["playlists.md"] -->|"read_folders"| folders["folders and playlist IDs"]
    folders -->|"list_tracks"| ytm["YouTube Music (ytmusicapi)"]
    ytm -->|"interleave"| queue["round-robin queue"]
    queue --> check{"song already in the library?"}
    check -->|"in this folder"| skip["skip"]
    check -->|"in another folder"| link["hard link"]
    check -->|"no"| fits{"fits under the size limit?"}
    fits -->|"no"| stop["stop the run"]
    fits -->|"yes"| ydl["yt-dlp and ffmpeg"]
    ydl --> yt["YouTube"]
    ydl --> mp3["library/folder/song.mp3"]
    link --> index[".index.json"]
    mp3 --> index
```

### External services

- YouTube Music, through ytmusicapi, signed out: playlist contents and song metadata.
- YouTube, through yt-dlp, signed out: audio, thumbnail and the player JavaScript, which yt-dlp runs locally in Deno or Node.js to solve YouTube's challenges.

No account, key or environment variable is used.

### Data model and storage

- `library/<folder>/<song> - <album>.mp3`. Names are built by `file_stem()` (`download.py:105`) and cut to 70 characters so Tamil names, 3 bytes per character in UTF-8, stay under the 255-byte limit.
- `library/.index.json`: `{video_id: [paths relative to the library]}`, rewritten through a temporary file and a rename after every song (`save_index()`, `download.py:112`).
- Duplicates across folders are hard links. `disk_usage()` (`download.py:90`) counts each inode once.

## Getting started, as verified

Prerequisites: Python 3.11 or newer, ffmpeg, and Node.js 22 or newer or Deno 2.3 or newer on `PATH`. There is no configuration beyond `playlists.md` and the command-line options; no environment variable is read.

Run on 2026-11-28 on macOS (arm64), with the network allowed only for `pip install`:

| Step | Command | Result |
|-|-|-|
| Install, Python 3.14.4 | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` | yt-dlp 2026.11.23, ytmusicapi 1.12.4 and ten more packages |
| Install, Python 3.11.15 | the same, in a Python 3.11 venv | the same versions |
| Install, Python 3.10.20 | the same, in a Python 3.10 venv | fails: no yt-dlp 2026.10.26 or newer supports Python 3.10 |
| Compile | `.venv/bin/python -m py_compile download.py` | passes |
| Command line | `.venv/bin/python download.py --help` | prints the five options on 3.11 and 3.14 |
| Tests | `.venv/bin/python -m unittest` | no tests; exit status 5 on Python 3.12 and newer, 0 on 3.11 |

Not verified, because they contact YouTube Music or YouTube: `download.py --dry-run`, a download, the small real run and the `ffprobe` checks in AGENTS.md, and the song counts and sizes in the README.

## Code quality

- One module of 239 lines with constants at the top, type hints on every function signature, and comments that give reasons (YouTube's hourly limit, the square crop, the `meta_*` fields, the retry). No dead code or duplication.
- `main()` (`download.py:145` to `235`) holds the link, size, dry-run, retry and failure logic in one loop: ruff counts 15 branches and 75 statements (PLR0912, PLR0915).
- Error handling covers the expected cases: a missing playlist (`KeyError`, `YTMusicError`), a failed download (`DownloadError`, one retry) and an interrupted run (the index is saved after every song). Not handled: a network error or a non-JSON reply while listing (ytmusicapi lets `requests` exceptions through, so the run ends with a traceback before any download), `os.link` on a file system without hard links, and a damaged `.index.json`.
- A failed session is removed from `downloaders` (`download.py:212`) but stays in the `ExitStack` that entered it (`download.py:205`), so it is only closed at the end of the run. In a test against two local HTTP servers, 20 such sessions kept 20 connections open until they were closed.
- Output is `print` only. ruff's default rules report one finding, EXE001: `download.py` has a shebang but is not executable in git (mode 100644), so it runs as `python download.py`, as the README shows. mypy reports only the missing yt-dlp type stubs; bandit reports nothing.

## Testing

There are no tests on `main`, and AGENTS.md says so (line 31). Changes are checked by hand: compile, a dry run, a small real run with two folders sharing a playlist and a 20 MB cap, and `ffprobe` on the result.

[#3](https://github.com/saru2020/download_songs/pull/3) adds 28 offline tests that replace YouTube Music and yt-dlp with fakes. They cover the doc parser, track listing, the queue, file names, the size estimate, disk usage, index writes and the main loop, run in under a second without network access, reach 99% of the statements of `download.py`, and catch each of 14 deliberate faults introduced in a scratch copy. [#4](https://github.com/saru2020/download_songs/pull/4) adds three more, which check folder names against yt-dlp's real path code. Still untested: the real conversion, tags and cover, and real YouTube Music replies.

## Security

- Secrets: none. gitleaks found nothing in the tree or in either commit, and the tool uses no account or key.
- Dependencies: pip-audit found no known vulnerabilities in the packages `requirements.txt` installs, on 2026-11-28. Lower bounds only, so each install picks up new releases, fixes and regressions alike. `python3 -m venv` on Python 3.14.4 installs its bundled pip 26.0.1, which has four advisories fixed by pip 26.2 (osv-scanner); `.venv/bin/pip install -U pip` updates it.
- Untrusted input: song titles come from YouTube Music and become file names. yt-dlp replaces path separators and reserved characters in them with look-alike characters, so a title such as `../../escape` stays inside its folder (checked offline). Headings come from `playlists.md` in the repository.
- YouTube's player JavaScript runs on the Mac: yt-dlp starts Node.js with its permission model (`--permission`, or `--experimental-permission` before 23.5) and Deno with `--no-remote`, `--no-prompt` and no `--allow-*` flags (`yt_dlp/extractor/youtube/jsc/_builtin/`).
- Public repository: `.gitignore` covers `library/` and `library-192k/` only, while the README says to move `library/` aside before redoing it at another bitrate, so a library moved under another name would show up as untracked audio.
- GitHub secret scanning and push protection are on; Dependabot alerts are off.

## Performance and scalability

A full run is slow on purpose: yt-dlp sleeps 5 to 10 seconds before each download, which AGENTS.md says keeps a signed-out session under YouTube's limit of about 300 videos an hour (not verified). Everything else is small: one library walk at start, one index rewrite per song or link, and a queue of about a thousand entries in memory. The size check stops at the first song that does not fit rather than looking for smaller ones. Hard links need APFS, HFS+ or ext4: on an exFAT disk image, `os.link` failed with `OSError` 45 (operation not supported), which ends a run at the first duplicate, as the README warns.

## Tooling and delivery

There is no `pyproject.toml`, lockfile, linter or formatter configuration, pre-commit configuration, container or CI workflow, and nothing is deployed: `main` at 6c05ed2 has no workflows, and the repository has no deployments, environments, webhooks or Pages site. Commits follow Conventional Commits (AGENTS.md). [#2](https://github.com/saru2020/download_songs/pull/2) adds a workflow that installs the requirements, compiles `download.py`, runs `--help` and, once there are tests, runs them, on Python 3.11 and 3.14.

## Documentation

The README and AGENTS.md are detailed and mostly match the code. Checked against `download.py` and the installed yt-dlp:

- "Python 3.10 or newer" (README, Requirements): installs need 3.11 or newer.
- "A line starting with a single `# ` ends the downloadable part" (README, Choosing playlists): it ends the current folder only; a later `##` heading is read again (`download.py:50`).
- "year" (README, Library layout): yt-dlp writes the YouTube upload date to the date tag (`FFmpegMetadata` reads `upload_date`), not the film's release year.
- "named exactly like the heading" (README, Choosing playlists): yt-dlp writes `#` for `: ? * " < > | \` and a final dot or space, while `download.py` links duplicates under the raw heading (risk 2 below).

The first three are corrected in the same change as this analysis, the fourth with the fix in [#4](https://github.com/saru2020/download_songs/pull/4). AGENTS.md is not changed; its line 31 ("There is no test suite") goes out of date once the tests are merged (IMP-13).

## Risks and known issues

| # | Risk | Severity | Evidence | Plan |
|-|-|-|-|-|
| 1 | The README asked for Python 3.10, which fails at `pip install` | Medium | pip on 3.10.20: no yt-dlp 2026.10.26 or newer for Python 3.10 | IMP-02 |
| 2 | A heading or `--out` folder name with `: ? * " < > \| \`, or ending in a dot or space: songs split across two folders, and the next run links every downloaded song again; with `--out`, a `ValueError` after the first download, with the file outside the library | Medium; none of the 14 headings is affected, but 12 playlist titles in `playlists.md` have a colon ("Midnight Romance: Tamil"), and the doc suggests adding a heading for a playlist | offline run with yt-dlp's own path code: `Moods# Tamil` holds the downloads, `Moods: Tamil` the links | IMP-01 |
| 3 | No tests or CI, and unpinned dependencies that the README says to upgrade after a YouTube change | Medium | AGENTS.md line 31; `requirements.txt` | IMP-03, IMP-04, IMP-11 |
| 4 | YouTube changes, rate limits (HTTP 403) and its Terms of Service | Medium, inherent | README "Troubleshooting" and "Note"; AGENTS.md "Traps found so far" | keep yt-dlp current |
| 5 | Audio committed by mistake to this public repository after a library is moved aside | Low | `.gitignore` | IMP-05 |
| 6 | `--out` on exFAT or FAT stops at the first duplicate | Low, documented | `OSError` 45 from `os.link` on an exFAT image | IMP-06 |
| 7 | Failed sessions stay open until the run ends | Low | 20 failed sessions kept 20 connections in a test against local servers | IMP-07 |
| 8 | A network error while listing ends the run with a traceback | Low | `download.py:66` catches `KeyError` and `YTMusicError` only | IMP-08 |
| 9 | The date tag is the upload date, not the release year | Low | yt-dlp `FFmpegMetadata`: `upload_date` 20190704 written although the release year was 1995 | IMP-09 |
| 10 | Node.js 22 reaches end of life on 2027-04-30 and Python 3.11 on 2027-10-31 | Low | endoflife.date | IMP-10 |
| 11 | 70 four-byte characters (emoji) make a 285-byte file name with `.webm`, over the 255-byte limit of ext4 | Low; APFS accepted it | offline name check | IMP-12 |

## Strengths

- Small and readable: one file, clear constants, comments that explain decisions.
- Safe to stop and rerun: the index is written atomically after every song, and nothing in the library is ever deleted.
- Considerate of YouTube: a pause between downloads, one retry on a fresh session, a stop after ten failures in a row.
- Space-aware: hard links for shared songs, inode-aware usage, and a round-robin queue so a cap trims every folder evenly.
- Clean names and tags from YouTube Music rather than raw video titles, with names cut to fit Tamil script.
- Documentation that records decisions and traps, with a way to verify changes without a full download.

See the [detailed improvement plan](IMPROVEMENT_PLAN_DETAILED.md).
