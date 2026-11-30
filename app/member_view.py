"""Builds the member-facing phone screen and the plain-English "why" for a decision.

The screen is an original, generic health app ("Member Health, concept app"). It is
driven entirely by the decision engine's output contract, the same JSON a real app
team would receive.
"""
from __future__ import annotations

import re
from datetime import date
from html import escape

APP_NAME = "Member Health"

ICONS = {
    "appointments": '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "lab_results": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/>',
    "messaging": '<path d="M4 5h16v11H8l-4 4z"/>',
    "prescriptions": '<rect x="3" y="9" width="18" height="6" rx="3"/><path d="M12 9v6"/>',
    "billing": '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M3 10h18"/>',
    "evisit": '<rect x="6" y="4" width="12" height="17" rx="2"/><path d="M9 9h6M9 13h6"/>',
    "video_visit": '<rect x="3" y="7" width="12" height="10" rx="2"/><path d="M15 11l6-3v8l-6-3"/>',
    "family_access": '<circle cx="9" cy="8" r="3"/><circle cx="17" cy="10" r="2.5"/>'
                     '<path d="M3 20c0-3 3-5 6-5s6 2 6 5M14 20c0-2 1.5-4 3.5-4S21 18 21 20"/>',
    "care_manager_messaging": '<path d="M4 14v-2a8 8 0 0 1 16 0v2"/><rect x="3" y="13" width="4" height="6" rx="1"/>'
                              '<rect x="17" y="13" width="4" height="6" rx="1"/>',
    "employee_benefits_hub": '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M9 8V5h6v3"/>',
    "hospital_stay": '<rect x="4" y="4" width="16" height="17" rx="2"/><path d="M12 8v6M9 11h6"/>',
    "program": '<path d="M12 21s-7-4.5-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 11c0 5.5-7 10-7 10z"/>',
    "lock": '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
}

POPULATION_PHRASES = {
    "PATIENT": "a patient",
    "BSWH_EMPLOYEE": "a BSW team member",
    "EMPLOYER_CLIENT": "covered by an employer benefit",
    "QUALITY_ALLIANCE": "part of a health plan partnership",
}

