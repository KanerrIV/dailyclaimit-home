#!/usr/bin/env python3
"""Regenerate the static site from offers.json.

Usage:  python3 scripts/build.py
Writes index.html, category pages, legal pages, 404.html, sitemap.xml, robots.txt.
No dependencies beyond the Python 3 standard library. Commit the output.
"""
import json, os, sys, html, re, glob
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = "https://dailyclaimit.com"
CLARITY = "x6fjwt28zp"
CATS = {
    "sweepstakes": ("Sweepstakes", "💰", "Free-to-enter giveaways and cash sweepstakes from our partners."),
    "surveys-quizzes": ("Surveys & Quizzes", "📝", "Paid surveys, quizzes and reward apps that pay in cash or gift cards."),
    "free-stuff": ("Free Stuff", "🎁", "Free samples, product testing and freebie offers."),
}
SWEEPS_NOTE = "No purchase necessary. See official rules on offer page."
REQUIRED = ["id", "title", "category", "description", "cta", "url", "network", "active", "added"]
e = lambda s: html.escape(str(s or ""), quote=True)


# Categories with at least one active offer (set in main()). Nav, footer and homepage
# category cards only show these, so empty categories are hidden automatically.
LIVE_CATS = set(CATS)


def live_cats():
    return [(k, v) for k, v in CATS.items() if k in LIVE_CATS]


def load_offers():
    with open(os.path.join(ROOT, "offers.json"), encoding="utf-8") as f:
        data = json.load(f)
    offers, ids, s1s = data["offers"], set(), set()
    for o in offers:
        missing = [k for k in REQUIRED if k not in o]
        if missing: sys.exit(f"offer {o.get('id')} missing {missing}")
        if o["category"] not in CATS: sys.exit(f"offer {o['id']} bad category {o['category']}")
        if o["id"] in ids: sys.exit(f"duplicate id {o['id']}")
        ids.add(o["id"])
        s1 = [p.split("=", 1)[1] for p in o["url"].split("?", 1)[-1].split("&") if p.startswith(("s1=", "subId1="))]
        if not s1: sys.exit(f"offer {o['id']} url has no s1/subId1 subID")
        if s1[0] in s1s: sys.exit(f"duplicate s1 {s1[0]}")
        s1s.add(s1[0])
        # allowed_traffic / restrictions are compliance notes (see README.md). This site is
        # Contextual traffic (text links + cards), so an active offer must allow Contextual.
        if o["active"] and "Contextual" not in o.get("allowed_traffic", ["Contextual"]):
            sys.exit(f"offer {o['id']} is active but allowed_traffic excludes Contextual")
        if o.get("banner"): check_banner(o)
    return [o for o in offers if o["active"]]


def check_banner(o):
    """Banner-only offers (network allows banners, no text links): rendered as the official
    image, unaltered, linking to the click URL whose c= is the banner id. See README.md."""
    b = o["banner"]
    miss = [k for k in ("id", "image", "width", "height", "alt") if not b.get(k)]
    if miss: sys.exit(f"offer {o['id']} banner missing {miss}")
    c = re.search(r"[?&]c=([^&]*)", o["url"])
    if not c or c.group(1) != str(b["id"]): sys.exit(f"offer {o['id']} url c= must be banner id {b['id']}")
    if not b["image"].startswith("/assets/"): sys.exit(f"offer {o['id']} banner image must be self-hosted under /assets/")
    if o["active"] and not os.path.isfile(os.path.join(ROOT, b["image"].lstrip("/"))):
        sys.exit(f"offer {o['id']} banner image {b['image']} not found")


def is_banner(o): return bool(o.get("banner"))


# ---- Per-placement sub-ID tracking -------------------------------------------------------
# Every rendered offer link gets its s1 (MaxBounty) / subId1 (Impact) value rewritten to
#   dc_<page>_<placement>_<offer>   (lowercase [a-z0-9_], <= 50 chars)
# offers.json keeps its base URLs (and the s1/subId1 validator above still checks them).
# All tags used in a build are written to the table in README.md.
PLACEMENTS = ("top", "mid", "end", "card", "home", "cat", "kit", "banner")
PAGE_SHORT = {
    "home": "home", "sweepstakes": "sweeps", "surveys-quizzes": "surveys", "free-stuff": "free",
    "how-to-make-money-with-paid-quizzes": "paidquiz", "are-paid-quizzes-legit": "quizlegit",
    "legit-paid-survey-sites": "surveysites", "rewards-apps-extra-money": "rewardsapps",
    "rewards-sites-compared": "rewardscmp", "free-samples-legitimately": "freesamples",
    "best-free-stuff-categories": "freecats", "product-testing-programs-explained": "prodtest",
    "beginners-guide-daily-sweepstakes": "sweepsbegin", "how-online-sweepstakes-work": "sweepswork",
    "spot-fake-sweepstakes-scams": "sweepsscams", "sweepstakes-taxes-us": "sweepstax",
    "protect-privacy-giveaways": "privacy", "how-long-to-cash-out-survey-sites": "cashout",
    "what-happens-if-you-win-sweepstakes": "winclaim", "why-you-get-screened-out-of-surveys": "screenout",
    "are-game-apps-that-pay-legit": "gameapps", "make-money-answering-questions-online": "answerq",
    "gift-card-rewards-redeem-safely": "giftcards",
    "receipt-scanning-apps-explained": "receipts", "what-survey-sites-do-with-your-data": "surveydata",
    "starter-kit-pdf": "pdf",
    "start-surveys2cash": "starts2c", "start-bigcash": "startbc",
}
TAG_RE = re.compile(r"^[a-z0-9_]{1,50}$")
TAGS = {}  # tag -> (page key, placement, offer id)


def page_short(key):
    if key in PAGE_SHORT: return PAGE_SHORT[key]
    short = re.sub(r"[^a-z0-9]", "", key.lower())[:12]
    if short in PAGE_SHORT.values(): sys.exit(f"page short {short} for {key} collides; add it to PAGE_SHORT")
    return short


def make_tag(page_key, placement, offer_id):
    if placement not in PLACEMENTS: sys.exit(f"bad placement {placement}")
    tag = f"dc_{page_short(page_key)}_{placement}_{offer_id}"
    if not TAG_RE.match(tag): sys.exit(f"bad tag {tag!r} (must be [a-z0-9_], <=50 chars)")
    prev = TAGS.setdefault(tag, (page_key, placement, offer_id))
    if prev != (page_key, placement, offer_id): sys.exit(f"tag collision {tag}: {prev}")
    return tag


