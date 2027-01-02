// Candidate built against the official Auth0 SPA SDK; hosted Universal Login owns
// passwords, password reset and MFA. Bundle SDK locally; never load remote scripts.
import {createAuth0Client} from '@auth0/auth0-spa-js';
const el=id=>document.getElementById(id);
const status=message=>{el('status').textContent=message;};
const allowed=new Set(['/v1/ownership/coverage','/v1/fundamentals/coverage']);
async function start(){
  const config=await fetch('/customer-config.json',{cache:'no-store',credentials:'same-origin',redirect:'error'}).then(r=>{if(!r.ok)throw Error('config');return r.json();});
  const issuer=new URL(config.issuer),api=new URL(config.apiOrigin);
  if(location.protocol!=='https:'||issuer.protocol!=='https:'||issuer.pathname!=='/'||issuer.username||issuer.password||issuer.port||issuer.search||issuer.hash||
     api.protocol!=='https:'||api.origin!==config.apiOrigin||!config.clientId||!config.audience||config.clientId===config.audience)throw Error('config');
  const auth=await createAuth0Client({domain:issuer.hostname,clientId:config.clientId,cacheLocation:'memory',useRefreshTokens:false,
    authorizationParams:{redirect_uri:location.origin+'/',audience:config.audience,scope:'openid profile read:capital-signal'}});
  // SDK validates its PKCE/state transaction; do not trust callback query parameters.
  const q=new URLSearchParams(location.search);
  if(q.has('code')||q.has('error')){
    try{await auth.handleRedirectCallback();}finally{history.replaceState(null,'',location.pathname);}
  }
  const present=await auth.isAuthenticated();
  el('signIn').disabled=false;
  el('signIn').onclick=()=>auth.loginWithRedirect().catch(()=>status('Login unavailable. Please try again.'));
  // Discard visible results immediately, even if provider logout fails or
  // an earlier authorized API response completes during logout.
  let signingOut=false;
  el('signOut').onclick=async()=>{
    signingOut=true;el('result').textContent='';el('products').hidden=true;el('signOut').hidden=true;el('entry').hidden=false;el('signIn').disabled=true;
    status('Signing out…');
    try{await auth.logout({logoutParams:{returnTo:location.origin+'/'}});}
    catch{status('Could not confirm provider sign-out. Close this browser tab.');}
  };
  el('entry').hidden=present;el('products').hidden=!present;el('signOut').hidden=!present;
  status(present?'':'Sign in using the secure hosted login.');
  for(const button of document.querySelectorAll('button[data-path]'))button.onclick=async()=>{
    const path=button.dataset.path;if(signingOut||!allowed.has(path))return;
    button.disabled=true;el('result').textContent='Checking access…';
    try{
      const accessToken=await auth.getTokenSilently();
      if(signingOut)return;
      const r=await fetch(api.origin+path,{headers:{Authorization:'Bearer '+accessToken},credentials:'omit',redirect:'error',cache:'no-store'});
      if(signingOut)return;
      if(!r.ok){el('result').textContent=r.status===403?'This product is not included in your current license.':r.status===401?'Session expired. Please sign in again.':'Data service unavailable.';return;}
      // textContent only: no injection of customer data as markup.
      const body=await r.json();if(!signingOut)el('result').textContent=JSON.stringify(body,null,2);
    }catch{if(!signingOut)el('result').textContent='Session or service unavailable. Please sign in again.';}finally{if(!signingOut)button.disabled=false;}
  };
}
start().catch(()=>status('Customer service is not configured. No credentials are collected here.'));
