export const APPEARANCE_KEY = "classical-literature:appearance:v1";

// Synchronous head script avoids a bright flash before the saved dark mode loads.
// Only validated preferences become HTML attributes; no user content is executed.
export const appearanceBootstrap = `(function(){var m='system',p='jade';try{var s=JSON.parse(localStorage.getItem('${APPEARANCE_KEY}')||'{}');if(['light','dark','system'].includes(s.mode))m=s.mode;if(['jade','ocean','berry','graphite'].includes(s.palette))p=s.palette}catch(e){}var r=document.documentElement;r.dataset.mode=m;r.dataset.palette=p;r.dataset.theme=m==='system'?(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'):m})()`;
