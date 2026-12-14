import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';

test('public HTML starts on the destination, without a splash or executable inline code',()=>{
 const built=fs.readFileSync('landing/dist/index.html','utf8');
 assert.match(built,/src="\/assets\/main-[A-Z0-9]+\.js"/);
 assert.match(built,/class="hero container"/);
 assert.match(built,/href="\/app\/"/);
 assert.match(built,/href="\/token\/"/);
 assert.match(built,/src="\/assets\/first-language-[a-f0-9]+\.js"/);
 assert.match(built,/Membership/);
 assert.doesNotMatch(built,/__FIRST_|__APP_|<script(?![^>]*src=)[^>]*>/i);
 for(const route of ['','token-site/','whitepaper/','roadmap/','support/','vpn/']){
  const html=fs.readFileSync('landing/dist/'+route+'index.html','utf8');
  assert.match(html,/<h1>/);
  assert.doesNotMatch(html,/fti-boot|Loading…|در حال بارگذاری|If loading does not finish/);
  for(const [,asset]of html.matchAll(/(?:src|href|srcSet)="(\/assets\/[^"]+)"/ig))assert(fs.existsSync('landing/dist'+asset),asset);
 }
});
