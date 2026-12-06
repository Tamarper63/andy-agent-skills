# Review domains and official source entry points

Open relevant current documentation during each review. These are research entry points, not a substitute for reading guidance or evidence of tool execution. If a page cannot be opened, continue the inspection the evidence supports and mark conclusions that depend on that guidance NOT VERIFIED. Apply domains conditionally to the actual site, assess them across the in-scope page types and templates, and distinguish eligibility requirements from improvements.

| Domain | Inspection focus |
| --- | --- |
| Crawling and index eligibility | Intended public/private scope, status codes, robots rules, meta robots and X-Robots-Tag where available, access restrictions, accidental staging settings, resource access. |
| URLs and canonicalization | URL clarity, canonical targets and consistency, duplicate URL variants, redirect chains/loops, migrations, sitemap membership and consistency with canonicals, stale or conflicting references. |
| Discovery and site structure | Crawlable internal links, reachability of each page type from navigation and index pages, links between related pages, pagination, broken destinations, descriptive anchors, disconnected page risks, shared root causes. |
| Content and on-page signals | Page purpose, stated search intent (or intent inferred from the page purpose, labeled as inferred), useful original content, specific titles and descriptions that are not duplicated across pages, a clear primary heading and a logically nested heading hierarchy, missing metadata on pages about to be published, duplication and misleading metadata. Do not invent keyword volumes or assert a universal word count. |
| Rendering | Source versus delivered HTML and rendered DOM, availability of main content/links/metadata, JavaScript routing, resource failures and lazy-loaded content when observable. |
| Structured data | Applicable page types and a clear page-type fit, visible-content consistency, syntax and required properties against current feature documentation. Separate schema vocabulary validity from Google feature eligibility. |
| Page experience | HTTPS, mobile presentation, intrusive overlays, content accessibility and observed performance; keep SEO review distinct from a full accessibility certification. |
| Images and video | Descriptive surrounding content and alternatives, resource discoverability, lazy loading, and applicable media search requirements. |
| International and specialist features | When applicable: language/region variants, hreflang, localized URLs, ecommerce/product variants, local-business or other supported search features. Fetch the specific official documentation before judging them. |
| Search performance and index reports | When available: relevant property/date/URL evidence, indexing reports and measured changes. Do not infer causality, backlinks, traffic, or search demand from source code. |

## Interpretation safeguards

- robots.txt controls crawling; a disallowed URL can still appear in the index. Do not prescribe robots blocking as a reliable removal method. Verify interactions with noindex before recommending changes. [R2]
- Canonical declarations and sitemap inclusion are signals, not proof of Google's selected canonical. Missing canonical markup is not automatically a blocker. [R3]
- JavaScript source omissions require rendering evidence before concluding that delivered content is absent. Crawling, rendering, and indexing are distinct stages. [R4]
- Correct structured data does not guarantee rich-result display. Do not recommend unsupported markup types or promise ranking gains. [R5]
- Assess page experience using available evidence; do not convert static code observations into Core Web Vitals measurements. [R6]
- Treat heading organization, title clarity, and metadata quality as context-sensitive checks. Do not assert “exactly one H1,” fixed character limits, or an SEO score as universal ranking requirements without applicable official support.
- Do not recommend removing intentional privacy, staging, or duplicate-content controls merely to increase the number of indexed URLs.

## Official references

Baseline references inspected during authoring on 2026-11-15; recheck applicability when using them.

- R1 — Google SEO Starter Guide: https://developers.google.com/search/docs/fundamentals/seo-starter-guide
- R2 — Google robots.txt introduction: https://developers.google.com/search/docs/crawling-indexing/robots/intro
- R3 — Google canonicalization: https://developers.google.com/search/docs/crawling-indexing/consolidate-duplicate-urls
- R4 — Google JavaScript SEO basics: https://developers.google.com/search/docs/crawling-indexing/javascript/javascript-seo-basics
- R5 — Google structured data guidelines: https://developers.google.com/search/docs/appearance/structured-data/sd-policies
- R6 — Google page experience: https://developers.google.com/search/docs/appearance/page-experience
- R7 — Search Console URL Inspection: https://support.google.com/webmasters/answer/9012289?hl=en

For domain-specific rules not covered by these entry points, locate and inspect the applicable official page. A referenced link is not a verified source until its relevant content has been read.
