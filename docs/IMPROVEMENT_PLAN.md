# Improvement plan

*Read time: 1 min*

For `main` at [6c05ed2](https://github.com/saru2020/download_songs/tree/6c05ed2da1eeeb498776fe545ebec72deb262d97) (2026-11-13). Five items are addressed, four by pull requests and one in the same change as this plan; the rest are proposed. There are no open issues.

- **IMP-01, P1:** Use the folder names yt-dlp writes to, so a heading such as "Moods: Tamil" stays one folder and an `--out` path with a colon works. Addressed in [#4](https://github.com/saru2020/download_songs/pull/4).
- **IMP-02, P1:** Correct the README: Python 3.11 or newer, what a `# ` line does, and that the date tag is the YouTube upload date. Addressed in the same change as this plan.
- **IMP-03, P1:** Offline tests for the doc parser, the size limit, hard links, resuming and retries. Addressed in [#3](https://github.com/saru2020/download_songs/pull/3).
- **IMP-04, P2:** CI that installs, compiles and tests on Python 3.11 and 3.14. Addressed in [#2](https://github.com/saru2020/download_songs/pull/2).
- **IMP-05, P2:** Ignore libraries moved aside under any `library-` name, and stray MP3s, so no audio is committed to this public repository. Addressed in [#1](https://github.com/saru2020/download_songs/pull/1).

Next come IMP-06, copying instead of hard-linking on exFAT and FAT drives, and IMP-08, skipping a playlist that fails to load for network reasons instead of ending the run. Before April 2027, IMP-10 moves to Node.js 24 or 26, as Node.js 22 reaches end of life on 2027-04-30.

[Detailed improvement plan](IMPROVEMENT_PLAN_DETAILED.md).
