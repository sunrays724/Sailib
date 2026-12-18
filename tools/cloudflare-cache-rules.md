# Cloudflare Cache Rules for pathofsai.com — ready to apply

Batch B (2026-12-17). **Not applied**: the stored Cloudflare token is
purge + zone-read only (settings calls return 403). Apply either in the
dashboard (**Caching → Cache Rules → Create rule**, "Custom filter
expression") in the order below, or mint a token with **Zone → Cache
Rules → Edit** (plus Zone → Zone → Read) for the pathofsai.com zone
and use the API JSON at the bottom.

Why: GitHub Pages serves everything with `Cache-Control: max-age=600`
and Cloudflare currently caches almost nothing, so a returning visitor
after 10 minutes re-downloads every asset. The site's `?v=` versioning
discipline makes long caching of versioned assets safe: a changed file
gets a new URL. Batch B versioned the last unversioned JS references
(devotees, photo index, quiz bank, home_split, books/read), so no
script URL is unversioned anymore.

Rule order matters: Cache Rules stack, and for a conflicting setting
the **last** matching rule wins — so broad rules first, specific last.

## Rule 1 — HTML stays fresh (≤10 min)
- Name: `HTML short TTL`
- Expression:
  ```
  (http.host eq "pathofsai.com" and (http.request.uri.path eq "/" or ends_with(http.request.uri.path, "/") or ends_with(http.request.uri.path, ".html")))
  ```
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Override origin → 600 seconds** (10 minutes)
- Browser TTL: **Override origin → 600 seconds**

## Rule 2 — Static images/fonts, 30 days
Covers unversioned images (photo thumbs, covers, atlas). Their URLs are
stable and content rarely changes; the post-publish purge clears the
edge when it does. Browser copies may lag up to 30 days after a rare
in-place image change — acceptable for thumbs/covers; anything that
must change instantly should get a `?v=` (Rule 3 then applies).
- Name: `Static media 30d`
- Expression:
  ```
  (http.host eq "pathofsai.com" and http.request.uri.path.extension in {"jpg" "jpeg" "png" "webp" "gif" "svg" "ico" "woff" "woff2"})
  ```
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Override origin → 2592000 seconds** (30 days)
- Browser TTL: **Override origin → 2592000 seconds** (30 days)

## Rule 3 — Versioned assets, 1 year immutable-by-URL
Site version params look like `?v202612161259` (no `=`). A changed
file always ships under a new `?v=`, so a year is safe.
- Name: `Versioned assets 1y`
- Expression:
  ```
  (http.host eq "pathofsai.com" and http.request.uri.query matches "^v[0-9]{8,}")
  ```
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Override origin → 31536000 seconds** (1 year)
- Browser TTL: **Override origin → 31536000 seconds** (1 year)

## Rule 4 — Unversioned JS/CSS/JSON, short (safety net)
Nothing should match this after Batch B, but if a future page adds an
unversioned script it must not inherit a long TTL from anywhere.
- Name: `Unversioned code short TTL`
- Expression:
  ```
  (http.host eq "pathofsai.com" and http.request.uri.path.extension in {"js" "css" "json"} and not http.request.uri.query matches "^v[0-9]{8,}")
  ```
- Cache eligibility: **Eligible for cache**
- Edge TTL: **Override origin → 86400 seconds** (1 day)
- Browser TTL: **Override origin → 3600 seconds** (1 hour)

## Rule 5 — `?fresh=` QA bypass (last, wins)
The site's fresh-param preserver appends `?fresh=<ts>` for QA; make
sure those requests always reach origin.
- Name: `Fresh param bypass`
- Expression:
  ```
  (http.host eq "pathofsai.com" and http.request.uri.query contains "fresh=")
  ```
- Cache eligibility: **Bypass cache**

## After applying
1. Purge everything once (existing purge script) so objects cached
   under the old 600s behaviour are re-fetched under the new rules.
2. Verify: `curl -sI https://pathofsai.com/assets/sailib-digest-items.js?v202612161259`
   twice — second response should show `cf-cache-status: HIT` and a
   long `cache-control`. Repeat for `/` (600s) and a photo thumb (30d).
3. Keep the publish routine unchanged: push → wait for Pages deploy →
   purge → `check_site.py --served`. The purge still matters for HTML
   and unversioned media; versioned assets self-invalidate by URL.

## API equivalent (needs Cache Rules Edit token)
Phase: `http_request_cache_settings`. One rule object per rule above:
```json
{
  "description": "Versioned assets 1y",
  "expression": "(http.host eq \"pathofsai.com\" and http.request.uri.query matches \"^v[0-9]{8,}\")",
  "action": "set_cache_settings",
  "action_parameters": {
    "cache": true,
    "edge_ttl":    { "mode": "override_origin", "default": 31536000 },
    "browser_ttl": { "mode": "override_origin", "default": 31536000 }
  }
}
```
Bypass rule: `"action_parameters": { "cache": false }`.
Create/replace via
`PUT /zones/{zone_id}/rulesets/phases/http_request_cache_settings/entrypoint`
with `{"rules": [ ...all five, in order... ]}` — note this replaces
the whole phase ruleset, so include any pre-existing cache rules.