def tag_url(url, tag):
    new, n = re.subn(r"([?&](?:s1|subId1)=)[^&]*", lambda m: m.group(1) + tag, url, count=1)
    if n != 1: sys.exit(f"cannot tag url {url}")
    return new


def offer_url(o, page_key, placement):
    return tag_url(o["url"], make_tag(page_key, placement, o["id"]))


CTA_ORDER = ["surveys2cash", "bigcash", "inboxdollars", "swagbucks"]


def cta_offers(offers):
    items = [o for o in offers if o["category"] == "surveys-quizzes" and not is_banner(o)]
    return sorted(items, key=lambda o: (CTA_ORDER.index(o["id"]) if o["id"] in CTA_ORDER else 99, o["id"]))


def offer_attrs(o):
    """data-offer on MaxBounty outbound links (read by the s1 sub-ID script, SUBID_JS)."""
    return f' data-offer="{e(o["id"])}"' if o.get("network") == "maxbounty" else ""


# Bridge pages (/start/<offer>/) for offers that have one.
BRIDGES = {"surveys2cash": "/start/surveys2cash/", "bigcash": "/start/bigcash/"}

# One primary offer per guide, matched to the guide's topic (Kane, Dec 3). Guides whose own
# category has no active offers point to a bridge page instead (internal link, no affiliate URL).
GUIDE_PRIMARY = {
    "are-game-apps-that-pay-legit": "bigcash", "are-paid-quizzes-legit": "surveys2cash",
    "gift-card-rewards-redeem-safely": "bigcash", "how-long-to-cash-out-survey-sites": "bigcash",
    "how-to-make-money-with-paid-quizzes": "surveys2cash", "legit-paid-survey-sites": "surveys2cash",
    "make-money-answering-questions-online": "surveys2cash", "receipt-scanning-apps-explained": "inboxdollars",
    "rewards-apps-extra-money": "bigcash", "rewards-sites-compared": "surveys2cash",
    "why-you-get-screened-out-of-surveys": "surveys2cash", "what-survey-sites-do-with-your-data": "surveys2cash",
}
PRIMARY_HEAD = {"surveys2cash": "Want a paid survey site you can join in one quick form?",
                "bigcash": "Want to test a rewards app with a low first cash-out?",
                "inboxdollars": "Want a rewards site that shows your balance in cash?"}


def primary_offer(offers, page_key):
    by_id = {o["id"]: o for o in offers}
    return by_id.get(GUIDE_PRIMARY.get(page_key, ""))


def primary_box(offers, page_key, g=None):
    """Above-the-fold CTA box featuring one primary offer."""
    o = primary_offer(offers, page_key)
    if not o:
        if (g or {}).get("category") == "surveys-quizzes": return ""
        return ('<div class="start-box primary-box">\n<p class="start-box-label">Looking for something that pays now?</p>\n'
                '<p class="primary-reason">Paid surveys are the quickest place to start. Here\'s what to expect before you join one.</p>\n'
                '<p class="start-row"><a class="start-btn" href="/start/surveys2cash/">See the 1-page survey signup →</a></p>\n</div>')
    btn = (f'<a class="start-btn" href="{e(offer_url(o, page_key, "top"))}" rel="sponsored nofollow noopener" '
           f'target="_blank"{offer_attrs(o)}>{e(o["cta"])} →</a>')
    more = (f' <a class="primary-more" href="{BRIDGES[o["id"]]}">What to expect first</a>' if o["id"] in BRIDGES else "")
    tip = f'<p class="card-tip">{e(o["tip"])}</p>' if o.get("tip") else ""
    return (f'<div class="start-box primary-box">\n<p class="start-box-label">{e(PRIMARY_HEAD.get(o["id"], "Start here"))}</p>\n'
            f'<p class="primary-reason">{e(o.get("reason", o["description"]))}</p>\n'
            f'<p class="start-row">{btn}{more}</p>{tip}\n</div>')


def cta_box(offers, page_key, kind, heading=""):
    """Guide CTA markers. top: rendered by primary_box above the fold instead (returns "").
    mid / end: one button for the guide's primary offer (no rows of equal-weight buttons)."""
    if kind == "top": return ""
    o = primary_offer(offers, page_key)
    items = [o] if o else []
    if not items: return ""
    a = lambda o, label: (f'<a class="start-btn" href="{e(offer_url(o, page_key, kind))}" '
                          f'rel="sponsored nofollow noopener" target="_blank"{offer_attrs(o)}>{e(label)} →</a>')
    if kind == "top":
        lis = "".join(f'<li>{a(o, o["cta"])}<span>{e(o.get("reason", o["description"]))}</span></li>' for o in items)
        return (f'<div class="start-box">\n<p class="start-box-label">{heading or "⚡ Start here: pick one or two"}</p>\n'
                f'<ul class="start-list">{lis}</ul>\n</div>')
    label = lambda o: o["cta"]
    btns = " ".join(a(o, label(o)) for o in items)
    default = "Ready to try it?" if kind == "mid" else "Ready to get started?"
    return (f'<div class="start-box start-box-{kind}">\n<p class="start-box-label">{heading or default}</p>\n'
            f'<p class="start-row">{btns}</p>\n</div>')


def kit_links(offers):
    """(offer, tagged url) pairs for the Starter Kit PDF (scripts/build_starter_kit.py)."""
    return [(o, offer_url(o, "starter-kit-pdf", "kit")) for o in cta_offers(offers)]


def write_tag_table():
    rows = "".join(f"| `{t}` | {p} | {pl} | {o} |\n" for t, (p, pl, o) in sorted(TAGS.items(), key=lambda kv: (kv[1][0], PLACEMENTS.index(kv[1][1]), kv[1][2])))
    table = ("<!-- TAGS:START (generated by scripts/build.py; do not edit) -->\n"
             "| s1 / subId1 tag | Page | Placement | Offer |\n|---|---|---|---|\n" + rows + "<!-- TAGS:END -->")
    p = os.path.join(ROOT, "README.md")
    s = open(p, encoding="utf-8").read()
    s = re.sub(r"<!-- TAGS:START.*?<!-- TAGS:END -->", lambda m: table, s, flags=re.S) if "<!-- TAGS:START" in s else s.rstrip() + "\n\n" + table + "\n"
    open(p, "w", encoding="utf-8").write(s)
    print("wrote README.md tag table", len(TAGS), "tags")


