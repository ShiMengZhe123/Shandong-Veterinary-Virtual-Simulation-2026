
import {displayError} from './display-names.js';

export function bindLogin({submit,onBrowse}){
  const form=document.getElementById('login-form');
  const username=form.elements.username,password=form.elements.password,remember=form.elements.remember;
  const status=document.getElementById('login-status'),toggle=document.getElementById('login-reveal');
  const demos=document.getElementById('login-demos'),list=document.getElementById('login-demo-accounts');
  const loginButton=document.getElementById('login-submit');
  const key='hospital-remembered-account';
  let busy=false;
  const report=(text,error=false)=>{
    status.textContent=text;
    status.dataset.error=String(error);
  };
  function readRemembered(){
    try{
      username.value=localStorage.getItem(key)||'';
      remember.checked=Boolean(username.value);
    }catch{}
  }
  function mask(){
    password.type='password';
    toggle.textContent='显示';
    toggle.setAttribute('aria-pressed','false');
  }
  toggle.onclick=()=>{
    const show=password.type==='password';
    password.type=show?'text':'password';
    toggle.textContent=show?'隐藏':'显示';
    toggle.setAttribute('aria-pressed',String(show));
  };
  document.getElementById('login-browse').onclick=()=>onBrowse();
  form.onsubmit=async event=>{
    event.preventDefault();
    if(busy)return;
    busy=true;
    loginButton.disabled=true;
    report('正在验证账号…');
    const identity=username.value.trim();
    try{
      await submit({username:identity,password:password.value});
      try{
        if(remember.checked)localStorage.setItem(key,identity);
        else localStorage.removeItem(key);
      }catch{}
      password.value='';
      mask();
      report('');
    }catch(error){
      report(displayError(error),true);
      password.focus();
    }finally{
      busy=false;
      loginButton.disabled=false;
    }
  };
  function open(config){
    readRemembered();
    password.value='';
    mask();
    report('');
    list.replaceChildren();
    demos.hidden=!config;
    if(!config)return;
    document.getElementById('login-demo-password').textContent=config.password;
    for(const account of config.accounts){
      const entry=document.createElement('div');
      entry.className='login-demo-row';
      const accountButton=document.createElement('button');
      accountButton.type='button';
      accountButton.className='login-demo-account';
      const title=document.createElement('strong');
      title.textContent=account.label;
      const id=document.createElement('span');
      id.textContent=account.username;
      accountButton.append(title,id);
      accountButton.onclick=()=>{
        if(busy)return;
        username.value=account.username;
        password.value=config.password;
        mask();
        report('已填充 '+account.username+'。');
      };
      const quick=document.createElement('button');
      quick.type='button';
      quick.className='login-demo-quick';
      quick.textContent='登录';
      quick.setAttribute('aria-label','快速登录 '+account.username);
      quick.onclick=()=>{
        if(busy)return;
        accountButton.click();
        form.requestSubmit();
      };
      entry.append(accountButton,quick);
      list.append(entry);
    }
  }
  return {open};
}
