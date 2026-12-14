import React from 'react';
import {LANGUAGES} from '../../frontend/language-policy.js';
import mark from './assets/fti-mark-compact.webp';
import heroArtwork from './assets/fti-orbit.webp';
import mobileArtwork from './assets/fti-orbit-mobile.webp';

export const app=__FTI_APP_URL__||'/app/';
export const servicePath=name=>__FTI_STATIC_SERVICES__?'/?service='+name:'/'+name+'/';

export function Icon({kind='arrow',...props}){
 const paths={sun:'M12 2v2m0 16v2M2 12h2m16 0h2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42m0-14.14-1.42 1.42m-11.3 11.3-1.42 1.42M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0',moon:'M20 14A9 9 0 0 1 10 4 9 9 0 1 0 20 14Z',menu:'M3 6h18M3 12h18M3 18h18',close:'M5 5l14 14M19 5 5 19',arrow:'M7 17 17 7M7 7h10v10',member:'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M16 3a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-3.87',token:'M7 10h10M7 14h7',support:'M4 13v-2a8 8 0 0 1 16 0v2M4 12H2v6h4v-6H4M20 12h2v6h-4v-6h2M18 18a6 6 0 0 1-6 4',shield:'m12 3 8 4v5c0 5-8 10-8 10S4 17 4 12V7l8-4Zm-4 9 3 3 5-6',code:'m8 7-5 5 5 5m8-10 5 5-5 5m-3-13-2 16',book:'M12 6C9 3 4 3 2 4v15c3-1 7-1 10 2 3-3 7-3 10-2V4c-2-1-7-1-10 2Zm0 0v15',check:'m5 12 4 4L19 6'};
 return <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{kind==='member'&&<circle cx="9" cy="7" r="4"/>}{kind==='token'&&<circle cx="12" cy="12" r="10"/>}<path d={paths[kind]||paths.arrow}/></svg>;
}
export function Logo(){return <a href="/" className="brand" aria-label="FTI Protocol"><span className="brand-image"><img src={mark} width="48" height="48" alt="" fetchPriority="high"/></span><span>FTI <small>PROTOCOL</small></span></a>}

// The build and the interactive page use the same labels, destinations and artwork.
export function Header({m,t,lang,languageLabel,setLanguage,light=false,setLight,menu=false,setMenu}){
 return <header className="header" id="top"><div className="container nav"><Logo/><nav id="navigation" className={menu?'navigation is-open':'navigation'} aria-label={t.menu}>
  {[[app,m('members')],['/token/#trade',m('trade')],[setMenu?'#protocol':'/token-site/',m('how')],['/whitepaper/',m('docs')],[servicePath('support'),m('support')]].map(([url,label])=><a key={url} href={url} onClick={()=>setMenu(false)}>{label}</a>)}
 </nav><div className="nav-tools"><select className="landing-language" aria-label={languageLabel} disabled={!setLanguage} value={lang} onChange={event=>setLanguage(event.target.value)}>{LANGUAGES.map(item=><option key={item.code} value={item.code} lang={item.code}>{item.label}</option>)}</select><button className="icon-button" disabled={!setLight} onClick={()=>setLight(!light)} aria-label={t.theme} aria-pressed={light}><Icon kind={light?"moon":"sun"}/></button><a className="button primary nav-launch" href={app}>{m('workspace')} <Icon/></a><button className="icon-button mobile-menu" disabled={!setMenu} onClick={()=>setMenu(!menu)} aria-expanded={menu} aria-controls="navigation" aria-label={t.menu}><Icon kind={menu?"close":"menu"}/></button></div></div></header>;
}

export function Hero({m}){
 const heroTitle=[m('headline'),m('emphasis')];
 return <section className="hero container"><div className="hero-copy"><div className="eyebrow"><svg viewBox="0 0 20 20" fill="currentColor" aria-hidden="true"><path d="M10 0 16 6 13.5 8.5 10 5 6.5 8.5 4 6ZM10 20 4 14 6.5 11.5 10 15 13.5 11.5 16 14ZM0 10 2.5 7.5 5 10 2.5 12.5ZM15 10l2.5-2.5L20 10l-2.5 2.5ZM7.5 10 10 7.5 12.5 10 10 12.5Z"/></svg> BNB Smart Chain</div><h1>{heroTitle[0]}<br/><em>{heroTitle[1]}</em></h1><p className="lead">{m('heroText')}</p><div className="actions"><a className="button primary" href={app}>{m('workspace')} <Icon/></a><a className="button outline" href="/token/">{m('trade')} <Icon kind="token"/></a></div></div><div className="hero-art" aria-hidden="true"><div className="orbit"><picture><source media="(max-width:730px)" srcSet={mobileArtwork}/><img src={heroArtwork} alt="" fetchPriority="high" width="1672" height="941"/></picture><span className="floating-mark"/></div></div></section>;
}