def banner_card(o, page_key):
    """Banner-only offer: the official creative is the only offer link (no text CTA)."""
    b = o["banner"]
    out = (f'<div class="offer-card offer-card-banner" data-offer-id="{e(o["id"])}">'
           f'<a class="banner-link" href="{e(offer_url(o, page_key, "banner"))}" rel="sponsored nofollow noopener" target="_blank"{offer_attrs(o)}>'
           f'<img class="offer-banner" src="{e(b["image"])}" width="{int(b["width"])}" height="{int(b["height"])}" alt="{e(b["alt"])}" loading="lazy" /></a>'
           f'<div class="card-body"><h3 class="card-title">{e(o["title"])}</h3><div class="card-desc">{e(o["description"])}</div>')
    if o["category"] == "sweepstakes":
        rules = (f' <a href="{e(o["rules_url"])}" rel="nofollow noopener" target="_blank">Official rules</a>.'
                 if o.get("rules_url") else " See official rules on offer page.")
        out += f'<p class="card-legal">No purchase necessary.{rules}</p>'
    return out + '</div></div>'


def card(o, page_key, placement):
    if is_banner(o): return banner_card(o, page_key)
    label, icon, _ = CATS[o["category"]]
    c = e(o["category"])
    out = (f'<div class="offer-card" data-offer-id="{e(o["id"])}">'
           f'<div class="card-visual card-visual-{c}">{icon}<div class="card-tag tag-{c}">{e(label)}</div></div>'
           f'<div class="card-body"><h3 class="card-title">{e(o["title"])}</h3>')
    if o.get("payout_note"): out += f'<div class="card-payout">{e(o["payout_note"])}</div>'
    out += (f'<div class="card-desc">{e(o["description"])}</div>'
            f'<a href="{e(offer_url(o, page_key, placement))}" class="card-cta cta-{c}" rel="sponsored nofollow noopener" target="_blank"{offer_attrs(o)}>{e(o["cta"])} →</a>')
    if o.get("tip"): out += f'<p class="card-tip">{e(o["tip"])}</p>'
    if o["category"] == "sweepstakes": out += f'<p class="card-legal">{SWEEPS_NOTE}</p>'
    out += '</div></div>'
    return out


# Site rule: disclosures/disclaimers appear only at the bottom of the page, just above the footer.
# No banners above content and no per-card/per-button disclosure lines. Links keep rel="sponsored".
# Exception: SWEEPS_NOTE stays on sweepstakes offer cards (legal requirement).
DISCLOSURE_TEXT = ('<strong>Disclosure:</strong> Some links on this page are affiliate links. If you sign up through them, '
                   'DailyClaimIt may earn a commission at no cost to you. Rewards and earnings vary. '
                   '<a href="/disclosure/">See our full disclosure</a>.')


def disclosure_block(extra=""):
    extra_html = f"<p>{extra}</p>" if extra else ""
    return ('\n  <aside class="disclosure-block" aria-label="Affiliate disclosure">'
            f'<p>{DISCLOSURE_TEXT}</p>{extra_html}</aside>')


def grid(items, page_key, placement, category=None, limit=0, banners=False):
    attrs = f' data-category="{category}"' if category else ""
    if banners: attrs += " data-banners"  # site.js renders banner-only offers only in these grids
    else: items = [o for o in items if not is_banner(o)]
    attrs += f' data-tag="dc_{page_short(page_key)}_{placement}"'  # site.js re-renders cards with the same tags
    if limit: attrs += f' data-limit="{limit}"'
    if limit: items = items[:limit]
    inner = "".join(card(o, page_key, placement) for o in items) or '<p class="empty-note">No open offers in this category right now. Check back soon.</p>'
    return f'<div class="offer-grid" data-offers{attrs}>{inner}</div>'


# Email signups (Daily Drop + Starter Kit) are hidden until the mailing address and welcome
# sequence are ready (Kane, Dec 3). Set True to bring both boxes back.
SIGNUPS_ENABLED = False


def email_block(source):
    if not SIGNUPS_ENABLED: return ""
    return f'''
  <section class="email-capture" id="daily-drop">
    <div class="email-capture-inner">
      <div class="email-capture-eyebrow">✉️ The Daily Drop</div>
      <h2>Get new <span>freebies &amp;&nbsp;giveaways</span> in your inbox</h2>
      <p class="email-capture-sub">We email a hand-picked freebie, giveaway, or reward offer. Free to join, unsubscribe any time.</p>
      <form class="email-form" id="email-form" data-source="{source}" novalidate>
        <label for="email-input" class="sr-only">Email address</label>
        <input type="email" id="email-input" name="email" placeholder="your@email.com" autocomplete="email" required />
        <button type="submit" id="email-submit-btn">Send Me Freebies →</button>
      </form>
      <div class="email-error" id="email-error" role="alert">Please enter a valid email address.</div>
      <div class="email-confirm" id="email-confirm" role="status">
        <span class="email-confirm-icon">✓</span><span>Thanks! Check your inbox.</span>
      </div>
      <p class="email-consent">By subscribing you agree to receive emails from DailyClaimIt, which may include sponsored offers. See our <a href="/privacy/">Privacy Policy</a>. Unsubscribe any time.</p>
    </div>
  </section>'''


KIT_PDF = "/downloads/paid-quiz-survey-starter-kit.pdf"  # built by scripts/build_starter_kit.py


def kit_block(placement):
    # Lead magnet signup. Same Apps Script/Sheets mechanism as the Daily Drop form (assets/site.js);
    # the sheet's source column receives "dailyclaimit-starter_kit-<placement>".
    if not SIGNUPS_ENABLED: return ""
    fid = f"kit-email-{placement}"
    return f'''
  <section class="kit-box" id="starter-kit">
    <div class="kit-inner">
      <div class="email-capture-eyebrow">📋 Free download</div>
      <p class="kit-title">Get the free <span>Paid Quiz &amp; Survey Starter Kit</span></p>
      <p class="kit-sub">A 2-page printable checklist: the daily routine, mistakes that cost you rewards, red flags, and where to start.</p>
      <form class="email-form kit-form" data-source="starter_kit-{placement}" novalidate>
        <label for="{fid}" class="sr-only">Email address</label>
        <input type="email" id="{fid}" name="email" placeholder="your@email.com" autocomplete="email" required />
        <button type="submit">Get the Free Kit →</button>
      </form>
      <div class="email-error" role="alert">Please enter a valid email address.</div>
      <div class="kit-thanks" role="status" hidden>
        <p class="kit-thanks-title"><span class="email-confirm-icon">✓</span> You're in! Your starter kit is ready.</p>
        <a class="kit-download" href="{KIT_PDF}" download="DailyClaimIt-Paid-Quiz-Survey-Starter-Kit.pdf" target="_blank" rel="noopener">⬇ Download the Starter Kit (PDF)</a>
      </div>
      <p class="email-consent">By subscribing you agree to receive emails from DailyClaimIt, which may include sponsored offers. See our <a href="/privacy/">Privacy Policy</a>. Unsubscribe any time.</p>
    </div>
  </section>'''


