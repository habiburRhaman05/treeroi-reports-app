// Chris's compute() copied verbatim from "TreeROI Growth Report Builder_Chris.html", driven by a JSON file instead of the page state.
const fs = require("fs");
const S = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const TIERS=[{price:2495,name:"Starter",upTo:1000000},{price:4995,name:"Growth",upTo:3000000},{price:7500,name:"Scale",upTo:Infinity}];
const num=v=>(v===null||v===""||v===undefined||isNaN(+v))?null:+v;
const plural=(n,one,many)=>`${n} ${n===1?one:(many||one+"s")}`;

function compute(){
  const M=S.model, pct=x=>(num(x)||0)/100;
  const share={"1":pct(M.s1),"2":pct(M.s2),"3":pct(M.s3),"out":pct(M.sOut)};
  const c2l=pct(M.c2l), org=pct(M.organic), aiS=pct(M.ai);
  const kws=S.keywords.filter(k=>num(k.searches)!=null);
  let mapClicks=0, orgClicks=0;
  kws.forEach(k=>{const s=num(k.searches); if(k.map!=="nc") mapClicks+=s*share[k.map]; if(k.page1==="yes") orgClicks+=s*org;});
  const mapLeads=mapClicks*c2l;
  const estLeads=(mapClicks+orgClicks)*c2l;
  const curLeads=num(S.biz.knownLeads)??estLeads;
  const E={};
  ["cons","bench"].forEach(k=>{const e=S.econ[k];E[k]={close:pct(e.close),ticket:num(e.ticket)||0,margin:pct(e.margin)};E[k].perLead=E[k].close*E[k].ticket;E[k].gpLead=E[k].perLead*E[k].margin});

  const opps=[], wins=[], asks=[], notChecked=[];
  const addL=(o,lo,hi)=>{if(hi<=0)return;o.lo=lo;o.hi=hi;o.unit="leads";
    o.jobsLo=lo*E.cons.close;o.jobsHi=hi*E.bench.close;opps.push(o)};
  const addJ=(o,jLo,jHi,leadEqLo,leadEqHi)=>{if(jHi<=0)return;o.lo=leadEqLo;o.hi=leadEqHi;o.unit="jobs";o.jobsLo=jLo;o.jobsHi=jHi;opps.push(o)};

  kws.forEach(k=>{
    const s=num(k.searches), q=`“${k.kw} ${S.biz.city}”`;
    if(k.map==="nc") notChecked.push(`Map position for ${q}`);
    else if(k.map==="1") wins.push(`Spot 1 on the Google map for ${q}`);
    else if(k.map==="out") addL({id:"map-"+k.kw,group:"Google",owner:"Marketing",when:"Weeks 7–12",title:`Get into the top 3 map spots for ${q}`,saw:`Not in the top 3 map results. About ${s} searches a month.`},s*(share["3"]-share.out)*c2l*0.6,s*(share["3"]-share.out)*c2l);  /* high end: a top-3 spot (not spot 1 on every search) */
    else addL({id:"map-"+k.kw,group:"Google",owner:"Marketing",when:"Weeks 7–12",title:`Move from spot ${k.map} to spot 1 for ${q}`,saw:`Map spot ${k.map} of 3. Spot 1 gets the most calls.`},s*(share["1"]-share[k.map])*c2l*0.5,s*(share["1"]-share[k.map])*c2l);
    if(k.page1==="nc") notChecked.push(`Page 1 of Google for ${q}`);
    else if(k.page1==="yes") wins.push(`On page 1 of Google for ${q}`);
  });
  const p1Miss=kws.filter(k=>k.page1==="no"&&k.type!=="emergency"&&k.type!=="crane");
  const p1Checked=kws.filter(k=>k.page1!=="nc");
  if(p1Miss.length){const s=p1Miss.reduce((a,k)=>a+num(k.searches),0);
    addL({id:"page1",group:"Google",owner:"Marketing",when:"Weeks 7–12",title:"Get on page 1 of Google below the map",saw:`Not on page 1 for ${p1Miss.length} of ${plural(p1Checked.length,"search","searches")} we checked (${p1Miss.map(k=>k.kw).join(", ")}). Many people skip the map and scroll.`},s*org*c2l*0.5,s*org*c2l)}
  const aiChecked=kws.filter(k=>k.ai!=="nc"), aiMiss=aiChecked.filter(k=>k.ai==="no");
  if(aiChecked.length&&aiMiss.length){const s=aiMiss.reduce((a,k)=>a+num(k.searches),0);
    addL({id:"ai",group:"Google",owner:"Marketing",when:"Weeks 7–12",title:"Get named in Google’s AI answers",saw:`Google’s AI answer does not name you on ${aiMiss.length} of ${plural(aiChecked.length,"search","searches")}.`},s*aiS*c2l*0.5,s*aiS*c2l)}
  else if(aiChecked.length) wins.push("Named in Google’s AI answers");
  const gp=[["hours","Business hours on Google","Hours are missing from your Google profile."],["address","Address or service area on Google","Address or service area is missing from your Google profile."],["services","Services and categories on Google","Services and categories are incomplete."],["photos90","Fresh photos on Google","No new photos in the last 90 days."]];
  const gpRates={hours:[.05,.08],address:[.04,.07],services:[.03,.06],photos90:[.02,.05]};
  gp.forEach(([k,label,saw])=>{const v=S.gbp[k];if(v==="nc"){notChecked.push(label);return}
    if(v==="yes"){wins.push(label);return}
    addL({id:"gbp-"+k,group:"Google",owner:"Marketing",when:k==="photos90"?"Weeks 3–6":"Weeks 1–2",title:`Fix your Google profile: ${label.toLowerCase()}`,saw},mapLeads*gpRates[k][0],mapLeads*gpRates[k][1])});
  const cp=num(S.cityPages), ns=num(S.nearbySearches);
  if(cp==null) notChecked.push("Pages for nearby towns");
  else if(cp<5&&ns) addL({id:"city",group:"Website",owner:"Marketing",when:"Weeks 3–6",title:"Add pages for the towns around you",saw:`${cp===0?"No":"Only "+cp} town ${cp===1?"page":"pages"} on your site. Nearby towns add about ${ns} tree searches a month.`},ns*0.03*c2l,ns*0.06*c2l);
  else if(cp>=5) wins.push(`${cp} pages for nearby towns`);

  const R=S.reviews, rc=num(R.count), rt=num(R.rating), rn=num(R.new12), rr=num(R.replied);
  const comps=S.competitors.filter(c=>c.name);
  const leader=comps.reduce((a,c)=>(num(c.reviews)||0)>(num(a?.reviews)||0)?c:a,null);
  if(rc!=null&&leader&&num(leader.reviews)){const lr=num(leader.reviews);
    if(rc<lr*0.5) addL({id:"rev-gap",group:"Reviews",owner:"Marketing",when:"Weeks 3–6",title:"Close the review gap with the top competitor",saw:`${plural(rc,"review")} against ${plural(lr,"review")} for ${leader.name}. People compare counts before they call.`},mapLeads*0.10,mapLeads*0.20);
    else wins.push(`${plural(rc,"review")}, within range of the top competitor`)}
  if(rn==null) notChecked.push("New reviews in the last 12 months");
  else{const perMo=rn/12; if(perMo<4) addL({id:"rev-vel",group:"Reviews",owner:"Marketing",when:"Weeks 3–6",title:"Get 4 or more new reviews a month",saw:rn===0?`No new reviews in the last 12 months.`:`${plural(rn,"new review")} in the last 12 months, about ${(Math.round(perMo*10)/10)} a month.`},mapLeads*0.05,mapLeads*0.10); else wins.push(`About ${Math.round(perMo)} new reviews a month`)}
  if(rr==null) notChecked.push("Replies to reviews");
  else if(rr<8) addL({id:"rev-reply",group:"Reviews",owner:"Marketing",when:"Weeks 1–2",title:"Reply to every review",saw:`${rr} of your 10 newest reviews have a reply.`},mapLeads*0.02,mapLeads*0.05);
  else wins.push(`You reply to ${rr} of your 10 newest reviews`);
  if(rt==null) notChecked.push("Google rating");
  else if(rt<4.6) addL({id:"rev-rating",group:"Reviews",owner:"Marketing",when:"Weeks 3–6",title:"Lift your star rating",saw:`${rt} stars. Most people filter for 4.5 and up.`},mapLeads*0.05,mapLeads*0.15);
  else if(rc!=null) wins.push(`${rt} stars from ${plural(rc,"review")}`);

  const W=S.web, lcp=num(W.lcp);
  if(lcp==null) notChecked.push("Phone page speed");
  else if(lcp>2.5){const lo=Math.min(.3,(lcp-2.5)*.07), hi=Math.min(.35,(lcp-2.5)*.12);
    addL({id:"web-speed",group:"Website",owner:"Marketing",when:"Weeks 1–2",title:"Make your site load fast on a phone",saw:`Main content takes ${lcp} seconds to show on a phone. Google’s target is 2.5 seconds.`},curLeads*lo,curLeads*hi)}
  else wins.push(`Site loads in ${lcp} seconds on a phone`);
  const web=[["tapCall","Tap-to-call button","Add a tap-to-call button on every page","No tap-to-call link, so calling from a phone takes extra steps.",.08,.15,"Weeks 1–2"],
    ["formAbove","Quote form near the top of the home page","Put the quote form near the top of the home page","The quote form is not visible without scrolling.",.05,.10,"Weeks 1–2"],
    ["trust","License, insurance or ISA certification shown","Show your license, insurance and ISA certification","No license, insurance or certification on the site.",.05,.10,"Weeks 1–2"],
    ["booking","Online booking for estimates","Let people book an estimate online","No way to book an estimate online.",.03,.06,"Weeks 3–6"],
    ["photos","Before-and-after job photos","Add before-and-after job photos","No job photos on the site.",.03,.06,"Weeks 3–6"]];
  web.forEach(([k,label,title,saw,lo,hi,when])=>{const v=W[k];if(v==="nc"){notChecked.push(label);return}if(v==="yes"){wins.push(label);return}
    addL({id:"web-"+k,group:"Website",owner:"Marketing",when,title,saw},curLeads*lo,curLeads*hi)});
  [["emergencyPage","emergency","Emergency tree removal page","Add an emergency tree removal page"],["cranePage","crane","Crane removal page","Add a crane removal page"]].forEach(([k,t,label,title])=>{
    const v=W[k];if(v==="nc"){notChecked.push(label);return}if(v==="yes"){wins.push(label);return}
    const s=S.keywords.filter(x=>x.type===t).reduce((a,x)=>a+(num(x.searches)||0),0);
    if(s) addL({id:"web-"+k,group:"Website",owner:"Marketing",when:"Weeks 3–6",title,saw:`No ${t==="crane"?"crane":"emergency"} page. These jobs pay more, and about ${s} people a month search for them.`},s*org*c2l*1.5*0.5,s*org*c2l*1.5)});

  const P=S.paid;
  if(P.lsa==="no"){const s=kws.filter(k=>k.type!=="crane").reduce((a,k)=>a+num(k.searches),0);
    addL({id:"lsa",group:"Paid",owner:"Marketing",when:"Weeks 3–6",optional:true,title:"Get the Google Guaranteed badge (Local Services Ads)",saw:"No Local Services Ads. These show above the map. You pay per lead, and that cost is not taken out here."},s*0.03*c2l*2,s*0.06*c2l*2)}
  else if(P.lsa==="yes") wins.push("Running Google Local Services Ads");
  else notChecked.push("Google Local Services Ads");
  if(P.gads==="nc") notChecked.push("Google Ads");
  if(P.fb==="nc") notChecked.push("Facebook ads");

  const O=S.ops;
  const opsQ={afterHours:"What happens to a call that comes in after 5 pm or while you are up a tree?",fastReply:"How long does a web form usually wait before someone calls back?",itemized:"Do your estimates list each line of work and price, and can customers sign online?",followup:"Who follows up on estimates that have not been accepted, and when?",cardPay:"Can customers pay by card from the invoice?",crm:"Where do calls, forms and estimates live today? Can you see which source each job came from?"};
  Object.keys(opsQ).forEach(k=>{if(O[k]==="ask")asks.push(opsQ[k])});
  if(O.afterHours==="no") addJ({id:"ops-calls",group:"Operations",owner:"TreeROI",when:"Weeks 1–2",title:"Answer every call, including after hours",saw:"Calls after hours or during jobs go to voicemail. Many of those callers try the next company."},curLeads*.10*E.cons.close,curLeads*.20*E.bench.close,curLeads*.10,curLeads*.20);
  else if(O.afterHours==="yes") wins.push("Every call gets answered");
  if(O.fastReply==="no") addJ({id:"ops-reply",group:"Operations",owner:"TreeROI",when:"Weeks 1–2",title:"Reply to web forms within 5 minutes",saw:"Forms wait more than an hour for a reply. The first company to call back usually gets the job."},curLeads*E.cons.close*.05,curLeads*E.bench.close*.10,curLeads*.05,curLeads*.10);
  else if(O.fastReply==="yes") wins.push("Fast replies to web forms");
  if(O.itemized==="no") addJ({id:"ops-est",group:"Operations",owner:"TreeROI",when:"Weeks 3–6",title:"Send itemized estimates people can sign online",saw:"Estimates are a single price with no line items and no online signing."},curLeads*.03,curLeads*.06,curLeads*.03/E.cons.close,curLeads*.06/E.bench.close);
  else if(O.itemized==="yes") wins.push("Itemized estimates");
  if(O.followup==="no") addJ({id:"ops-follow",group:"Operations",owner:"TreeROI",when:"Weeks 3–6",title:"Follow up on every unsold estimate",saw:"No set follow-up on estimates that have not been accepted."},curLeads*(1-E.cons.close)*.05,curLeads*(1-E.bench.close)*.10,curLeads*(1-E.cons.close)*.05/E.cons.close,curLeads*(1-E.bench.close)*.10/E.bench.close);
  else if(O.followup==="yes") wins.push("Follow-up on unsold estimates");
  if(O.cardPay==="yes") wins.push("Card payments from the invoice");
  if(O.crm==="yes") wins.push("Calls, forms and estimates tracked in one place");

  opps.forEach(o=>{o.revLo=o.jobsLo*E.cons.ticket;o.revHi=o.jobsHi*E.bench.ticket;o.gpLo=o.revLo*E.cons.margin;o.gpHi=o.revHi*E.bench.margin});
  opps.sort((a,b)=>(!!a.optional-!!b.optional)||(b.revHi-a.revHi));
  const core=opps.filter(o=>!o.optional);
  const T={leadsLo:core.reduce((a,o)=>a+o.lo,0),leadsHi:core.reduce((a,o)=>a+o.hi,0),
    jobsLo:core.reduce((a,o)=>a+o.jobsLo,0),jobsHi:core.reduce((a,o)=>a+o.jobsHi,0),
    revLo:core.reduce((a,o)=>a+o.revLo,0),revHi:core.reduce((a,o)=>a+o.revHi,0),
    gpLo:core.reduce((a,o)=>a+o.gpLo,0),gpHi:core.reduce((a,o)=>a+o.gpHi,0)};
  const rev=num(S.biz.annualRevenue);
  const tier=S.tier==="auto"?(rev==null?TIERS[0]:TIERS.find(t=>rev<=t.upTo)):TIERS.find(t=>t.price===+S.tier);
  const be={cons:tier.price/E.cons.gpLead,bench:tier.price/E.bench.gpLead};
  return {opps,core,wins,asks,notChecked,T,E,tier,be,mapLeads,curLeads,estLeads};
}
const R=compute();
console.log(JSON.stringify({opps:R.opps.map(o=>({id:o.id,title:o.title,saw:o.saw,when:o.when,optional:!!o.optional,lo:o.lo,hi:o.hi,jobsLo:o.jobsLo,jobsHi:o.jobsHi,revLo:o.revLo,revHi:o.revHi,gpLo:o.gpLo,gpHi:o.gpHi})),wins:R.wins,asks:R.asks,notChecked:R.notChecked,T:R.T,tier:R.tier,be:R.be,curLeads:R.curLeads,mapLeads:R.mapLeads}));
