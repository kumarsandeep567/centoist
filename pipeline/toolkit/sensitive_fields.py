"""One exclusion rule for DOM readers and recorded form answers."""
import re

# "pass" alone or as password / passcode / passwd / passphrase, never passport, passionate or compass
_PATTERN = r"pass(word|code|wd|phrase)|(?<![a-z])pass(?![a-z])|\bssn\b|social.?security|one.?time|otp\b|verification code"
_SENSITIVE = re.compile(_PATTERN, re.I)


def sensitive(field):
    """Check metadata only. Never inspect the answer to decide whether it is safe."""
    return (str(field.get("type", "")).lower() == "password"
            or str(field.get("k", "")).lower() == "password"
            or "one-time-code" in str(field.get("autocomplete", "")).lower().split()
            or any(_SENSITIVE.search(str(field.get(k) or "")) for k in ("q", "n", "id", "name", "label", "prompt")))


_JS = r"""(e,label='')=>{
  if(!e)return false;
  const attr=k=>e.getAttribute?.(k)||'';
  if(e.type==='password'||/(^|\s)one-time-code(\s|$)/i.test(e.autocomplete||attr('autocomplete')))return true;
  const root=e.getRootNode?.()||e.ownerDocument||document;
  const text=n=>n?.innerText||n?.textContent||'';
  const byId=id=>text(root.getElementById?.(id));
  const labels=[label,e.name,e.id,e.placeholder,attr('name'),attr('aria-label'),attr('label'),
    ...Array.from(e.labels||[],text),...attr('aria-labelledby').split(/\s+/).filter(Boolean).map(byId),
    text(e.closest?.('label')),text(e.closest?.('fieldset')?.querySelector?.('legend')),
    e.matches&&text(e.closest?.('[class*=_fieldEntry],.application-question,.custom-question,.input-row,.form-group,.ant-form-item')?.querySelector?.('label,legend'))];
  if(e.id)labels.push(byId(e.id+'-label'));
  return /__PATTERN__/i.test(labels.join(' '));
}""".replace("__PATTERN__", _PATTERN)


def safe_fields(expression):
    """Bind sensitive(e, optionalLabel) locally without installing page globals."""
    return "((sensitive)=>(%s))(%s)" % (expression, _JS)