# Kane's s1 sub-ID script (Dec 3): on pages with offer links, every a[data-offer] gets
# s1=<utm_source>_<utm_content> (e.g. pinterest_s2c_noapp_01; "direct_none" without UTMs).
# Addition: the build-time placement tag already in s1 (dc_<page>_<placement>_<offer>) is
# kept in s2 so per-placement data isn't lost. Exposed as window.dcSubId so site.js can
# re-apply it after re-rendering offer cards from offers.json. Clarity gets a custom event
# too (no GA4 on the site, so the gtag call is a no-op unless GA4 is added later).
SUBID_JS = '''  <script>
(function() {
  var params = new URLSearchParams(window.location.search);
  var src = (params.get('utm_source') || 'direct').replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 12);
  var cnt = (params.get('utm_content') || 'none').replace(/[^a-zA-Z0-9_-]/g, '').slice(0, 30);
  var subId = (src + '_' + cnt).slice(0, 48);

  window.dcSubId = function() {
    document.querySelectorAll('a[data-offer]').forEach(function(link) {
      try {
        var url = new URL(link.href);
        var prev = url.searchParams.get('s1');
        if (prev && prev !== subId && !url.searchParams.has('s2')) url.searchParams.set('s2', prev);
        url.searchParams.set('s1', subId);
        link.href = url.toString();
      } catch (e) {}

      if (link.getAttribute('data-subid-bound')) return;
      link.setAttribute('data-subid-bound', '1');
      link.addEventListener('click', function() {
        if (typeof gtag === 'function') {
          gtag('event', 'outbound_offer_click', {
            offer_name: link.getAttribute('data-offer'),
            traffic_source: src,
            content_angle: cnt,
            sub_id: subId
          });
        }
        if (typeof clarity === 'function') {
          try { clarity('event', 'offer_click_' + link.getAttribute('data-offer')); clarity('set', 'sub_id', subId); } catch (e) {}
        }
      });
    });
  };
  window.dcSubId();
})();
</script>
'''


def page(path, title, desc, body, current=None, noindex=False, head_extra="", og_type="website", disclose=False, disclose_extra=""):
    canonical = SITE + path
    nav = "".join(
        f'<a class="nl" href="/{k}/"{" aria-current=\"page\"" if current == k else ""}>{e(v[0])}</a>'
        for k, v in live_cats())
    nav += f'<a class="nl" href="/guides/"{" aria-current=\"page\"" if current == "guides" else ""}>Guides</a>'
    og_img = "" if "og:image" in head_extra else '\n  <meta property="og:image" content="https://dailyclaimit.com/assets/logo-full.png" />'
    robots = '\n  <meta name="robots" content="noindex" />' if noindex else ""
    return f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta name="impact-site-verification" value="2bfb9a7f-0743-4772-bbd6-8b48c01298c2">
<meta name="p:domain_verify" content="36e69989807e6a2d329cbec363cc1277"/>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{e(title)}</title>
  <meta name="description" content="{e(desc)}" />{robots}
  <link rel="canonical" href="{canonical}" />
  <meta property="og:site_name" content="DailyClaimIt" />
  <meta property="og:title" content="{e(title)}" />
  <meta property="og:description" content="{e(desc)}" />
  <meta property="og:type" content="{og_type}" />
  <meta property="og:url" content="{canonical}" />
  <meta name="twitter:card" content="summary" />
  <meta name="theme-color" content="#F7F5F0" />
  <script defer src="https://www.clarity.ms/tag/{CLARITY}"></script>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link rel="preload" as="style" href="https://fonts.googleapis.com/css2?family=Syne:wght@700;800&family=Inter:wght@400;500;600&display=swap" onload="this.onload=null;this.rel='stylesheet'" />
  <noscript><link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Syne:wght@700;800&family=Inter:wght@400;500;600&display=swap" /></noscript>
  <link rel="icon" type="image/png" sizes="32x32" href="/assets/favicon-32.png" />
  <link rel="icon" type="image/png" sizes="512x512" href="/assets/favicon.png" />
  <link rel="apple-touch-icon" href="/assets/apple-touch-icon.png" />
  <link rel="stylesheet" href="/assets/site.css" />{head_extra}{og_img}
