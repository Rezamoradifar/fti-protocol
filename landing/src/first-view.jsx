import React from 'react';
import {renderToStaticMarkup} from 'react-dom/server';
import {Header,Hero,app} from './intro.jsx';
import {homeMessage} from './home-messages.js';

const titles={
 'token-site':'FTI Token', whitepaper:'Protocol whitepaper', roadmap:'Roadmap',
 support:'Support', vpn:'NodeShield VPN'
};

// Keep the links usable even in a browser that blocks all scripts. No quote,
// account or network state is embedded in the static response.
export function firstView(route){
 if(route){
  if(!titles[route])throw Error('Missing document title for '+route);
  return renderToStaticMarkup(<main className="document-intro">
   <a href="/">FTI Protocol</a><h1>{titles[route]}</h1>
   <nav><a href={app}>Open app</a><a href="/token/">Token market</a></nav>
  </main>);
 }
 const m=key=><span data-copy={key}>{homeMessage(key,'en')}</span>;
 const html=renderToStaticMarkup(<div data-first-view="">
  <Header m={m} lang="en" languageLabel="Choose language" t={{menu:'Menu',theme:'Theme'}}/>
  <main id="main"><Hero m={m}/></main>
 </div>);
 // React 19 prepends image hints. The document head already provides
 // media-specific preloads, so never request both hero sizes.
 const start=html.indexOf('<div data-first-view=');
 if(start<0)throw Error('Missing homepage markup');
 return html.slice(start);
}
