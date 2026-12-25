(()=>{
const h=[...document.querySelectorAll('h1,h2,h3,p,span,div')].find(e=>e.children.length===0&&/^Apply to /.test(e.innerText.trim())&&e.getBoundingClientRect().width>0);
if(!h) return {err:'no modal'};
let dlg=h;while(dlg.parentElement&&!dlg.parentElement.innerText.includes('Skip to search'))dlg=dlg.parentElement;
window.__dlg=dlg;
const lab=e=>{let l='';if(e.id){const x=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(x)l=x.innerText}
 if(!l){const f=e.closest('fieldset');if(f){const lg=f.querySelector('legend');if(lg)l=lg.innerText}}
 if(!l)l=e.getAttribute('aria-label')||e.placeholder||'';return l.replace(/\s+/g,' ').trim()};
const f=[...dlg.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&e.type!=='file'&&e.type!=='password').map(e=>({tag:e.tagName,type:e.type,id:e.id,name:e.name,label:lab(e),value:(e.type==='radio'||e.type==='checkbox')?((e.checked?'[x] ':'[ ] ')+(e.value||'')):e.value,req:e.required||e.getAttribute('aria-required')==='true',opts:e.tagName==='SELECT'?[...e.options].map(o=>o.text).slice(0,20):undefined}));
return {fields:f,buttons:[...dlg.querySelectorAll('button')].map(b=>(b.innerText.trim()||b.getAttribute('aria-label')||'')).filter(Boolean),text:dlg.innerText.slice(0,4000)};})()
