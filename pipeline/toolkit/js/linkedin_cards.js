(()=>{const out=[];for(const c of document.querySelectorAll('div[role=button][componentkey^="job-card-component-ref-"]')){
const id=c.getAttribute('componentkey').replace('job-card-component-ref-','');
const lines=c.innerText.split('\n').map(s=>s.trim()).filter(Boolean);
out.push({id,lines:[...new Set(lines)].slice(0,12)});}return out;})()
