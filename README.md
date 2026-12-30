# Year in Code

## Public profile edition

Run `python3 -B profile_film.py "$DECADE_RUN" "$AUDIT_RUN"` with a completed decade run and a completed commit-attribution archive. This offline command builds a separate 90-second profile movie. It validates the inputs against both manifests before rendering. Repository names need a public visibility record, and named organizations must own a public repository in the snapshot. The audit inventory can veto a repository that became private. Visibility is evaluated at snapshot time. The renderer uses only aliases for private projects and PR partners.

The AI scene counts personal primary-author commits across affiliated repositories, deduplicated by SHA, and distinguishes coauthor trailers from explicit content declarations. This layout is designed for the 2017–2026 snapshot. Inspect the output before publishing. The command does not upload anything. Use `gh-attach` on the public film only.

## Private replay with repository and account names

Use `python3 -B evolution.py --private` with an existing completed decade cache. Select a particular saved run with `--cache`. This mode verifies the cached CSVs and soundtrack against the original manifest, refuses live collection and keeps the original export intact. It creates a separate owner-only run under `/Users/Shared/Codex`. The ordinary film keeps its masked labels.

Keep the private film and named tables on your machine. The display uses full repository paths, including private projects, and actual organization and collaborator handles. The default-branch private ranking uses matched non-merge commits. Project and organization rankings use attributable profile credits. All tied first places remain in the named tables.

The private edition includes an AI review scene and `outputs/ai_review.html` with the underlying `ai_review.csv`. It counts PRs opened by the account that received a same-year review from either of two identified bots. The cached per-account totals lack PR-level joins, so the report bounds the union instead of assuming disjoint coverage. These records cannot establish how much code was written with assistance or allocate reviews to individual projects.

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

## A decade in code · 2017–2026

Run `python3 -B evolution.py` from this project on macOS. It uses the latest completed local evolution cache automatically. If none exists, the initial collection uses authenticated GitHub metadata and transient single-branch Git repositories. It requires the same tools as the annual film plus Git. The 90-second score is the original `assets/evolution.wav`. No software is installed. A fresh folder is created for each completed replay, preserving the previous one.

| Task | Command |
| --- | --- |
| Render the latest data offline | `python3 -B evolution.py` once the first run is complete |
| Replay the first saved decade | `python3 -B evolution.py --cache /Users/Shared/Codex/year-in-code-evolution-2017-2026-github-to-film` |
| Refresh the last year and cross-year histories | `python3 -B evolution.py --refresh` |
| Continue interrupted data collection | Pass the incomplete run directory to `python3 -B evolution.py --resume` |

The command reads the saved CSVs directly on replay. The only live operation during a refresh is authenticated read access. A refresh reuses previous annual profile, repository and organization tables, updates 2026, and rescans cross-year PR, comment and file histories. It uses the current UTC time, capped at the end of 2026. Private metadata and actual names stay outside Git. Keep the same authenticated account when refreshing an existing cache.

### Reading the results

- **Watch** `outputs/evolution-2017-2026.mp4` for the comparison. The film uses stable aliases. It includes aggregate private activity.
- **Explore** `outputs/explorer.html` locally in a browser. Choose a year, select the full period, sort columns, search, reveal names or include bots. The HTML contains the real names behind the toggle. Treat it and the CSV directory as private.
- **Analyze** `outputs/annual.csv`, `monthly.csv`, `languages.csv`, `rankings.csv` and `all_time.csv`. A score shared by multiple entities produces tied ranks. The animation uses one representative in case of a tie. Local lookup files under `inputs/` map aliases to names.
- **Reproduce** the run using its own `inputs/source` copy and the cache command. The run README describes the cutoff, inputs, tools, verification and output files. CSV tables are UTF-8 with headers. The MP4, tables and HTML are generated artifacts and are ignored or kept outside the checkout.

### Comparing years consistently

**Profile activity.** Each year's total is the sum of GitHub's daily contribution calendar. Days with at least one contribution are active. Restricted counts enter the calendar once. The positive difference between the calendar and the known categories is recorded separately. Profile dates follow GitHub's rules. All API intervals are inclusive and use UTC boundaries.

**Repositories and organizations.** Each attributable commit, opened PR, opened issue and credited review counts once. The organization score sums the same four fields for repositories under that current owner, including organizations in which the account is not a member. The number of contributions inside today's memberships is a separate measure. Anonymous restricted credits cannot be assigned to projects. The collector splits periods that exceed the 100-repository API limit.

