/* Machina CAD De-ID benchmark explorer: aggregate data only. */
"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const source = window.MACHINA_BENCHMARKS;
  const P = window.Plotly;
  const colors = {blue:"#146c94", teal:"#008a78", amber:"#d97706", ink:"#182c40", muted:"#576b7d", grid:"#e7edf3"};
  const percent = (n, digits = 2) => Number(n).toFixed(digits) + "%";
  const number = (n, digits = 0) => Number(n).toLocaleString("en-US", {minimumFractionDigits:digits,maximumFractionDigits:digits});
  const showError = err => {
    $("error").hidden = false;
    $("error").textContent = "Unable to load benchmark dashboard: " + err.message;
    console.error(err);
  };
  if (!source || !P) { showError(new Error("Benchmark data or local Plotly library is missing.")); return; }
  const T = source.figure_tables;
  const S = source.summary_metrics;
  const data = prefix => {
    const name = Object.keys(T).find(k => k.startsWith(prefix + "_"));
    if (!name) throw new Error("Missing figure table: " + prefix);
    return T[name];
  };
  const m = (scope, metric) => {
    const row = S.find(r => r.scope === scope && r.metric === metric);
    if (!row || !Number.isFinite(row.value)) throw new Error("Missing metric: " + scope + " / " + metric);
    return row.value;
  };
  const h = key => m("Frozen synthetic holdout", key);
  const gp = key => m("General scalability", key);
  const st = key => m("STEP scalability", key);
  const pv = key => m("Privacy", key);
  const geom = key => m("Geometry", key);
  const card = (label, value, foot, tone) => {
    const node = el("div","kpi");
    node.append(el("div","kpi-label", label),el("div","kpi-value " + (tone||""),value),el("div","kpi-foot",foot));
    return node;
  };
  function cards(id, items) { $(id).replaceChildren(...items.map(item => card(...item))); }
  function table(id, headers, rows, highlighted = -1) {
    const tbl = $(id);
    const caption = tbl.querySelector("caption");
    tbl.replaceChildren();
    if (caption) tbl.append(caption);
    const head = el("thead"); const tr = el("tr");
    headers.forEach(hd => {const th=el("th","",hd);th.scope="col";tr.append(th);}); head.append(tr);
    const body = el("tbody");
    rows.forEach((r,i) => {
      const line=el("tr",i===highlighted?"highlight":"");
      r.forEach((v,j) => {const cell=el(j===0?"th":"td","",String(v));if(j===0){cell.scope="row";cell.style.background="inherit";}line.append(cell);});
      body.append(line);
    });
    tbl.append(head,body);
  }
  const plotJobs = [];
  function plot(id, traces, extras = {}) {
    const target = $(id);
    const base = {
      autosize:true, paper_bgcolor:"#ffffff", plot_bgcolor:"#ffffff",
      margin:{l:58,r:18,t:27,b:48},
      font:{family:"Inter, -apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif",size:11,color:colors.ink},
      hoverlabel:{bgcolor:"#ffffff",bordercolor:"#cbd7e2",font:{size:12,color:colors.ink}},
      showlegend:false,
      xaxis:{showgrid:false,automargin:true,zeroline:false,tickfont:{color:colors.muted}},
      yaxis:{gridcolor:colors.grid,automargin:true,zeroline:false,rangemode:"tozero",tickfont:{color:colors.muted}},
      ...extras,
    };
    const config={responsive:true,displaylogo:false,displayModeBar:"hover",scrollZoom:false,
      modeBarButtonsToRemove:["lasso2d","select2d"],toImageButtonOptions:{format:"png",filename:"machina-"+id,scale:2}};
    const job=P.react(target,traces,base,config);
    plotJobs.push(job);
    return job;
  }
  const pAxis = {range:[0,108],ticksuffix:"%",gridcolor:colors.grid,automargin:true,zeroline:false};
  const legend = {orientation:"h",x:0,y:1.13,font:{size:11}};
  function traceBar(name, x, y, color, custom, unit = "%") {
    return {type:"bar",name,x,y,marker:{color,line:{width:0}},customdata:custom,
      hovertemplate:"%{x}<br>"+name+": %{y:.2f}"+unit+"<br>%{customdata}<extra></extra>"};
  }
  function checkPlot(id, rows) {
    const shortLabels={
      "Observed identifiers removed":"Identifiers removed",
      "Engineering text preserved":"Engineering text",
      "Planted metadata checks passed":"Metadata checks",
      "Text pseudonym consistency":"Pseudonym consistency",
      "Original files unchanged":"Original files unchanged",
      "Models passing benchmark":"Models passed",
      "Geometry metric matches":"Geometry metrics",
      "Topology count / validity checks":"Topology / validity",
      "Original models unchanged":"Original models unchanged",
      "Negative controls rejected":"Negative controls"
    };
    const displayed=rows.map(r=>shortLabels[r.metric]||r.metric);
    return plot(id,[{type:"bar",orientation:"h",name:"Checks passed",x:rows.map(r=>r.rate_percent),y:displayed,
      marker:{color:colors.teal},text:rows.map(r=>percent(r.rate_percent,0)+" · "+r.successful_checks+"/"+r.total_checks),
      textposition:"inside",insidetextanchor:"end",textfont:{color:"white",size:12},
      customdata:rows.map(r=>[r.metric,r.successful_checks,r.total_checks]),
      hovertemplate:"%{customdata[0]}<br>%{x:.2f}%<br>%{customdata[1]} / %{customdata[2]}<extra></extra>"}],
      {margin:{l:165,r:20,t:12,b:38},xaxis:{range:[0,105],ticksuffix:"%",gridcolor:colors.grid,zeroline:false},
       yaxis:{autorange:"reversed",automargin:true,tickfont:{size:11}},bargap:.38});
  }
  function line(id, rows, xkey, ykey, ytitle, name, opts = {}) {
    const x=rows.map(r=>r[xkey]), y=rows.map(r=>r[ykey]);
    const trace={type:"scatter",mode:"lines+markers",name,x,y,marker:{size:8,color:colors.blue},
      line:{color:colors.blue,width:3},customdata:rows.map(r=>[r.repetitions,r.minimum_seconds,r.maximum_seconds]),
      hovertemplate:"%{x} files<br>"+name+": %{y:.3f} "+opts.unit+"<br>%{customdata[0]} repetitions"+
        (opts.error?"<br>Min: %{customdata[1]:.3f} s<br>Max: %{customdata[2]:.3f} s":"")+"<extra></extra>"};
    if (opts.error) trace.error_y={type:"data",symmetric:false,array:rows.map(r=>r.maximum_seconds-r[ykey]),arrayminus:rows.map(r=>r[ykey]-r.minimum_seconds),color:"#8ab6c9",thickness:1.5,width:4};
    return plot(id,[trace],{margin:{l:65,r:15,t:20,b:55},xaxis:{title:"Files per batch",automargin:true,showgrid:false,zeroline:false},
      yaxis:{title:ytitle,gridcolor:colors.grid,automargin:true,zeroline:false,rangemode:"tozero"}});
  }
  function renderDev() {
    const rows=data("01");
    const metric=$("dev-metric").value;
    const names={f1_percent:"F1 score",precision_percent:"Precision",recall_percent:"Recall",exact_case_accuracy_percent:"Exact case accuracy"};
    const versions=[...new Set(rows.map(r=>r.detector_version))].sort((a,b)=>Number(a)-Number(b));
    const traces=[...new Set(rows.map(r=>r.dataset))].map((ds,i)=>{
      const rs=rows.filter(r=>r.dataset===ds);
      return {type:"scatter",mode:"lines+markers",name:ds+" ("+rs[0].cases+" cases)",x:versions.map(v=>"v"+v),y:versions.map(v=>rs.find(r=>r.detector_version===v)?.[metric]??null),
        connectgaps:false,line:{width:3,color:i===0?colors.blue:colors.teal},marker:{size:9},
        customdata:versions.map(v=>{const r=rs.find(q=>q.detector_version===v);return r?[r.true_positives,r.false_positives,r.false_negatives]:[null,null,null];}),
        hovertemplate:"%{x}<br>"+names[metric]+": %{y:.2f}%<br>TP %{customdata[0]} · FP %{customdata[1]} · FN %{customdata[2]}<extra>%{fullData.name}</extra>"};
    });
    const values=rows.map(r=>r[metric]);
    let lower=Math.max(0,Math.floor(Math.min(...values)/5)*5-5);
    return plot("detector-development",traces,{showlegend:true,legend,margin:{l:60,r:20,t:50,b:48},
      xaxis:{type:"category",categoryorder:"array",categoryarray:versions.map(v=>"v"+v),title:"Detector version",automargin:true,showgrid:false},
      yaxis:{...pAxis,range:[lower,103],title:names[metric]+" (%)"}});
  }
  function renderAll() {
    const overview=data("02");
    const cats=data("03");
    const errors=data("04");
    const privacy=data("05");
    const geometry=data("06");
    const general=data("07");
    const formats=data("08");
    const memory=data("09");
    const step=data("10");
    const stepThroughput=data("11");
    const stepMem=data("12");
    const phone=cats.find(r=>r.category_code==="PHONE");
    const largestGeneral=general[general.length-1],largestStep=step[step.length-1];
    const holdoutCount=h("total_cases"), expected=h("expected_identifiers");
    $("version").textContent="Detector v"+source.holdout_detector.version;
    $("hero-f1").textContent=percent(h("f1_percent"));
    $("hero-cases").textContent=number(holdoutCount);
    $("hero-identifiers").textContent=number(expected);
    $("holdout-scope").textContent=number(holdoutCount)+" synthetic cases · "+number(expected)+" expected identifiers";
    cards("overview-kpis",[
      ["Holdout precision",percent(h("precision_percent")),"Frozen synthetic evaluation",""],
      ["Identifiers removed",number(privacy[0].successful_checks)+"/"+number(privacy[0].total_checks),"Observable planted occurrences","teal"],
      ["Geometry matches",number(geometry[1].successful_checks)+"/"+number(geometry[1].total_checks),"Synthetic STEP models","teal"],
      ["Successful operations",number(gp("successful_files")+st("successful_files")),"Repeated general + STEP workloads",""]
    ]);
    const tp=h("true_positives"), fp=h("false_positives"), fn=h("false_negatives");
    const errItems=[["True positives",tp,"good"],["False positives",fp,"bad"],["False negatives",fn,"bad"]];
    $("error-kpis").replaceChildren(...errItems.map(([label,value,cls])=>{const b=el("div","error-block "+cls);b.append(el("span","",number(value)),el("small","",label));return b;}));
    const distribution=el("div","distribution-track");
    const correct=el("span"),missed=el("span");
    correct.style.width=(tp/(tp+fn)*100)+"%";missed.style.width=(fn/(tp+fn)*100)+"%";
    distribution.append(correct,missed);
    const disLabel=el("div","distribution-label");disLabel.append(el("span","","Expected identifiers found"),el("span","",tp+"/"+(tp+fn)));
    $("error-distribution").replaceChildren(disLabel,distribution);
    if(phone){
      $("phone-headline").textContent="Phone recall: "+percent(phone.recall_percent);
      $("phone-note").textContent=number(phone.false_negatives)+" missed / wrong-span phone matches and "+number(phone.false_positives)+" false positives in the frozen holdout.";
    }
    cards("detection-kpis",[
      ["Precision",percent(h("precision_percent")),"TP / (TP + FP)",""],
      ["Recall",percent(h("recall_percent")),"TP / (TP + FN)",""],
      ["Exact case accuracy",percent(h("exact_case_accuracy"),1),number(h("exact_cases"))+" of "+number(holdoutCount)+" cases",""],
      ["Engineering negatives",number(m("Holdout engineering negatives","preserved_cases"))+"/"+number(m("Holdout engineering negatives","negative_cases")),"No false alarms in negative cases","teal"]
    ]);
    cards("privacy-kpis",[
      ["Identifiers",number(privacy[0].successful_checks)+"/"+number(privacy[0].total_checks),"Observable planted identifiers","teal"],
      ["Engineering text",number(privacy[1].successful_checks)+"/"+number(privacy[1].total_checks),"Preserved occurrences","teal"],
      ["Metadata checks",number(privacy[2].successful_checks)+"/"+number(privacy[2].total_checks),"Selected planted checks","teal"],
      ["Pseudonym consistency",number(privacy[3].successful_checks)+"/"+number(privacy[3].total_checks),"Eligible text identifiers","teal"]
    ]);
    cards("geometry-kpis",[
      ["Geometry metrics",number(geometry[1].successful_checks)+"/"+number(geometry[1].total_checks),"Models matching metrics","teal"],
      ["Topology checks",number(geometry[2].successful_checks)+"/"+number(geometry[2].total_checks),"Counts and validity match","teal"],
      ["Negative controls",number(geometry[4].successful_checks)+"/"+number(geometry[4].total_checks),"Altered models rejected","teal"],
      ["Max volume error",number(geom("maximum_volume_error_mm3"),2)+" mm³","Successful metric comparisons",""]
    ]);
    cards("performance-kpis",[
      ["Successful files",number(gp("successful_files"))+"/"+number(gp("total_input_files")),"Repeated top-level operations","teal"],
      ["Passed experiments",number(gp("passed_experiments"))+"/"+number(gp("total_experiments")),"Controlled repeated experiments","teal"],
      ["Largest mixed batch",number(largestGeneral.file_count)+" files",number(largestGeneral.median_seconds,2)+" s median processing",""],
      ["Peak sampled RSS",number(Math.max(...memory.map(r=>r.maximum_sampled_rss_mib)),2)+" MiB","Mixed workload sizes",""]
    ]);
    cards("step-kpis",[
      ["Successful STEP files",number(st("successful_files"))+"/"+number(st("total_input_files")),"Repeated operations","teal"],
      ["Geometry matches",number(st("matched_geometry_files"))+"/"+number(st("total_input_files")),"Production metric comparison","teal"],
      ["Largest STEP batch",number(largestStep.batch_size)+" files",number(largestStep.median_seconds,2)+" s median",""],
      ["Throughput at largest batch",number(largestStep.median_files_per_second,2)+" /s","Successful STEP files per second",""]
    ]);
    plot("holdout-overall",[{type:"bar",x:overview.map(r=>r.metric),y:overview.map(r=>r.rate_percent),
      marker:{color:[colors.blue,colors.teal,"#447d97"]},text:overview.map(r=>percent(r.rate_percent)),textposition:"outside",
      customdata:overview.map(r=>[r.numerator,r.denominator]),
      hovertemplate:"%{x}: %{y:.4f}%<br>Formula numerator %{customdata[0]}<br>Formula denominator %{customdata[1]}<extra></extra>"}],
      {margin:{l:50,r:12,t:23,b:38},yaxis:pAxis,bargap:.45});
    renderDev();
    $("dev-metric").addEventListener("change",()=>renderDev().catch(showError));
    const categoryCustom=cats.map(r=>"TP "+r.true_positives+" · FP "+r.false_positives+" · FN "+r.false_negatives);
    plot("holdout-category",[
      traceBar("Precision",cats.map(r=>r.category),cats.map(r=>r.precision_percent),colors.blue,categoryCustom),
      traceBar("Recall",cats.map(r=>r.category),cats.map(r=>r.recall_percent),colors.amber,categoryCustom),
      traceBar("F1",cats.map(r=>r.category),cats.map(r=>r.f1_percent),colors.teal,categoryCustom)
    ],{showlegend:true,legend,barmode:"group",bargap:.2,margin:{l:50,r:12,t:50,b:50},yaxis:pAxis});
    table("category-table",["Category","Expected","TP","FP","FN","Precision","Recall","F1"],
      cats.map(r=>[r.category,r.expected_identifiers,r.true_positives,r.false_positives,r.false_negatives,percent(r.precision_percent),percent(r.recall_percent),percent(r.f1_percent)]),
      cats.findIndex(r=>r.category_code==="PHONE"));
    const errX=errors.map(r=>r.evaluation.replace("Development ","").replace(" / "," · "));
    const errCustom=errors.map(r=>r.cases+" cases · "+r.expected_identifiers+" expected identifiers");
    const countTrace=(name,key,color)=>({type:"bar",name,x:errX,y:errors.map(r=>r[key]),marker:{color},customdata:errCustom,
      hovertemplate:"%{x}<br>"+name+": %{y}<br>%{customdata}<extra></extra>"});
    plot("detection-errors",[countTrace("False positives","false_positives",colors.blue),countTrace("False negatives","false_negatives",colors.amber)],
      {showlegend:true,legend,barmode:"group",margin:{l:50,r:10,t:45,b:75},xaxis:{tickangle:-25,automargin:true},yaxis:{gridcolor:colors.grid,dtick:1,rangemode:"tozero",title:"Count"}});
    checkPlot("privacy-checks",privacy);
    checkPlot("geometry-checks",geometry);
    ["privacy","geometry"].forEach((name,i)=>table(name+"-table",["Check","Passed","Evaluated","Rate"],(i?geometry:privacy).map(r=>[r.metric,r.successful_checks,r.total_checks,percent(r.rate_percent)])));
    line("general-time",general,"file_count","median_seconds","Time (s)","Median elapsed time",{unit:"s",error:true});
    const formatRows=[...formats].sort((a,b)=>b.median_files_per_second-a.median_files_per_second);
    plot("format-throughput",[{type:"bar",orientation:"h",x:formatRows.map(r=>r.median_files_per_second),y:formatRows.map(r=>r.workload.toUpperCase()),
      marker:{color:colors.blue},customdata:formatRows.map(r=>[r.file_count,r.repetitions]),hovertemplate:"%{y}<br>%{x:.2f} files/s<br>%{customdata[0]} files per batch<br>%{customdata[1]} repetitions<extra></extra>"}],
      {margin:{l:50,r:14,t:15,b:50},yaxis:{autorange:"reversed",automargin:true},xaxis:{title:"Files / second",gridcolor:colors.grid,automargin:true},bargap:.4});
    line("general-memory",memory,"file_count","maximum_sampled_rss_mib","RSS (MiB)","Maximum sampled RSS",{unit:"MiB"});
    line("step-time",step,"batch_size","median_seconds","Time (s)","Median elapsed time",{unit:"s",error:true});
    line("step-throughput",stepThroughput,"batch_size","median_files_per_second","Files / second","Median successful throughput",{unit:"files/s"});
    const stepMemTraces=[["Median sampled peak RSS","median_peak_sampled_rss_mib",colors.blue],["Maximum sampled peak RSS","maximum_peak_sampled_rss_mib",colors.teal]].map(([name,key,color])=>({type:"scatter",mode:"lines+markers",name,x:stepMem.map(r=>r.batch_size),y:stepMem.map(r=>r[key]),line:{width:3,color},marker:{size:7},hovertemplate:"%{x} files<br>"+name+": %{y:.2f} MiB<extra></extra>"}));
    plot("step-memory",stepMemTraces,{showlegend:true,legend:{orientation:"h",x:0,y:1.18,font:{size:10}},margin:{l:64,r:12,t:50,b:50},
      xaxis:{title:"Files per batch",automargin:true,zeroline:false},yaxis:{title:"RSS (MiB)",gridcolor:colors.grid,rangemode:"tozero",automargin:true}});

    const ul=el("ul");Object.values(source.limitations).forEach(v=>ul.append(el("li","",v)));$("limitations").replaceChildren(ul);
    const pairs=[["Detector SHA-256",source.holdout_detector.sha256],["Holdout dataset SHA-256",source.holdout_detector.dataset_sha256],["Export input SHA-256",source.provenance.input_sha256],
      ["Historical source reports",String(source.provenance.reference_report_count)],...Object.entries(source.provenance.reference_report_sha256).map(([k,v])=>[k.replaceAll("_"," "),v])];
    $("provenance").replaceChildren(...pairs.flatMap(([k,v])=>[el("dt","",k),el("dd","",v)]));
    const figNames=["Detector development","Holdout overall","Holdout by category","Detection errors","Privacy checks","Geometry preservation","General batch time","Format throughput","General memory","STEP batch time","STEP throughput","STEP memory"];
    $("figure-downloads").replaceChildren(...Object.keys(T).sort().map((name,i)=>{
      const a=el("a");a.href="benchmark-data/csv/"+encodeURIComponent(name)+".csv";a.download="";a.append(el("span","",figNames[i]||name),el("span","","CSV ↓"));return a;
    }));
    Promise.all(plotJobs).then(()=>{document.body.dataset.chartsReady="true";}).catch(showError);
  }
  const sidebar=$("sidebar"), menu=$("menu");
  function closeNav(){sidebar.classList.remove("open");menu.setAttribute("aria-expanded","false");}
  menu.addEventListener("click",()=>{const open=sidebar.classList.toggle("open");menu.setAttribute("aria-expanded",String(open));});
  const navLinks=[...$("nav").querySelectorAll("a")];
  const sections=navLinks.map(a=>document.querySelector(a.hash));
  function active(id){navLinks.forEach(a=>{const yes=a.hash==="#"+id;a.classList.toggle("active",yes);if(yes)a.setAttribute("aria-current","location");else a.removeAttribute("aria-current");});}
  navLinks.forEach(a=>a.addEventListener("click",()=>{active(a.hash.slice(1));closeNav();}));
  document.addEventListener("keydown",e=>{if(e.key==="Escape")closeNav();});
  document.addEventListener("click",e=>{if(sidebar.classList.contains("open")&&!sidebar.contains(e.target)&&!menu.contains(e.target))closeNav();});
  let scheduled=false;
  window.addEventListener("scroll",()=>{if(scheduled)return;scheduled=true;requestAnimationFrame(()=>{
    let current=sections[0];for(const s of sections){if(s.getBoundingClientRect().top<=150)current=s;}
    if(window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-8)current=sections[sections.length-1];
    if(current)active(current.id);scheduled=false;
  });},{passive:true});
  try { renderAll(); } catch (err) { showError(err); }
})();
