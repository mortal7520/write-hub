(()=>{
"use strict";
const $=id=>document.getElementById(id);
const isZh=()=>String(document.documentElement.lang||"zh").toLowerCase().startsWith("zh");
const L=(zh,en)=>isZh()?zh:en;
const STORE_KEY="writehub_v6_project_state";

async function postJson(url,body){
  const r=await fetch(url,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await r.json();
  if(!r.ok)throw new Error(data.error||("HTTP "+r.status));
  return data;
}

function el(tag,cls,txt){
  const n=document.createElement(tag);
  if(cls)n.className=cls;
  if(txt!==undefined&&txt!==null)n.textContent=String(txt);
  return n;
}

function badge(text,kind){
  return el("span","v6-badge v6-"+(kind||"info"),text);
}

function renderCardList(container,items){
  if(!container)return;
  container.replaceChildren();
  if(!items||!items.length){
    container.append(el("p","mn",L("没有发现问题或条目。","No items or findings.")));
    return;
  }
  items.forEach(it=>{
    const card=el("div","finding-item "+(it.cls||"ok"));
    const hd=el("div","finding-head");
    hd.append(el("span","",it.title||""),badge(it.tag||"OK",it.kind||"ok"));
    card.append(hd);
    if(it.body)card.append(el("div","finding-msg",it.body));
    container.append(card);
  });
}

function initProjectPersistence(){
  const draft=$("draftInput"),ev=$("evidenceInput"),pr=$("promptInput"),
    btnExport=$("btnExportProj"),btnImport=$("btnImportProj"),impFile=$("importProjFile"),statusEl=$("projPersistStatus");
  if(!draft)return;
  try{
    const saved=JSON.parse(localStorage.getItem(STORE_KEY)||"null");
    if(saved&&!draft.value.trim()&&saved.draft){
      draft.value=saved.draft;
      if(ev&&saved.evidence)ev.value=saved.evidence;
      if(pr&&saved.prompt)pr.value=saved.prompt;
      draft.dispatchEvent(new Event("input"));
      if(statusEl)statusEl.textContent=L("已自动恢复上次草稿","Restored saved draft");
    }
  }catch(_e){}

  let timer=null;
  const save=()=>{
    try{
      localStorage.setItem(STORE_KEY,JSON.stringify({draft:draft.value,evidence:ev?ev.value:"",prompt:pr?pr.value:"",ts:Date.now()}));
      if(statusEl)statusEl.textContent=L("本地已自动保存","Auto-saved locally");
    }catch(_e){}
  };
  [draft,ev,pr].filter(Boolean).forEach(node=>node.addEventListener("input",()=>{clearTimeout(timer);timer=setTimeout(save,450);}));

  if(btnExport)btnExport.onclick=()=>{
    const blob=new Blob([JSON.stringify({schema:"writehub-project/v6",prompt:pr?pr.value:"",evidence:ev?ev.value:"",draft:draft.value},null,2)],{type:"application/json"});
    const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="writehub-project.json";
    document.body.append(a);a.click();a.remove();
  };
  if(btnImport&&impFile){
    btnImport.onclick=()=>impFile.click();
    impFile.onchange=async()=>{
      const f=impFile.files&&impFile.files[0];if(!f)return;
      try{
        const obj=JSON.parse(await f.text());
        if(typeof obj.draft==="string")draft.value=obj.draft;
        if(ev&&typeof obj.evidence==="string")ev.value=obj.evidence;
        if(pr&&typeof obj.prompt==="string")pr.value=obj.prompt;
        draft.dispatchEvent(new Event("input"));save();
        if(statusEl)statusEl.textContent=L("已导入工程文件","Imported project JSON");
      }catch(err){if(statusEl)statusEl.textContent="Error: "+err.message;}
    };
  }
}

function initSelectionSurgery(){
  const draft=$("draftInput"),btnPol=$("btnSurgicalPolish"),btnAcc=$("btnSurgicalAccept"),
    btnRej=$("btnSurgicalReject"),box=$("surgicalDiffBox"),meta=$("surgicalMeta");
  if(!draft||!btnPol||!box)return;
  let pending=null;
  const setActions=on=>{if(btnAcc)btnAcc.hidden=!on;if(btnRej)btnRej.hidden=!on;};
  setActions(false);

  btnPol.onclick=async()=>{
    const s=draft.selectionStart,e=draft.selectionEnd;
    if(e<=s){
      if(meta)meta.textContent=L("请先在正文框用鼠标划选一段文字。","Highlight a span in the draft first.");
      return;
    }
    const sel=draft.value.slice(s,e);
    const dom=($("domainSelect")&&$("domainSelect").value)||"general_prose_biz";
    if(meta)meta.textContent=L("局部润色选中段落中...","Polishing selected span...");
    try{
      const res=await postJson("/api/polish",{text:sel,domain_id:dom,mode:"balanced"});
      const after=res.polished_text||sel;
      pending={start:s,end:e,before:sel,after};
      if(window.whRenderWordDiff)window.whRenderWordDiff(box,sel,after);
      else box.textContent=after;
      if(meta)meta.textContent=L("选中 "+sel.length+" 字 -> 改后 "+after.length+" 字（点接受仅替换该段）","Selected "+sel.length+"c -> "+after.length+"c");
      setActions(true);
    }catch(err){if(meta)meta.textContent="Error: "+err.message;}
  };
  if(btnAcc)btnAcc.onclick=()=>{
    if(!pending)return;
    draft.value=draft.value.slice(0,pending.start)+pending.after+draft.value.slice(pending.end);
    draft.dispatchEvent(new Event("input"));
    pending=null;setActions(false);
    if(meta)meta.textContent=L("已仅替换选中片段。","Replaced selected span only.");
  };
  if(btnRej)btnRej.onclick=()=>{
    pending=null;setActions(false);box.textContent="-";
    if(meta)meta.textContent=L("已放弃局部改写。","Discarded selection rewrite.");
  };
}

function initV6VisualStudio(){
  const draft=$("draftInput"),ev=$("evidenceInput"),cards=$("v6ResultCards"),bars=$("v6SparkBars");
  if(!draft||!cards)return;

  const bind=(id,fn)=>{const b=$(id);if(b)b.onclick=async()=>{
    cards.replaceChildren(el("p","mn",L("分析中...","Analyzing...")));
    if(bars)bars.replaceChildren();
    try{await fn();}catch(err){renderCardList(cards,[{title:"Error",tag:"ERR",kind:"bad",cls:"blocking",body:err.message}]);}
  };};

  bind("btnV6KbSearch",async()=>{
    const q=($("v6KbQuery")&&$("v6KbQuery").value.trim())||"Scrivener";
    const res=await postJson("/api/kb",{action:"query",use_default_kb:true,query:q,limit:6});
    const hits=res.hits||[];
    cards.replaceChildren();
    if(!hits.length){cards.append(el("p","mn",L("本地知识库未命中。","No local KB hits.")));return;}
    hits.forEach(h=>{
      const card=el("div","finding-item ok");
      const hd=el("div","finding-head");
      hd.append(el("span","",h.rel_path+" (L"+h.line+")"),badge("score "+h.score,"info"));
      const msg=el("div","finding-msg",h.excerpt||"");
      const loadBtn=el("button","b bs",L("载入事实依据框","Load into Evidence"));
      loadBtn.type="button";
      loadBtn.onclick=()=>{
        if(ev){ev.value=(ev.value?ev.value+"\n\n":"")+"["+h.rel_path+":L"+h.line+"] "+(h.excerpt||"");ev.dispatchEvent(new Event("input"));}
      };
      card.append(hd,msg,loadBtn);cards.append(card);
    });
  });

  bind("btnV6AutoPareto",async()=>{
    const dom=($("domainSelect")&&$("domainSelect").value)||"general_prose_biz";
    const res=await postJson("/api/evolve-pareto",{text:draft.value,domain_id:dom,evidence_text:ev?ev.value:"",auto_generate:true});
    cards.replaceChildren();
    (res.candidates||[]).forEach(c=>{
      const sc=c.scores||{};
      const isWin=c.index===res.recommended_index;
      const card=el("div","finding-item "+(isWin?"ok":""));
      const hd=el("div","finding-head");
      hd.append(el("span","",c.label+(isWin?L(" [推荐最优]"," [WINNER]"):"")),badge(c.pareto_optimal?"PARETO":"DOMINATED",c.pareto_optimal?"ok":"warn"));
      const msg=el("div","finding-msg","Fact "+sc.fact_preservation+" | Voice "+sc.voice_fidelity+" | Craft "+sc.structural_craft+" | Clean "+sc.rule_cleanliness+" -- "+c.preview);
      card.append(hd,msg);
      if(isWin&&c.text&&c.text!==draft.value){
        const applyBtn=el("button","b bp bs",L("采用帕累托最优改稿","Apply Pareto Winner"));
        applyBtn.type="button";
        applyBtn.onclick=()=>{draft.value=c.text;draft.dispatchEvent(new Event("input"));};
        card.append(applyBtn);
      }
      cards.append(card);
    });
  });

  bind("btnV6VerifyClaims",async()=>{
    const res=await postJson("/api/verify-claims",{draft_text:draft.value,evidence_text:ev?ev.value:""});
    const mapKind={SUPPORTED:"ok",CONTRADICTED:"bad",UNVERIFIED:"warn",OUT_OF_SCOPE:"info"};
    renderCardList(cards,(res.claims||[]).map(c=>({
      title:"L"+c.line+": "+c.claim.slice(0,80),
      tag:c.verdict+(c.evidence_line?" (E:L"+c.evidence_line+")":""),
      kind:mapKind[c.verdict]||"info",
      cls:c.verdict==="CONTRADICTED"?"blocking":"ok",
      body:c.reason,
    })));
  });

  bind("btnV6Hostile",async()=>{
    const persona=($("v6PersonaSelect")&&$("v6PersonaSelect").value)||"reviewer2";
    const res=await postJson("/api/hostile",{text:draft.value,persona});
    const objs=res.open_objections||[];
    if(!objs.length){renderCardList(cards,[{title:persona,tag:"PASS",kind:"ok",body:L("未发现明显致命漏洞。","No open lethal objections.")}]);return;}
    renderCardList(cards,objs.map(o=>({
      title:(o.paragraph?"P"+o.paragraph+" ":"")+o.id,
      tag:"OPEN",kind:"warn",cls:"review_required",body:o.question,
    })));
  });

  bind("btnV6Perplexity",async()=>{
    const res=await postJson("/api/perplexity",{text:draft.value,allow_live_server:false});
    if(bars){
      bars.replaceChildren();
      (res.sentences||[]).slice(0,24).forEach(s=>{
        const row=el("div","v6-bar-row");
        const pct=Math.max(12,Math.min(100,Math.round((s.perplexity||20)*1.6)));
        const fill=el("div","v6-bar-fill v6-"+(s.predictability_risk==="high"?"bad":(s.predictability_risk==="medium"?"warn":"ok")));
        fill.style.width=pct+"%";
        row.append(el("span","mn","#"+s.index+" ("+s.perplexity+")"),fill,el("span","v6-bar-txt",s.sentence.slice(0,52)));
        bars.append(row);
      });
    }
    renderCardList(cards,[{
      title:L("引擎: ","Engine: ")+res.engine,
      tag:L("高套话句 ","Cliché ")+res.high_cliche_count+"/"+res.sentences_analyzed,
      kind:res.high_cliche_count?"warn":"ok",
      body:L("平均惊奇度: ","Mean perplexity: ")+res.mean_perplexity,
    }]);
  });

  bind("btnV6Sparkline",async()=>{
    const res=await postJson("/api/sparkline",{text:draft.value});
    renderCardList(cards,(res.beats||[]).map(b=>({
      title:L("第 "+b.section+" 段","Sec "+b.section),
      tag:b.state,
      kind:b.state==="what_could_be"||b.state==="contrast_peak"?"ok":(b.state==="what_is"?"warn":"info"),
      body:b.preview,
    })));
  });

  bind("btnV6Golden3",async()=>{
    const chs=draft.value.split(/(?=^##\s+)/m).filter(s=>s.trim());
    const res=await postJson("/api/golden3",{chapters:chs.length?chs:[draft.value],platform:"qidian"});
    renderCardList(cards,(res.findings||[]).length
      ? res.findings.map(f=>({title:f.code,tag:"Ch"+(f.chapter||1),kind:"warn",cls:"review_required",body:f.message}))
      : [{title:L("黄金三章体检","Golden 3 Chapters"),tag:"PASS",kind:"ok",body:L("前 300 字钩子与设定比例均达标。","Hook and exposition gates passed.")}]
    );
  });

  bind("btnV6Fdx",async()=>{
    const res=await postJson("/api/fdx",{action:"to_fdx",text:draft.value,title:"WriteHub Script"});
    if(res.fdx_xml){
      const a=document.createElement("a");
      a.href=URL.createObjectURL(new Blob([res.fdx_xml],{type:"application/xml"}));
      a.download="script.fdx";document.body.append(a);a.click();a.remove();
    }
    renderCardList(cards,[{title:"Final Draft (.fdx)",tag:res.scene_count+" scenes",kind:"ok",body:L("已编译并下载 .fdx 工业剧本文件。","Compiled and downloaded .fdx XML.")}]);
  });

  bind("btnV6Draftbox",async()=>{
    const tgt=($("v6DraftboxTarget")&&$("v6DraftboxTarget").value)||"wechat_clipboard";
    const title=($("promptInput")&&$("promptInput").value.trim().slice(0,48))||"WriteHub Draft";
    const res=await postJson("/api/draftbox",{title,text:draft.value,target:tgt});
    renderCardList(cards,[{
      title:L("草稿箱打包完成: ","Draftbox ready: ")+res.target,
      tag:L("需人工终审","HUMAN GATE"),
      kind:"ok",
      body:(res.note||"")+" | Files: "+(res.files||[]).join(", "),
    }]);
  });
}

window.addEventListener("DOMContentLoaded",()=>{
  initProjectPersistence();
  initSelectionSurgery();
  initV6VisualStudio();
});
})();