CSS = """
<style>
  .phone, .phone * { box-sizing: border-box; }
  .phone { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; width: 360px; margin: 0 auto; border: 10px solid #1d2733; border-radius: 40px; overflow: hidden;
           background: #f4f7fa; box-shadow: 0 6px 24px rgba(20, 40, 60, .18); }
  .phone .screen { height: 700px; display: flex; flex-direction: column; }
  .phone .scroll { flex: 1; overflow-y: auto; padding: 0 16px 16px; }
  .phone .top { background: #1f3a5f; color: #fff; padding: 18px 16px 14px; }
  .phone .brand { font-size: 13px; letter-spacing: .04em; opacity: .85; }
  .phone .proxybar { margin-top: 10px; background: rgba(255,255,255,.14); border-radius: 10px; padding: 8px 10px; font-size: 13px; }
  .phone .chips { display: flex; gap: 6px; margin-top: 10px; flex-wrap: wrap; }
  .phone .chip { font-size: 12px; padding: 5px 10px; border-radius: 999px; background: rgba(255,255,255,.16); color: #fff; }
  .phone .chip.on { background: #fff; color: #1f3a5f; font-weight: 600; }
  .phone .chip small { opacity: .8; font-weight: 400; }
  .phone .hello { margin: 16px 0 4px; font-size: 22px; font-weight: 700; color: #1d2733; }
  .phone .sub { font-size: 14px; color: #4a5a6a; margin-bottom: 14px; }
  .phone .banner { background: #e3f1f1; border-left: 0; border-radius: 14px; padding: 12px 14px; font-size: 13px; color: #0b5e60;
            margin-bottom: 14px; }
  .phone .banner b { display: block; font-size: 14px; color: #08484a; margin-bottom: 2px; }
  .phone .alert { display: flex; gap: 10px; background: #fff7e6; border-radius: 14px; padding: 12px; font-size: 13px; color: #6b4a00;
           margin-bottom: 14px; }
  .phone .admit { display: flex; gap: 12px; align-items: center; background: #1f3a5f; color: #fff; border-radius: 14px;
           padding: 14px; margin-bottom: 14px; }
  .phone .admit b { display: block; font-size: 15px; }
  .phone .admit span { font-size: 12px; opacity: .85; }
  .phone .grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-bottom: 18px; }
  .phone .tile { background: #fff; border-radius: 14px; padding: 12px 6px; text-align: center; font-size: 12px; color: #1d2733;
          box-shadow: 0 1px 2px rgba(20, 40, 60, .08); }
  .phone .tile svg, .phone .admit svg, .phone .alert svg, .phone .prog svg, .phone .lockbox svg { stroke: currentColor; fill: none; stroke-width: 1.7;
          stroke-linecap: round; stroke-linejoin: round; }
  .phone .tile svg { width: 26px; height: 26px; color: #0f8b8d; display: block; margin: 0 auto 6px; }
  .phone h3 { font-size: 15px; margin: 4px 0 10px; color: #1d2733; }
  .phone .prog { display: flex; gap: 12px; background: #fff; border-radius: 14px; padding: 12px; margin-bottom: 10px;
          box-shadow: 0 1px 2px rgba(20, 40, 60, .08); }
  .phone .prog svg { width: 24px; height: 24px; color: #c0392b; flex: none; margin-top: 2px; }
  .phone .prog b { font-size: 14px; color: #1d2733; display: block; }
  .phone .prog span { font-size: 12px; color: #4a5a6a; display: block; margin-top: 2px; }
  .phone .prog .note { color: #8a5a00; }
  .phone .empty { font-size: 13px; color: #6a7a8a; background: #fff; border-radius: 14px; padding: 12px; }
  .phone .nav { display: flex; justify-content: space-around; background: #fff; border-top: 1px solid #e3e8ee; padding: 10px 0 14px;
         font-size: 11px; color: #6a7a8a; }
  .phone .nav .on { color: #1f3a5f; font-weight: 700; }
  .phone .lockbox { text-align: center; padding: 80px 24px; color: #4a5a6a; font-size: 14px; }
  .phone .lockbox svg { width: 44px; height: 44px; color: #1f3a5f; margin-bottom: 12px; }
  .phone .lockbox b { display: block; color: #1d2733; font-size: 18px; margin-bottom: 6px; }
</style>
"""


def _svg(name: str, size: int = 24) -> str:
    return f'<svg viewBox="0 0 24 24" width="{size}" height="{size}" aria-hidden="true">{ICONS.get(name, ICONS["info"])}</svg>'


def sponsor_name(client: dict) -> str:
    """How a sponsor is named to a member: no '(fictional)' tags, and BSW's own benefit named naturally."""
    if client["populationType"] == "BSWH_EMPLOYEE":
        return "your BSW team member benefits"
    return client["displayName"].replace(" (fictional)", "")


def _first(display_name: str) -> str:
    return display_name.split()[0]


def _nice_date(iso: str | None) -> str:
    if not iso:
        return ""
    d = date.fromisoformat(iso)
    return f"{d.strftime('%b')} {d.day}, {d.year}"


