// Independent of the application bundle. If it is late or unavailable,
// the server-rendered links and the English page still work.
import {language,initializeLanguage} from '../../frontend/language-policy.js';
const view=document.querySelector('[data-first-view]');
if(view){
 initializeLanguage();
 try{document.documentElement.dataset.theme=localStorage.getItem('fti-theme')==='light'?'light':'dark'}catch{}
 view.querySelector('select').value=language;
 const copy=__FIRST_COPY__[language];
 for(const el of view.querySelectorAll('[data-copy]'))el.textContent=copy[el.dataset.copy];
}
