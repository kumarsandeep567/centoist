// jobs.a16z.com listing -> JSON rows in the cli/vc_boards.py shape
JSON.stringify([...document.querySelectorAll('article')].map(a => {
  const t = a.querySelector('time');
  const line = t ? t.closest('div') : null;
  // the time line is [salary ·] location · time; salary spans carry a "$" or "Equity"
  const parts = line ? [...line.querySelectorAll(':scope > span > span')].map(s => s.innerText.trim()).filter(x => x && x !== '·') : [];
  const pay = parts.filter(x => /\$|equity/i.test(x));
  const locs = parts.filter(x => !/\$|equity/i.test(x));
  const apply = [...a.querySelectorAll('a[target=_blank]')].find(x => /apply/i.test(x.innerText));
  return {
    source: 'a16z',
    company: (a.querySelector('div a') || {}).innerText || '',
    title: (a.querySelector('h2') || {}).innerText || '',
    locations: locs.length ? locs[0].split(' · ') : [],
    apply_url: apply ? apply.href : '',
    posted: t ? t.getAttribute('datetime') : null,
    salary: pay[0] || null,
    min_years: null,
  };
}).filter(r => r.title))
