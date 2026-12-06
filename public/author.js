(()=>{
"use strict";
function tokSplit(s){return String(s||"").match(/[\u4e00-\u9fff]|[A-Za-z0-9_]+|\s+|./g)||[];}
function renderWordDiff(el,before,after){
  if(!el)return;
  el.replaceChildren();
  const a=tokSplit(before),b=tokSplit(after);
  if(a.join("")===b.join("")){el.textContent="(no diff)";return;}
  if(a.length*b.length>160000){
    const d=document.createElement("del");d.className="wh-del";d.textContent=before;
    const i=document.createElement("ins");i.className="wh-ins";i.textContent=after;
    el.append(d," ",i);return;
  }
  const m=a.length,n=b.length,dp=Array.from({length:m+1},()=>new Uint16Array(n+1));
  for(let i=m-1;i>=0;i--)for(let j=n-1;j>=0;j--)dp[i][j]=a[i]===b[j]?dp[i+1][j+1]+1:Math.max(dp[i+1][j],dp[i][j+1]);
  const ops=[];let i=0,j=0;
  while(i<m&&j<n){
    if(a[i]===b[j]){ops.push(["eq",a[i]]);i++;j++;}
    else if(dp[i+1][j]>=dp[i][j+1]){ops.push(["del",a[i++]]);}
    else{ops.push(["ins",b[j++]]);}
  }
  while(i<m)ops.push(["del",a[i++]]);
  while(j<n)ops.push(["ins",b[j++]]);
  for(let k=0;k<ops.length;){
    const kind=ops[k][0];let chunk="";
    while(k<ops.length&&ops[k][0]===kind){chunk+=ops[k][1];k++;}
    if(kind==="eq"){el.append(document.createTextNode(chunk));}
    else{
      const node=document.createElement(kind==="del"?"del":"ins");
      node.className=kind==="del"?"wh-del":"wh-ins";
      node.textContent=chunk;
      el.append(node);
    }
  }
}
function bindAuthorTools(cfg){
  const draft=cfg.draft,quietSel=cfg.quietSelect,badge=cfg.authorshipBadge,
    saveBtn=cfg.saveSnapshotBtn,listEl=cfg.snapshotList,diffEl=cfg.snapshotDiff,
    lbl=cfg.label,onDraftChange=cfg.onDraftChange;
  let pastedChars=0,typedChars=0,lastLen=0,showAuth=true;
  const snaps=[];
  function renderAuth(){
    if(!badge)return;
    const curLen=draft.value.replace(/\s+/g,"").length;
    if(!curLen){pastedChars=0;typedChars=0;}
    const tot=Math.max(1,typedChars+pastedChars);
    const humPct=curLen?Math.round((typedChars/tot)*100):100;
    badge.hidden=!showAuth;
    badge.textContent=lbl("人工 "+humPct+"%"+(pastedChars?" | 粘贴 "+(100-humPct)+"%":""),"Human "+humPct+"%"+(pastedChars?" | Pasted "+(100-humPct)+"%":""));
  }
  draft.addEventListener("paste",ev=>{
    const txt=(ev.clipboardData&&ev.clipboardData.getData("text"))||"";
    pastedChars+=txt.replace(/\s+/g,"").length;
    setTimeout(()=>{lastLen=draft.value.length;renderAuth();},0);
  });
  draft.addEventListener("input",()=>{
    const delta=draft.value.length-lastLen;
    if(delta>0&&delta<=12)typedChars+=delta;
    else if(delta<0&&pastedChars>0)pastedChars=Math.max(0,pastedChars+delta);
    lastLen=draft.value.length;
    renderAuth();
  });
  window.addEventListener("keydown",ev=>{
    if(ev.altKey&&ev.key.toLowerCase()==="a"){ev.preventDefault();showAuth=!showAuth;renderAuth();}
  });
  if(quietSel){
    const applyQuiet=()=>{document.documentElement.dataset.quiet=quietSel.value||"polish";};
    quietSel.addEventListener("change",applyQuiet);
    applyQuiet();
  }
  function renderSnaps(){
    if(!listEl)return;
    listEl.replaceChildren();
    if(!snaps.length){
      const p=document.createElement("p");p.className="mn";
      p.textContent=lbl("尚无本地快照。","No local snapshots yet.");
      listEl.append(p);return;
    }
    snaps.slice().reverse().forEach(sn=>{
      const row=document.createElement("div");row.className="finding-item ok";
      const hd=document.createElement("div");hd.className="finding-head";
      hd.textContent=sn.name+" ("+sn.text.replace(/\s+/g,"").length+"c)";
      const acts=document.createElement("div");acts.className="br";
      const cmp=document.createElement("button");cmp.type="button";cmp.className="b bs";cmp.textContent=lbl("对比当前","Diff");
      cmp.onclick=()=>{renderWordDiff(diffEl,sn.text,draft.value);};
      const rst=document.createElement("button");rst.type="button";rst.className="b bs";rst.textContent=lbl("恢复","Restore");
      rst.onclick=()=>{draft.value=sn.text;lastLen=sn.text.length;if(onDraftChange)onDraftChange();renderAuth();};
      acts.append(cmp,rst);row.append(hd,acts);listEl.append(row);
    });
  }
  if(saveBtn){
    saveBtn.onclick=()=>{
      const t=draft.value;
      if(!t.trim())return;
      const idx=snaps.length+1;
      snaps.push({id:idx,name:lbl("快照 #"+idx,"Snap #"+idx),text:t});
      if(snaps.length>12)snaps.shift();
      renderSnaps();
    };
  }
  renderAuth();
  renderSnaps();
  return{refresh:()=>{renderAuth();renderSnaps();}};
}
function renderCipherRules(el,rules,onDelete,lbl){
  if(!el)return;
  el.replaceChildren();
  const arr=Array.isArray(rules)?rules:[];
  if(!arr.length){
    const p=document.createElement("p");p.className="mn";
    p.textContent=lbl("尚无已学习的文风规则。","No learned style rules yet.");
    el.append(p);return;
  }
  arr.forEach(r=>{
    const card=document.createElement("div");card.className="finding-item ok";
    const hd=document.createElement("div");hd.className="finding-head";
    const title=document.createElement("span");
    title.textContent=(r.rule_key||"rule")+" ["+(r.trust_tier||"speculative")+"] x"+(r.occurrences||1);
    const del=document.createElement("button");del.type="button";del.className="b bs";
    del.textContent=lbl("删除","Delete");
    del.onclick=()=>onDelete(r.rule_key);
    hd.append(title,del);
    const msg=document.createElement("div");msg.className="finding-msg";
    msg.textContent=r.summary||"";
    card.append(hd,msg);
    el.append(card);
  });
}
window.whRenderCipherRules=renderCipherRules;
window.whRenderWordDiff=renderWordDiff;
window.whBindAuthorTools=bindAuthorTools;
})();
