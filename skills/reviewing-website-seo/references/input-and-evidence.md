# Input routes and evidence boundaries

## Repository or directory

Inspect the provided project in place without changing its files. Identify the site root, build configuration, content sources, and deployment rules, in addition to the routes, templates, and generators the review traces. Search broadly, then read relevant files in context; filenames and search hits alone are not findings. Trace generated values instead of assuming a missing literal HTML tag means absent output. Keep repository state distinct from published behavior.

Use existing generated output where available. If a build would materially improve evidence, inspect its commands and side effects first and follow the host's execution permissions. Prefer an isolated working copy/output directory; never run unknown scripts, install packages, or use credentials automatically. If execution is unavailable, report source-level findings and the missing rendered evidence.

## Uploaded ZIP or other archive

List archive entries before extraction. Extract into a new isolated directory, keeping the upload unchanged. Reject absolute paths, traversal outside the destination, escaping symlinks, and unreasonable expansion; do not execute bundled files. If safe extraction tools are unavailable or the format is unsupported, request accessible extracted files instead of claiming inspection.

Identify nested project roots and distinguish source from build output. Then follow the repository route. A ZIP does not need a Git history or live URL to support a source review. Do not demand Search Console to begin. A missing file in a partial upload proves only that the evidence was not provided.

## Live website

Inspect the supplied domain using available read-only tools. Record redirects, final URLs, status/headers when accessible, HTML and rendered behavior separately. Read robots.txt and the sitemaps it lists or that the site publishes at its standard location. Bound requests to the in-scope site; avoid infinite calendar/filter/query spaces and disruptive crawl rates. Report access failures without bypassing restrictions or equating your tool's failure with a search-engine outage.

Search snippets alone do not establish page content, HTTP state, or complete index coverage. Record observation time and scope. Do not submit private content to third-party analysis services without authorization.

## Individual files or combined inputs

Review the supplied material with explicit limits. Screenshots cannot establish headers or hidden metadata. A single page cannot establish site-wide duplication or orphan status. When source, live pages, exports, and archives disagree, record each observation and date; establish their relationship before choosing which represents production. Never merge evidence from unrelated versions silently.

## Evidence layers

Keep each observation tied to the layer it came from, and do not let one layer stand in for another:

- Source code and configuration show what the site is set up to produce, not what is deployed.
- Generated build output shows what a build produces. A local build is not a deployment check.
- Live HTTP responses show status codes, headers, redirects, and delivered HTML at the observation time. A successful fetch by your tool is not proof of search-engine access.
- Rendered pages show the DOM after scripts run. Conclude that delivered content is absent only from rendering evidence.
- Search-engine reports show the engine's recorded state for the property, URL, and date they cover.

## Search and measurement evidence

Use supplied or authorized read-only Search Console evidence for the relevant property, exact URL, report type, and observation date. Separate the indexed report from the live test. The live test concerns potential indexability; it does not prove inclusion or Google's chosen canonical. Missing search results are not conclusive evidence of deindexing. Do not claim that a page is indexed without a search-engine report or another explicit source.

When Search Console evidence is unavailable, report the observed indexing signals: status codes, robots rules, meta robots and X-Robots-Tag, canonical declarations, sitemap membership, and internal links. List the indexing conclusions that remain unverified, such as inclusion in the index, the canonical Google selected, and the reasons for exclusion.

Use observed tool output for speed and Core Web Vitals. Distinguish lab measurements from field data, including device and observation period. Source-level risks are not measured performance failures. Do not infer aggregate website health from one URL.

Official reference: https://support.google.com/webmasters/answer/9012289?hl=en
