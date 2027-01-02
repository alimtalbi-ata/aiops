"use strict";
const GammaSignalReview=require("../vertical/gamma_signal_review.js");
const GammaWatch=require("./gamma_watch.js");
const fs=require("node:fs"),path=require("node:path"),{once}=require("node:events");
const {TextDecoder}=require("node:util");
const check=ok=>{if(!ok)throw Error("format");};
const keys=(o,names)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).sort().join(" ")===names&&
  Object.keys(o).length===names.split(" ").length&&names.split(" ").every(k=>Object.hasOwn(o,k));
async function* lines(name){
  const stream=name==="-"?process.stdin:fs.createReadStream(name);
  const decoder=new TextDecoder("utf8",{fatal:true});
  let pending="";
  for await(const part of stream){
    const pieces=(pending+decoder.decode(part,{stream:true})).split("\n");
    pending=pieces.pop();
    for(const text of pieces)yield text;
    check(pending.length<=GammaSignalReview.size);
  }
  pending+=decoder.decode();
  if(pending.length)yield pending;
}
let source,phase="initialisation",number=0;
function frame(text){
  const f=GammaSignalReview.parse(text);
  check(keys(f,"at environment source values")&&f.environment==="LAB"&&typeof f.source==="string"&&
    /^[A-Za-z0-9._-]{1,80}$/.test(f.source)&&Array.isArray(f.values)&&f.values.length<=128);
  if(!source)source=f.source;
  check(f.source===source);
  const values=f.values.map(v=>{
    check(keys(v,"metric production_authorized resource unit value")&&v.production_authorized===false&&
      typeof v.metric==="string"&&typeof v.resource==="string");
    return {...v,tick:number,occurred_at:f.at};
  });
  return {at:f.at,values};
}

const digest=text=>require("node:crypto").createHash("sha256").update(text).digest("hex");
const catalogue="93179fbf4ca57d2f49277e5fa3d6fe3540ad0b612d09ccc414806e57a842636f";
let db,token=null;
function openState(file){
  check(file&&file.endsWith(".sqlite"));
  const {DatabaseSync}=require("node:sqlite");
  let fresh=false;
  try{fs.closeSync(fs.openSync(file,"wx",0o600));fresh=true;}
  catch(e){if(e.code!=="EEXIST")throw e;}
  const st=fs.lstatSync(file);
  check(st.isFile()&&st.nlink===1&&st.size<16000000&&(fresh||st.size>0));
  db=new DatabaseSync(file);
  db.exec("PRAGMA trusted_schema=OFF; PRAGMA synchronous=FULL; PRAGMA secure_delete=ON");
  if(fresh){
    db.exec("CREATE TABLE gamma62(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL, hash TEXT NOT NULL) STRICT");
    return {tick:0,records:[]};
  }
  check(db.prepare("PRAGMA quick_check").get().quick_check==="ok");
  const row=db.prepare("SELECT body,hash FROM gamma62 WHERE id=1").get();
  check(row&&digest(row.body)===row.hash);
  const state=JSON.parse(row.body);
  check(state.schema==="gamma.lab.resume.1"&&state.catalogue===catalogue&&
    Number.isSafeInteger(state.tick)&&state.tick>0&&Array.isArray(state.records)&&
    state.records.length>0&&state.records.length<=Math.min(state.tick,60));
  token=row.hash;
  return state;
}
function save(tick,records){
  const body=JSON.stringify({schema:"gamma.lab.resume.1",catalogue,tick,records});
  const next=digest(body);
  // One SQLite transaction per record. A stale writer cannot replace a newer checkpoint.
  const result=token===null?
    db.prepare("INSERT INTO gamma62 VALUES(1,?,?)").run(body,next):
    db.prepare("UPDATE gamma62 SET body=?,hash=? WHERE id=1 AND hash=?").run(body,next,token);
  check(result.changes===1);
  token=next;
}
async function main(){
  const args=process.argv.slice(2);
  if(args[0]==="--aide"){
    console.log("node suivre.cjs [--etat suivi.sqlite | --historique avant.ndjson] [flux.ndjson ou -]");return;
  }
  const doc=fs.readFileSync(path.join(process.cwd(),"GAMMA-Supervision-P061.html"),"utf8");
  const {rules}=JSON.parse(doc.split('id="data">')[1].split('</script>')[0]);
  check(digest(JSON.stringify(rules))===catalogue);
  const history=[];
  let offset=0,records=[],last=-Infinity,file;
  const persistent=args[0]==="--etat";
  if(persistent){
    phase="reprise SQLite";
    check(args.length<=3&&args.length>=2);
    args.shift();
    file=path.resolve(args.shift());
    check(file!==path.resolve(args[0]??"-"));
    const state=fs.existsSync(file)?openState(file):{tick:0,records:[]};
    offset=state.tick;records=state.records;
    for(const text of records){
      number++;
      const f=frame(text);
      check(Date.parse(f.at)-last>=5000);
      last=Date.parse(f.at);history.push(f);
    }
  }else if(args[0]==="--historique"){
    args.shift();const previous=args.shift();
    check(previous&&previous!=="-");phase="historique";
    for await(const text of lines(previous)){
      check(++number<=60);history.push(frame(text));
    }
    check(number>0);
  }
  check(args.length<=1);
  const step=GammaWatch.monitor(rules,history);
  const citation=id=>!persistent?id:"t"+(offset+Number(id.slice(1))-(id[0]==="h"?history.length:0));
  phase="flux";number=0;
  for await(const text of lines(args[0]??"-")){
    number++;const sample=frame(text);
    const tick=number+offset,time=Date.parse(sample.at);
    if(persistent)check(time-last>=5000&&Number.isSafeInteger(tick));
    const rows=step(sample).map(r=>({resource:r.rule.resource,metric:r.rule.metric,unit:r.rule.unit,values:r.values,
      threshold:r.rule.threshold,direction:r.rule.low?"<=":">=",state:r.state,guide:r.guide,
      baseline:r.state==="CONFLICT"?null:r.before??null,reference_at:r.state==="CONFLICT"?null:r.referenceAt??null,
      citations:r.citations.map(citation)}));
    const output={environment:"LAB",source,at:sample.at,tick,rows,operational_decision:"DENY",
      action_authorized:false,production_authorized:false,worker_submissions:0,l4:"HOLD",root_cause:"UNKNOWN"};
    if(persistent){
      records.push(text);
      while(records.length>60||time-Date.parse(JSON.parse(records[0]).at)>=300000)records.shift();
      phase="écriture SQLite";if(!db)check(openState(file).tick===0);save(tick,records);phase="flux";last=time;
    }
    if(!process.stdout.write(JSON.stringify(output)+"\n"))await once(process.stdout,"drain");
  }
  check(number>0);
}
main().catch(()=>{console.error("Lecture interrompue · "+phase+" · ligne "+number+" · vérifiez les données, la source, les dates et le fichier d’état.");process.exitCode=1;})
.finally(()=>db?.close());