</head>
<body>
  <nav>
    <a href="/" class="nav-logo"><img src="/assets/logo.png" alt="DailyClaimIt" width="215" height="44" /></a>
    <div class="nav-links">{nav}<a href="/#offers" class="nav-pill"><span class="nav-dot"></span>Today's Offers</a></div>
  </nav>
{body}{disclosure_block(disclose_extra) if disclose else ''}
  <footer>
    <div class="footer-logo">daily<span>claim</span>it</div>
    <p>
      {"".join(f'<a href="/{k}/">{e(v[0])}</a> &nbsp;|&nbsp; ' for k, v in live_cats())}<a href="/guides/">Guides</a>
    </p>
    <p>
      <a href="/about/">About</a> &nbsp;|&nbsp;
      <a href="/disclosure/">Affiliate Disclosure</a> &nbsp;|&nbsp;
      <a href="/privacy/">Privacy Policy</a> &nbsp;|&nbsp;
      <a href="/terms/">Terms</a> &nbsp;|&nbsp;
      <a href="/contact/">Contact</a>
    </p>
    <p style="margin-top:8px;">© {date.today().year} DailyClaimIt &nbsp;·&nbsp; DailyClaimIt lists third-party offers and may earn a commission when you complete them. We are not the sponsor of any sweepstakes or offer. See individual offer terms for full details.</p>
  </footer>
{SUBID_JS if ('data-offer=' in body or 'data-offers' in body) else ''}  <script src="/assets/site.js" defer></script>
</body>
</html>
'''


def home(offers):
    featured = [o for o in offers if o.get("featured") and not is_banner(o)] or [o for o in offers if not is_banner(o)]
    cats = "".join(
        f'<a class="cat-card" href="/{k}/"><div class="ci">{v[1]}</div><h3>{e(v[0])}</h3>'
        f'<p>{e(v[2])}</p></a>' for k, v in live_cats())
    body = f'''
  <section class="hero">
    <div class="hero-text">
      <div class="hero-kicker"><span class="kicker-icon">🎁</span>Offers reviewed &amp; updated regularly</div>
      <h1>Your daily<br><span class="accent">rewards</span><br><span class="accent-green">drop.</span></h1>
      <p class="hero-body">Paid surveys, quizzes and rewards apps — collected in one place. Every listing links to the partner's own page and terms.</p>
      <div class="hero-actions">
        <a href="#offers" class="btn-primary">Browse Today's Offers →</a>
        <a href="/start/surveys2cash/" class="btn-ghost">New to paid surveys? Start here →</a>
      </div>
    </div>
    <div class="hero-visual">
      <div class="stat-ring">
        <div class="stat-ring-inner">
          <div class="stat-number">$0</div>
          <div class="stat-label">to use DailyClaimIt</div>
        </div>
      </div>
      <div class="float-badge badge-a"><span class="badge-dot" style="background:var(--green)"></span>Free to join</div>
      <div class="float-badge badge-b">📝 Surveys &amp; rewards apps</div>
      <div class="float-badge badge-c"><span class="badge-dot" style="background:var(--gold)"></span>Offers vetted daily</div>
    </div>
  </section>

  <section class="offers" id="offers">
    <div class="offers-header">
      <div>
        <div class="section-label">Featured</div>
        <h2 class="offers-title">Today's <span>featured</span> offers</h2>
      </div>
    </div>
    {grid(featured, "home", "home", limit=6)}
  </section>

  <section class="how" id="categories">
    <div class="how-inner">
      <div class="section-label">Browse by category</div>
      <div class="cat-grid">{cats}</div>
    </div>
  </section>
{guides_section(load_guides()[:6])}
{email_block("homepage")}

  <section class="how" id="how">
    <div class="how-inner">
      <div class="section-label">How DailyClaimIt works</div>
      <div class="how-steps">
        <div class="how-step"><div class="step-num">01</div><div class="step-title">Browse open offers</div><div class="step-body">We list active paid survey, quiz and rewards app offers from partner networks.</div></div>
        <div class="how-step"><div class="step-num">02</div><div class="step-title">Read the partner's terms</div><div class="step-body">Each offer opens on the partner's site. Eligibility, requirements and official rules are set by them.</div></div>
        <div class="how-step"><div class="step-num">03</div><div class="step-title">Complete the offer</div><div class="step-body">Follow the offer instructions. Rewards are provided by the offer sponsor, not DailyClaimIt.</div></div>
      </div>
    </div>
  </section>

  <div class="trust-strip">
    <div class="trust-inner">
      <div class="trust-item"><div class="trust-icon">🆓</div><span>Free to join</span></div>
      <div class="trust-item"><div class="trust-icon">✅</div><span>Offers vetted daily</span></div>
      <div class="trust-item"><div class="trust-icon">🔗</div><span>Links go to official partner pages</span></div>
      <div class="trust-item"><div class="trust-icon"><svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="#A8832A" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.01"/></svg></div><span><a href="/disclosure/" style="color:inherit">Affiliate relationships disclosed</a></span></div>
    </div>
  </div>
'''
    return page("/", "DailyClaimIt — Paid Surveys, Quizzes & Rewards Apps",
                "Browse paid surveys, quizzes and rewards app offers in one place. Free to use; offers are from affiliate partners.",
                body, disclose=True)


BEFORE_YOU_ENTER = '''
  <section class="guide-links" aria-labelledby="before-you-enter">
    <h2 id="before-you-enter">Before you enter</h2>
    <ul>
      <li><a href="/guides/how-online-sweepstakes-work/">What "No Purchase Necessary" means and how to read official rules</a>: why you never have to buy anything to enter, and how the free entry method works.</li>
      <li><a href="/guides/sweepstakes-taxes-us/">How sweepstakes winnings are taxed in the US</a>: fair market value, Form 1099-MISC, and state taxes on prizes.</li>
    </ul>
  </section>'''


def category(slug, offers):
    label, icon, blurb = CATS[slug]
    items = [o for o in offers if o["category"] == slug]
    extra = (f'{SWEEPS_NOTE} Sweepstakes are run by their sponsors; odds, eligibility and prizes are set in each sponsor\'s official rules.'
             if slug == "sweepstakes" else "")
    body = f'''
  <header class="page-head page-head-compact">
    <div class="section-label">{icon} Category</div>
    <h1>{e(label)}</h1>
  </header>
  <section class="offers" style="padding-top:20px">
    {grid(items, slug, "cat", category=slug, banners=True)}
    <p class="cat-intro">{e(blurb)} Every listing opens the partner's own page, where their terms apply.</p>
  </section>{BEFORE_YOU_ENTER if slug == "sweepstakes" else ""}
{kit_block(slug) if slug == "surveys-quizzes" else ""}
{email_block(slug)}
'''
    titles = {
        "sweepstakes": ("Free Sweepstakes & Giveaways to Enter | DailyClaimIt",
                        "Enter free sweepstakes and cash giveaways from our partners. No purchase necessary; see official rules on each offer page."),
        "surveys-quizzes": ("Paid Surveys & Quizzes for Cash and Gift Cards | DailyClaimIt",
                            "Find paid surveys, quizzes and reward apps that pay in cash or gift cards. Requirements vary by offer."),
        "free-stuff": ("Free Stuff, Samples & Product Testing Offers | DailyClaimIt",
                       "Free samples, product testing and freebie offers from our partners. Availability and eligibility vary."),
    }
    t, d = titles[slug]
    return page(f"/{slug}/", t, d, body, current=slug, disclose=True, disclose_extra=extra)





def legal(path, title, desc, h1, content, dated=True):
    body = f'''
  <main class="prose">
    <h1>{h1}</h1>
    {f'<p class="updated">Last updated: {date.today().strftime("%B %-d, %Y")}</p>' if dated else ""}
    {content}
  </main>
