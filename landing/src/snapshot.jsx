import React,{useEffect,useState} from 'react';
import {tokenPriceAmount,tokenPriceFreshness} from './token-price-view.mjs';
import {poolAmount,poolInteger} from './hourly-pool-view.mjs';
import {translate} from './public-locale.js';

const glyphs=[
 'M3 18h18M4 13l4-4 4 3 7-8m-5 0h5v5',
 'M4 8h16l-8-5-8 5m2 3v6m6-6v6m6-6v6M3 20h18',
 'M12 3 2 8l10 5 10-5-10-5M2 12l10 5 10-5M2 16l10 5 10-5',
 'M5 20a7 7 0 0 1 14 0M12 11a4 4 0 1 0 0-8 4 4 0 1 0 0 8M2 18a5 5 0 0 1 3-5m17 5a5 5 0 0 0-3-5'
];

// This read is independent of wallet initialization and the optional RPC charts.
export default function Snapshot({m,lang}){
 const [{data,busy,error},set]=useState({data:null,busy:true,error:false});
 const [refresh,reload]=useState(0);
 useEffect(()=>{
  let stopped=false,timer,abort;
  async function update(){
   clearTimeout(timer);
   if(stopped||document.hidden||abort)return;
   abort=new AbortController();
   const timeout=setTimeout(()=>abort?.abort(),8000);
   try{
    const response=await fetch('/api/state',{cache:'no-store',signal:abort.signal,credentials:'omit'});
    if(!response.ok)throw Error();
    const data=await response.json();
    if(![data.price,data.reserve,data.supply,data.count].every(n=>typeof n==='string'&&/^(0|[1-9]\d{0,77})$/.test(n))
      ||!Number.isSafeInteger(data.block)||data.block<=0||!Number.isSafeInteger(data.timestamp)
      ||data.timestamp<=0||data.timestamp*1000>Date.now()+60000)throw Error();
    if(!stopped)set({data,busy:false,error:false});
   }catch{
    if(!stopped)set(prev=>({...prev,busy:false,error:true}));
   }finally{
    clearTimeout(timeout);
    abort=null;
    if(!stopped&&!document.hidden)timer=setTimeout(update,30000);
   }
  }
  document.addEventListener('visibilitychange',update);
  update();
  return ()=>{stopped=true;clearTimeout(timer);abort?.abort();document.removeEventListener('visibilitychange',update)};
 },[refresh]);
 const stale=error||!data||tokenPriceFreshness(data.timestamp)!=='fresh';
 function size(value){
  const n=BigInt(value);
  if(n<10000000000000000n)return poolAmount(value,lang);
  // Only the overview rounds amounts. Quoting and writes use contract values.
  return poolAmount(String((n+5000000000000000n)/10000000000000000n*10000000000000000n),lang);
 }
 const rows=[
  [m('price'),data&&data.supply!=='0'?tokenPriceAmount(data.price,lang):null,'USD'],
  [m('reserve'),data&&size(data.reserve),'USD'],
  [m('supply'),data&&size(data.supply),'FTI'],
  [m('accounts'),data&&poolInteger(data.count,lang),'']
 ];
 const observed=data?new Date(data.timestamp*1000):null;
 return <section className="container snapshot" aria-label={m('live')}>
  <dl>{rows.map(([name,value,unit],i)=><div key={name}>
   <dt><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={glyphs[i]}/></svg>{name}</dt>
   <dd><bdi dir="ltr">{value??'—'}</bdi> <small>{unit}</small></dd>
  </div>)}</dl>
  <div className="readout"><span className={stale?'delayed':''} role="status">
   <i/>{data?(stale?m('lastRead'):m('live')):busy?m('loading'):m('noRead')}
   {observed&&<time dateTime={observed.toISOString()}>{observed.toLocaleString(lang,{dateStyle:'short',timeStyle:'medium'})}</time>}
  </span>
  <button type="button" disabled={busy} onClick={()=>{set(prev=>({...prev,busy:true}));reload(n=>n+1)}} aria-label={translate('Refresh',lang,'تازه‌سازی')}>⟳</button>
  <a href="#live-data">{m('inspect')} <span aria-hidden="true">↓</span></a></div>
 </section>;
}
