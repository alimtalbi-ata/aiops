"use strict";
(()=>{
 const get=id=>document.getElementById(id);
 function add(parent,tag,text=""){const el=document.createElement(tag);el.textContent=text;parent.append(el);return el;}
 const data=JSON.parse(get("data").textContent),search=GammaWatch.index(data.rules);
 const labels={CONFLICT:"Contradiction",GUIDE:"À vérifier",MISSING_BEFORE:"Référence absente",RETURN:"Retour dans la plage",NORMAL:"Dans la plage"};
 const order=Object.keys(labels);
 const short=r=>r.resource.replace("NODE-CI-ENT-","");
 const units={ms:"ms",percent:"%",watts:"W",binary:"",seconds:"s",bytes:"octets",days:"jours",celsius:"°C",count:"",count_per_minute:"/ min"};
 const num=(v,r)=>v===undefined?"—":v.toLocaleString("fr-FR")+" "+(units[r.unit]??r.unit);
 let pos=0,frames=[],selected=0,timer;
 function pause(){clearInterval(timer);timer=null;get("play").textContent="Lecture ▶";}
 function badge(parent,r){
   const el=add(parent,"mark",labels[r.state]);
   el.className=r.guide?"good":["NORMAL","RETURN"].includes(r.state)?"info":"";
 }
 function detail(row){
   const p=get("panel");p.replaceChildren();
   if(!row){add(p,"h2","Aucun relevé à cet instant");add(p,"p","L’état du service reste à vérifier.");return;}
   const r=row.rule;
   const top=add(p,"div");top.className="row";add(top,"small",short(r)+" · "+r.metric);badge(top,row);
   add(p,"h2",["NORMAL","RETURN"].includes(row.state)?r.indicator:r.title);
   const nums=add(p,"div");nums.className="readings";
   for(const [key,val] of [["Référence",num(row.before,r)],["Relevé",row.values.map(x=>num(x,r)).join(" / ")],["Seuil LAB",(r.low?"≤ ":"≥ ")+num(r.threshold,r)]]){
     const n=add(nums,"div");add(n,"small",key);add(n,"b",val);
   }
   if(row.referenceAt && row.state!=="CONFLICT"){
     const source=row.referenceId.startsWith("h")?"Historique avant démarrage":"Séquence en cours";
     add(p,"p",source+" · "+row.referenceAt.slice(11,19)+" UTC · "+(Date.parse(row.at)-Date.parse(row.referenceAt))/1000+" s avant ce relevé").className="hint";
   }
   if(row.benefit)add(p,"p",get("history").checked?"Sans historique, cette alerte resterait sans conseil.":"Une mesure antérieure est disponible. Cochez l’historique pour la vérifier.").className="hint";
   const explanation={CONFLICT:"Deux valeurs différentes portent sur le même instant. Vérifier la source et reprendre une référence.",
     GUIDE:"Le relevé franchit le seuil par rapport à une référence récente. Contrôle à confirmer par un opérateur.",
     MISSING_BEFORE:"Le seuil est atteint. Obtenir une mesure antérieure hors alerte avant de conclure.",
     RETURN:"La valeur repasse dans la plage attendue. Il reste à vérifier le fonctionnement du service.",
     NORMAL:"La valeur est dans la plage prévue. Elle peut servir de référence pour une prochaine alerte."};
   add(p,"p",explanation[row.state]).id="why";
   if(row.guide){add(p,"p",row.guide).id="check";add(p,"small","Mesures utilisées · "+row.citations.join(" puis "));}
   else add(p,"small","Aucun guide proposé par le tri.");
   if(r.paths.length)add(p,"p","Applications liées · "+r.paths.map(x=>x.application).join(", ")).className="hint";
   else add(p,"p","Aucun chemin applicatif direct établi.").className="hint";
 }
 function show(t,i=0){
   pos=t;selected=i;const f=frames[t];
   get("clock").textContent=f.at.slice(11,19);
   get("sequence").textContent=f.at.slice(0,10)+" · Instant "+(t+1)+"/120 · "+f.volume+" observations";
   get("count").textContent=f.rows.length+" séries";
   get("prev").disabled=!pos;get("next").disabled=pos===119;
   get("slider").value=String(t+1);
   Array.from(get("timeline").children).forEach((el,k)=>el.classList.toggle("focus",k===pos));
   const list=get("list");list.replaceChildren();
   for(const [j,row] of f.rows.entries()){
     const b=add(list,"button");b.className="item";b.setAttribute("aria-pressed",String(j===i));
     const s=add(b,"span",["NORMAL","RETURN"].includes(row.state)?row.rule.indicator:row.rule.title);add(s,"small",short(row.rule)+" · "+row.values.map(x=>num(x,row.rule)).join(" / "));
     badge(b,row);b.onclick=()=>{pause();show(pos,j);};
   }
   if(!f.rows.length)add(list,"p","Aucun nouveau signal.");
   detail(f.rows[i]);
 }
 function jump(state){
   pause();
   for(let k=1;k<=frames.length;k++){
     const n=(pos+k)%frames.length,j=frames[n].rows.findIndex(x=>state==="BENEFIT"?x.benefit:x.state===state);
     if(j>=0){show(n,j);return;}
   }
 }
 function change(keep=false){
   pause();
   const c=data.campaigns[Number(get("run").value)],on=get("history").checked;
   const previous=keep?frames[pos].rows[selected]?.rule:null;
   const warm=GammaWatch.monitor(data.rules,c.history),cold=GammaWatch.monitor(data.rules);
   let gain=0,total=0;
   frames=c.frames.map(f=>{
     const prior=warm(f),fresh=cold(f);
     const rows=on?prior:fresh;
     rows.forEach((r,j)=>{
       r.benefit=prior[j].state==="GUIDE"&&fresh[j].state==="MISSING_BEFORE";
       if(r.benefit)gain++;
       if(r.state==="GUIDE")total++;
     });
     return {at:f.at,volume:f.values.length,rows:rows.sort((a,b)=>order.indexOf(a.state)-order.indexOf(b.state))};
   });
   get("gain").textContent=total+" conseils sur la séquence · "+gain+(on?" grâce à l’historique":" de plus avec historique");
   const timeline=get("timeline");timeline.replaceChildren();
   for(const f of frames){
     const bar=add(timeline,"i");bar.style.height=Math.max(2,f.volume*35/Math.max(...frames.map(x=>x.volume)))+"px";
     if(f.rows.some(r=>r.state==="CONFLICT"))bar.className="alert";
   }
   if(keep)show(pos,Math.max(0,frames[pos].rows.findIndex(x=>x.rule===previous)));
   else{pos=-1;jump("BENEFIT");}
 }
 get("run").onchange=()=>change();
 get("history").onchange=()=>change(true);
 get("benefit").onclick=()=>jump("BENEFIT");
 get("slider").oninput=()=>{pause();show(Number(get("slider").value)-1);};
 get("play").onclick=()=>{
   if(timer){pause();return;}
   if(pos===119)show(0);
   get("play").textContent="Pause Ⅱ";
   timer=setInterval(()=>{show(pos+1);if(pos===119)pause();},2000);
 };
 get("prev").onclick=()=>{pause();show(Math.max(0,pos-1));};
 get("next").onclick=()=>{pause();show(Math.min(119,pos+1));};
 get("reset").onclick=()=>{pause();show(0);};
 get("guide").onclick=()=>jump("GUIDE");get("conflict").onclick=()=>jump("CONFLICT");get("missing").onclick=()=>jump("MISSING_BEFORE");
 get("query").oninput=()=>{
   pause();const root=get("results");root.replaceChildren();
   const q=get("query").value.trim();if(!q)return;
   for(const hit of search(q)){
     const a=add(root,"article");add(a,"h3",hit.rule.title);add(a,"p",hit.rule.guide);
     add(a,"small",short(hit.rule)+" · "+hit.found.join(" · "));
   }
   if(!root.children.length)add(root,"p","Aucune correspondance. Essayez un actif ou un indicateur.");
 };
 get("export").onclick=()=>{
   pause();const f=frames[pos],r=f.rows[selected];
   const content={revision:data.revision,environment:"LAB",sequence:Number(get("run").value)+1,tick:pos+1,at:f.at,
     resource:r?.rule.resource??null,metric:r?.rule.metric??null,unit:r?.rule.unit??null,values:r?.values??[],
     history_enabled:get("history").checked,history_helped:Boolean(r?.benefit&&r.guide),
     reference_at:r?.referenceAt??null,reference_id:r?.referenceId??null,
     baseline:r?.before??null,state:r?.state??"EMPTY",guide:r?.guide??null,citations:r?.citations??[],
     production_authorized:false,action_authorized:false,worker_submissions:0,root_cause:"UNKNOWN"};
   const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([JSON.stringify(content,null,2)],{type:"application/json"}));
   a.download="gamma-releve.json";document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
 };
 get("proof").textContent="Révision du LAB · "+data.revision;
 change();
})();