'''
    return page(path, title, desc, body)


DISCLOSURE = '''
<p><strong>DailyClaimIt is an affiliate site.</strong> We earn commissions when users complete offers listed on this site. In plain terms: if you click an offer and then sign up, enter, complete a survey, or take another qualifying action, the advertiser (through an affiliate network such as MaxBounty or Glitchy) may pay us. This costs you nothing extra.</p>
<h2>How this affects what you see</h2>
<p>Every offer on DailyClaimIt is a sponsored/affiliate link, and links are marked as sponsored. Compensation may influence which offers we list and where they appear. We try to list only offers that look legitimate and clearly explain their requirements, but we do not guarantee any offer, prize, or reward.</p>
<h2>Who provides the offer</h2>
<p>Offers, sweepstakes, surveys and free products are provided by third-party advertisers, not by DailyClaimIt. Each offer's eligibility rules, official rules, privacy policy and terms are set by the advertiser and shown on their page. Sweepstakes: no purchase necessary; see official rules on the offer page.</p>
<h2>Questions</h2>
<p>Contact us at <a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a>.</p>
<p>This disclosure is provided in line with the U.S. Federal Trade Commission's Endorsement Guides (16 CFR Part 255).</p>
'''

PRIVACY = '''
<p>This policy explains what information DailyClaimIt ("we", "us") collects on dailyclaimit.com and how it is used.</p>
<h2>Information we collect</h2>
<ul>
<li><strong>Email address</strong> — only if you subscribe to our email list. It is sent to and stored in a Google Sheet via Google Apps Script, with the time and the page you signed up from.</li>
<li><strong>Usage data</strong> — we use Microsoft Clarity to understand how visitors use the site. Clarity collects device and browser information, pages viewed, clicks, scrolls and session recordings, and uses cookies or similar technology. See the <a href="https://privacy.microsoft.com/privacystatement" rel="noopener" target="_blank">Microsoft Privacy Statement</a>.</li>
<li><strong>Hosting and security data</strong> — our hosting and CDN providers (GitHub Pages and Cloudflare) may process IP addresses and request logs to deliver and protect the site.</li>
</ul>
<h2>Affiliate partners</h2>
<p>Offers on this site are affiliate links through networks such as MaxBounty and Glitchy. When you click an offer you leave DailyClaimIt; the network and advertiser may set cookies and record your click (including a tracking ID that tells them the click came from us). Any information you submit on an advertiser's page is governed by <em>their</em> privacy policy, not ours. We do not receive the personal information you give to advertisers; we may receive aggregated reports of clicks and completed offers.</p>
<h2>How we use information</h2>
<ul><li>To send the emails you signed up for, which may include sponsored offers.</li><li>To understand and improve the site.</li><li>To track affiliate performance.</li></ul>
<h2>Sharing</h2>
<p><strong>We never sell or share your email address.</strong> It is stored only with the service provider we use to run our email list (Google) and is not given to advertisers or affiliate partners. Affiliate partners and advertisers receive personal information only if you submit it yourself on their offer page. We may disclose information where required by law.</p>
<h2>Your choices</h2>
<p>You can unsubscribe from emails at any time using the link in any email or by writing to us. You can ask us to delete your email address by contacting <a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a>. You can block cookies in your browser settings. Depending on where you live (for example California or the EU/UK), you may have additional rights to access, correct or delete your data.</p>
<h2>Children</h2>
<p>This site is not directed to children under 13 (and many offers require users to be 18+). We do not knowingly collect information from children.</p>
<h2>Changes</h2>
<p>We may update this policy; the date above shows the latest version.</p>
<h2>Contact</h2>
<p><a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a></p>
'''

TERMS = '''
<p>By using dailyclaimit.com (the "Site") you agree to these terms.</p>
<h2>What the Site is</h2>
<p>DailyClaimIt is a directory of third-party offers, including sweepstakes, paid surveys and quizzes, and free product offers. We do not run, sponsor, or fulfill any of the offers listed. We earn commissions from affiliate partners when users complete offers (see our <a href="/disclosure/">Affiliate Disclosure</a>).</p>
<h2>Third-party offers</h2>
<p>Each offer is provided by a third-party advertiser and is subject to that advertiser's own terms, official rules, eligibility requirements and privacy policy. Offers may change, end, or be unavailable in your area without notice. Prizes, rewards and products are the responsibility of the advertiser. Sweepstakes: no purchase necessary; see official rules on the offer page.</p>
<h2>No guarantees</h2>
<p>The Site is provided "as is". We do not guarantee that any offer is available, accurate, or that you will qualify for or receive any reward. Information on the Site is for general informational purposes only.</p>
<h2>Limitation of liability</h2>
<p>To the fullest extent permitted by law, DailyClaimIt is not liable for any loss or damage arising from your use of the Site or of any third-party offer.</p>
<h2>Email list</h2>
<p>If you subscribe, you agree to receive emails that may include sponsored offers. You can unsubscribe at any time.</p>
<h2>Eligibility</h2>
<p>Many offers are limited to U.S. residents aged 18 or older. You are responsible for checking each offer's eligibility.</p>
<h2>Changes</h2>
<p>We may update these terms at any time. Continued use of the Site means you accept the updated terms.</p>
<h2>Contact</h2>
<p><a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a></p>
'''


GUIDE_DATE = "2026-10-15"


def load_guides():
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "content", "guides", "*.html"))):
        raw = open(f, encoding="utf-8").read()
        m = re.match(r"<!--(\{.*?\})-->\n", raw, re.S)
        if not m: sys.exit(f"{f}: missing front matter")
        meta = json.loads(m.group(1)); meta["slug"] = os.path.basename(f)[:-5]; meta["body"] = raw[m.end():]
        out.append(meta)
    order = ["legit-paid-survey-sites", "spot-fake-sweepstakes-scams", "how-online-sweepstakes-work",
             "free-samples-legitimately", "rewards-apps-extra-money", "sweepstakes-taxes-us"]
    out.sort(key=lambda g: (order.index(g["slug"]) if g["slug"] in order else 99, g["slug"]))
    return out


def guide_card(g):
    label, icon, _ = CATS[g["category"]]
    return (f'<a class="cat-card" href="/guides/{g["slug"]}/"><div class="ci">{icon}</div>'
            f'<h3>{e(g["title"])}</h3><p>{e(g["description"])}</p></a>')


def guides_section(gs):
    return f'''
  <section class="how" id="guides">
    <div class="how-inner">
      <div class="section-label">Guides</div>
      <div class="cat-grid">{"".join(guide_card(g) for g in gs)}</div>
      <p style="margin-top:22px"><a class="btn-primary" href="/guides/">All guides →</a></p>
    </div>
  </section>'''


def guide_page(g, offers):
    def embed(m):
        cat = m.group(1)
        items = [o for o in offers if o["category"] == cat and not is_banner(o)]  # banner offers: category page only
        if not items: return ""
        return f'<div class="guide-offers">{grid(items, g["slug"], "card", category=cat)}</div>'
    if re.search(r"https?://(afflat|[a-z0-9-]+\.7eer\.net)", g["body"]):
        sys.exit(f"{g['slug']}: raw affiliate URL in content; use href=\"offer:<id>:<placement>\" instead")
    by_id = {o["id"]: o for o in offers}

    def link(m):
        oid, pl = m.group(1), m.group(2)
        if oid not in by_id: sys.exit(f"{g['slug']}: offer {oid} is not active")
        if is_banner(by_id[oid]): sys.exit(f"{g['slug']}: offer {oid} is banner-only; no text links")
        return f'href="{e(offer_url(by_id[oid], g["slug"], pl))}"' + offer_attrs(by_id[oid])
    body_html = g["body"]
    if "inboxdollars" in by_id and by_id["inboxdollars"].get("tip"):
        # InboxDollars sign-ups need email confirmation: the tip follows every paragraph that links it.
        body_html = re.sub(r'(<p>(?:(?!</p>).)*href="offer:inboxdollars:[a-z]+"(?:(?!</p>).)*</p>)',
                           lambda m: m.group(1) + f'\n<p class="card-tip">{e(by_id["inboxdollars"]["tip"])}</p>', body_html, flags=re.S)
    body_html = re.sub(r'href="offer:([a-z0-9]+):([a-z]+)"', link, body_html)
    body_html = re.sub(r"<!--cta:(top|mid|end)(?:\|(.*?))?-->", lambda m: cta_box(offers, g["slug"], m.group(1), m.group(2) or ""), body_html)
    body_html = re.sub(r"<!--offers:([a-z-]+)-->", embed, body_html)
    body_html = body_html.replace("<!--starterkit-->", kit_block(g["slug"]))
    url = f"{SITE}/guides/{g['slug']}/"
    gdate = g.get("date", GUIDE_DATE)  # optional "date" (YYYY-MM-DD) in front matter; older guides use GUIDE_DATE
    gdate_label = date.fromisoformat(gdate).strftime("%B %-d, %Y")
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
          "description": g["description"], "datePublished": gdate, "dateModified": gdate,
          "mainEntityOfPage": url, "author": {"@type": "Organization", "name": "DailyClaimIt", "url": SITE + "/about/"},
          "publisher": {"@type": "Organization", "name": "DailyClaimIt", "url": SITE}}
    head = '\n  <meta property="article:published_time" content="' + gdate + '" />' \
           '\n  <script type="application/ld+json">' + json.dumps(ld, ensure_ascii=False).replace("</", "<\\/") + '</script>'
    related = [x for x in load_guides() if x["slug"] != g["slug"] and x["category"] == g["category"]][:3]
    rel_html = "".join(f'<li><a href="/guides/{x["slug"]}/">{e(x["title"])}</a></li>' for x in related)
    body = f'''
  <main class="prose guide">
    <p class="crumbs"><a href="/">Home</a> › <a href="/guides/">Guides</a></p>
    <h1>{e(g["title"])}</h1>
    <p class="updated">By the DailyClaimIt team · Published <time datetime="{gdate}">{gdate_label}</time></p>
    {primary_box(offers, g["slug"], g)}
    {body_html}
    <aside class="related"><h2>Related guides</h2><ul>{rel_html}<li><a href="/guides/">All guides</a></li></ul></aside>
  </main>