def phone_html(out: dict, member: dict, viewer: dict | None, catalog: dict, clients: dict) -> str:
    """The screen the member (or their proxy) would see."""
    first = escape(_first(member["displayName"]))
    viewer_first = escape(_first(viewer["displayName"])) if viewer else first
    parts = ['<!doctype html><html><head><meta charset="utf-8">', CSS,
             '<style>body{margin:0;padding:8px 0;background:transparent}</style></head><body>',
             '<div class="phone"><div class="screen">']

    # Header, with proxy bar and profile switcher
    header = f'<div class="top"><div class="brand">{APP_NAME.upper()} · CONCEPT APP</div>'
    if out["viewer"]["relationship"] == "PROXY":
        header += f'<div class="proxybar">{viewer_first}, you\'re viewing <b>{first}\'s</b> account</div>'
    elif len(out["profiles"]) > 1:
        chips = []
        for p in out["profiles"]:
            label = "You" if p["relationship"] == "SELF" else escape(p["firstName"])
            extra = " <small>· limited</small>" if p["access"] == "LIMITED" else ""
            chips.append(f'<span class="chip{" on" if p["relationship"] == "SELF" else ""}">{label}{extra}</span>')
        header += '<div class="chips">' + "".join(chips) + "</div>"
    header += "</div>"
    parts.append(header)

    if out["access"] == "DENIED":
        parts.append(f'<div class="scroll"><div class="lockbox">{_svg("lock", 44)}<b>You don\'t have access</b>'
                     f'{viewer_first} doesn\'t have permission to view {first}\'s account. '
                     f'{first} can grant access from their own account.</div></div>')
        parts.append(_nav(out))
        parts.append("</div></div></body></html>")
        return "".join(parts)

    parts.append('<div class="scroll">')
    hello = f"Hi, {viewer_first}" if out["viewer"]["relationship"] == "PROXY" else f"Welcome back, {first}"
    parts.append(f'<div class="hello">{hello}</div>')

    banner = out["content"]["homeBanner"]
    sponsor = escape((banner["sponsorDisplayName"] or "").replace(" (fictional)", ""))
    key = banner["key"]
    if key == "banner.bswh_employee":
        parts.append('<div class="banner"><b>Your team member benefits</b>Wellness programs and employee resources, in one place.</div>')
    elif key.startswith("banner.employer."):
        parts.append(f'<div class="banner"><b>Benefits from {sponsor}</b>Programs your employer provides, at no cost to you.</div>')
    elif key == "banner.quality_alliance":
        parts.append(f'<div class="banner"><b>Care support through {sponsor}</b>Help finding the right care, when you need it.</div>')
    else:
        parts.append('<div class="sub">Everything for your care, in one place.</div>')

    for r in out["restrictions"]:
        if r["code"] == "ADOLESCENT_PROXY":
            parts.append(f'<div class="alert">{_svg("info", 20)}<div>Because {first} is a teenager, messages and test '
                         f'results are private to {first}. You can still manage appointments and billing.</div></div>')

    feats = out["features"]
    if "hospital_stay" in feats:
        parts.append(f'<div class="admit">{_svg("hospital_stay", 28)}<div><b>My hospital stay</b>'
                     '<span>Your care team, schedule and updates while you\'re admitted</span></div></div>')

    tiles = [f for f in feats if f != "hospital_stay"]
    if tiles:
        parts.append('<div class="grid">')
        for f in tiles:
            parts.append(f'<div class="tile">{_svg(f, 26)}{escape(catalog["features"][f]["label"])}</div>')
        parts.append("</div>")

    parts.append("<h3>Your programs</h3>")
    if out["programs"]:
        for p in out["programs"]:
            sp = escape(sponsor_name(clients[p["sponsorClientId"]]))
            if p["basis"] == "CONTINUITY_OF_CARE":
                line = (f'<span class="note">Continues until {_nice_date(p["availableUntil"])} so you can finish '
                        'the care you started</span>')
            else:
                until = f" · through {_nice_date(p['availableUntil'])}" if p["availableUntil"] else ""
                verb = "Included with" if sp.startswith("your ") else "Provided by"
                line = f"<span>{verb} {sp}{until}</span>"
            parts.append(f'<div class="prog">{_svg("program", 24)}<div><b>{escape(p["displayName"])}</b>{line}</div></div>')
    else:
        parts.append('<div class="empty">No programs right now. Programs from an employer or health plan will appear here.</div>')

    parts.append("</div>")
    parts.append(_nav(out))
    parts.append("</div></div></body></html>")
    return "".join(parts)


def _nav(out: dict) -> str:
    items = ["Home"]
    if "messaging" in out["features"]:
        items.append("Messages")
    if out["programs"]:
        items.append("Programs")
    items.append("Profile")
    return '<div class="nav">' + "".join(
        f'<span class="{"on" if i == "Home" else ""}">{i}</span>' for i in items) + "</div>"


