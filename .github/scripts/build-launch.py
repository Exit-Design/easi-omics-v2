"""Build the Version 2 site for a review URL or an approved production URL."""
import argparse
from html import escape
import json
from pathlib import Path
import re
import shutil
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "review-upload"
ROUTES = {
    "": ("EASI-OMICS", "Explore European multi-omics research services and calls for proposals."),
    "call-1": ("Call 1", "An overview of the first EASI-OMICS call for multi-omics research proposals."),
    "call-1/detailed-information": ("Call 1 detailed information", "Scope, eligibility and selection criteria for the first EASI-OMICS call."),
    "call-1/application-process": ("Call 1 application process", "Application steps, timeline and calendar for the first EASI-OMICS call."),
    "call-1/catalogue-of-services": ("Call 1 catalogue of services", "Explore the genomics, transcriptomics, epigenomics and proteomics services offered in Call 1."),
    "legal-information": ("Legal information", "Publisher and Horizon Europe funding information for EASI-OMICS."),
    "privacy-policy": ("Privacy and cookies", "How the EASI-OMICS website handles privacy, cookies and enquiries."),
    "accessibility": ("Accessibility", "Accessibility information and assistance for the EASI-OMICS website."),
}
NOTICES = {
    "legal-information": ("li-h", "Legal information"),
    "privacy-policy": ("pp-h", "Privacy and cookies"),
    "accessibility": ("accessibility-h", "Accessibility"),
}
FOOTER_LINKS = {
    "legal-information": "Legal information",
    "privacy-policy": "Privacy and cookies",
    "accessibility": "Accessibility",
}
PLACEHOLDER_FILE = ROOT / "placeholders.json"
CALL_STATUSES = {
    "coming-soon": ("COMING SOON", "Planned Feb27"),
    "open": ("APPLICATIONS OPEN", "Applications open"),
    "closed": ("APPLICATIONS CLOSED", "Applications closed"),
}

REVIEW_NOTICES = {
    "legal-information": """<p>This website is a Version 2 review of the EASI-OMICS project website. The project is coordinated by CNAG, a public-law consortium based at Baldiri Reixac 4, Tower I, Parc Científic de Barcelona, 08028 Barcelona, Spain.</p>
<h2 class="med">Project contact</h2>
<p><a class="u" href="mailto:contact@easi-omics.eu">contact@easi-omics.eu</a></p>
<h2 class="med">European Union funding</h2>
<p>EASI-OMICS is funded by Horizon Europe under Grant Agreement No. 101284500. Views and opinions expressed are those of the authors and do not necessarily reflect those of the European Union or the granting authority. Neither the European Union nor the granting authority can be held responsible for them.</p>""",
    "privacy-policy": """<p>This notice describes the Version 2 review website.</p>
<h2 class="med">Cookies and website use</h2>
<p>This review site does not use cookies, browser storage or visitor analytics. Searches and filters work in your browser. The public review host, GitHub Pages, logs visitor IP addresses for security. See <a class="u" href="https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages#data-collection">GitHub Pages data collection</a>.</p>
<h2 class="med">Email and external services</h2>
<p>If you email the project, your message and contact details are available to the team handling your enquiry. Applications and registrations on external platforms are handled through those services. Consult the privacy information presented by the service before submitting personal data.</p>
<h2 class="med">Privacy enquiries</h2>
<p>Contact the project at <a class="u" href="mailto:contact@easi-omics.eu">contact@easi-omics.eu</a>. For CNAG's privacy contact, see the <a class="u" href="https://www.cnag.eu/privacy-policy">CNAG privacy policy</a>.</p>""",
    "accessibility": """<p>This statement describes the accessibility review of Version 2 of the EASI-OMICS website. The production assessment is in progress.</p>
<h2 class="med">Review status</h2>
<p>The review includes keyboard navigation, text spacing, reflow, 200% zoom, motion controls and NVDA with Microsoft Edge on Windows. The iPhone Safari and VoiceOver check and the review of linked documents and external application workflows are pending.</p>
<h2 class="med">Feedback and alternative formats</h2>
<p>To report a barrier or request information in another format, contact the project at <a class="u" href="mailto:contact@easi-omics.eu">contact@easi-omics.eu</a>. Include the page and the information or action you need.</p>
<h2 class="med">Assessment and review</h2>
<p>The project team is preparing its production statement using the <a class="u" href="https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32018D1523">EU model accessibility statement</a>.</p>""",
}


