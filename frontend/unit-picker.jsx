import React,{useRef} from 'react';
import {t} from './locale.js';

// Keep the existing named, uncontrolled form field. The controller also updates
// it when a wallet changes, and remains responsible for the cost and submission.
export function UnitPicker(){
 const input=useRef(null);
 function step(delta){
  const field=input.current;
  if(!field||field.disabled)return;
  const n=/^[1-9]\d*$/.test(field.value)?BigInt(field.value)+delta:1n;
  field.value=String(n<1n?1n:n);
  field.dispatchEvent(new Event('input',{bubbles:true}));
 }
 return <div className="unit-picker">
  <label htmlFor="fti-units">{t('Number of units')}</label>
  <div className="unit-stepper" dir="ltr">
   <button type="button" aria-label={t('Decrease units')} aria-controls="fti-units" data-unit-step="down" onClick={()=>step(-1n)}>−</button>
   <input ref={input} id="fti-units" name="units" type="number" min="1" step="1" defaultValue="1" inputMode="numeric" aria-describedby="registration-cost" required/>
   <button type="button" aria-label={t('Increase units')} aria-controls="fti-units" data-unit-step="up" onClick={()=>step(1n)}>+</button>
  </div>
 </div>;
}