def explain(out: dict, member: dict, viewer: dict | None, catalog: dict, clients: dict) -> tuple[list[str], list[str]]:
    """Plain-English reasons: what's shown and why, what's not shown and why."""
    first = _first(member["displayName"])
    shown, hidden = [], []
    if out["access"] == "DENIED":
        hidden.append(f"{_first(viewer['displayName']) if viewer else 'This viewer'} has no valid permission to view "
                      f"{first}'s account, so nothing is shown (rule R1).")
        return shown, hidden

    if out["viewer"]["relationship"] == "PROXY":
        shown.append(f"{_first(viewer['displayName'])} is viewing as an authorized proxy for {first} (rule R1).")
    pops = [POPULATION_PHRASES[p] for p in out["populations"]]
    if len(pops) > 1:
        shown.append(f"{first} is {', '.join(pops[:-1])} and {pops[-1]}; the benefits from each are combined (rule R4).")
    else:
        shown.append(f"{first} is {pops[0]}, so the standard features apply (rules R2, R10).")
    for p in out["programs"]:
        sp = sponsor_name(clients[p["sponsorClientId"]])
        if p["basis"] == "CONTINUITY_OF_CARE":
            shown.append(f"{p['displayName']} continues until {_nice_date(p['availableUntil'])}: {first} started it "
                         f"before the {sp} contract ended (rule R5).")
        else:
            shown.append(f"{p['displayName']} is {'included with' if sp.startswith('your ') else 'provided by'} {sp}" +
                         (f" through {_nice_date(p['availableUntil'])}" if p["availableUntil"] else "") + " (rules R2, R6).")
    if "hospital_stay" in out["features"]:
        shown.append(f"My hospital stay appears because {first} is currently admitted, not because of the network "
                     "they're on (rule R11).")
    if len(out["profiles"]) > 1:
        others = [p for p in out["profiles"] if p["relationship"] != "SELF"]
        shown.append(f"{first} can switch to {', '.join(p['firstName'] for p in others)}'s account" +
                     (" (limited access for teenagers)" if any(p["access"] == "LIMITED" for p in others) else "") +
                     " (rule R12).")
    banner = out["content"]["homeBanner"]
    if banner["sponsorDisplayName"]:
        top = next(c for c in clients.values() if c["displayName"] == banner["sponsorDisplayName"])
        shown.append(f"The home message is about {sponsor_name(top)}, {first}'s highest-priority "
                     "membership (rule R9).")

    for r in out["restrictions"]:
        if r["code"] == "ADOLESCENT_PROXY":
            hidden.append(f"Messages and test results are hidden because {first} is a teenager and is being viewed "
                          "by a proxy (rule R8).")
    for t in out["trace"] or []:
        if t["outcome"] != "fail":
            continue
        d = t["detail"]
        if t["rule"] == "R3":
            hidden.append(d.replace("membership ignored", "so dependent benefits don't apply") + " (rule R3).")
        elif t["rule"] == "R7":
            hidden.append(_friendly_r7(d, catalog) + " (rule R7).")
        elif t["rule"] == "R2":
            m = re.match(r"(.+) \((?:subscriber|dependent|self)\) is not active on .*\(ended (\d{4}-\d{2}-\d{2})\)", d)
            if m:
                hidden.append(f"{m.group(1).replace(' (fictional)', '')} coverage ended on {_nice_date(m.group(2))}, so its other benefits "
                              "no longer apply (rule R2).")
    return shown, hidden


def _friendly_r7(detail: str, catalog: dict) -> str:
    for kind, table, label in (("Feature", catalog["features"], "label"), ("Program", catalog["programs"], "displayName")):
        prefix = f"{kind} "
        if detail.startswith(prefix):
            item_id = detail[len(prefix):].split(" ")[0]
            if item_id in table:
                name = table[item_id][label]
                rest = detail[len(prefix) + len(item_id):].strip()
                if rest.startswith("requires age"):
                    return f"{name} is for adults only ({rest.split(';')[1].strip()})"
                return f"{name} isn't offered: {rest}"
    return detail