**Language mix.** Three different views answer different questions.

1. Primary-language share divides credited commits in repositories currently labeled with that language by all detailed commit credits that year. One credited commit has at most one primary label. The race animates the leading entries, with interpolation between annual observations.
2. Language tags describe the present contents of repositories with commit credit that year. One repository can have many tags. A tag alone is insufficient evidence of an edit by the viewer.
3. File changes count a path once per non-merge commit in each scanned repository. The scan covers repositories with public commit credit and currently accessible private repositories. It matches author email exactly against the local Git identity, the public GitHub address if available and GitHub's no-reply formats. It uses UTC committer year and currently reachable default-branch history. A change to multiple files can have more weight than a single-file edit. The same change may occur in several forks. Copies and renames can count under multiple paths. Commit counts per language can overlap. There is no inference about proficiency or lines of code.

The file classifier uses extensions, special filenames and repository language tags for selected ambiguous extensions. It separates code and build tools, markup, data, documentation, unknown and excluded paths. It cannot detect every generated file, embedded language, old email or deleted branch. Git fetches use blob filters without a checkout. If a history is too large or unavailable, file lists can be recovered from GitHub's commit API, narrowing to windows around credited days when needed. `file_coverage.csv` records the scan status.

**Collaboration.** For each account, count distinct PRs opened by the viewer in the year on which that account submitted a review or posted a top-level comment in that same year. A person commenting five times on a PR receives one credit. The review and comment columns can overlap. The GitHub account type and bot naming conventions distinguish known bots. Deleted or unavailable accounts are counted as unknown events. PRs received from other authors and inline comments alone are outside this ranking. Outgoing reviews, direct issue/PR comments and merge timestamps are counted separately. Merged PRs can have been opened in earlier years.

Current repository ownership, primary languages and visibility can change after the observation period. Saved snapshots preserve the observed values for reproducible comparison. Only code, documentation and original sound recordings belong in the repository.

## Audit explicit AI credit in commit history

The commit audit uses a separate private archive. It reads the authenticated GitHub repository inventory through REST and GraphQL, including personal, organization and collaborator access. It requests all visible Git heads and tags with a tree filter, checks the commit counts and removes the temporary Git repositories. The compressed history contains original messages, author and committer identities, repository names and private metadata. Keep it local.

Run the collector from this checkout, then set RUN to the new directory printed by the first command. Pass the same directory to the collector with --resume to complete an interrupted download. A new collection creates a separate snapshot.

```sh
python3 -B attribution_history.py --workers 5
python3 -B attribution_scan.py "$RUN" --resolve
python3 -B attribution_totals.py "$RUN"
```

For offline replay, skip collection and omit --resolve. The scan uses cached commit messages and the totals use cached account linkage. Run only the totals step to rebuild tables and the offline report from existing detections. Source copies and a SHA-256 manifest accompany each report.

The year is the Git committer year in UTC. Each repository counts a SHA once. Each annual scope deduplicates across all included repositories, including forks and upstream commits. The personal view uses the Git primary author, with separately recorded coauthor involvement. Signed commits have an explicit AI coauthor, an identifiable AI author or a statement crediting AI with some submitted content. Git-parsed terminal trailers have a separate count. Reviewer, committer, sign-off and session markers alone do not establish writing credit. No signature rate can quantify the share of code generated by AI.

## Upload a README attachment

Use the standalone `gh-attach` script with Python 3.9+ and a GitHub CLI login that has push access to the target GitHub.com repository. The upload is immediate. Confirm the repository visibility before uploading sensitive material.

```sh
./gh-attach --dry-run OWNER/REPO "./movie.mp4"
./gh-attach OWNER/REPO "./movie.mp4"
./gh-attach OWNER/REPO "./cover.png"
```

Paste the output into the README. Leave the video URL alone in its own paragraph for inline playback. Images get Markdown by default. Use `--url-only` for a bare image URL. The script does not edit files or create issues, releases, commits or branches. Each invocation without `--dry-run` makes a new upload.

The script uses the [GitHub CLI attachment upload implementation](https://github.com/cli/cli/blob/v2.108.0/internal/attachments/client.go) as a reference. This endpoint is internal and authentication support can change. The [attachment limits](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/attaching-files) apply per file. Dry runs check file extension, size, repository identity and push access. GitHub determines plan eligibility during upload. Keep the original media and verify playback on the rendered README.
