# SPDX-License-Identifier: MIT
"""Groups mails into conversations and links them to each other."""
from __future__ import annotations

import hashlib
from datetime import datetime

from . import mail_parts
from .notes import strip_prefixes

TOPIC_DAYS = 30             # a reply without identifiers joins the latest mail with the same topic, at most this old


class _Groups:
    def __init__(self):
        self.parent = {}

    def find(self, x):
        self.parent.setdefault(x, x)
        root = x
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[x] != root:
            self.parent[x], x = root, self.parent[x]
        return root

    def join(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def _conversation(rec: dict) -> str:
    """Bytes 6 to 21 of the conversation index name the conversation."""
    guid = rec["conversation_index"][12:44]
    return "c:" + guid if len(guid) == 32 and guid.strip("0") else ""


def _node(rec: dict) -> str:
    return "m:" + (rec["message_id"] or rec["id"])


def sort_key(rec: dict) -> tuple:
    return (rec["sent_utc"] or rec["received_utc"] or rec["date_local"] or "9999", rec["id"])


def _days(a: dict, b: dict) -> float:
    try:
        one, two = (datetime.fromisoformat(sort_key(r)[0].replace("Z", "")) for r in (a, b))    # Python 3.10 rejects the 'Z'
        return abs((one - two).total_seconds()) / 86400
    except (ValueError, TypeError):
        return float("inf")


def _parent_missing(rec: dict, linked: dict, message_ids: set) -> bool:
    """True if the link leads to an earlier mail of the chain, because the answered mail itself is not in the archive."""
    if rec["link_source"] not in ("references", "conversation_index"):
        return False
    named = rec["in_reply_to"] or next(reversed(rec["references"]), "")
    if named:
        return named not in message_ids
    return rec["conversation_index"].lower()[:-10] != linked["conversation_index"].lower()


def _root(rec: dict) -> str:
    """A name for the conversation that does not depend on which of its mails are in the archive."""
    return _conversation(rec) or "m:" + next(iter(rec["references"]), rec["in_reply_to"] or rec["message_id"] or rec["id"])


def _name(groups: _Groups, recs: list) -> None:
    named = {}
    for r in recs:                                      # in time order, so the first mail names the conversation
        root = groups.find(_node(r))
        if root not in named:
            named[root] = "t-" + hashlib.sha256(_root(r).encode("utf-8")).hexdigest()[:12]
        r["thread_id"] = named[root]


def link(recs: list) -> tuple:
    """Sets thread_id, role, reply_to, forward_of, quotes ... on every record. Returns (history records, statistics)."""
    recs.sort(key=sort_key)
    groups, by_topic = _Groups(), {}
    for r in recs:
        node, topic = _node(r), strip_prefixes(r["topic"] or r["subject"]).casefold()
        for ref in [*r["references"], r["in_reply_to"]]:
            if ref:
                groups.join(node, "m:" + ref)
        if _conversation(r):
            groups.join(node, _conversation(r))
        if not (r["references"] or r["in_reply_to"] or _conversation(r)) and mail_parts.subject_family(r["subject"]) != "none":
            before = by_topic.get(topic)
            if before is not None and len(topic) >= 4 and _days(before, r) <= TOPIC_DAYS:
                groups.join(node, _node(before))
        by_topic[topic] = r
    _name(groups, recs)

    work = []
    for r in recs:
        sender = r["from"]
        shown = f"{sender['name']} <{sender['email']}>" if sender["email"] else sender["name"]
        parsed = {"own": r["text"], "segments": r["quoted_parts"]}
        found = mail_parts.classify({"subject": r["subject"], "from": shown, "conversation_index": r["conversation_index"],
                                     "in_reply_to": r["in_reply_to"], "references": r["references"]}, parsed)
        r["role"], r["role_evidence"], r["role_conflict"] = found["role"], found["evidence"], found["conflict"]
        work.append({"uid": r["id"], "message_id": r["message_id"], "in_reply_to": r["in_reply_to"], "references": r["references"],
                     "conversation_index": r["conversation_index"], "thread_id": r["thread_id"], "role": r["role"],
                     "from": shown, "from_id": (sender["email"] or "name:" + sender["name"]).casefold(), "category": r["category"],
                     "date": (r["sent_utc"] or r["received_utc"] or "")[:10], "sort_key": sort_key(r)[0],
                     "body_new": r["text"], "segments": [dict(s) for s in r["quoted_parts"]]})
    history, stats = mail_parts.link_mails(work)
    by_id = {r["id"]: r for r in recs}
    message_ids = {r["message_id"] for r in recs if r["message_id"]}
    for r, w in zip(recs, work):
        r["reply_to"], r["forward_of"], r["link_source"] = w["reply_to_uid"], w["forward_of_uid"], w["link_source"]
        r["quotes"], r["same_text_as"], r["answers_in_quote"] = w["quotes"], w["same_text_as"], w["inline_added"]
        r["main_text"] = w["body_main"]
        parent = by_id.get(r["reply_to"] or r["forward_of"])
        r["parent_missing"] = parent is not None and _parent_missing(r, parent, message_ids)
        if parent is not None:
            groups.join(_node(r), _node(parent))
    _name(groups, recs)
    for h in history:
        h["thread_id"] = by_id[h["seen_in"][0]]["thread_id"]
    return history, stats
