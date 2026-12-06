(()=>{
"use strict";
const $=id=>document.getElementById(id);
const isZh=()=>String(document.documentElement.lang||"zh").toLowerCase().startsWith("zh");
const L=(zh,en)=>isZh()?zh:en;

async function postJson(url,body){
  const r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok)throw new Error(data.error||("HTTP "+r.status));
  return data;
}

function downloadBase64(b64,filename,mime){
  const bin=atob(b64);
  const bytes=new Uint8Array(bin.length);
  for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
  const url=URL.createObjectURL(new Blob([bytes],{type:mime}));
  const a=document.createElement("a");
  a.href=url;a.download=filename;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),1500);
}

function splitMarkdownScenes(md){
  const raw=String(md||"").replace(/\r\n/g,"\n");
  if(!raw.trim())return[{id:"s1",title:L("场景 1","Scene 1"),body:"",snaps:[]}];
  const parts=raw.split(/(?=^##\s+)/m).filter(s=>s.length>0);
  if(parts.length<=1){
    const first=(raw.trim().split("\n")[0]||"").replace(/^#+\s*/,"").slice(0,36)||L("场景 1","Scene 1");
    return[{id:"s1",title:first,body:raw,snaps:[]}];
  }
  return parts.map((chunk,i)=>{
    const head=(chunk.trim().split("\n")[0]||"").replace(/^#+\s*/,"").slice(0,36)||("Scene "+(i+1));
    return{id:"s"+(i+1),title:head,body:chunk,snaps:[]};
  });
}

function initSceneBinder(){
  const draft=$("draftInput"),treeEl=$("sceneTreeList"),statusEl=$("sceneBinderStatus"),
    btnSplit=$("btnSplitScenes"),btnAdd=$("btnAddScene"),btnStitch=$("btnToggleStitch"),
    btnSnap=$("btnSceneSnap"),diffEl=$("sceneSnapDiff");
  if(!draft||!treeEl)return;
  let scenes=splitMarkdownScenes(draft.value);
  let activeIdx=0,stitched=true;

  function syncActiveFromDraft(){
    if(stitched){
      const next=splitMarkdownScenes(draft.value);
      next.forEach((sc,i)=>{if(scenes[i])sc.snaps=scenes[i].snaps;});
      scenes=next;
      if(activeIdx>=scenes.length)activeIdx=Math.max(0,scenes.length-1);
    }else if(scenes[activeIdx]){
      scenes[activeIdx].body=draft.value;
    }
  }

  function render(){
    treeEl.replaceChildren();
    if(btnStitch)btnStitch.textContent=stitched?L("当前: 全部拼接 (点此切单场景)","Mode: Stitched (Click for single)"):L("当前: 单场景聚焦 (点此全部拼接)","Mode: Single Scene (Click to stitch)");
    scenes.forEach((sc,idx)=>{
      const row=document.createElement("div");
      row.className="finding-item "+(idx===activeIdx&&!stitched?"ok":"");
      const hd=document.createElement("div");hd.className="finding-head";
      const nm=document.createElement("span");
      const chars=sc.body.replace(/\s+/g,"").length;
      nm.textContent=(idx+1)+". "+sc.title+" ("+chars+"c"+(sc.snaps.length?", "+sc.snaps.length+" snaps":"")+")";
      const acts=document.createElement("div");acts.className="br";
      const openBtn=document.createElement("button");openBtn.type="button";openBtn.className="b bs";
      openBtn.textContent=L("聚焦","Focus");
      openBtn.onclick=()=>{syncActiveFromDraft();stitched=false;activeIdx=idx;draft.value=scenes[idx].body;draft.dispatchEvent(new Event("input"));render();};
      acts.append(openBtn);
      if(sc.snaps.length){
        const cmpBtn=document.createElement("button");cmpBtn.type="button";cmpBtn.className="b bs";
        cmpBtn.textContent=L("对比快照","Diff snap");
        cmpBtn.onclick=()=>{
          syncActiveFromDraft();
          const last=sc.snaps[sc.snaps.length-1];
          if(window.whRenderWordDiff&&diffEl)window.whRenderWordDiff(diffEl,last.text,sc.body);
        };
        acts.append(cmpBtn);
      }
      hd.append(nm,acts);row.append(hd);treeEl.append(row);
    });
    if(statusEl)statusEl.textContent=L("共 "+scenes.length+" 个场景","Total "+scenes.length+" scenes");
  }

  if(btnSplit)btnSplit.onclick=()=>{stitched=true;scenes=splitMarkdownScenes(draft.value);activeIdx=0;render();};
  if(btnAdd)btnAdd.onclick=()=>{
    syncActiveFromDraft();
    const n=scenes.length+1;
    scenes.push({id:"s"+n,title:L("新场景 "+n,"New Scene "+n),body:"## "+L("新场景 "+n,"New Scene "+n)+"\n\n",snaps:[]});
    activeIdx=scenes.length-1;
    draft.value=stitched?scenes.map(s=>s.body).join("\n\n"):scenes[activeIdx].body;
    draft.dispatchEvent(new Event("input"));
    render();
  };
  if(btnStitch)btnStitch.onclick=()=>{
    syncActiveFromDraft();
    stitched=!stitched;
    draft.value=stitched?scenes.map(s=>s.body).join("\n\n"):(scenes[activeIdx]?scenes[activeIdx].body:"");
    draft.dispatchEvent(new Event("input"));
    render();
  };
  if(btnSnap)btnSnap.onclick=()=>{
    syncActiveFromDraft();
    const sc=scenes[activeIdx];
    if(!sc)return;
    sc.snaps.push({ts:new Date().toLocaleTimeString(),text:sc.body});
    if(sc.snaps.length>8)sc.snaps.shift();
    if(diffEl)diffEl.textContent=L("已保存「"+sc.title+"」快照 #"+sc.snaps.length,"Saved snapshot #"+sc.snaps.length+" for "+sc.title);
    render();
  };
  render();
}

function renderPlaybookCards(out,res,btnLegalRedline,draft){
  out.replaceChildren();
  const mk=(t,tag,kind,body)=>{
    const c=document.createElement("div");c.className="finding-item "+(kind==="bad"?"blocking":"ok");
    const h=document.createElement("div");h.className="finding-head";
    const s1=document.createElement("span");s1.textContent=t;
    const s2=document.createElement("span");s2.className="v6-badge v6-"+kind;s2.textContent=tag;
    h.append(s1,s2);c.append(h);
    if(body){const d=document.createElement("div");d.className="finding-msg";d.textContent=body;c.append(d);}
    out.append(c);
  };
  if(res.redline_edits&&res.redline_edits.length&&btnLegalRedline){
    btnLegalRedline.hidden=false;
    btnLegalRedline.onclick=async()=>{
      const rl=await postJson("/api/redline",{original_text:draft.value,edits:res.redline_edits,author:"Legal Playbook"});
      if(rl.docx_base64)downloadBase64(rl.docx_base64,"legal-redline.docx",rl.mime_type||"application/vnd.openxmlformats-officedocument.wordprocessingml.document");
    };
  }else if(btnLegalRedline){btnLegalRedline.hidden=true;}
  if(res.triage&&Array.isArray(res.triage)){
    res.triage.forEach(tr=>mk(tr.clause||tr.rule||"Clause",(tr.tier||"AMBER").toUpperCase(),tr.tier==="red"?"bad":(tr.tier==="amber"?"warn":"ok"),tr.action||tr.fallback||""));
  }
  if(res.findings&&Array.isArray(res.findings)){
    res.findings.forEach(f=>mk(f.code||f.rule_id||"Check",f.severity||"info",f.severity==="blocking"?"bad":(f.severity==="review_required"?"warn":"info"),f.message||""));
  }
  if(res.concrete_commitments||res.unbacked_promises||res.pushback_questions){
    (res.concrete_commitments||[]).slice(0,5).forEach(x=>mk(L("对方给出的硬承诺","Commitment"),"FACT","ok",x));
    (res.unbacked_promises||[]).slice(0,5).forEach(x=>mk(L("无依据空话/虚承诺","Unbacked"),"WARN","warn",x));
    (res.hidden_omissions||[]).slice(0,5).forEach(x=>mk(L("刻意遗漏项","Omission"),"GAP","bad",x));
    (res.pushback_questions||[]).slice(0,5).forEach(x=>mk(L("建议直接反问","Pushback"),"ASK","info",x));
  }
  if(!out.children.length){
    mk(res.playbook||"Result",res.passed?"PASS":"CHECK",res.passed?"ok":"warn",L("检查完成，未发现阻断项。","Check completed with no blocking issues."));
  }
}

function initPlaybooksAndDeSpin(){
  const sel=$("v5PlaybookSelect"),btnPb=$("btnRunPlaybook"),btnDs=$("btnRunDeSpin"),btnLeg=$("btnLegalToRedline"),out=$("v5PlaybookBox"),draft=$("draftInput");
  if(!out||!draft)return;
  if(btnPb&&sel)btnPb.onclick=async()=>{
    out.textContent=L("运行编辑部剧本中...","Running editorial playbook...");
    try{
      const res=await postJson("/api/playbook",{playbook:sel.value,text:draft.value});
      renderPlaybookCards(out,res,btnLeg,draft);
    }catch(err){out.textContent="Error: "+err.message;}
  };
  if(btnDs)btnDs.onclick=async()=>{
    out.textContent=L("反向防忽悠阅读分析中...","Running Reverse De-Spin reader...");
    try{
      const res=await postJson("/api/despin",{text:draft.value});
      renderPlaybookCards(out,res,btnLeg,draft);
    }catch(err){out.textContent="Error: "+err.message;}
  };
}

function initProExportsAndResources(){
  const draft=$("draftInput"),polishOut=$("polishOutputBox"),out=$("v5ExportBox"),
    btnRed=$("btnExportRedline"),btnEpub=$("btnExportEpub"),btnTsv=$("btnExportFeishu"),
    btnLlms=$("btnExportLlms"),btnRes=$("btnProbeResources"),resPill=$("localResPill");

  if(btnRed&&draft)btnRed.onclick=async()=>{
    const orig=draft.value||"";
    const rev=(polishOut&&polishOut.textContent&&polishOut.textContent!=="-")?polishOut.textContent:orig;
    if(out)out.textContent=L("生成 Word 修订稿 (.docx)...","Compiling Word Track Changes (.docx)...");
    try{
      const res=await postJson("/api/redline",{original_text:orig,revised_text:rev,author:"WriteHub Editor"});
      if(res.docx_base64)downloadBase64(res.docx_base64,"writehub-redline.docx",res.mime_type||"application/vnd.openxmlformats-officedocument.wordprocessingml.document");
      if(out)out.textContent=L("已下载 Word 修订稿: ","Downloaded redline .docx: ")+(res.byte_length||0)+" bytes, ins="+(res.insertions||0)+", del="+(res.deletions||0);
    }catch(err){if(out)out.textContent="Error: "+err.message;}
  };

  if(btnEpub&&draft)btnEpub.onclick=async()=>{
    const title=($("promptInput")&&$("promptInput").value.trim().slice(0,48))||"WriteHub Book";
    if(out)out.textContent=L("编译 EPUB 3 电子书...","Compiling EPUB 3...");
    try{
      const res=await postJson("/api/epub",{title,markdown:draft.value||"# Chapter 1\n\nEmpty draft.",language:isZh()?"zh-CN":"en"});
      if(res.epub_base64)downloadBase64(res.epub_base64,"writehub-book.epub","application/epub+zip");
      if(out)out.textContent=L("已下载 EPUB 3: ","Downloaded EPUB 3: ")+(res.chapters_count||1)+" chapters, "+(res.byte_length||0)+" bytes";
    }catch(err){if(out)out.textContent="Error: "+err.message;}
  };

  if(btnTsv&&draft)btnTsv.onclick=async()=>{
    try{
      const res=await postJson("/api/export",{format:"feishu_tsv",text:draft.value||""});
      if(navigator.clipboard&&res.tsv)await navigator.clipboard.writeText(res.tsv).catch(()=>{});
      if(out)out.textContent=(res.tsv||"(empty)")+"\n-- "+L("已复制飞书/表格 TSV","Copied Feishu TSV");
    }catch(err){if(out)out.textContent="Error: "+err.message;}
  };

  if(btnLlms&&draft)btnLlms.onclick=async()=>{
    try{
      const title=($("promptInput")&&$("promptInput").value.trim().slice(0,48))||"Project";
      const res=await postJson("/api/export",{format:"llms_bundle",title,text:draft.value||""});
      if(out)out.textContent=res.llms_txt||JSON.stringify(res,null,2);
    }catch(err){if(out)out.textContent="Error: "+err.message;}
  };

  async function refreshResources(verbose){
    try{
      const r=await fetch("/api/resources?gpu=1");
      if(!r.ok)return;
      const d=await r.json();
      const gpu=(d.gpu&&d.gpu.name)?d.gpu.name:"CPU";
      const ready=Object.keys(d.slots_ready||{}).length;
      if(resPill)resPill.textContent=gpu.slice(0,22)+" | "+ready+" slots";
      if(verbose&&$("collabBox"))$("collabBox").textContent=JSON.stringify(d,null,2);
    }catch(_e){}
  }
  if(btnRes)btnRes.onclick=()=>refreshResources(true);
  if(resPill)refreshResources(false);
}

window.addEventListener("DOMContentLoaded",()=>{
  initSceneBinder();
  initPlaybooksAndDeSpin();
  initProExportsAndResources();
});
})();