'''
    return page(f"/guides/{g['slug']}/", g["meta_title"] + " | DailyClaimIt", g["description"], body,
                current="guides", head_extra=head, og_type="article", disclose=True)


def guides_index(gs):
    body = f'''
  <header class="page-head">
    <div class="section-label">📚 Guides</div>
    <h1>Guides</h1>
    <p>Straightforward, honest guides to sweepstakes, paid surveys, rewards apps and free stuff: how they work, what to expect, and how to avoid scams.</p>
  </header>
  <section class="offers" style="padding-top:32px">
    <div class="cat-grid">{"".join(guide_card(g) for g in gs)}</div>
  </section>
'''
    return page("/guides/", "Guides: Sweepstakes, Paid Surveys, Rewards Apps & Free Stuff | DailyClaimIt",
                "Honest, practical guides to entering sweepstakes, using paid survey and rewards sites, getting free samples, and avoiding scams.",
                body, current="guides", disclose=True)


def bridge_btn(o, page_key, placement, label, cls="bridge-cta"):
    return (f'<a class="{cls}" href="{e(offer_url(o, page_key, placement))}" rel="sponsored nofollow noopener" '
            f'target="_blank"{offer_attrs(o)}>{label}</a>')


def bridge_page(oid, offers):
    """Short mobile-first pre-sell pages (/start/<offer>/), linked from social posts with UTMs."""
    by_id = {o["id"]: o for o in offers}
    if oid not in by_id: return None
    key = f"start-{oid}"
    if oid == "surveys2cash":
        title = "Surveys2Cash: What to Expect Before You Sign Up (US 18+) | DailyClaimIt"
        desc = "What the Surveys2Cash signup asks for, who can join, and three quick tips before you start. US residents 18+."
        h1 = "Surveys2Cash: What to Expect Before You Sign Up (US 18+)"
        facts = ["<strong>Time to join:</strong> One quick 1-page form in your browser (no app download)",
                 "<strong>Eligibility:</strong> US residents, 18+ only",
                 "<strong>Best for:</strong> Getting a partner survey widget and other paid survey links from one signup"]
        cta = bridge_btn(by_id[oid], key, "top", "Start the 1-Page Surveys2Cash Signup →")
        steps_h = "Before you start"
        steps = ["<strong>Enter accurate US details.</strong> The form asks for your name, contact info and birthday, and inconsistent info gets screened out.",
                 "<strong>Optional tip:</strong> Use a dedicated rewards email address to keep survey invites organized.",
                 "<strong>Know where the paid surveys are.</strong> After signup, the optional sponsored questionnaire isn't a paid survey. Paid surveys are under the Surveys link in the menu."]
        extra = ""
        if "inboxdollars" in by_id:
            ib = by_id["inboxdollars"]
            extra = (f'<p class="bridge-alt">Want a second US survey option with a direct cash balance? '
                     f'{bridge_btn(ib, key, "end", "Try InboxDollars here", cls="bridge-alt-link")} (remember to confirm your welcome email).</p>'
                     + (f'<p class="card-tip">{e(ib["tip"])}</p>' if ib.get("tip") else ""))
    else:
        title = "How to Hit Your First $1 PayPal Cashout on BigCash | DailyClaimIt"
        desc = "BigCash's lowest cash-out is $1 via PayPal (250 coins). Three steps to reach your first cash-out without wasting time."
        h1 = "How to Hit Your First $1 PayPal Cashout on BigCash"
        facts = ["<strong>Lowest cashout:</strong> $1 via PayPal (250 coins), BigCash's lowest listed minimum. Its terms let minimums vary by account, so check your cash-out screen.",
                 "<strong>Devices:</strong> iPhone app, or bigcashweb.com in any phone or desktop browser. Open to the US, CA, UK, AU, DE and FR.",
                 "<strong>Best for:</strong> Testing a game-rewards app with a quick low-minimum payout"]
        cta = bridge_btn(by_id[oid], key, "top", "Try BigCash ($1 PayPal Minimum) →")
        steps_h = "Your first cash-out in 3 steps"
        steps = ["<strong>Sign up with the same email you use for PayPal</strong> to avoid payout delays.",
                 "<strong>Pick ONE simple game or offer milestone and finish it</strong> rather than jumping between 5 apps. BigCash's terms say rewards can be reversed when offers are started and abandoned.",
                 "<strong>Cash out as soon as you hit 250 coins</strong> ($1 PayPal) to confirm it works."]
        extra = ""
    body = f'''
  <main class="bridge">
    <h1>{h1}</h1>
    <ul class="bridge-facts">{"".join(f"<li>{x}</li>" for x in facts)}</ul>
    <p class="bridge-cta-wrap">{cta}</p>
    <h2>{steps_h}</h2>
    <ol class="bridge-steps">{"".join(f"<li>{x}</li>" for x in steps)}</ol>
    {extra}
  </main>
