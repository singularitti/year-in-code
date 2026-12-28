# Year in Code

Generate a one-minute animated recap of a GitHub contribution calendar. The film uses a 3D calendar, a daily histogram, a dot for each profile contribution, and a separate look at collaboration, organizations, private history, and languages. All labels and numbers come from local aggregates. No repository, organization, account, or contributor names appear in the movie.

## Refresh the 2026 film

Run this from the project directory on macOS. The same command works from the archived `inputs/source` directory. It uses the original 60-second instrumental soundtrack in `assets/score.wav`, or the adjacent input WAV in an archived run.

```sh
python3 -B movie.py --year 2026
```

This reads the currently authenticated GitHub account through `gh`. The window runs from January 1 through the earlier of the current UTC time and December 31 at 23:59:59 UTC. Run it again after year-end to include the last days. GitHub can revise earlier activity when a branch, contribution credit, or repository visibility changes.

Each invocation creates a private folder under `/Users/Shared/Codex` named `year-in-code-2026-github-to-film`, appending an attempt number if necessary. It preserves earlier films. Open `outputs/year-in-code-2026.mp4` in the new directory. The run README describes every input and output.

## Replay the saved data offline

```sh
python3 -B movie.py --replay /Users/Shared/Codex/year-in-code-2026-github-to-film
```

Replay copies the four CSVs and score to a new run. It does not contact GitHub. Use `--score` with a 60-second stereo WAV if the original score has moved. The renderer requires a nonempty contribution calendar and some credited commits with repository metadata. Layout and pacing target a full year of data.

## How it works

- `collect.py` calls GitHub's GraphQL and REST APIs. It checks that dates are consecutive and daily counts sum to the calendar total. The visible categories and restricted contributions must fit within that total. Any positive remainder is labeled separately.
- `collaboration_metrics.py` pages through searchable issues and pull requests and filters individual timestamps. The scripts read identifiers in memory for attribution and deduplication. They write dates, counts, and language labels to disk.
- `film.cpp` and `canvas.hpp` generate each frame in code with Core Graphics and Core Text. The renderer runs locally without a browser. The intro and end title use one particle per profile contribution. Intermediate shapes regroup the same totals without asserting an event-by-event mapping between unrelated API views.
- `movie.py` compiles the renderer with Apple Clang, streams frames directly to FFmpeg, and adds the original instrumental score. It checks the expected 3,600 frames, 1920 × 1080 resolution, 60 fps, stereo audio, and 60-second durations, then decodes the complete MP4. No package manager or additional Python packages are used.

The local tools are Python 3.9 or later, Apple command line developer tools, FFmpeg with libx264 and AAC, and FFprobe. The live collector also needs an authenticated GitHub CLI with repository and organization read access. The renderer uses Helvetica Neue, Georgia, Menlo, and Arial Black.

## What the numbers mean

| Measure | Source and limits |
| --- | --- |
| Contributions | GitHub's [profile calendar](https://docs.github.com/en/account-and-profile/reference/profile-contributions-reference) for the signed-in account. GitHub applies its own attribution and visibility rules. This count does not cover every push, branch, or action. |
| Active days and streak | Dates with at least one calendar contribution. The earliest streak or day wins a tie. |
| Restricted activity | The aggregate GitHub supplies without a detailed category. Included once in the headline. No private details are inferred from it. |
| Credited commits and languages | The visible commit count grouped by the primary language of each repository. This is a repository label, not file-level language detection. Up to 100 repositories can be identified in this grouping. Unassigned credits are included in the remainder. |
| Memberships | Active memberships returned by two authenticated REST listings. The film sums organization-scoped profile counts. Past memberships and inaccessible organizations may be missing. |
| Private history | The authenticated repository inventory includes owned, collaborator, and organization repositories. The collector follows the current default branch of each readable private repository and filters by GitHub author and date. It deduplicates commit IDs across repositories. This view can include fork history. Its dates and scope differ from the calendar. |
| Collaboration | Merged PRs are authored by the account and selected by merge time. Reviews use submission time, including comment-only reviews. Direct comments use creation time on issues and PRs, excluding inline review comments. These are search-visible results. A plus sign denotes a known incomplete result, including inaccessible threads or the search cap. |

Organization, history, and collaboration figures can overlap each other and the calendar. They are never added to the headline. Monthly counts are in `outputs/monthly.csv`. The live workflow reads metadata and does not modify GitHub. The film contains private activity in aggregate, so review it before publishing.
