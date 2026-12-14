import {test,expect} from '@playwright/test';

for(const width of [320,390,1280])test('usable first viewport without JavaScript at '+width,async({browser,baseURL})=>{
 const page=await browser.newPage({baseURL,javaScriptEnabled:false,viewport:{width,height:844}});
 try{
  await page.goto('/?lang=en');
  await expect(page.locator('#fti-boot, .fti-boot-card')).toHaveCount(0);
  await expect(page.locator('.hero h1')).toContainText('Membership');
  await expect(page.locator('.hero .primary')).toHaveAttribute('href','/app/');
  await expect(page.locator('.hero .outline')).toHaveAttribute('href','/token/');
  await expect(page.locator('.hero .primary')).toBeInViewport();
  expect(await page.locator('.hero img').evaluate(img=>img.naturalWidth)).toBeGreaterThan(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  await page.screenshot({path:'test-results/direct-'+width+'.png'});
 }finally{await page.close()}
});

for(const lang of ['en','fa','ar','zh-CN','tr','es','ru'])test('first view stays in place while JavaScript is delayed, '+lang,async({page})=>{
 await page.setViewportSize({width:390,height:844});
 const errors=[];
 page.on('pageerror',e=>errors.push(e.message));
 let release;
 const wait=new Promise(resolve=>{release=resolve});
 await page.route('**/assets/main-*.js',async route=>{await wait;await route.continue()});
 const measure=()=>page.evaluate(async()=>{
  await document.fonts.ready;
  return [...document.querySelectorAll('.hero h1,.hero .lead,.hero .actions a,.hero-art')].map(e=>{
   const {x,y,width,height}=e.getBoundingClientRect();
   return [e.innerText,x,y,width,height];
  });
 });
 let before;
 try{
  await page.goto('/?lang='+lang+'&sponsor=123',{waitUntil:'commit'});
  await expect(page.locator('html')).toHaveAttribute('lang',lang);
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await expect(page.locator('[data-first-view] .hero .primary')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('dir',['fa','ar'].includes(lang)?'rtl':'ltr');
  await expect(page.locator('#fti-boot')).toHaveCount(0);
  await expect(page.locator('.hero .primary')).toHaveAttribute('href','/app/');
  await expect(page.locator('.hero .outline')).toHaveAttribute('href','/token/');
  await page.locator('.hero img').evaluate(img=>img.decode());
  before=await measure();
  if(['en','fa'].includes(lang))await page.screenshot({path:'test-results/wait-'+lang+'.png',animations:'disabled'});
 }finally{release()}
 await expect(page.locator('[data-first-view]')).toHaveCount(0);
 await expect(page.locator('.snapshot')).toBeVisible();
 expect(await measure()).toEqual(before);
 expect(errors).toEqual([]);
 await expect(page).toHaveURL(/sponsor=123/);
});
