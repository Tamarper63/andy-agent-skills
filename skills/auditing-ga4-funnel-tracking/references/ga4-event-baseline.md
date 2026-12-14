# GA4 event baseline

The events to check first, and the official pages to read before recommending event names or parameters. Event names and parameters change: confirm each one on the current official page during the audit.

## Official sources

| Page | Use it for |
|---|---|
| [Recommended events (developer reference)](https://developers.google.com/analytics/devguides/collection/ga4/reference/events) | Event names and their parameters |
| [[GA4] Recommended events (Analytics Help)](https://support.google.com/analytics/answer/9267735) | Which recommended events apply to all properties and to each business type |
| [About events (Analytics Help)](https://support.google.com/analytics/answer/9322688) | The four event types: automatically collected, enhanced measurement, recommended, and custom; and key events |
| [Enhanced measurement events (Analytics Help)](https://support.google.com/analytics/answer/9216061) | Events the Google tag sends without code changes, and their parameters |
| [Monitor events in DebugView (Analytics Help)](https://support.google.com/analytics/answer/7201382) | Confirming that events reach GA4 |
| [Create or modify key events (Analytics Help)](https://support.google.com/analytics/answer/12844695) | Marking events as key events |

Recommended events are not sent automatically: the site or app must send them, with their prescribed parameters.

Enhanced measurement events need no code changes. They are turned on per web data stream, under Admin > Data collection and modification > Data streams > (the stream) > Enhanced measurement, and each option can be turned off: `page_view`, `scroll`, `click` (outbound links), `view_search_results` (site search, detected from a URL query parameter), `video_start`, `video_progress` and `video_complete` (embedded YouTube videos), `file_download`, `form_start`, and `form_submit`. Code and tag files do not show these events, so before reporting one of them as missing, check the stream setting, or report it as `NOT VERIFIED` when the setting is not available.

## Baseline actions

Check these actions when they exist in the flow. The event names are GA4 recommended events.

| Action | Recommended event |
|---|---|
| Internal search | `search`, or `view_search_results` from enhanced measurement when results pages use a search query parameter |
| Selecting content, such as a card or a related item | `select_content` |
| Sharing | `share` |
| Logging in | `login` |
| Signing up | `sign_up` |
| Submitting a lead form | `generate_lead` |
| Starting checkout | `begin_checkout` |
| Adding payment information | `add_payment_info` |
| Completing a purchase | `purchase` |

A product-specific action that none of these fits, such as copying a code sample, needs a custom event with a clear name and the parameters that identify the item.
