"""Match ordered alternatives against normalized option labels. Prefer an unambiguous exact match and return the original option index."""
import re

__all__ = ["norm_label", "pick_option", "pick_option_why"]


def norm_label(label):
    """The label as compared: stripped, inner whitespace collapsed (None -> '')."""
    return " ".join(str(label or "").split())


def _alts(alternatives):
    if alternatives is None:
        return []
    if isinstance(alternatives, str):
        return [alternatives]
    return [a for a in alternatives if a is not None]


def pick_option_why(options, alternatives):
    """(index, why). index is the position in `options` of the chosen label, or None. why says which alternative
    chose it, or, on a miss, what each alternative did ('no hit' / 'N hits: a | b' / 'bad regex')."""
    labels = [norm_label(o) for o in (options or [])]
    alts = _alts(alternatives)
    if not labels:
        return None, "no options"
    if not alts:
        return None, "no alternatives"
    notes = []
    for alt in alts:
        alt = str(alt)
        if not alt.strip():
            notes.append("%r: blank alternative, skipped" % alt)
            continue
        try:
            rx = re.compile(alt, re.I)
        except re.error as e:
            rx, bad = None, str(e)
        hits = [i for i, t in enumerate(labels) if t and rx.search(t)] if rx else []
        if len(hits) == 1:
            return hits[0], "%r matched %r" % (alt, labels[hits[0]])
        if len(hits) > 1:
            # tie-break: the one hit the regex matches in full ('^No\\b' -> 'No' over 'No, but ...'),
            # else hits that all share one label (a list that repeats an option) give the first
            full = [i for i in hits if rx.fullmatch(labels[i])]
            if len(full) == 1:
                return full[0], "%r matched %r in full (of %d hits)" % (alt, labels[full[0]], len(hits))
            if len({labels[i].casefold() for i in hits}) == 1:
                return hits[0], "%r matched %d options all labelled %r; took the first" % (alt, len(hits), labels[hits[0]])
        exact = [i for i, t in enumerate(labels) if t and t.casefold() == norm_label(alt).casefold()]
        if len(exact) == 1:
            return exact[0], "%r equals %r (regex gave %d hits)" % (alt, labels[exact[0]], len(hits))
        if rx is None:
            notes.append("%r: bad regex (%s)" % (alt, bad))
        elif not hits:
            notes.append("%r: no hit" % alt)
        else:
            notes.append("%r: %d hits: %s" % (alt, len(hits), " | ".join(labels[i] for i in hits)))
    return None, "no option picked; " + "; ".join(notes) + "; options: " + " | ".join(labels)


def pick_option(options, alternatives):
    """Index in `options` (label strings) of the option the alternatives pick, else None. See the module doc."""
    return pick_option_why(options, alternatives)[0]
