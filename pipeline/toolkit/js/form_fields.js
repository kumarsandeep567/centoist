(()=>{const f=__ROOT__;
const lab=e=>{let l='';if(e.id){const x=document.querySelector('label[for="'+CSS.escape(e.id)+'"]');if(x)l=x.innerText}
 if(!l&&e.getAttribute('aria-labelledby')){l=e.getAttribute('aria-labelledby').split(' ').map(i=>document.getElementById(i)?.innerText||'').join(' ')}
 if(!l){const fs=e.closest('fieldset');if(fs){const lg=fs.querySelector('legend');if(lg)l=lg.innerText}}
 if(!l)l=e.getAttribute('aria-label')||e.placeholder||'';return l.replace(/\s+/g,' ').trim()};
return [...f.querySelectorAll('input,select,textarea')].filter(e=>e.type!=='hidden'&&e.type!=='password'&&(e.getBoundingClientRect().width>0||['file','radio','checkbox'].includes(e.type))).map(e=>({tag:e.tagName,type:e.type,id:e.id,name:e.name,role:e.getAttribute('role'),label:lab(e).slice(0,140),value:(e.type==='radio'||e.type==='checkbox')?(e.checked?'[x]':'[ ]'):(e.type==='file'?[...e.files].map(x=>x.name).join(','):e.tagName==='SELECT'?(e.selectedOptions[0]||{}).text:e.value),req:e.required||e.getAttribute('aria-required')==='true'}));})()
