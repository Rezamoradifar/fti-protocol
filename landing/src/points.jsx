import React,{useState} from 'react';
import {translate} from './public-locale.js';

export function Points({m,lang}){
 const [values,set]=useState(['15','20','5']);
 const [left,right,cap]=values.map(Number);
 const matched=Math.min(left,right),payable=Math.min(matched,cap);
 const t=(en,fa)=>translate(en,lang,fa);
 const labels=[t('Left points','امتیاز چپ'),t('Right points','امتیاز راست'),t('Hourly point cap','سقف امتیاز ساعتی')];
 const complete=values.every(Boolean);
 return <section id="network" className="container point-lab">
  <div id="binary"><p className="eyebrow">{m('members')}</p>
   <h2>{m('calculator')}</h2><p>{m('example')}</p>
   <a className="text-link" href="/app/#network">{m('members')} <span aria-hidden="true">↗</span></a>
  </div>
  <div className="lab-body">
   <div className="lab-fields">{labels.map((label,i)=><label key={label}>{label}
    <input type="number" dir="ltr" inputMode="numeric" min="0" max="1000000" step="1" value={values[i]}
     onChange={event=>{
      const v=event.target.value;
      if(/^\d*$/.test(v)&&Number(v)<=1e6)set(values.map((old,j)=>j===i?v:old));
     }}/>
   </label>)}</div>
   <dl className="lab-results" aria-live="polite">
    {[[t('Payable points','امتیاز قابل پرداخت'),payable],[t('Flushed matches','تعادل حذف‌شده'),matched-payable],[t('Carried difference','اختلاف ذخیره‌شده'),Math.abs(left-right)]].map(([label,n])=>
     <div key={label}><dt>{label}</dt><dd>{complete?n.toLocaleString(lang):'—'}</dd></div>)}
   </dl>
  </div>
 </section>;
}
