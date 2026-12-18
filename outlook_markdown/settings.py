# SPDX-License-Identifier: MIT
"""What differs from project to project: how drawings are named, which words mean which status, who may approve.

`_briefs/settings.json` belongs to the user. `brief --init` writes a first version by counting what the mails and the
hub's registry hold; nothing here is tied to one CDE or one company.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path

from . import library

SETTINGS, SETTINGS_SCHEMA, REGISTRY_SCHEMA = "settings.json", "outlook_markdown.settings/1", "haparchida.registry/1"
STATUS = ("wip", "shared", "published", "archived")
DEFAULT_WORDS = {
    "wip": ["draft", "preliminary", "work in progress", "vorabzug", "entwurf", "in bearbeitung", "vorläufig"],
    "shared": ["issued for review", "issued for comment", "issued for coordination", "for review", "for comment", "for coordination", "under review",
               "zur prüfung", "zur freigabe", "zur abstimmung", "zur koordination", "zur durchsicht", "in prüfung"],
    "published": ["approved for construction", "issued for construction", "approved", "released", "zur ausführung freigegeben",
                  "freigegeben", "genehmigt", "freigabe erteilt"],
    "archived": ["superseded", "withdrawn", "obsolete", "no longer valid", "not valid any more", "out of date", "ersetzt", "ungültig",
                 "nicht mehr gültig", "gilt nicht mehr", "nicht mehr aktuell", "zurückgezogen", "hinfällig", "überholt"],
}
DEFAULT_TOPICS = ["design", "coordination", "approval", "defect", "schedule", "cost", "contract", "site", "meeting", "administration", "other"]
DEFAULT_DISCIPLINES = ["architecture", "structure", "hvac", "plumbing", "electrical", "fire safety", "landscape", "civil", "client", "other"]
FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com", "me.com", "gmx.de",
             "gmx.net", "web.de", "t-online.de", "naver.com"}

# Roles the hub shows. The list is closed on both sides, so that a name typed in as a role never reaches the hub.
ROLES = frozenset({
    "client", "client representative", "project manager", "architect", "landscape architect", "interior architect", "structural engineer",
    "mep engineer", "electrical engineer", "fire engineer", "civil engineer", "building physics", "surveyor", "checking engineer",
    "authority", "consultant", "bim manager", "document control", "site manager", "contractor", "subcontractor", "supplier",
    "facility manager", "user", "appointing party", "lead appointed party", "appointed party", "other"})
ROLE_NAMES = {name: role for role, names in {
    "client": "owner, employer, bauherr, bauherrin, bauherrschaft, auftraggeber, ag", "client representative": "bauherrenvertreter, bauherrenvertretung",
    "project manager": "project management, projektsteuerer, projektsteuerung, projektleiter, projektleitung", "architect": "architects, architekt, architektin, architekten, "
    "objektplaner, objektplanung, entwurfsverfasser", "landscape architect": "landschaftsarchitekt, landschaftsarchitektin, freianlagenplaner, freianlagenplanung",
    "interior architect": "interior designer, innenarchitekt, innenarchitektin", "structural engineer": "structure, structural, statiker, statikerin, tragwerksplaner, "
    "tragwerksplanerin, tragwerksplanung, statik", "mep engineer": "mep, hvac, tga, tga planer, tga planung, hls, hls planer, haustechnik", "electrical engineer": "elektroplaner, "
    "elektroplanung", "fire engineer": "fire safety, fire safety engineer, brandschutz, brandschutzplaner, brandschutzgutachter", "civil engineer": "bauingenieur, tiefbauplaner, "
    "verkehrsplaner", "building physics": "bauphysiker, bauphysik, acoustics", "surveyor": "vermesser, vermessung", "checking engineer": "checker, prüfingenieur, prüfer, prüfstatiker",
    "authority": "behörde, bauamt, bauaufsicht, building authority", "consultant": "berater, gutachter, fachplaner, sonderfachmann", "bim manager": "bim management, bim koordinator, "
    "bim coordinator", "document control": "document controller, planmanagement, dokumentenmanagement", "site manager": "site management, bauleiter, bauleitung, objektüberwachung",
    "contractor": "general contractor, main contractor, generalunternehmer, gu, bauunternehmen, baufirma, unternehmer, auftragnehmer, an",
    "subcontractor": "nachunternehmer, subunternehmer", "supplier": "manufacturer, lieferant, hersteller", "facility manager": "facility management, fm, betreiber, gebäudemanagement",
    "user": "nutzer, mieter, tenant", "appointing party": "informationsbesteller", "lead appointed party": "federführender informationsbereitsteller",
    "appointed party": "informationsbereitsteller"}.items() for name in names.split(", ")}


class SettingsError(Exception):
    """The settings or the registry cannot be used; the message says why."""


def defaults() -> dict:
    return {"schema": SETTINGS_SCHEMA, "container_pattern": "", "status_words": {k: list(v) for k, v in DEFAULT_WORDS.items()},
            "topics": list(DEFAULT_TOPICS), "disciplines": list(DEFAULT_DISCIPLINES), "parties": {}}


def load(path: Path) -> dict:
    """The settings, with defaults for what is missing. A mistake is reported, never ignored."""
    out = defaults()
    if not path.is_file():
        return out
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        raise SettingsError(f"{path.name} cannot be read ({type(exc).__name__}); correct it, or move it away and run brief --init") from None
    if not isinstance(data, dict) or data.get("schema") != SETTINGS_SCHEMA:
        raise SettingsError(f"{path.name} is not a settings file of this version ({SETTINGS_SCHEMA})")
    out.update({k: data[k] for k in out if k in data})
    words, parties = out["status_words"], out["parties"]
    if not isinstance(out["container_pattern"], str):
        raise SettingsError("container_pattern must be text")
    try:
        re.compile(out["container_pattern"])
        if out["container_pattern"] and re.compile(rf"(?:{out['container_pattern']})").fullmatch(""):
            raise SettingsError("container_pattern also matches an empty text")
    except (re.error, RecursionError, OverflowError) as exc:
        raise SettingsError(f"container_pattern is not a valid pattern ({exc})") from None
    if not isinstance(words, dict) or set(words) - set(STATUS) or not all(
            isinstance(v, list) and all(isinstance(w, str) and w.strip() for w in v) for v in words.values()):
        raise SettingsError(f"status_words must list words for {', '.join(STATUS)}")
    for name in ("topics", "disciplines"):
        if not isinstance(out[name], list) or not out[name] or not all(isinstance(t, str) and t.strip() for t in out[name]):
            raise SettingsError(f"{name} must be a list of words")
    if not isinstance(parties, dict) or not all(
            isinstance(p, dict) and isinstance(p.get("role", ""), str) and (p.get("may_approve") is None or isinstance(p["may_approve"], bool)) for p in parties.values()):
        raise SettingsError('parties must look like {"example.com": {"role": "architect", "may_approve": true}}')
    return out


def party(settings: dict, email: str) -> dict:
    """{'role', 'may_approve'} for an address: the address itself, its domain, or a domain above it."""
    table = {k.strip().lstrip("@").casefold(): v for k, v in settings["parties"].items()}
    email = (email or "").strip().casefold()
    name = email.rpartition("@")[2]
    found = table.get(email)
    while found is None and "." in name:
        found, name = table.get(name), name.partition(".")[2]
    return {"role": (found or {}).get("role", "").strip(), "may_approve": (found or {}).get("may_approve")}


class Register:
    """What the hub's registry says about drawings. Read-only; empty without a registry."""

    def __init__(self, path: Path = None):
        self.drawings, self.synced, self.path = {}, "", path
        if path is None:
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise SettingsError(f"{path.name} cannot be read ({type(exc).__name__}); give the project's _orchestrator/registry.json") from None
        if not isinstance(data, dict) or data.get("schema") != REGISTRY_SCHEMA:
            raise SettingsError(f"{path.name} is not a registry of haparchida-aec-orchestrator ({REGISTRY_SCHEMA})")
        self.synced = str(data.get("generated_at") or "")
        try:
            self._read(data.get("entities") or [])
        except (TypeError, AttributeError, ValueError) as exc:
            raise SettingsError(f"{path.name} has an unexpected form ({type(exc).__name__}); run the hub's sync again") from None

    def _read(self, entities: list) -> None:
        for ent in entities:
            kind, _, name = str(ent.get("key_raw") or ent.get("key") or "").partition(":")      # `key` has no spaces
            values = {k: v.get("value") for k, v in (ent.get("resolved") or {}).items() if isinstance(v, dict)}
            if kind == "container" and name:
                self._drawing(name).update({k: str(values.get(k) or "") for k in ("title", "revision", "status")})
            elif kind == "revision" and "/" in name:
                cid, _, rev = name.rpartition("/")
                self._drawing(cid)["revisions"][rev] = {"date": str(values.get("uploaded_at") or ""), "status": str(values.get("status") or ""),
                                                        "file": str(values.get("artifact.filename") or "")}

    def _drawing(self, cid: str) -> dict:
        return self.drawings.setdefault(cid, {"title": "", "revision": "", "status": "", "revisions": {}})

    def revision(self, cid: str, text: str) -> str:
        """The register's spelling of a revision a mail names: 'rev 2' is P02 if that is the only revision with this number."""
        known = self.drawings.get(cid, {}).get("revisions", {})
        same = [r for r in known if r.casefold() == text.casefold()]
        if not same and text.isdigit():
            same = [r for r in known if re.fullmatch(r"[A-Za-z]*0*" + (text.lstrip("0") or "0"), r)]
        return same[0] if len(same) == 1 else text.upper()