def replace_one(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected one occurrence of {before[:100]!r}")
    return text.replace(before, after, 1)


def substitute_one(pattern, replacement, text):
    result, count = re.subn(pattern, replacement, text, count=2, flags=re.DOTALL)
    if count != 1:
        raise ValueError(f"Expected one match of {pattern[:100]!r}")
    return result


def page_path(mount, route):
    return mount + (route + "/" if route else "")


def policy_link(mount, route):
    return f'<a class="u" href="{page_path(mount, route)}" data-route="#{route}">{FOOTER_LINKS[route]}</a>'


def add_notice(page, route, body):
    heading_id, heading = NOTICES[route]
    article = f"""<article class="doc" id="{route}" role="main" tabindex="-1" aria-labelledby="{heading_id}" hidden>
  <div class="doc-in">
    <h1 class="doc-h t16" id="{heading_id}">{heading}</h1>
    <div class="doc-g dg-p t12"><div class="doc-c">{body}</div></div>
  </div>
</article>"""
    if route == "accessibility":
        return replace_one(page, '\n<style>\nhtml[data-embed]', f'\n{article}\n\n<style>\nhtml[data-embed]')
    return substitute_one(rf'<article class="doc" id="{route}".*?</article>', lambda _: article, page)


def load_placeholders(file):
    settings = json.loads(PLACEHOLDER_FILE.read_text(encoding="utf-8"))
    provided = json.loads(file.read_text(encoding="utf-8"))
    if not isinstance(provided, dict) or set(provided) - set(settings):
        raise ValueError("Use the keys in placeholders.json")
    for key, raw in provided.items():
        if not isinstance(raw, str):
            raise ValueError(f"{key} must be a string")
        value = raw.strip()
        if key == "call_1_status" and value not in CALL_STATUSES:
            raise ValueError(f"{key} must be one of {', '.join(CALL_STATUSES)}")
        if value and key not in {"call_1_qa_date", "call_1_status"}:
            uri = urlsplit(value)
            web = uri.scheme == "https" and uri.hostname and not uri.username and not any(c.isspace() for c in value)
            email = key in {"call_1_technical_enquiries", "call_1_analysis_contacts"} and re.fullmatch(
                r"mailto:[^\s?@<>]+@[^\s?@<>]+", value
            )
            if not (web or email):
                raise ValueError(f"{key} requires an HTTPS URL" + (" or an email link" if not key.endswith("_url") else ""))
        settings[key] = value
    return settings


def apply_placeholders(page, settings):
    def destination(key, body, attrs="", label=None):
        value = settings[key]
        if value:
            target = f'href="{escape(value, quote=True)}"'
            status = ""
        else:
            target = 'role="link" aria-disabled="true"'
            status = ' <small class="placeholder-status">Soon</small>'
        if label:
            target += f' aria-label="{escape(label + ("" if value else " — coming soon"), quote=True)}"'
        return f'<a{attrs} {target} data-placeholder="{key}">{body}{status}</a>'

    secondary = {
        "Newsletter": "newsletter_url",
        "LinkedIn": "linkedin_url",
        "Blue Sky": "bluesky_url",
    }
    for label, key in secondary.items():
        label = re.escape(label)
        pattern = rf'<a class="ar" href="#">(<span class="aw" aria-hidden="true">→</span> <span class="u">{label}</span>)</a>'
        page, count = re.subn(pattern, lambda m: destination(key, m[1], ' class="ar"'), page)
        if count != 2:
            raise ValueError(f"Expected two menu/footer placements for {key}")
    page = substitute_one(r'<a( class="fb fb-n abs rv-card") href="#"( style="[^"]+")>(.*?)</a>',
                          lambda m: destination("newsletter_url", m[3], m[1] + m[2]), page)
    page = replace_one(page, '<span class="pend">News</span>', destination("news_url", "News"))
    page = replace_one(page, '<li class="off mn-c" style="--n:8"><span>Success stories</span></li>',
                       '<li class="mn-c" style="--n:8"><a href="#stories">Success stories</a></li>')

    for number in (2, 3):
        key = f"call_{number}_url"
        menu = f'<li class="off mn-c" style="--n:{number + 3}"><span>Call for Proposal {number}</span></li>'
        link = destination(key, f"Call for Proposal {number}")
        page = replace_one(page, menu, f'<li class="mn-c" style="--n:{number + 3}">{link}</li>')
        if settings[key]:
            page = replace_one(
                page, f'Call {number}<br><span class="cc-t">To be announced</span>',
                destination(key, f'Call {number}<br><span class="cc-t">View call details</span>'),
            )

    for site_key, label, old in (
        ("call_1_application_url", "ARIA platform", '<span class="u pend">ARIA Platform</span>'),
        ("call_1_notifications_url", "Subscribe to Call 1 notifications", '<span class="u pend">Subscribe to Call 1 Notification</span>'),
        ("call_1_technical_enquiries", "Technical enquiries", '<span class="u pend">Technical enquiries</span>'),
    ):
        page = replace_one(page, old, destination(site_key, label, ' class="u"'))
    page = replace_one(page, 'Complete the proposal template</span></li>',
                       destination("call_1_proposal_template_url", "Complete the proposal template", ' class="u"') + '</span></li>')
    page = replace_one(page, '<span role="cell">[Insert URL]</span>',
                       '<span role="cell"><a class="u" href="#call-1/catalogue-of-services">View the catalogue</a></span>')
    page = replace_one(page, '<span role="cell">[?????]</span>',
                       '<span role="cell">' + destination("call_1_analysis_contacts", "Analysis contacts", ' class="u"') + '</span>')
    page = replace_one(page,
                       'ARIA application platform</span><span role="cell"><a href="mailto:emanuelaoldoni@eatris.eu">emanuelaoldoni@eatris.eu</a>',
                       'ARIA application platform</span><span role="cell">' + destination("call_1_application_url", "Open ARIA", ' class="u"'))
    page = replace_one(page, '<a href="https://www.easi-omics.eu" target="_blank" rel="noopener">www.easi-omics.eu</a>',
                       destination("official_website_url", "Official website", ' class="u"'))
    date = settings["call_1_qa_date"]
    info = escape(date) if date else "Date to be confirmed"
    if settings["call_1_qa_url"]:
        info = destination("call_1_qa_url", escape(date or "Session details"), ' class="u"')
    page = replace_one(page, '<dt>Info &amp; Q&amp;A session</dt><dd>TBC</dd>',
                       f'<dt>Info &amp; Q&amp;A session</dt><dd>{info}</dd>')
    page = replace_one(page, 'Prospective applicants may attend an open information and Q&amp;A session that will be held on XXXX.',
                       f'Information and Q&amp;A session. {info}.')
    if settings["call_1_calendar_url"]:
        page = substitute_one(r'<a class="ar" href="data:text/calendar[^"]+" download="easi-omics-call-1\.ics" data-ics>',
                              f'<a class="ar" href="{escape(settings["call_1_calendar_url"], quote=True)}">', page)
        page = replace_one(page, 'Sync Application Schedule to your calendar (.ics)', 'Call 1 calendar (.ics)')
    else:
        page = replace_one(page, 'APPLICATION PROCESS TIMELINE</h2>', 'APPLICATION PROCESS TIMELINE (PROVISIONAL)</h2>')
        page = replace_one(page, 'Sync Application Schedule to your calendar (.ics)', 'Download provisional calendar (.ics)')
    badge, menu_status = CALL_STATUSES[settings["call_1_status"]]
    page = replace_one(page, '>Opening Feb27</span>', f'>{menu_status}</span>')
    page = page.replace('>COMING SOON</span>', f'>{badge}</span>')

    events = {
        "event_cnag_symposium_url": "CNAG symposium",
        "event_bmc_congress_url": "BMC Congress",
        "event_festival_of_genomics_url": "Festival of Genomics and Biodata",
        "event_black_pearl_awards_url": "Black Pearl Awards",
    }
    wrapper = '<span class="ev-l abs bl t12" style="--x:909;--b:67.1">'
    old_event_link = wrapper + '<span class="u pend">Link</span></span>'
    parts = page.split(old_event_link)
    if len(parts) != len(events) + 1:
        raise ValueError("Expected one previously unavailable link per event")
    page = parts[0] + "".join(
        wrapper + destination(key, "Details", ' class="u"', f"Details for {name}" if settings[key] else None) + '</span>' + part
        for (key, name), part in zip(events.items(), parts[1:])
    )
    page = substitute_one(
        r'<button class="ev-more abs rv-fx" type="button"( style="[^"]+") aria-label="More events" aria-disabled="true">(.+?)</button>',
        lambda m: destination("more_events_url", m[2], ' class="ev-more abs rv-fx"' + m[1], "More events"),
        page,
    )
    for story, organisation in (("organoids", "Institute of Molecular Oncology"), ("parkinsons", "SynaptiQ Diagnostics S.L.")):
        page = replace_one(page, f'<a class="u" href="#">{organisation}</a>',
                           destination(f"story_{story}_organisation_url", organisation, ' class="u"'))
        heading = "Multi-omics predictors" if story == "organoids" else "Blood-based multi-omics"
        page = substitute_one(
            rf'<a class="sc-a abs" href="#"( style="[^"]+") aria-label="({heading}[^"]+)">(.+?)</a>',
            lambda m: destination(f"story_{story}_url", m[3], ' class="sc-a abs"' + m[1], m[2]),
            page,
        )
    return page


def connect_routes(page, mount):
    routes = {route: page_path(mount, route) for route in ROUTES}
    links = "|".join(re.escape(route) for route in ROUTES if route)
    page = re.sub(rf'href="#({links})"', lambda m: f'href="{routes[m[1]]}" data-route="#{m[1]}"', page)
    home_sections = re.findall(r'<section class="screen [^"]+" id="([^"]+)"', page)
    links = "|".join(re.escape(section) for section in home_sections)
    page = re.sub(rf'href="#({links})"',
                  lambda m: f'href="{mount}{"" if m[1] == "home" else "#" + m[1]}" data-route="#{m[1]}"',
                  page)
    titles = {route: page_title(route) for route in ROUTES}
    page = replace_one(page, "  /* ---------- in-page links ---------- */", f"""  const siteRoot = {json.dumps(mount)};
  const routePaths = {json.dumps(routes)};
  const routeTitles = {json.dumps(titles)};
  function hasRoute(hash) {{
    return Boolean(hash) && Object.hasOwn(routePaths, hash.slice(1));
  }}
  function currentRoute() {{
    if (hasRoute(location.hash)) return location.hash;
    const pathname = location.pathname.replace(/index[.]html$/, '').replace(/\\/?$/, '/');
    const entry = Object.keys(routePaths).find(key => routePaths[key] === pathname);
    return entry ? '#' + entry : location.hash;
  }}
  function routeURL(hash) {{
    return hasRoute(hash) ? routePaths[hash.slice(1)] : hash;
  }}
  function normalizeRoute() {{
    if (hasRoute(location.hash)) {{
      history.replaceState(null, '', routeURL(location.hash) + location.search);
    }}
  }}
  // Preserve old fragment URLs without a reload or an extra history entry.
  normalizeRoute();

  /* ---------- in-page links ---------- */""")
    page = replace_one(page, """    const a = e.target.closest('a[href^="#"]');
    if (!a) return;""", """    const a = e.target.closest('a[data-route], a[href^="#"]');
    if (!a || e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;""")
    page = replace_one(page, """    const href = a.getAttribute('href');
    if (href === '#site-content')""", """    const href = a.dataset.route || a.getAttribute('href');
    if (href === '#site-content')""")
    page = replace_one(page, "history.pushState(null, '', href);", "history.pushState(null, '', routeURL(href));")
    page = replace_one(page, "history[view === 'call' ? 'replaceState' : 'pushState'](null, '', href)",
                       "history[view === 'call' ? 'replaceState' : 'pushState'](null, '', routeURL(href))")
    page = page.replace("docRoute(location.hash)", "docRoute(currentRoute())")
    page = page.replace("callRoute(location.hash)", "callRoute(currentRoute())")
    page = replace_one(page, "  addEventListener('popstate', () => {\n    const d = docRoute(currentRoute());",
                       "  addEventListener('popstate', () => {\n    normalizeRoute();\n    const d = docRoute(currentRoute());")
    page = page.replace("id === 'home' ? location.pathname + location.search : '#' + id",
                        "siteRoot + location.search + (id === 'home' ? '' : '#' + id)")
    page = replace_one(page, "['legal-information', 'privacy-policy'].forEach",
                       "['legal-information', 'privacy-policy', 'accessibility'].forEach")
    page = replace_one(page, "    showTab(t);\n    jumpTo(0);",
                       "    showTab(t);\n    document.title = routeTitles[t === 'glance' ? 'call-1' : 'call-1/' + t];\n    jumpTo(0);")
    page = replace_one(page, "    view = 'doc';\n    root.classList.add('in-doc');",
                       "    view = 'doc';\n    document.title = routeTitles[id];\n    root.classList.add('in-doc');")
    page = page.replace("    view = 'main';\n    root.classList.remove", "    view = 'main';\n    document.title = routeTitles[''];\n    root.classList.remove")
    page = replace_one(page, "location.href.split('#')[0] + '#call-1'",
                       "new URL(routePaths['call-1'], location.origin).href")
    return page


def select_initial_view(page, route):
    if not route:
        return page
    page = replace_one(page, 'href="#site-content"', f'href="#{"cp" if route.startswith("call-1") else route}" data-route="#site-content"')
    if route.startswith("call-1"):
        page = replace_one(page, '<html lang="en">', '<html lang="en" class="in-call">')
        page = replace_one(page, 'aria-label="Call 1" hidden>', 'aria-label="Call 1">')
        tab = route.partition("/")[2] or "glance"
        if tab != "glance":
            page = replace_one(page, 'id="cp" role="main" data-tab="glance"', f'id="cp" role="main" data-tab="{tab}"')
            page = replace_one(page, 'data-tab="glance" aria-labelledby="cg-h">', 'data-tab="glance" aria-labelledby="cg-h" hidden>')
            page = substitute_one(rf'(<section class="cpn[^"]*" data-tab="{tab}"[^>]+) hidden>', r'\1>', page)
    else:
        page = replace_one(page, '<html lang="en">', '<html lang="en" class="in-doc">')
        page = substitute_one(rf'(<article class="doc" id="{route}"[^>]+) hidden>', r'\1>', page)
    return page


def page_title(route):
    return f"{ROUTES[route][0]} | EASI-OMICS" if route else "EASI-OMICS — Advancing multi-omics research across Europe"


def build_page(page, route, mount, origin, indexable):
    _, description = ROUTES[route]
    title = page_title(route)
    canonical = origin + page_path(mount, route)
    image = origin + mount + "share.jpg"
    for pattern, value in {
        r'<title>[^<]+</title>': f'<title>{escape(title)}</title>',
        r'<meta name="description" content="[^"]+">': f'<meta name="description" content="{escape(description, quote=True)}">',
        r'<meta property="og:title" content="[^"]+">': f'<meta property="og:title" content="{escape(title, quote=True)}">',
        r'<meta property="og:description" content="[^"]+">': f'<meta property="og:description" content="{escape(description, quote=True)}">',
        r'<meta property="og:url" content="[^"]+">': f'<meta property="og:url" content="{escape(canonical, quote=True)}">',
        r'<meta property="og:image" content="[^"]+">': f'<meta property="og:image" content="{escape(image, quote=True)}">',
    }.items():
        page = substitute_one(pattern, lambda _: value, page)
    robots = "" if indexable else '<meta name="robots" content="noindex">'
    page = replace_one(page, '<meta name="robots" content="noindex">',
                       robots + f'\n<link rel="canonical" href="{escape(canonical, quote=True)}">')
    return select_initial_view(page, route)


def sitemap(output, origin, mount):
    root = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for route in ROUTES:
        ET.SubElement(ET.SubElement(root, "url"), "loc").text = origin + page_path(mount, route)
    ET.ElementTree(root).write(output / "sitemap.xml", encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--public-url", required=True, help="HTTPS homepage URL, including any project subdirectory")
    parser.add_argument("--output", type=Path, default=ROOT / "launch-candidate")
    parser.add_argument("--source", type=Path, default=SOURCE,
                        help="Directory holding the approved Version 2 source and static assets")
    parser.add_argument("--placeholders", type=Path, default=PLACEHOLDER_FILE,
                        help="JSON file of confirmed links and the Q&A date")
    parser.add_argument("--approved-notices", type=Path,
                        help="Directory holding CNAG-approved HTML body fragments for legal-information, privacy-policy and accessibility")
    args = parser.parse_args()
    parsed = urlsplit(args.public_url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.query or parsed.fragment
            or parsed.username or not re.fullmatch(r"/?(?:[A-Za-z0-9._~-]+/)*[A-Za-z0-9._~-]*", parsed.path)
            or any(part in {".", ".."} for part in parsed.path.split("/"))):
        parser.error("--public-url must be a plain HTTPS homepage URL")
    mount = "/" + parsed.path.strip("/") + "/" if parsed.path.strip("/") else "/"
    origin = f"https://{parsed.netloc}"
    output = args.output.resolve()
    marker = output / ".version-2-build"
    if output.exists() and any(output.iterdir()) and not marker.exists():
        parser.error("Choose an empty output directory or an existing Version 2 build")

    notices = REVIEW_NOTICES
    if args.approved_notices:
        notices = {route: (args.approved_notices / f"{route}.html").read_text(encoding="utf-8").strip()
                   for route in NOTICES}
        if not all(notices.values()):
            parser.error("Approved notice fragments must contain the final approved text")
    indexable = bool(args.approved_notices)

    try:
        settings = load_placeholders(args.placeholders)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    page = (args.source / "index.html").read_text(encoding="utf-8")
    page = re.sub(r'(src|data-v|href)="(assets/|favicon\.)', rf'\1="{mount}\2', page)
    page = apply_placeholders(page, settings)
    page = replace_one(page, '<div class="ccat">', '<div class="ccat">\n      <h1 class="launch-sr-only">Catalogue of Services</h1>')
    for route, body in notices.items():
        page = add_notice(page, route, body)
    homepage_accessibility = '<li><a class="ar" href="#accessibility"><span class="aw" aria-hidden="true">→</span> <span class="u">Accessibility</span></a></li>'
    existing_footer = '<li><a class="ar" href="#privacy-policy"><span class="aw" aria-hidden="true">→</span> <span class="u">Privacy Policy</span></a></li>'
    page = replace_one(page, existing_footer, existing_footer + "\n        " + homepage_accessibility)
    nav = '<nav class="notice-links" aria-label="Site information">' + " ".join(
        policy_link(mount, route) for route in FOOTER_LINKS) + "</nav>"
    page = replace_one(page, '\n<style>\nhtml[data-embed]', '\n' + nav + '\n<style>\nhtml[data-embed]')
    page = replace_one(page, '</head>', """<style>
.notice-links { display:none; position:relative; z-index:2; gap:1.5rem; flex-wrap:wrap; padding:1.5rem 5vw; background:#fff; color:#21122f; font:1rem/1.5 system-ui,sans-serif; }
html.in-call .notice-links,html.in-doc .notice-links { display:flex; }
.notice-links a:focus-visible { outline:2px solid #6e2c99; outline-offset:3px; }
.s-aim .ag, .s-offer .ocard, .s-impact .i-d, .ft-k { --grey:#6b6b6b; }
.ft-l .ar[href], .ft-k .ar[href] { display:inline-flex; align-items:center; min-height:24px; }
html.flow .cp .cg-com, html.flow .cp .cg-com .mono { color:#21122f; }
html.flow .cp .cflow .ct-r > span, html.flow .cp .cflow .ct-r > span + span:not(:empty),
html.flow .cp .cflow .ct-r .c50, html.flow .cp .cflow .ct-r a { color:#21122f; }
html.flow .cp .cflow .cn-h { color:#fff; }
.placeholder-status { display:inline-block; margin-inline-start:.35em; font-size:.8em; font-weight:400; text-decoration:none; white-space:nowrap; }
[data-placeholder][aria-disabled] { cursor:default; }
.fb-n .placeholder-status { position:absolute; inset-block-start:12%; inset-inline-end:7%; font-size:clamp(10px,1vw,14px); }
.sc-a .placeholder-status, .ev-more .placeholder-status { position:absolute; top:100%; right:0; margin:0; font-size:11px; }
.ev-more { color:inherit; }
.ev-more[href] { cursor:pointer; }
.launch-sr-only { position:absolute; width:1px; height:1px; padding:0; margin:-1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
</style>
<noscript><style>
.pending,.rv,.fx,.fx-card,.rv-fx,.rv-card { opacity:1!important; visibility:visible!important; transform:none!important; }
.hd-btn,.cm-fab,.ptool { display:none!important; }
</style></noscript>
</head>""")
    page = connect_routes(page, mount)

    output.mkdir(parents=True, exist_ok=True)
    marker.touch()
    (output / ".nojekyll").touch()
    shutil.copytree(args.source / "assets", output / "assets", dirs_exist_ok=True)
    for name in ("favicon.png", "favicon.svg", "share.jpg"):
        shutil.copyfile(args.source / name, output / name)
    for route in ROUTES:
        directory = output / route
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "index.html").write_text(build_page(page, route, mount, origin, indexable), encoding="utf-8")
    error = (args.source / "404.html").read_text(encoding="utf-8")
    error = error.replace('href="/easi-omics-v2/"', f'href="{mount}"')
    error = re.sub(r'href="[^"]*/(favicon\.(?:png|svg))"', rf'href="{mount}\1"', error)
    error = replace_one(error, "</body>", f'<footer aria-label="Site information">{" · ".join(policy_link(mount, route) for route in FOOTER_LINKS)}</footer>\n</body>')
    error = replace_one(error, "</style>", "footer a { color:#fff; }\n</style>")
    (output / "404.html").write_text(error, encoding="utf-8")
    sitemap(output, origin, mount)
    rules = f"User-agent: *\nSitemap: {origin}{mount}sitemap.xml\n" if indexable else "User-agent: *\n"
    if mount == "/":
        (output / "robots.txt").write_text(rules, encoding="utf-8")
    elif (output / "robots.txt").exists():
        (output / "robots.txt").unlink()
    print(f"Built {len(ROUTES)} routes in {output} ({'indexable' if indexable else 'noindex review'})")


if __name__ == "__main__":
    main()
