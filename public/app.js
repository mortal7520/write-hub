(()=>{
"use strict";
const ZH="终端(CollabHub并列)|深色|写作|净稿|全审X光|14派生|声纹|40配方|意图与矩阵|公众号|LaTeX|专利|SKU|日常|小说|写作要求|32域|受众|媒介|对象|字数|事实/BibTeX|正文|路由|生成简报|日常|长文|全审|净稿|写作简报|先写下这次想说的话，再点「生成简报」。也可以选一个示例试写。|净稿台(公式安全)|写回|公式表格锁定|结果|差分|六门全审与X光|X光|事实图|交接|点全审或X光|建议|遥测X光|14视图派生|生成14视图|复制|源码|预览|漏斗竞技|排序|漏斗|榜单|声纹记忆|提取|样章|记忆|检索|差分学习|学习|改前|改后|40全场景配方|百倍基准与A2A|百倍基准|节点|32域防火墙|调研标尺|深研档案|多文档|示例|研读参考作品|作品名或公开检索主题|研读所贴选段|按此主题联网检索|导入研究档案（JSON）|移除此档案|作品选段（本地研读）|本地快照与词级对比|保存快照|记住偏好|已学文风规则|刷新".split("|");
const EN={},FAMS=["academic_ip","tech_dev","biz_gov_legal","med_edu_l10n","media_commerce","av_spoken","narrative_everyday"],TRKS=["unified","track_02","track_08","track_09"],CATS=["everyday","tech_oss","academic_ip","biz_gov_med_l10n","copy_media","narrative"];
const DOMS=("academic_paper|SCI LaTeX|1|academic_scholarly|1200-12000|0|0\nacademic_thesis_zh|硕博论文|0|academic_zh|1500-30000|0|0\npeer_review_rebuttal|Rebuttal|1|scholarly_rebuttal|400-6000|0|0\npatent_ip_spec|专利权属|0|patent_claims|500-15000|0|0\n"+
"tech_security_report|安全RFC|1|en_clinical|100-8000|1|1\nopen_source_launch|README|1|oss_launch|120-6000|0|1\napi_developer_docs|API文档|1|dev_docs|150-8000|0|1\nprompt_agent_spec|Agent规范|1|instruction_deterministic|120-6000|0|1\n"+
"general_prose_biz|商务方案|0|formal_prose|80-5000|0|2\nlegal_contract|法律合同|0|legal_normative|300-20000|0|2\ngov_official|政务公文|0|official_document|150-8000|0|2\nfinance_investment_memo|投研备忘|0|financial_analytical|400-10000|0|2\ncareer_resume|STAR简历|0|career_impact|120-3500|0|2\ncrisis_pr_support|危机公关|0|empathetic_accountable|100-3000|0|2\n"+
"medical_clinical|临床指南|0|clinical_health|150-6000|0|3\nedu_courseware|课程教案|0|pedagogical_clear|200-8000|0|3\nnews_journalism|新闻5W1H|0|journalistic_factual|200-6000|0|3\nbilingual_localization|中英L10n|0|l10n_natural|20-6000|0|3\n"+
"wechat_article|公众号|0|nonfiction_column|1000-4500|0|4\nxhs_cards|小红书|0|social_cards|120-1000|0|4\necommerce_listing|SKU文案|0|ecommerce_human|120-1400|0|4\noverseas_en_copy|SaaS出海|1|en_landing|80-3000|0|4\nsocial_microblog|微博/X|0|microblog_punchy|40-2000|0|4\nemail_newsletter_crm|EDM邮件|1|newsletter_direct|100-2500|0|4\n"+
"short_video_script|短视频|0|spoken_video|180-1200|2|5\ndrama_vertical|竖屏短剧|0|script_av|350-1500|2|5\nlivestream_podcast|直播播客|0|live_conversational|200-4000|0|5\nkeynote_speech|演讲路演|0|oratory_cadence|250-5000|0|5\n"+
"novel_male|男频小说|0|fiction_cold|2200-3600|1|6\nnovel_female|女频言情|0|fiction_angst|2000-3400|3|6\nscreenplay_stage|影视剧本|0|stage_screenplay|300-8000|2|6\neveryday_writing|日常写字|0|everyday_human|40-2500|0|6").split("\n").map(ln=>{
const[d,n,l,r,rg,tk,fi]=ln.split("|"),[a,b]=rg.split("-");
return{domain_id:d,display_name:n,language:+l?"en":"zh",register:r,recommended_length_min:+a,recommended_length_max:+b,lead_track:TRKS[+tk],family:FAMS[+fi]};
});
const RCPS=("everyday-quick-reply|0|31|Direct Reply|Conclusion\nsay-no-without-friction|0|31|Refuse|Boundary\nrough-notes-to-memo|0|31|Notes->Memo|Factual\nen-zh-de-translationese|0|31|De-Trans|Crisp\nincident-apology-update|0|31|Apology|ETA\nanchor-wheel-voice-clone|0|31|AnchorWheel|Rules\n"+
"github-readme-launch|1|5|README|Bench\nrelease-notes-changelog|1|5|Release|SHA\nshow-hn-post|1|5|Show HN|Limits\nbug-bounty-clinical-report|1|4|Security|Repro\nrfc-adr-synthesis|1|4|ADR|Rollback\napi-runbook-contract|1|6|API SKILL|Schema\n"+
"sci-latex-imrad-paper|2|0|SCI LaTeX|IMRaD\nzh-core-journal-thesis|2|1|硕博论文|7714\nnsfc-grant-proposal|2|1|基金标书|指标\nreviewer-rebuttal-letter|2|2|Rebuttal|Anchor\npatent-claims-antecedent|2|3|Patent|Basis\nworked-courseware-handout|2|15|Courseware|Rubric\n"+
"gbt9704-official-notice|3|10|GB/T 9704|四级\ncommercial-contract-review|3|9|Contract|Cure\ninvestment-diligence-memo|3|11|Diligence|Risk\nstar-xyz-resume-review|3|12|Resume|STAR\ncrisis-accountable-statement|3|13|Crisis PR|Remedy\nclinical-patient-guide|3|14|Clinical|Dose\nnews-5w1h-dispatch|3|16|5W1H|Lead\nbilingual-l10n-qa|3|17|L10n QA|{var}\nsystem-prompt-audit|3|7|Agent Spec|IO\n"+
"wechat-empirical-column|4|18|WeChat Col|HTML\nwechat-friend-chat-viral|4|18|WeChat Essay|Hook\nxhs-5card-visual-deck|4|19|XHS 3:4|<=12c\nxianyu-peer-seller-sku|4|20|SKU Copy|OS\ndouyin-3s-spoken-hook|4|24|Short Video|SRT\nsaas-landing-seven-sweeps|4|21|SaaS Copy|Swap\nab-headline-arena|4|20|Arena|BT\nx-thread-and-newsletter|4|22|Thread|Punch\n"+
"tomato-serial-chapter|5|28|Serial|Sensory\nqidian-worldbuilding-chapter|5|28|World|Canon\nfemale-angst-restraint-scene|5|29|Restraint|FID\nvertical-drama-9x16-episode|5|25|9:16 Drama|3s\nstage-screenplay-and-live|5|30|Stage|Cue").split("\n").map(ln=>{
const[s,c,d,t,m]=ln.split("|");return{slug:s,category:CATS[+c],domain_id:DOMS[+d].domain_id,title:t,summary:m};
});
const PRESETS={
wechat:["写公众号复盘","wechat_article","peer_engineer","mobile_feed","104 项测试全通，0.02ms，端口 5292。","# 写稿门禁终端\n\n实测 104 项单测通过，监听 5292。"],
academic:["Audit LaTeX","academic_paper","reviewer_scholar","latex_journal","ACL 2026, $$E=mc^2$$, Figure 1.","\\section{Intro}\nSee \\cite{s24}.\n$$E=mc^2$$ in Figure 1.\n\\begin{thebibliography}{9}\n\\bibitem{s24} S 2024.\n\\end{thebibliography}"],
patent:["核查权利要求","patent_ip_spec","counsel_regulator","print_formal","权利要求1公开量子阱层。","1. 芯片含衬底与量子阱层。\n2. 如权利要求 1，所述量子阱层设于衬底上。"],
listing:["闲鱼详情","ecommerce_listing","layperson","mobile_feed","6 脚本 Win11 19.9 元。","自用 6 脚本，Win11 跑通，19.9 元。"],
everyday:["回复联调","everyday_writing","peer_engineer","chat_im","周五 14:30 联调 5292。","周明，周五 14:30 可联调 5292。"],
novel:["雨夜取证","novel_male","general","mobile_feed","手电 20%。","卷帘门卡住。陈墨钻入，手电扫过空瓶。"]
};
const TGTS=[["wechat","WeChat"],["xhs","XHS"],["xhs_svg","SVG 3:4"],["docx","DOCX"],["typst_pdf","Typst"],["short_video","9:16"],["srt","SRT"],["slides","Slides"],["academic_abstract","Abstract"],["rebuttal_matrix","Rebuttal"],["ecommerce","Listing"],["overseas_en","EN"],["tech_security","Spec"],["general_prose","Formal"]];
const OPTS={audienceSelect:"general,peer_engineer,reviewer_scholar,executive,counsel_regulator,layperson,patient_family",mediumSelect:"desktop_doc,mobile_feed,latex_journal,print_formal,card_3x4,spoken_cue,chat_im",recipientSelect:"peer,superior,client,seller_buyer,direct_report,friend,public_community",polishModeSelect:"balanced,subtle,full,voice-match,formal-safe",wechatThemeSelect:"classic,tech,warm,minimal"};
const $=id=>document.getElementById(id),ce=t=>document.createElement(t),qa=s=>document.querySelectorAll(s),V=id=>$(id).value,D=()=>V("draftInput"),chosenDomain=()=>V("domainSelect")||null,Dm=()=>chosenDomain()||S.inferredDomain||"wechat_article",Ev=()=>V("evidenceInput"),Pr=()=>V("promptInput"),esc=s=>String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;"),jOut=(id,v)=>{$(id).textContent=JSON.stringify(v,null,2);};
const P=x=>({domain_id:Dm()||"general_prose_biz",evidence_text:Ev(),...x});
const S={lang:"zh",theme:"light",domains:DOMS,recipes:RCPS,demo:new URLSearchParams(location.search).has("demo")||location.protocol==="file:"||location.hostname.endsWith("github.io"),lastAudit:null,lastPol:"",derived:{},tgt:"wechat",health:null,demoMods:[{id:"vitality_guard",slot:"plugin",title:"Anti-Checklist Vitality Guard",state:"READY",detachable:true},{id:"cite_verifier",slot:"adapter",title:"5-Source Citation Verifier",state:"READY",detachable:true},{id:"docx_native",slot:"renderer",title:"Zero-Dep OOXML Renderer",state:"READY",detachable:true}]};
const applyI18n=()=>{$("domainSelect").options[0].textContent=label("自动识别","Automatic");const qm=$("quietModeSelect");if(qm&&qm.options.length>=3){qm.options[0].textContent=label("终校","Polish");qm.options[1].textContent=label("推敲","Spar");qm.options[2].textContent=label("起草","Draft");}qa("[data-i18n]").forEach(e=>{const k=e.dataset.i18n;e.textContent=S.lang==="zh"?(ZH[+k.slice(1)]||EN[k]):EN[k];});$("btnLangToggle").textContent=S.lang==="zh"?"EN":"中文";$("btnThemeToggle").textContent=S.theme==="light"?(S.lang==="zh"?"深色":"Dark"):(S.lang==="zh"?"浅纸":"Paper");if(S.lastAudit)renderAudit(S.lastAudit);if(S.lastBrief)renderBrief(S.lastBrief.brief,S.lastBrief.input);if(S.ds)renderWorks($("studyResult"),S.ds);if(S.authorTools)S.authorTools.refresh();};
const switchTab=id=>{qa(".nav-tab").forEach(b=>b.classList.toggle("active",b.dataset.tab===id));qa(".workspace").forEach(w=>w.classList.toggle("active",w.id==="ws-"+id));};
const updateCnt=()=>{const t=V("draftInput")||"",h=(t.match(/[\u4e00-\u9fff]/g)||[]).length;$("liveCounter").textContent=t.replace(/\s+/g,"").length+"c | "+h+"z";if(window.whRenderBackdrop)window.whRenderBackdrop(t,window.__whLastFindings||[]);};
function renderDomains(){
const sel=$("domainSelect"),tb=$("domainMatrixBody"),cur=sel.value;sel.replaceChildren(new Option(label("自动识别","Automatic"),""));tb.innerHTML="";
S.domains.forEach(d=>{
const o=ce("option");o.value=d.domain_id;o.textContent=d.domain_id+" | "+d.display_name;sel.appendChild(o);
const tr=ce("tr");tr.innerHTML=[d.domain_id,d.family||"-",d.register,d.language,d.recommended_length_min+"-"+d.recommended_length_max,d.lead_track].map(v=>"<td>"+esc(v)+"</td>").join("");tb.appendChild(tr);
});
if(S.domains.some(d=>d.domain_id===cur))sel.value=cur;
}
function renderRecipes(q=""){
const g=$("recipesGrid"),f=q.trim().toLowerCase();g.innerHTML="";
S.recipes.filter(r=>!f||(r.slug+r.category+r.domain_id+r.title+r.summary).toLowerCase().includes(f)).forEach(r=>{
const c=ce("button");c.type="button";c.className="recipe-card";
c.innerHTML="<div class='rcm'>"+esc(r.category+" | "+r.domain_id)+"</div><div class='rct'>"+esc(r.title)+"</div><div class='rcd'>"+esc(r.summary)+"</div>";
c.onclick=()=>{$("promptInput").value=r.title+": "+r.summary;$("domainSelect").value=r.domain_id;switchTab("studio");doBrief();};
g.appendChild(c);
});
}
function demoApi(p,b={}){
const pr=b.prompt||"",dom=b.domain_id||(/latex|\\cite/i.test(pr)?"academic_paper":(/专利|权利/.test(pr)?"patent_ip_spec":(/邮件|回复/.test(pr)?"everyday_writing":"wechat_article")));
if(p==="/api/route")return{domain_id:dom,confidence:.9};
if(p==="/api/context-matrix")return{max_para_chars:b.medium==="mobile_feed"?130:320,guardrails:["Aud="+(b.audience||"general"),"Med="+(b.medium||"desktop_doc")]};
if(p==="/api/brief")return{domain_id:dom,author_request:pr,demo:true};
if(p==="/api/everyday")return{domain_id:"everyday_writing",pipeline_role:"Everyday -> "+b.recipient,beats:["Conclusion first","Crisp facts"]};
if(p==="/api/plan-longform")return{domain_id:dom,pipeline_role:"Longform DAG",sections:[{section_id:"S1",title:"Lead",word_budget:750},{section_id:"S2",title:"Method",word_budget:1500}]};
if(p==="/api/polish"){const t=b.text||"",o=t.replace(/\u00b7|\u30fb/g," - ").replace(/值得注意的是[，,]?\s*/g,"");return{polished_text:o,invariants_verified:true,applied_fixes:o!==t?["clean"]:[],unified_diff:o===t?"":"- before\n+ polished"};}
if(p==="/api/audit"){
const tx=b.text||"",hz=(tx.match(/[\u4e00-\u9fff]/g)||[]).length,fn=[];
[["forbidden-middle-dot",/\u00b7|\u30fb/],["adlaw-claim",/全网最低|YYDS|闭眼入/]].forEach(([id,rx])=>{const m=tx.match(rx);if(m)fn.push({rule_id:id,severity:"blocking",line:1,message:m[0]});});
return{domain_id:dom,passed:!fn.length,lint:{hanzi_count:hz,findings:fn,metrics:{sentence_cv:.35,lexical_density:.69}},evidence:{},claim_graph:{},plugins:Array.from({length:16},(_,i)=>({module:"p"+i,loaded:true,passed:true})),blocking_reasons:fn.map(x=>x.rule_id)};
}
if(p==="/api/derive"){const ls=(b.master_text||"WriteHub").trim().split(/\n+/).filter(Boolean),tt=(ls[0]||"WriteHub").replace(/^#+\s*/,"").replace(/https?:\/\/\S+/g,"").trim()||"WriteHub",t1=tt.slice(0,16),t2=tt.slice(16,32);return{artifacts:TGTS.map(([t])=>t==="docx"?{target:"docx",content:"UEsDBBQAAAAIAFdemoDocxOoxmlArchiveBase64Payload==",metadata:{encoding:"base64"}}:({target:t,content:t==="wechat"?"<section><h1>"+esc(tt)+"</h1>"+ls.slice(1).map(x=>"<p>"+esc(x)+"</p>").join("")+"</section>":(t==="xhs_svg"?'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440"><rect width="1080" height="1440" fill="#FAF8F4"/><rect x="56" y="56" width="968" height="1328" rx="28" fill="#FFFFFF" stroke="#E4DEC9" stroke-width="3"/><text x="96" y="220" font-size="56" font-weight="800" fill="#181715">'+esc(t1)+"</text>"+(t2?'<text x="96" y="294" font-size="56" font-weight="800" fill="#181715">'+esc(t2)+"</text>":"")+'<text x="96" y="420" font-size="32" fill="#262421">'+esc((ls[1]||"").slice(0,28))+"</text></svg>":"# "+tt+" ("+t+")\n\n"+ls.slice(1).join("\n\n"))}))};}
if(p==="/api/span-apply"){let cps=Array.from(String(b.source_text||""));for(const e of (b.edits||[]).slice().sort((a,c)=>c.start-a.start)){if(e.expected_old&&cps.slice(e.start,e.end).join("")!==e.expected_old)return{ok:false,conflicts:[e.edit_id]};cps.splice(e.start,e.end-e.start,...Array.from(String(e.replacement||"")));}return{ok:true,text:cps.join(""),applied:(b.edits||[]).length};}
if(p==="/api/modules"){if(b&&b.action&&b.module_id){const hit=S.demoMods.find(x=>x.id===b.module_id);if(hit)hit.state=b.action==="enable"?"READY":"DETACHED";return{ok:true,module_id:b.module_id,enabled:b.action==="enable",state:hit?hit.state:"READY"};}const rdy=S.demoMods.filter(x=>x.state==="READY").length;return{ok:true,summary:{ready:rdy,detached:S.demoMods.length-rdy,broken:0},modules:S.demoMods.map(x=>({...x}))};}
if(p.startsWith("/api/bench"))return{ok:true,warm_memoized:{audit_speedup_x:389,lint_speedup_x:422,polish_speedup_x:579},batch_stream_unseen:{speedup_vs_v2_cli_x:222},speed_100x_passed:true,modular_health_passed:true};
if(p==="/api/xray"){const tx=String(b.text||""),rws=[];const m=tx.match(/(?:总而言之|综上所述|不可否认的是)[，,]?\s*/);if(m){const cpIdx=Array.from(tx.slice(0,m.index)).length,cpLen=Array.from(m[0]).length;rws.push({rule_id:"xray-zh-signpost-cut",start:cpIdx,end:cpIdx+cpLen,before:m[0],expected_old:m[0],after:""});}return{plugin:"xray_demo",domain_id:dom,readability_index:9.2,rhythm_sparkline:"▃▅▂▆▄",findings:[],rewrite_suggestions:rws};}
const M={
"/api/calibrate":{spec_id:"rub_demo",calibration_score:91,band_alignment:"aligned",passed:true},
"/api/recon":{demo:true,status:"requires_local_sources"},
"/api/research":{demo:true,status:"requires_local_sources"},
"/api/manuscript":{files_count:1,passed:true,reference_graph:{dangling_refs:0},rtm:{coverage_ratio:1}},
"/api/claim-graph":{demo:true,status:"requires_local_evidence_check"},
"/api/voice-dna":{profile_name:"demo_voice",sentence_cv:.42,dialogue_ratio:.18},
"/api/learn-diff":{extracted_rules:[{rule_key:"cut-filler"}],rhythm_deltas:{char_delta:-8}},
"/health":{ok:true,version:"4.0.0",domains_count:32,plugins_loaded:Array(17).fill("ok"),mode:"demo"},
"/.well-known/agent-card.json":{name:"WriteHub",version:"4.0.0",protocol:"a2a/1.0",capabilities:{domains:32,plugins:17,mcp_tools:32,mcp_prompts:40,recipes:40}}
};
if(M[p])return M[p];
if(p==="/api/arena")return b.product_summary?{funnel_modules:Array(14).fill("ok"),visual_5slide_deck:Array(5).fill("slide")}:{winner_index:0,leaderboard:[{index:0,score:.89},{index:1,score:.11}]};
if(p.startsWith("/api/memories"))return{count:1,memories:[{slug:"demo-rule",trust_tier:"verified",title:"Zero middle dots"}]};
if(p==="/api/learned-rules"){if(b.action==="delete"&&b.rule_key)S.demoRules=(S.demoRules||[]).filter(r=>r.rule_key!==b.rule_key);const rs=S.demoRules||[{rule_key:"cut-filler",trust_tier:"observed",occurrences:2,summary:"Cut filler signpost"}];S.demoRules=rs;return{ok:true,count:rs.length,rules:rs};}
return{ok:true,demo:true};
}
async function api(p,body){
if(S.demo)return demoApi(p,body||{});
let r;
try{r=await fetch(p,body===null?undefined:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});}
catch(err){S.health=null;setPill();throw new Error("Offline: "+(err.message||err));}
if(!r.ok){let m="HTTP "+r.status;try{const j=await r.json();if(j&&j.error)m+=": "+j.error;}catch(e){console.debug(e);}throw new Error(m);}
return await r.json();
}
const setPill=()=>{const d=$("statusDot"),t=$("statusText");if(S.demo||!S.health){d.classList.add("offline");t.textContent=S.demo?"Demo | 32D/40R":"Offline | Retry";return;}d.classList.remove("offline");t.textContent=":"+S.health.port+" | "+(S.health.domains_count||32)+"D/"+(Array.isArray(S.health.plugins_loaded)?S.health.plugins_loaded.length:16)+"P";};
const label=(chinese,english)=>S.lang==="zh"?chinese:english;
const list=value=>Array.isArray(value)?value:[];
const nonempty=value=>typeof value==="string"&&value.trim();
function add(parent,tag,value,className) {
  const el=ce(tag);
  if(className)el.className=className;
  el.textContent=value;
  parent.append(el);
  return el;
}
function sourceLink(parent,url) {
  if(!nonempty(url))return;
  let parsed;
  try {parsed=new URL(url);} catch {return;}
  if(!["http:","https:"].includes(parsed.protocol))return;
  const a=add(parent,"a",label("查看来源","View source"));
  a.href=parsed.href;a.target="_blank";a.rel="noopener noreferrer";
}
function renderWorks(panel,dossier) {
  const study=dossier.work_study||{};
  const works=Array.isArray(study.works)?study.works:list(dossier.sources);
  const scopes={full_text:label("全文","Full text"),excerpt:label("节选","Excerpt"),abstract:label("摘要","Abstract"),snippet:label("检索片段","Search snippet"),metadata:label("仅元数据","Metadata only")};
  const axes={recent:label("近期发表","Recent"),frontier:label("前沿","Frontier"),popular:label("热度","Popularity"),representative:label("代表性","Representativeness")};
  panel.replaceChildren();
  if(!works.length)add(panel,"p",label("档案中没有可供研读的作品。","This dossier contains no works to review."),"mn");
  for(const work of works) {
    if(!work||typeof work!=="object")continue;
    const row=add(panel,"details","");
    const title=[work.source_id,work.title].filter(nonempty).join(" ")||label("未命名来源","Untitled source");
    add(row,"summary",title+" — "+(scopes[work.reading_scope]||label("阅读范围未注明","Reading scope unrecorded")));
    if(nonempty(work.author))add(row,"p",work.author,"mn");
    sourceLink(row,work.url);
    const reasons=list(work.selection_evidence).filter(item=>nonempty(item?.basis));
    if(!reasons.length)add(row,"p",label("档案未注明入选依据。","No selection basis recorded."),"mn");
    for(const item of reasons) {
      const p=add(row,"p",[axes[item.axis]||item.axis,item.basis,item.as_of].filter(nonempty).join(" | ")+" ");
      sourceLink(p,item.url);
    }
    for(const note of list(work.observations)) {
      if(!note||typeof note!=="object")continue;
      if(nonempty(note.move))add(row,"h4",note.move);
      if(nonempty(note.basis))add(row,"p",label("观察依据　","Basis: ")+note.basis);
      if(nonempty(note.transfer))add(row,"p",label("用在自己的写作中　","Try in your writing: ")+note.transfer);
      if(nonempty(note.origin)) {
        const provenance={textual_cue:label("根据文中线索提取","Based on a textual cue"),supplied_reading_note:label("来自所附阅读笔记","Supplied reading note")};
        add(row,"p",provenance[note.origin]||note.origin,"mn");
      }
    }
  }
  const gaps=list(study.selection_gaps).filter(nonempty).map(gap=>axes[gap]||gap);
  if(gaps.length)add(panel,"p",label("尚缺入选依据　","Selection basis still missing: ")+gaps.join(label("、",", ")),"mn");
}
function renderBrief(brief,input) {
  const panel=$("briefPanel");
  function section(title,values) {
    const items=values.filter(nonempty);
    if(!items.length)return;
    add(panel,"h3",title,"pt st");
    const entries=add(panel,"ul","","beat-list");
    items.slice(0,4).forEach(item=>add(entries,"li",item));
    if(items.length>4) {
      const more=add(panel,"details","");
      add(more,"summary",label("另有 "+(items.length-4)+" 项",(items.length-4)+" more"));
      const rest=add(more,"ul","","beat-list");
      items.slice(4).forEach(item=>add(rest,"li",item));
    }
  }
  S.lastBrief={brief,input};
  panel.replaceChildren();
  $("routeBadge").textContent=[brief.profile?.display_name||brief.domain_id,input.audience,input.channel].filter(Boolean).join(" | ");
  const author=brief.author_request??brief.prompt??input.prompt;
  if(nonempty(author)) {
    add(panel,"h3",label("作者原话","In your words"),"pt st");
    add(panel,"p",author,"code-box");
  }
  const question=list(brief.cold_read_questions).find(nonempty);
  if(question) {
    add(panel,"h3",label("读完再问","Read-back question"),"pt st");
    add(panel,"p",question);
  }
  const mentions=list(brief.prompt_claims).map(fact=>fact?.raw_value);
  section(label("写作要求中提到","Mentioned in your request"),mentions);
  const hasSource=Boolean(input.evidence_text?.trim()||input.research_dossier?.evidence_text?.trim());
  // Legacy servers reported the prompt itself as evidence when no source was supplied.
  const facts=list(brief.locked_evidence).filter(fact=>fact?.source_label!=="author_request"&&
    (Array.isArray(brief.prompt_claims)||hasSource||["supplied_material","research_dossier"].includes(fact?.source_label)));
  section(label("材料中的事实","Facts from your sources"),facts.map(fact=>fact?.raw_value));
  if(brief.demo&&hasSource)
    add(panel,"p",label("演示版不核验材料。","Source checking is available in the local Studio."),"mn");
  else if(mentions.length&&!hasSource&&!facts.length)
    add(panel,"p",label("这些内容来自写作要求。可以在材料栏补充出处。","These details come from your request. Add their sources in the evidence field."),"mn");
  const study=brief.work_study||input.research_dossier?.work_study;
  if(study) {
    const task=study.original_assignment||{};
    section(label("从作品回到自己的题目","Your original assignment"),[task.topic,task.author_material_prompt,task.composition_prompt,task.readback_prompt]);
    section(label("研读后再想想","Questions from the reading"),list(study.craft_questions));
    if(list(study.works).length||list(study.selection_gaps).length) {
      const sources=add(panel,"details","");
      add(sources,"summary",label("查看本次简报的阅读依据","Reading behind this brief"));
      renderWorks(add(sources,"div",""),{work_study:study});
    }
  }
  section(label("要点","Key points"),list(brief.key_points_locked));
  const beats=list(brief.structural_beats||brief.beats||brief.guardrails).filter(nonempty);
  const sections=list(brief.sections).filter(s=>nonempty(s?.title));
  const cap=brief.context_matrix?.max_para_chars;
  if(beats.length||sections.length||brief.pipeline_role||cap) {
    const outline=add(panel,"details","");
    outline.open=!question&&!mentions.length&&!facts.length;
    add(outline,"summary",label("写作结构","Writing structure"));
    if(brief.pipeline_role)add(outline,"p",brief.pipeline_role);
    const entries=add(outline,"ul","","beat-list");
    beats.forEach(beat=>add(entries,"li",beat));
    sections.forEach(s=>add(entries,"li",[s.section_id,s.title,s.word_budget?label(s.word_budget+" 字",s.word_budget+" words"):""].filter(Boolean).join(" | ")));
    if(cap)add(outline,"p",label("每段建议不超过 "+cap+" 字符。","Suggested paragraph limit: "+cap+" characters."),"mn");
  }
  if(!panel.childElementCount)add(panel,"p",label("先写下这次想说的话，再点「生成简报」。","Enter your writing request, then choose Create brief."),"mn");
}
let briefRevision=0;
async function showBrief(path,input) {
  const revision=++briefRevision;
  try {
    const brief=await api(path,input);
    if(revision!==briefRevision)return;
    if(brief.domain_id)S.inferredDomain=brief.domain_id;
    renderBrief(brief,input);
  } catch(error) {
    if(revision!==briefRevision)return;
    S.lastBrief=null;
    $("briefPanel").textContent=String(error);
  }
}
const bindGutter=(rws)=>{if(!window.whRenderGutter)return;const refresh=async()=>{const xr=await api("/api/xray",{text:D(),domain_id:Ad(),source_text:Ev()});bindGutter(xr.rewrite_suggestions||xr.span_rewrites||[]);};window.whRenderGutter($("surgicalGutter"),D(),rws,async(ed,undoTxt)=>{if(undoTxt!==undefined){$("draftInput").value=undoTxt;updateCnt();await refresh();return;}await window.whApplySpanFix(api,D(),ed,async nx=>{$("draftInput").value=nx;updateCnt();await refresh();});});};
const renderAudit=rep=>{
S.lastAudit=rep;const bn=$("auditVerdict");bn.className="verdict-banner "+(rep.passed?"ok":"bad");
bn.firstElementChild.textContent=S.demo?label("演示措辞检查","Demo wording check"):rep.passed?label("机检未发现阻断项","PASS | No blocking issues"):label("发现 "+(rep.blocking_reasons||[]).length+" 处需先核实或修改","BLOCKED | "+(rep.blocking_reasons||[]).length+" issues");
$("auditDigest").textContent="domain="+rep.domain_id;
const rcBox=$("auditReaderCheck");
if(rcBox){
  rcBox.replaceChildren();
  const rc=rep.reader_check||{};
  if(nonempty(rc.readback_question))add(rcBox,"p",label("读完再问　","Read-back question: ")+rc.readback_question);
  if(nonempty(rc.mechanical_scope))add(rcBox,"p",rc.mechanical_scope,"mn");
  const note=nonempty(rc.human_judgment_note)?rc.human_judgment_note:label("机检通过只说明未触发明面规则，不能替代目标读者的真实理解、决定或感受。","Passing automated checks never replaces your intended reader's judgment.");
  add(rcBox,"p",note,"mn");
}
const m=(rep.lint&&rep.lint.metrics)||{},cg=rep.claim_graph||(rep.evidence&&rep.evidence.claim_graph)||{};
$("auditKpis").innerHTML=[[label("汉字","Hanzi"),rep.lint?rep.lint.hanzi_count:0],[label("句长变化","CV"),m.sentence_cv??"-"],[label("词汇密度","Lex"),m.lexical_density??"-"],[label("事实核验","F1"),cg.factuality_f1??"-"],[label("锁定事实","Facts"),rep.evidence?.locked_facts_count??"-"],[label("模块","Plugins"),Array.isArray(rep.plugins)?rep.plugins.length:16]].map(([k,v])=>"<div class='kpi-card'><div class='kpi-label'>"+esc(k)+"</div><div class='kpi-val'>"+esc(v)+"</div></div>").join("");
const all=[].concat((rep.lint&&rep.lint.findings)||[],(rep.lint&&rep.lint.plugin_findings)||[],(rep.firewall&&rep.firewall.findings)||[],(rep.evidence&&rep.evidence.findings)||[]);
window.__whLastFindings=all;if(window.whRenderBackdrop)window.whRenderBackdrop(D(),all);
$("findingsBox").innerHTML=all.length?all.map(f=>"<div class='finding-item "+esc(f.severity||"advisory")+"'><div class='finding-head'>["+esc(f.severity||"info")+"] "+esc(f.rule_id||f.code||"rule")+" L"+esc(f.line||1)+"</div><div class='finding-msg'>"+esc(f.message||"")+"</div>"+(f.suggestion||f.need_action?"<div class='finding-tip'>"+esc(f.suggestion||f.need_action)+"</div>":"")+"</div>").join(""):"<div class='finding-item ok'>"+label("未发现显性规则问题。","Zero rule issues.")+"</div>";
bindGutter(rep.span_rewrites||rep.rewrite_suggestions||[]);
jOut("telemetryBox",{reader_check:rep.reader_check||{},evidence:rep.evidence,claim_graph:cg,surgical_brief:rep.writer_surgical_brief||[],plugins:rep.plugins});
};
const renderDerive=t=>{
S.tgt=t;qa("#deriveTabs button").forEach(b=>b.classList.toggle("bp",b.dataset.target===t));
const a=S.derived[t],pv=$("derivePreviewBox");if(!a){$("deriveSourceBox").textContent="-";pv.textContent="-";return;}
$("deriveSourceBox").textContent=a.content||"";
if(t==="xhs_svg"){pv.innerHTML="";const sdoc=new DOMParser().parseFromString(String(a.content||""),"image/svg+xml"),sok=new Set("SVG,G,RECT,TEXT,TSPAN,LINE,CIRCLE,PATH".split(",")),sw=(s,d)=>s.childNodes.forEach(n=>{if(n.nodeType===3){d.append(n.textContent||"");return;}if(n.nodeType!==1||!sok.has(n.tagName.toUpperCase()))return;const el=document.createElementNS("http://www.w3.org/2000/svg",n.tagName.toLowerCase());Array.from(n.attributes).forEach(at=>{if(!/^on/i.test(at.name)&&!/javascript:/i.test(at.value))el.setAttribute(at.name,at.value);});sw(n,el);d.append(el);});if(sdoc.documentElement&&sdoc.documentElement.tagName.toLowerCase()==="svg"){const root=document.createElementNS("http://www.w3.org/2000/svg","svg");Array.from(sdoc.documentElement.attributes).forEach(at=>{if(!/^on/i.test(at.name))root.setAttribute(at.name,at.value);});sw(sdoc.documentElement,root);pv.append(root);}else{pv.textContent=a.content||"";}return;}
if(t!=="wechat"){const isB64=(a.metadata&&a.metadata.encoding==="base64")||a.encoding==="base64";pv.textContent=isB64?("[binary "+t+" | "+(a.content||"").length+" base64 chars]"):(a.content||"");return;}
pv.innerHTML="";const doc=new DOMParser().parseFromString(String(a.content||""),"text/html"),ok=new Set("SECTION,DIV,H1,H2,H3,P,STRONG,EM,CODE,PRE,BLOCKQUOTE,UL,OL,LI,BR,SPAN".split(",")),okS=/^(?:color|background(?:-color)?|font-(?:size|weight|family)|line-height|margin(?:-(?:top|bottom))?|padding|border(?:-(?:left|bottom|radius))?|text-align|max-width)$/i;
const w=(s,d)=>s.childNodes.forEach(n=>{if(n.nodeType===3){d.append(n.textContent||"");return;}if(n.nodeType!==1||!ok.has(n.tagName.toUpperCase()))return;const el=ce(n.tagName.toLowerCase()),st=(n.getAttribute("style")||"").split(";").map(x=>x.trim()).filter(x=>{const[k,v]=x.split(":");return v&&okS.test(k.trim())&&!/url\s*\(|expression|javascript:/i.test(v);}).join(";");if(st)el.setAttribute("style",st);w(n,el);d.append(el);});w(doc.body,pv);
};
const TB="telemetryBox",CB="collabBox",AU="audit",Ad=()=>Dm()||"academic_paper",srcSeed=()=>Ev().trim()?[{title:"Seed",text:Ev()}]:[];
const runTo=(box,ep,fn,tab,cb)=>async()=>{try{const r=await api(ep(),fn?fn():null);jOut(box,r);if(cb)cb(r);}catch(e){jOut(box,{error:String(e)});}if(tab)switchTab(tab);};
const doBrief=()=>showBrief("/api/brief",P({prompt:Pr(),domain_id:chosenDomain(),audience:V("audienceSelect"),channel:V("mediumSelect"),draft_text:D(),calibration_spec:S.sp,research_dossier:S.ds}));
const doPol=async go=>{const before=D(),r=await api("/api/polish",{text:before,domain_id:Dm()||"everyday_writing",mode:V("polishModeSelect")});S.lastPolBefore=before;S.lastPol=r.polished_text||"";$("polishOutputBox").textContent=S.lastPol;$("polishStatusText").textContent=r.invariants_verified?"INVARIANTS VERIFIED":"ROLLBACK";$("polishDeltaMeta").textContent="fixes="+(r.applied_fixes||[]).length;if(window.whRenderWordDiff)window.whRenderWordDiff($("polishDiffBox"),before,S.lastPol);else $("polishDiffBox").textContent=(r.unified_diff||"(no diff)")+"\nFixes: "+JSON.stringify(r.applied_fixes||[]);if(go)switchTab("polish");};
const doAud=async()=>{try{renderAudit(await api("/api/audit",P({text:D(),assignment_prompt:Pr(),strict_provenance:true,calibration_spec:S.sp,dossier:S.ds})));}catch(e){S.lastAudit=null;const b=$("auditVerdict");b.className="verdict-banner bad";b.firstElementChild.textContent=S.health?"ERROR | Request failed":"OFFLINE | Retry";$("findingsBox").textContent=String(e);jOut(TB,{error:String(e)});}switchTab(AU);};
const doXray=runTo(TB,()=>"/api/xray",()=>({text:D(),domain_id:Ad(),source_text:Ev()}),AU,r=>bindGutter(r.rewrite_suggestions||r.span_rewrites||[]));
const doReconCal=runTo(TB,()=>"/api/recon",()=>({topic:Pr()||"WriteHub",domain_id:Dm()||"general_prose_biz",draft_text:D(),sources:srcSeed()}),AU,r=>{if(r.calibration_spec)S.sp=r.calibration_spec;});
let studyRevision=0;
function attachDossier(dossier) {
  if(dossier)S.ds=dossier;else delete S.ds;
  $("studyClear").hidden=!dossier;
  $("studyResult").replaceChildren();
  $("studyStatus").textContent=dossier?label("下次生成简报时会使用这份档案。","Your next brief will use this dossier."):"";
  if(dossier)renderWorks($("studyResult"),dossier);
}
async function studyWorks(mode) {
  const revision=++studyRevision, status=$("studyStatus"), topic=V("studyTopic").trim();
  try {
    let dossier;
    if(mode==="file") {
      const file=$("studyFile").files[0];
      if(!file)return;
      const data=JSON.parse(await file.text());
      dossier=Array.isArray(data?.works)?{work_study:data}:data;
      if(!Array.isArray(dossier?.work_study?.works)&&!Array.isArray(dossier?.sources))
        throw new Error(label("请选择包含作品记录或来源的研究档案。","Choose a dossier with works or sources."));
    } else {
      const live=mode==="web", passage=V("studyText"), author=Pr().trim();
      if(live&&!topic){status.textContent=label("先填写要公开检索的主题。","Enter the topic to search publicly.");$("studyTopic").focus();return;}
      if(!live&&!passage.trim()){status.textContent=label("请粘贴要研读的作品选段，或导入研究档案。","Paste a passage to study or import a dossier.");$("studyText").focus();return;}
      if(S.demo){status.textContent=label("演示版可导入档案；检索和研读材料请使用本地 Studio。","Import a dossier here, or use the local Studio to search and study material.");return;}
      status.textContent=live?label("正在检索作品…","Searching for works…"):label("正在研读材料…","Reading supplied material…");
      let domain=chosenDomain();
      const context=author||D().trim()||(!topic&&!live?passage.trim():"");
      if(!domain&&context){
        const route=await api("/api/route",{prompt:context,channel:V("mediumSelect")});
        if(revision!==studyRevision)return;
        if(route.matched_by!=="default_fallback")domain=route.domain_id;
      }
      // With no explicit or inferred genre, research routes its own topic locally.
      dossier=await api("/api/research",{topic:live?topic:(topic||author||label("已填材料","Supplied material")),domain_id:domain,allow_live_web:live,
        sources:live?[]:[{title:topic||label("所贴作品选段","Supplied passage"),text:passage,reading_scope:"excerpt",source_role:"exemplar"}]});
      if(!Array.isArray(dossier.work_study?.works)&&!Array.isArray(dossier.sources))
        throw new Error(label("本次研究未返回作品档案。","Research returned no dossier."));
    }
    if(revision===studyRevision)attachDossier(dossier);
  } catch(error) {
    if(revision===studyRevision)status.textContent=String(error.message||error);
  }
}
const doResearch=()=>{switchTab("studio");$("studyTools").open=true;$("studyTopic").focus();};
const doManuscript=runTo(TB,()=>"/api/manuscript",()=>({domain_id:Ad(),files:{"chapter1.md":D()||"# Draft","notes.md":Ev()||""}}),AU);
const doDer=async()=>{const r=await api("/api/derive",{master_text:D(),evidence_text:Ev(),targets:TGTS.map(x=>x[0]),wechat_theme:V("wechatThemeSelect")});S.derived={};(r.artifacts||[]).forEach(a=>{S.derived[a.target]=a;});renderDerive(S.tgt);switchTab("derive");};
const preset=k=>{const p=PRESETS[k];if(!p)return;delete S.sp;++studyRevision;attachDossier(null);$("studyFile").value="";$("studyTopic").value="";$("studyText").value="";[$("promptInput").value,$("domainSelect").value,$("audienceSelect").value,$("mediumSelect").value,$("evidenceInput").value,$("draftInput").value]=p;updateCnt();doBrief();};
function openCmd(){
const dlg=$("cmdDialog"),lst=$("cmdList"),acts=[["Write",()=>switchTab("studio")],["Polish",()=>switchTab("polish")],["Audit",doAud],["X-Ray",doXray],["Recon Rubric",doReconCal],["Deep Research",doResearch],["Manuscript",doManuscript],["14 Derive",doDer],["40 Recipes",()=>switchTab("recipes")],["Bench 100x",()=>$("btnRunBench").click()],["Modules",()=>$("btnRefreshModules").click()],["Theme",()=>$("btnThemeToggle").click()],["Language",()=>$("btnLangToggle").click()]];
const r=f=>{lst.innerHTML="";acts.filter(([n])=>!f||n.toLowerCase().includes(f.toLowerCase())).forEach(([n,fn])=>{const b=ce("button");b.type="button";b.className="cmd-item";b.textContent=n;b.onclick=()=>{dlg.close();fn();};lst.appendChild(b);});};
r("");$("cmdSearch").value="";$("cmdSearch").oninput=e=>r(e.target.value);if(typeof dlg.showModal==="function")dlg.showModal();
}
async function boot(){
qa("[data-i18n]").forEach(e=>{EN[e.dataset.i18n]=e.textContent;});
Object.entries(OPTS).forEach(([id,csv])=>{$(id).innerHTML=csv.split(",").map(v=>"<option>"+v+"</option>").join("");});
$("deriveTabs").innerHTML=TGTS.map(([k,l],i)=>"<button class='b bs"+(i?"":" bp")+"' data-target='"+k+"' type='button'>"+l+"</button>").join("");
renderDomains();renderRecipes();applyI18n();
$("studyLocal").onclick=()=>studyWorks("local");
$("studyWeb").onclick=()=>studyWorks("web");
$("studyFile").onchange=()=>studyWorks("file");
$("studyClear").onclick=()=>{++studyRevision;attachDossier(null);$("studyFile").value="";};
qa(".nav-tab").forEach(b=>{b.onclick=()=>switchTab(b.dataset.tab);});
qa("#deriveTabs button").forEach(b=>{b.onclick=()=>renderDerive(b.dataset.target);});
$("btnThemeToggle").onclick=()=>{S.theme=S.theme==="light"?"dark":"light";document.documentElement.setAttribute("data-theme",S.theme);applyI18n();};
$("btnLangToggle").onclick=()=>{S.lang=S.lang==="zh"?"en":"zh";applyI18n();};
$("btnCmdPalette").onclick=openCmd;$("btnCloseCmd").onclick=()=>$("cmdDialog").close();
window.addEventListener("keydown",e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==="k"){e.preventDefault();openCmd();}});
$("domainSelect").onchange=$("promptInput").oninput=()=>{$("routeBadge").textContent="";};$("draftInput").oninput=updateCnt;$("recipeFilterInput").oninput=e=>renderRecipes(e.target.value);
if(window.whBindCanvasSync)window.whBindCanvasSync($("draftInput"),$("draftBackdrop"));
if(window.whBindAuthorTools)S.authorTools=window.whBindAuthorTools({draft:$("draftInput"),quietSelect:$("quietModeSelect"),authorshipBadge:$("authorshipBadge"),saveSnapshotBtn:$("btnSaveSnapshot"),snapshotList:$("snapshotList"),snapshotDiff:$("snapshotDiff"),label,onDraftChange:updateCnt});
const toggleMod=async m=>{try{const tr=await api("/api/modules",{action:m.state==="READY"?"disable":"enable",module_id:m.id});jOut(CB,tr);await loadMods();}catch(e){jOut(CB,{error:String(e)});}};
const loadMods=async()=>{try{const mr=await api("/api/modules",null);jOut(CB,mr);if(window.whRenderModules)window.whRenderModules($("moduleSwitchboard"),mr,toggleMod);}catch(e){jOut(CB,{error:String(e)});}};
const loadRules=async()=>{try{const rr=await api("/api/learned-rules",{action:"list"});if(window.whRenderCipherRules)window.whRenderCipherRules($("cipherRulesBox"),rr.rules||[],async rk=>{await api("/api/learned-rules",{action:"delete",rule_key:rk});await loadRules();},label);}catch(e){$("cipherRulesBox").textContent=String(e);}};
$("btnRefreshRules").onclick=loadRules;loadRules();
$("btnRefreshModules").onclick=loadMods;
[["btnClaimGraph","/api/claim-graph",()=>P({draft_text:D(),strict_provenance:true}),TB],["btnRunArena","/api/arena",()=>P({variants:[V("arenaVarA"),V("arenaVarB")]}),"arenaOutputBox"],["btnCompileFunnel","/api/arena",()=>P({product_summary:Pr()||V("arenaVarA")}),"arenaOutputBox"],["btnExtractVoice","/api/voice-dna",()=>({text:V("voiceSampleInput")||D(),domain_id:Dm()}),"voiceResultBox"],["btnLearnDiff","/api/learn-diff",()=>({before_text:V("diffBeforeInput"),after_text:V("diffAfterInput"),domain_id:Dm()}),"learnDiffBox"],["btnSyncAnchorWheel","/api/learn-diff",()=>({from_anchor_wheel:true,domain_id:Dm()}),"learnDiffBox"],["btnSearchMem",null,null,"memOutputBox"],["btnRunBench","/api/bench?iterations=40",null,CB],["btnBuildHandoff","/api/collab/handoff",()=>P({text:D()}),CB],["btnViewA2A","/.well-known/agent-card.json",null,CB],["btnViewOtlp","/api/traces/otlp",null,CB]].forEach(([id,u,fn,o])=>{$(id).onclick=runTo(o,()=>u||"/api/memories?q="+encodeURIComponent(V("memQueryInput")||""),fn);});
[["btnAutoRoute",async()=>{$("domainSelect").value="";const prompt=Pr().trim()||D().trim()||V("studyTopic").trim();const r=await api("/api/route",{prompt,channel:V("mediumSelect")});if(!chosenDomain()){S.inferredDomain=r.domain_id;$("routeBadge").textContent=r.domain_id;}}],["btnCompileBrief",doBrief],["btnRunAudit",doAud],["btnQuickPolish",()=>doPol(true)],["btnRunPolish",()=>doPol(false)],["btnApplyPolish",()=>{if(S.lastPol){$("draftInput").value=S.lastPol;updateCnt();switchTab("studio");}}],["btnLearnPolish",async()=>{const b=S.lastPolBefore||D(),a=S.lastPol||D();if(!b||!a||b===a)return;const r=await api("/api/learn-diff",{before_text:b,after_text:a,domain_id:Dm()});$("polishDeltaMeta").textContent=label("已记录 "+(r.extracted_rules||[]).length+" 条偏好","Learned "+(r.extracted_rules||[]).length+" rule(s)");jOut("learnDiffBox",r);}],["btnReAudit",doAud],["btnRunXray",doXray],["btnReconCal",doReconCal],["btnDeepRes",doResearch],["btnManuscript",doManuscript],["btnDeriveNow",doDer],["btnEveryday",()=>{$("domainSelect").value="everyday_writing";return showBrief("/api/everyday",{prompt:Pr(),recipient:V("recipientSelect"),key_points:Ev()});}],["btnPlanLongform",()=>showBrief("/api/plan-longform",P({prompt:Pr(),domain_id:chosenDomain(),target_words:+V("targetWordsInput")||3000}))],["btnHandoffFromAudit",runTo(CB,()=>"/api/collab/handoff",()=>P({text:D()}),"recipes")],["btnCopyDerived",async()=>{const t=$("deriveSourceBox").textContent||"",b=$("btnCopyDerived"),o=b.textContent;if(navigator.clipboard&&t)await navigator.clipboard.writeText(t).catch(e=>{console.warn(e);});b.textContent="OK";setTimeout(()=>{b.textContent=o;},1000);}],["btnRefreshFed",async()=>{const h=await api("/health",null);S.health=h.ok?h:null;setPill();jOut(CB,h);}]].forEach(([id,fn])=>{$(id).onclick=fn;});
"Wechat,Academic,Patent,Listing,Everyday,Novel".split(",").forEach(k=>{$("preset"+k).onclick=()=>preset(k.toLowerCase());});
window.addEventListener("message",ev=>{if(ev.data&&ev.data.method==="ui/initialize")window.parent.postMessage({jsonrpc:"2.0",id:ev.data.id,result:{ready:true,version:"4.0.0"}},"*");});
if(!S.demo){try{const[h,d,r,mr]=await Promise.all([fetch("/health").then(x=>x.json()),fetch("/api/domains").then(x=>x.json()),fetch("/api/recipes").then(x=>x.json()),fetch("/api/modules").then(x=>x.json())]);S.health=h;if(Array.isArray(d.domains)&&d.domains.length){S.domains=d.domains;renderDomains();}if(Array.isArray(r.recipes)&&r.recipes.length){S.recipes=r.recipes;renderRecipes();}if(mr&&window.whRenderModules)window.whRenderModules($("moduleSwitchboard"),mr,toggleMod);jOut(CB,h);}catch(err){console.warn("offline:",err);S.health=null;}}
else{loadMods();}
setPill();updateCnt();
}
boot();
})();
