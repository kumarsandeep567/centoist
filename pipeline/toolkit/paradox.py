"""Paradox chat applications. Read the latest messages after each answer and confirm the final action with the user."""

OX_TA = "document.querySelector('textarea')"


def ox_tail(n=450):
    """The end of the conversation since 'Conversation Started'."""
    t = js("document.body.innerText"); i = t.rfind('Conversation Started')
    return t[max(i, 0):][-n:].replace('\n', ' | ')


def ox_options():
    return js("[...document.querySelectorAll('button,[role=button],[role=option],label')].filter(e=>e.getBoundingClientRect().width>0).map(e=>e.innerText.trim()).filter(Boolean).slice(-15)")


def ox_send(msg, w=6):
    """Type a free-text answer and press Enter."""
    click_expr(OX_TA); wait(0.3); type_text(msg); wait(0.5); press_key('Enter'); wait(w)
    return ox_tail()


def ox_pick(opt, w=6):
    """Click a quick-reply button / option whose text is exactly `opt` (the newest one on the page). click_expr
    classifies it: a Submit option goes through submit_guard()."""
    e = "[...document.querySelectorAll('button,[role=button],[role=option],label,li')].filter(e=>e.getBoundingClientRect().width>0&&e.innerText.trim()===%s).pop()" % json.dumps(opt)
    if not js("!!(%s)" % e):
        return 'NO OPTION %r in %s' % (opt, ox_options()[-8:])
    click_expr(e); wait(w)
    return ox_tail()


def ox_choose(opt, w=7):
    """Radio-style answer: click the label, then the 'Done' button when the bot shows one."""
    e = "[...document.querySelectorAll('label')].filter(e=>e.getBoundingClientRect().width>0&&e.innerText.trim()===%s).pop()" % json.dumps(opt)
    if not js("!!(%s)" % e):
        return 'NO OPTION %r in %s' % (opt, ox_options()[-8:])
    click_expr(e); wait(1)
    d = "[...document.querySelectorAll('button')].filter(e=>e.getBoundingClientRect().width>0&&e.innerText.trim()==='Done').pop()"
    if js("!!(%s)" % d):
        click_expr(d)
    wait(w)
    return ox_tail()
