import {test,expect} from '@playwright/test';
import fs from 'node:fs';
import {COLLATERAL_ABI} from '../../core/deployment-network.mjs';
const cfg=JSON.parse(fs.readFileSync(new URL('../../deployments/mainnet-20261016.json',import.meta.url)));
const fixture=JSON.parse(fs.readFileSync(new URL('../../preview/state.json',import.meta.url)));

test('membership stepper updates amounts without submitting or overriding overdue settlement',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const methods=[];
 await page.route('**/api/config',route=>route.fulfill({json:cfg}));
 await page.route('**/abi/*',route=>{
  const name=new URL(route.request().url()).pathname.split('/').at(-1);
  const abi=name==='Collateral'?COLLATERAL_ABI:JSON.parse(fs.readFileSync(new URL('../../artifacts/'+name+'.json',import.meta.url))).abi;
  return route.fulfill({json:abi});
 });
 const now=Math.floor(Date.now()/1000);
 await page.route('**/api/state*',route=>route.fulfill({json:{...fixture,phase:'0',monthPhase:'0',timestamp:now,epochEnd:now-1,block:139200000}}));
 await page.route('**/rpc',route=>{
  const data=route.request().postDataJSON();
  const fail=call=>{
   methods.push(call.method);
   return call.method==='eth_chainId'?{jsonrpc:'2.0',id:call.id,result:'0x38'}:{jsonrpc:'2.0',id:call.id,error:{code:-32000,message:'Fixture'}};
  };
  return route.fulfill({json:Array.isArray(data)?data.map(fail):fail(data)});
 });
 await page.goto('/app/?lang=fa#network');
 const field=page.locator('#fti-units');
 await expect(page.locator('#connect')).toBeEnabled();
 await expect(page.locator('#membership-availability')).toContainText('تسویه عقب افتاده');
 await page.evaluate(()=>{window.submits=0;document.querySelector('#register-form').addEventListener('submit',e=>{window.submits++;e.preventDefault()})});
 const plus=page.getByRole('button',{name:'افزایش تعداد یونیت'});
 const minus=page.getByRole('button',{name:'کاهش تعداد یونیت'});
 await plus.click();await plus.click();
 await expect(field).toHaveValue('3');
 await expect(page.locator('#registration-cost')).toHaveText(/(300|۳۰۰) USD/);
 await minus.click();await minus.click();await minus.click();
 await expect(field).toHaveValue('1');
 await field.fill('12');await plus.click();
 await expect(page.locator('#registration-cost')).toHaveText(/(1,300|۱٬۳۰۰) USD/);
 await expect(page.locator('#register-button')).toBeDisabled();
 expect(await page.evaluate(()=>window.submits)).toBe(0);
 expect(methods.filter(m=>/sign|sendTransaction/i.test(m))).toEqual([]);
});

test('rounding, stale data and price unavailable on zero supply',async({page})=>{
 const state={...fixture,price:'120000000000000000',reserve:'101999000000000000000',supply:'850000000000000000000',count:'12',block:117,timestamp:Math.floor(Date.now()/1000)-300};
 let ok=true;
 await page.route('**/api/state',route=>ok?route.fulfill({json:state}):route.fulfill({status:503,body:'{}'}));
 await page.goto('/?lang=en');
 const panel=page.locator('.snapshot');
 await expect(panel).toContainText('Last known values');
 await expect(panel.locator('dd').nth(1)).toContainText('102');
 await expect(panel.locator('dd').first()).toContainText('0.12000000');
 state.supply='0';await panel.getByRole('button').click();
 await expect(panel.locator('dd').first()).toContainText('—');
 ok=false;await page.reload();
 await expect(panel).toContainText('Contract data unavailable');
 await expect(page.locator('.hero .primary')).toBeVisible();
});

test('point examples recalculate with no network or wallet',async({page})=>{
 await page.goto('/?lang=en');
 const lab=page.locator('.point-lab');
 await lab.locator('input').nth(0).fill('18');
 await lab.locator('input').nth(1).fill('11');
 await lab.locator('input').nth(2).fill('7');
 await expect(lab.locator('dd')).toHaveText(['7','4','7']);
 await lab.locator('input').nth(2).fill('');
 await expect(lab.locator('dd')).toHaveText(['—','—','—']);
});