'''
    return page(f"/start/{oid}/", title, desc, body, disclose=True)


ABOUT = '''
<p><strong>DailyClaimIt is a small, independent team</strong> that curates free offers: sweepstakes, paid surveys and quizzes, rewards programs, and free stuff. Our goal is simple: make it easier to find legitimate opportunities, and make it just as easy to understand the fine print before you sign up.</p>
<h2>What we do</h2>
<p>We review offers available through affiliate networks and list the ones that look legitimate and clearly explain what you get and what's required. We sort them into <a href="/sweepstakes/">Sweepstakes</a>, <a href="/surveys-quizzes/">Surveys &amp; Quizzes</a>, and <a href="/free-stuff/">Free Stuff</a>, and we update listings as offers change or end. We also publish <a href="/guides/">guides</a> on how these programs work, what to realistically expect, and how to avoid scams.</p>
<h2>How we vet offers</h2>
<ul>
<li><strong>Free to start.</strong> We don't list offers that require payment just to enter a sweepstakes or claim a prize.</li>
<li><strong>Clear terms.</strong> The offer page should explain eligibility, requirements, and, for sweepstakes, official rules with an identifiable sponsor.</li>
<li><strong>Reputable sources.</strong> We work with established affiliate networks and advertisers.</li>
<li><strong>Ongoing checks.</strong> We review listings regularly and remove offers that expire, stop working, or no longer meet our standards.</li>
</ul>
<p>We can't guarantee any offer, prize, or reward. Each offer is run by the advertiser, under their own terms. If you spot a problem with a listing, please tell us.</p>
<h2>How we make money</h2>
<p>DailyClaimIt is free to use. We earn affiliate commissions when users complete some offers listed on the site, for example signing up for a rewards program or entering a sweepstakes. This doesn't cost you anything extra. Read our full <a href="/disclosure/">affiliate disclosure</a>.</p>
<h2>Your privacy</h2>
<p>If you join our email list, we never sell or share your email address. See our <a href="/privacy/">Privacy Policy</a>.</p>
<h2>Contact</h2>
<p>Questions, feedback, or partnership inquiries: <a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a>.</p>
'''

CONTACT = '''
<p>We'd love to hear from you, whether it's a question about a listing, a problem with an offer, feedback on a guide, or a partnership inquiry.</p>
<p style="font-size:20px;margin:22px 0"><strong>Email:</strong> <a href="mailto:contact@dailyclaimit.com">contact@dailyclaimit.com</a></p>
<h2>Before you write</h2>
<ul>
<li><strong>Questions about a specific offer, prize, or reward</strong> (eligibility, missing points, prize delivery) are best sent to the advertiser who runs the offer. Their contact details are on the offer page or in the official rules. We'll still try to help point you in the right direction.</li>
<li><strong>To unsubscribe</strong> from our emails, use the unsubscribe link in any email, or email us.</li>
<li><strong>Privacy requests</strong>, including deleting your email from our list, can be sent to the address above. See our <a href="/privacy/">Privacy Policy</a>.</li>
</ul>
<p>We read every message and aim to reply within a few business days.</p>
'''


def write(rel, content):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f: f.write(content)
    print("wrote", rel)


def main():
    offers = load_offers()
    LIVE_CATS.clear()
    LIVE_CATS.update(o["category"] for o in offers)
    write("index.html", home(offers))
    for slug in CATS: write(f"{slug}/index.html", category(slug, offers))
    write("disclosure/index.html", legal("/disclosure/", "Affiliate Disclosure | DailyClaimIt",
          "DailyClaimIt earns commissions when users complete offers listed on the site. Read our FTC affiliate disclosure.",
          "Affiliate Disclosure", DISCLOSURE))
    write("privacy/index.html", legal("/privacy/", "Privacy Policy | DailyClaimIt",
          "How DailyClaimIt collects and uses information, including email signups, Microsoft Clarity analytics, and affiliate partner tracking.",
          "Privacy Policy", PRIVACY))
    write("terms/index.html", legal("/terms/", "Terms of Use | DailyClaimIt",
          "Terms of use for DailyClaimIt, a directory of third-party sweepstakes, survey and free stuff offers.",
          "Terms of Use", TERMS))
    guides = load_guides()
    for g in guides: write(f"guides/{g['slug']}/index.html", guide_page(g, offers))
    write("guides/index.html", guides_index(guides))
    bridges = []
    for oid, path in BRIDGES.items():
        html_ = bridge_page(oid, offers)
        if html_: write(path.strip("/") + "/index.html", html_); bridges.append(path)
    write("about/index.html", legal("/about/", "About DailyClaimIt: Who We Are and How We Vet Offers",
          "DailyClaimIt is a small independent team curating legitimate free offers daily. Learn how we vet offers and how we make money.",
          "About DailyClaimIt", ABOUT, dated=False))
    write("contact/index.html", legal("/contact/", "Contact DailyClaimIt",
          "Contact the DailyClaimIt team at contact@dailyclaimit.com with questions, feedback or partnership inquiries.",
          "Contact us", CONTACT, dated=False))
    write("404.html", page("/404.html", "Page Not Found | DailyClaimIt",
          "The page you were looking for could not be found.",
          '\n  <main class="prose"><h1>Page not found</h1><p>That page doesn\'t exist or has moved.</p>'
          '<p><a class="btn-primary" href="/">Back to today\'s offers →</a></p></main>\n', noindex=True))
    paths = ["/"] + [f"/{s}/" for s in CATS] + bridges + ["/guides/"] + [f"/guides/{g['slug']}/" for g in guides] + ["/about/", "/contact/", "/disclosure/", "/privacy/", "/terms/"]
    today = date.today().isoformat()
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{SITE}{p}</loc><lastmod>{today}</lastmod></url>\n" for p in paths) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
    kit_links(offers)  # register the Starter Kit PDF tags for the README table
    write_tag_table()


if __name__ == "__main__":
    main()
