"use strict";
const fs=require("node:fs"),path=require("node:path"),os=require("node:os"),a=require("node:assert/strict");
const {spawnSync,spawn}=require("node:child_process"),{once}=require("node:events");
const {DatabaseSync}=require("node:sqlite");
const dir=path.resolve(process.argv[2]||__dirname);
const src=fs.existsSync(path.join(__dirname,"gamma_watch_stream.cjs"))?path.join(__dirname,"gamma_watch_stream.cjs"):path.join(dir,"suivre.cjs");
const temp=fs.mkdtempSync(path.join(os.tmpdir(),"gamma62-"));
const doc=fs.readFileSync(path.join(dir,"GAMMA-Supervision-P061.html"),"utf8");
const {campaigns,revision}=JSON.parse(doc.split('id="data">')[1].split('</script>')[0]);
const line=f=>JSON.stringify({environment:"LAB",source:"LAB-01",at:f.at,
  values:f.values.map(({resource,metric,value,unit})=>({resource,metric,value,unit,production_authorized:false}))})+"\n";
const name=s=>path.join(temp,s+".sqlite");
let rejected=0;
function run(input,store,fail=false){
  const res=spawnSync(process.execPath,[src,...(store?["--etat",name(store)]:[])],{cwd:dir,input,encoding:"utf8",timeout:30000,maxBuffer:5000000});
  a.equal(res.status,fail?1:0,res.stderr);
  if(fail){a.equal(res.stdout,"");rejected++;return;}
  return res.stdout.trim().split("\n").map(x=>JSON.parse(x));
}
function inspect(key){
  const db=new DatabaseSync(name(key),{readOnly:true});
  try{return JSON.parse(db.prepare("SELECT body FROM gamma62").get().body);}finally{db.close();}
}
async function test(){
 let checked=0,series=0,guides=0;
 for(const [j,c] of campaigns.entries()){
   const key="lab"+j, stream=c.history.concat(c.frames).map(line);
   const continuous=run(stream.join(""));
   const parts=[];
   for(const [start,end] of [[0,60],[60,61],[61,117],[117,180]]){
     parts.push(...run(stream.slice(start,end).join(""),key));
     a.equal(inspect(key).records.length,60);
   }
   a.deepEqual(parts,continuous);
   for(const f of parts.slice(60)){
     a.equal(f.action_authorized,false);a.equal(f.worker_submissions,0);
     checked++;series+=f.rows.length;guides+=f.rows.filter(r=>r.state==="GUIDE").length;
   }
 }
 a.deepEqual([checked,series,guides],[360,1523,663]);
 const c=campaigns[0],before=c.history.map(line).join(""),current=line(c.frames[0]);
 // Kill the writer after its last acknowledged line, without normal process cleanup.
 const worker=spawn(process.execPath,[src,"--etat",name("killed")],{cwd:dir,stdio:["pipe","pipe","inherit"]});
 const stopped=once(worker,"exit");
 const timer=setTimeout(()=>worker.kill("SIGKILL"),20000);
 let count=0;
 worker.stdout.on("data",b=>{count+=b.toString().split("\n").length-1;if(count===60)worker.kill("SIGKILL");});
 worker.stdin.write(before);
 await stopped;clearTimeout(timer);a.equal(count,60);
 const row=run(current,"killed")[0].rows[0];
 a.equal(row.state,"GUIDE");a.deepEqual(row.citations,["t57","t61"]);
 a.equal(run(current)[0].rows[0].state,"MISSING_BEFORE");
 a.equal(row.baseline,0);a.equal(row.reference_at,"2027-01-02T08:59:40Z");
 a.deepEqual(row.values,[80]);a.equal(row.threshold,10);
 a.equal(row.metric,"http_403_rate");a.equal(row.resource,"NODE-CI-ENT-OBJENDPOINT-LYO");
 const initial=inspect("killed");
 const next=line(c.frames[1]);
 for(const bad of [current,next.replace("LAB-01","LAB-02"),next.replace('"LAB"','"PROD"'),
   next.replace("false","true"),next.replace("09:00:05","09:00:01"),"{",next.replace("09:00:05","08:59:55")]){
   run(bad,"killed",true);a.deepEqual(inspect("killed"),initial);
 }
 const expired=run(current.replace("09:00:00","09:05:01"),"killed")[0].rows[0];
 a.equal(expired.state,"MISSING_BEFORE");a.equal(expired.guide,null);
 const db=new DatabaseSync(name("killed"));
 db.exec("UPDATE gamma62 SET body=body||' '");db.close();
 run(next,"killed",true);
 fs.writeFileSync(name("broken"),"invalid file");run(next,"broken",true);
 const alert=JSON.parse(current);
 const point=(at,values)=>JSON.stringify({...alert,at:"2027-01-02T"+at+"Z",values:values.map(value=>({...alert.values[0],value}))})+"\n";
 for(const [key,at,expected] of [["edge","09:05:00","GUIDE"],["old","09:05:01","MISSING_BEFORE"]]){
   run(point("09:00:00",[0]),key);
   a.equal(run(point(at,[80]),key)[0].rows[0].state,expected);
   a.equal(inspect(key).records.length,1);
 }
 run(point("09:00:00",[0])+point("09:00:05",[1,2]),"conflict");
 a.equal(run(point("09:00:10",[80]),"conflict")[0].rows[0].state,"MISSING_BEFORE");
 const result={revision,checked,series,guides,rejected,restart_boundaries:9,forced_stop:true,citations:row.citations};
 console.log("REPRISE_OK",JSON.stringify(result));
 if(process.argv[2]){
   a.match(revision,/^[0-9a-f]{40}$/);
   const html=fs.readFileSync(path.join(__dirname,"gamma_watch_restart.html"),"utf8");
   a.ok(html.includes(row.guide)&&html.includes("321 secondes")&&html.includes("REVISION_PLACEHOLDER"));
   fs.writeFileSync(path.join(dir,"GAMMA-Reprise-P062.html"),html.replace("REVISION_PLACEHOLDER",revision));
   fs.writeFileSync(path.join(dir,"restart.json"),JSON.stringify(result,null,2));
 }
}
test().catch(e=>{console.error(e);process.exitCode=1;}).finally(()=>fs.rmSync(temp,{recursive:true,force:true}));
