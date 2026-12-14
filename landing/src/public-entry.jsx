import React from 'react';
import {createRoot} from 'react-dom/client';
import {initializeLanguage} from '../../frontend/locale.js';
import {PublicSite} from './public-site.jsx';
import '@fontsource-variable/manrope';
import '@fontsource-variable/vazirmatn';
import './public-style.css';
import '../../frontend/global-interface.css';
import '../../frontend/glass-interface.css';
import './library-pages.css';
initializeLanguage();
try{document.documentElement.dataset.theme=localStorage.getItem('fti-theme')==='light'?'light':'dark';}catch{}
createRoot(document.getElementById('root')).render(<PublicSite/>);
