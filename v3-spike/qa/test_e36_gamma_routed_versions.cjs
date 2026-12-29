/* Source-only regression for the real GAMMA review click handler. No browser
   or model claims: HTTP fixture server on an ephemeral loopback port;
   DOM adapter only. Existing E28/HD jobs remain untouched. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const http = require("node:http");
const vm = require("node:vm");
const {once} = require("node:events");
const html = fs.readFileSync(path.join(__dirname, "../vertical/operator.html"), "utf8");
const extract = (start,end) => {
  const a=html.indexOf(start), b=html.indexOf(end,a+start.length);
  assert(a>=0 && b>a, start); return html.slice(a,b);
};
const validators=extract("function invocationDetails(", '$("ai-runtime-review").addEventListener');
const reset=extract("function resetAI(", 'for(const id of ["assessment-runs"');
const handler=extract('$("ai-runtime-review").addEventListener', '$("ai-runtime-measures").addEventListener');
const overview=extract("function renderOverviewAIcards(", "function renderOverviewContextSummary(");
const clearOverview=extract("function clearOverviewAI(", "let memoryGeneration=");
class Element {
  constructor(tag="div"){this.tag=tag;this.dataset={};this.children=[];this.ownText="";this.hidden=false;this.disabled=false;}
  set textContent(v){this.ownText=String(v);this.children=[];}
  get textContent(){return this.ownText+this.children.map(n=>n.textContent).join(" ");}
  append(...nodes){for(const node of nodes)this.children.push(...(node.tag==="#fragment"?node.children:[node]));}
  replaceChildren(...nodes){this.ownText="";this.children=[];this.append(...nodes);}
  all(predicate){return [...(predicate(this)?[this]:[]),...this.children.flatMap(n=>n.all(predicate))];}
}
const document={createElement:tag=>new Element(tag),createDocumentFragment:()=>new Element("#fragment")};
const validString=html.match(/function validString\(v\)\{[^\n]+\}/)[0];
const assessmentHash=html.match(/const assessmentHash=[^\n]+/)[0];

const ids=["RUN-0123456789ABCDEF","RUN-1123456789ABCDEF"], hash="a".repeat(64), ref="REF-"+hash;
const qwen="qwen3.5:9b", dgx="nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4";
const receipt=(role,version,model,status="VALIDATED")=>({role,model,status,prompt_version:version,
  latency_ms:12,provider_identity_attested:false,cost:null,ttft_ms:null,
  request_count:1,retry_count:0,request_bytes:200,usage_source:"unavailable",
  prompt_tokens:null,completion_tokens:null,total_tokens:null});
function review(version,routed){
  const invocations=["ANALYST","CRITIC"].map(role=>routed?
    {...receipt(role,version,qwen),dgx_attempt:receipt(role,version,dgx,"UNAVAILABLE_OR_INVALID")}:
    receipt(role,version,dgx));
  const result=verdict=>({verdict,candidate_id:"HC-fixture",evidence_ids:["EV-fixture"],reference_ids:[ref]});
  return {classification:"SYNTHETIC_GAMMA_AI_RUNTIME_E27",production_authorized:false,
    operational_decision:"DENY",tenant_acl_qualified:false,review_id:"AI-"+"b".repeat(32),
    receipt_sha256:hash,run_ids:ids,assessment:{classification:"SYNTHETIC_RAG_ADVISORY_E24",
      production_authorized:false,operational_decision:"DENY",tenant_acl_qualified:false,
      root_cause:"UNKNOWN",confidence:null,causality_established:false,model_independence_attested:false,
      context_sha256:hash,rag_sha256:hash,state:"DISPUTED",invocations,
      reference_reviews:{ANALYST:{[ref]:"APPLICABLE_CHECK"},CRITIC:{[ref]:"APPLICABLE_CHECK"}},
      analyst:result("SELECT_CANDIDATE"),critic:result("CHALLENGE_CANDIDATE")}};
}
function telemetry(d){return {classification:"SYNTHETIC_GAMMA_AI_TELEMETRY_E26",
  production_authorized:false,operational_decision:"DENY",tenant_acl_qualified:false,
  run_ids:ids,reviews:[{review_id:d.review_id,receipt_sha256:d.receipt_sha256,
    context_sha256:d.assessment.context_sha256,state:d.assessment.state,run_ids:ids}]};}
async function run(){
  const cases=[
    ["legacy direct",review("E25_V5",false),true],
    ["legacy routed",review("E25_V5",true),true],
    ["E36 metadata routed",review("E36_V1",true),true],
    ["E36 technical routed",review("E36_V2",true),true],
    ["E36 technical direct",review("E36_V2",false),true],
    ["mixed role versions",review("E36_V1",true),false,d=>{d.assessment.invocations[1].prompt_version="E36_V2";d.assessment.invocations[1].dgx_attempt.prompt_version="E36_V2";}],
    ["mixed direct role versions",review("E25_V5",false),false,d=>{d.assessment.invocations[1].prompt_version="E36_V1";}],
    ["unknown version",review("E99_V1",false),false],
    ["mismatched primary",review("E36_V2",true),false,d=>d.assessment.invocations[0].dgx_attempt.prompt_version="E36_V1"],
    ["false attestation",review("E36_V2",true),false,d=>d.assessment.invocations[0].provider_identity_attested=true],
    ["primary veto cannot fallback",review("E36_V2",true),false,d=>d.assessment.invocations[0].dgx_attempt.status="REJECTED"],
    ["receipt mismatch",review("E36_V2",true),false,null,true],
    ["no invocations / unknown",review("E25_V5",false),true,d=>{
      Object.assign(d.assessment,{state:"UNKNOWN",invocations:[],analyst:null,critic:null,reference_reviews:{}});
    }],
    ["analyst abstains, no critic",review("E36_V2",true),true,d=>{
      Object.assign(d.assessment,{state:"UNKNOWN",invocations:[d.assessment.invocations[0]],critic:null,
        analyst:{verdict:"ABSTAIN",candidate_id:null,evidence_ids:[],reference_ids:[]},reference_reviews:{ANALYST:{}}});
    }],
    ["breaker skipped primary",review("E36_V2",true),true,d=>{
      d.assessment.invocations[0].dgx_attempt=null;
    }],
    ["late telemetry A-B-A",review("E36_V2",true),true,null,false,true],
    ["direct critic rejection",review("E36_V2",false),true,d=>{
      d.assessment.invocations[1].status="REJECTED";
      Object.assign(d.assessment,{state:"UNKNOWN",critic:null,reference_reviews:{ANALYST:d.assessment.reference_reviews.ANALYST}});
    }],
    ["shared fallback deadline / unknown",review("E36_V2",true),true,d=>{
      const c=d.assessment.invocations[0];
      Object.assign(c,{status:"UNAVAILABLE_OR_INVALID",reason:"CALLER_DEADLINE_OR_BUSY",
        request_bytes:null,request_count:null,latency_ms:null});
      Object.assign(d.assessment,{state:"UNKNOWN",invocations:[c],analyst:null,critic:null,reference_reviews:{}});
    }],
  ];
  let data, badReceipt, requests, deferTelemetry;
  const server=http.createServer(async(req,res)=>{
    let body="";for await(const chunk of req)body+=chunk;
    requests.push([req.method,req.url,JSON.parse(body)]);
    res.setHeader("Content-Type","application/json");
    if(req.url==="/api/v1/enterprise-correlation/ai-review")res.end(JSON.stringify(data));
    else if(req.url==="/api/v1/ai-telemetry"){
      const t=telemetry(data);if(deferTelemetry){deferTelemetry.seen();await deferTelemetry.release;}if(badReceipt)t.reviews[0].receipt_sha256="b".repeat(64);
      res.end(JSON.stringify(t));
    }else{res.statusCode=404;res.end("{}");}
  });
  server.listen(0,"127.0.0.1");await once(server,"listening");
  const failures=[];
  try{
    for(const [name,d,accepted,mutate,mismatch,late] of cases){
      data=d;if(mutate)mutate(d);badReceipt=mismatch;requests=[];
      const dom=new Map();let click;
      const $=id=>{
        if(!dom.has(id))dom.set(id,Object.assign(new Element(),{valueAsNumber:30,checkValidity:()=>true,addEventListener:(event,cb)=>{assert.equal(event,"click");click=cb;}}));
        return dom.get(id);
      };
      const c=vm.createContext({$,document,assessmentIds:()=>ids.slice(),
        assessmentRunId:v=>/^RUN-[A-F0-9]{16}$/.test(v),fetch:(url,opts)=>fetch("http://127.0.0.1:"+server.address().port+url,opts),
        aiEnabled:true,aiBusy:false,aiGeneration:0,aiRunIds:null,dynamicGeneration:0,selectedDynamicRun:ids[0]});
      vm.runInContext(validString+"\n"+assessmentHash+"\n"+reset+"\n"+validators+"\n"+overview+"\n"+clearOverview+"\n"+handler,c);
      if(late){
        let seen,release;
        const arrived=new Promise(resolve=>{seen=resolve;});
        const held=new Promise(resolve=>{release=resolve;});
        deferTelemetry={seen,release:held};
        const pending=click();
        try{
          await arrived;
          assert.equal($("overview-ai-cards").hidden,true);
          vm.runInContext('selectedDynamicRun="RUN-1123456789ABCDEF"; resetAI("UNKNOWN / DENY — selection changed"); selectedDynamicRun="RUN-0123456789ABCDEF"; resetAI("UNKNOWN / DENY — selection changed");',c);
        }finally{release();}
        await pending;
        deferTelemetry=null;
        assert.equal(requests.length,2);
        assert.equal($("ai-runtime-result").textContent,"");
        assert.equal($("ai-runtime-measures").disabled,true);
        assert.equal($("overview-ai-cards").hidden,true);
        assert.equal($("overview-ai-cards").children.length,0);
        assert.equal($("overview-ai-details").hidden,true);
        assert.match($("ai-runtime-state").textContent,/UNKNOWN \/ DENY/);
        console.log("PASS",name);
        continue;
      }
      await click();
      try{
        assert.equal(requests[0][0],"POST");
        assert.equal(requests[0][1],"/api/v1/enterprise-correlation/ai-review");
        assert.deepEqual(requests[0][2],{run_ids:ids,window_seconds:30});
        assert.equal($("ai-runtime-result").textContent.includes("Persisted receipt verified"),accepted);
        assert.equal($("ai-runtime-measures").disabled,!accepted);
        assert.match($("ai-runtime-state").textContent,/DENY/);
        if(accepted){
          assert.equal(requests.length,2);
          assert.deepEqual(requests[1],["POST","/api/v1/ai-telemetry",{run_ids:ids}]);
          const root=$("overview-ai-cards");
          assert.equal(root.hidden,false);
          assert.equal($("overview-ai-details").hidden,false);
          assert.match(root.textContent,/Policy DENY/);
          const cards=root.all(n=>n.className==="gamma-model-card");
          assert.deepEqual(cards.map(n=>n.dataset.role),["ANALYST","CRITIC"]);
          assert(!root.textContent.includes("null ms"),"missing latency displayed as null ms");
          for(const card of cards){
            const call=d.assessment.invocations.find(c=>c.role===card.dataset.role);
            if(!call){assert.match(card.textContent,/Aucune invocation enregistrée/);continue;}
            if(call.latency_ms===null)assert.match(card.textContent,/Latence indisponible/);
            if(Object.hasOwn(call,"dgx_attempt")){
              if(call.dgx_attempt===null)assert.match(card.textContent,/Aucune tentative DGX enregistrée/);
              else{
                assert.match(card.textContent,/Tentative DGX enregistrée/);
                assert(card.textContent.includes(call.dgx_attempt.model));
                assert(card.textContent.includes(call.dgx_attempt.status));
              }
              assert.match(card.textContent,/Modèle alternatif/);
            }else assert(!card.textContent.includes("Modèle alternatif"));
          }
          if(d.assessment.invocations.length===2&&d.assessment.invocations.every(c=>c.model===qwen))
            assert.match(root.textContent,/Même modèle déclaré pour les deux rôles/);
          const lines=$("ai-runtime-result").textContent;
          if(d.assessment.critic)assert.match(lines,/CHALLENGE_CANDIDATE/);
          if(d.assessment.analyst?.verdict==="ABSTAIN")assert.match(lines,/Model abstained/);
          if(d.assessment.invocations.length){
            assert.match(lines,/Provider identity not attested/);
            assert(lines.includes(d.assessment.invocations[0].prompt_version));
          }else assert.match(lines,/No model invocation recorded/);
          if(d.assessment.invocations.some(c=>c.reason==="CALLER_DEADLINE_OR_BUSY"))
            assert.match(lines,/CALLER_DEADLINE_OR_BUSY/);
        }else{
          assert.equal(requests.length,mismatch?2:1);
          assert.equal($("ai-runtime-result").textContent,"");
          assert.equal($("overview-ai-cards").hidden,true);
          assert.equal($("overview-ai-cards").children.length,0);
          assert.equal($("overview-ai-details").hidden,true);
        }
        vm.runInContext('resetAI("UNKNOWN / DENY — selection changed")',c);
        assert.equal($("overview-ai-cards").hidden,true);
        assert.equal($("overview-ai-cards").children.length,0);
        assert.equal($("overview-ai-result").textContent,"");
        console.log("PASS",name);
      }catch(e){failures.push(name+": "+e.message);console.error("FAIL",name,e.message);}
    }
  }finally{await new Promise(resolve=>server.close(resolve));}
  assert.deepEqual(failures,[]);console.log("E36_GAMMA_ROUTED_VERSIONS_SOURCE_HTTP_PASS",cases.length);
}
run().catch(e=>{console.error(e);process.exitCode=1;});