def suggest(recs: list, register: Register) -> tuple:
    """(settings, notes for the user): a first version made by counting."""
    out, notes = defaults(), []
    ids = list(register.drawings)
    other = [i for i in ids if not library.ISO_ID.fullmatch(i.upper())]
    if ids and len(other) > len(ids) / 2:
        shapes = Counter(_shape(i) for i in other)
        shape, count = shapes.most_common(1)[0]
        out["container_pattern"] = shape
        notes.append(f"drawing IDs: pattern taken from {count} of {len(ids)} IDs in the registry")
    else:
        notes.append("drawing IDs: ISO 19650 names with seven fields" + (f" ({len(ids) - len(other)} of {len(ids)} in the registry)" if ids else ""))
    domains = Counter(m for r in recs for m in {p["email"].rpartition("@")[2].casefold() for p in [r["from"], *r["to"], *r["cc"]]} if "." in m)
    for domain, _count in [d for d in domains.most_common() if d[0] not in FREE_MAIL][:30]:
        out["parties"][domain] = {"role": "", "may_approve": None}
    notes.append(f"mail domains: {len(out['parties'])} listed; give each a role such as client, architect or contractor (list in docs/reference.md), "
                 "and say who may approve (true or false)")
    return out, notes


def _shape(name: str) -> str:
    """'A-101.2' -> '[A-Z]+-\\d{3}\\.\\d{1}': letters by kind, digits by number."""
    return re.sub(r"[A-Za-z]+|\d+|[^A-Za-z\d]", lambda m: "[A-Z]+" if m.group(0).isalpha() else rf"\d{{{len(m.group(0))}}}"
                  if m.group(0).isdigit() else re.escape(m.group(0)), name)
