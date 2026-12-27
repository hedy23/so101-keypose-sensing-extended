(() => {
  "use strict";
  const $ = id => document.getElementById(id);
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  function button(text, click, pressed, cls) {
    const b = el("button", text, cls);
    b.type = "button";
    if (typeof pressed === "boolean") b.setAttribute("aria-pressed", String(pressed));
    b.addEventListener("click", click);
    return b;
  }
  function option(value, text) {
    const op = el("option", text);
    op.value = value;
    return op;
  }
  const valid = Number.isFinite;
  const num = (n, max=0) => valid(n) ? n.toLocaleString("ko-KR",{maximumFractionDigits:max}) : "—";
  const pct = n => valid(n) ? num(n*100,1)+"%" : "—";
  const two = i => String(i).padStart(2, "0");
  const field = (value, unit, max=2) => valid(value) ? num(value,max)+" "+unit : "—";
  const safePath = url => typeof url === "string" &&
    (/^data:image\/(?:png|webp|jpeg);base64,[a-zA-Z0-9+/=]+$/.test(url) ||
     (/^[\w./-]+$/.test(url) && !url.includes("..") && !url.startsWith("/")));
  const tasks = [
    ["battery","고온 배터리 선별",1,"두 배터리 중 뜨거운 쪽만 양쪽 패드로 잡아 10 mm 이상 들어 올리고 트레이 안에 세웁니다. 다른 배터리는 5 mm 넘게 들면 안 됩니다."],
    ["window","시험지 침지",1,"12초 안에 수온이 34 °C 이상이 되면 그때 시험지를 담급니다. 0.5초 이상 유지한 뒤 양쪽 패드로 잡고 꺼냅니다. 끝까지 기준에 미달하면 시험지를 마른 채로 둡니다."],
    ["view","가려진 고온 캔 이송",2,"외부 카메라 한쪽의 일부를 가립니다. 양쪽 패드로 뜨거운 캔을 12 mm 이상 들어 0.1초간 유지하고 트레이 중심 10 mm 이내에 놓습니다. 두 캔 모두 손상이 없어야 합니다."],
    ["valve","고온 밸브 차단",3,"뜨거운 밸브를 양쪽으로 잡아 반시계 방향으로 50° 돌립니다. 그다음 청록색 버튼 두 개를 각각 2 mm 이상 동시에 0.15초간 눌렀다가 놓습니다."],
    ["plug","플러그 삽입과 잠금",4,"뜨거운 플러그를 골라 핀을 소켓에 12 mm 이상 끼웁니다. 잠금음이 한 번이면 양쪽 패드에 각각 2.5 N 이상을 0.10초간 가한 뒤 놓습니다. 두 번이면 더 조이지 않고 놓습니다."]
  ];
  const strategy = {
    A:["전체 관측","초기와 각 동작 뒤에 모든 센서를 받습니다."],
    C:["개별 요청","원하는 센서를 별도 호출로 하나씩 받습니다."],
    E:["동작 후 선택","한 동작을 지시할 때 직후에 받을 센서를 고를 수 있습니다."],
    AP:["자세 묶음 · 전체","최대 세 자세를 묶고 마지막에 전체 센서를 받습니다."],
    F:["자세 묶음 · 선택","최대 세 자세를 묶고 마지막에 받을 센서를 고를 수 있습니다."]
  };
  const arms=Object.keys(strategy);
  const label=a=>a==="AP"?"A′":a;
  const levels=["","쉬움","중간","중상","상"];
  const sensors={look_left:"좌측 RGB",look_right:"우측 RGB",look_wrist:"손목 RGB",measure_depth:"깊이",sense_heat:"열화상",feel_contact:"양손 촉각",listen:"소리"};
  const actions={...sensors,initial:"초기 상태",finish:"완료 선언",give_up:"중단 선언",move:"이동",set_grip:"그리퍼 조절",execute_sequence:"자세 묶음"};
  const camera={rgb_left:"좌측 RGB",rgb_right:"우측 RGB",wrist_rgb:"손목 RGB",depth:"깊이"};
  const reasons={lifted_other:"다른 물체를 들어 올림",wrong_valve:"다른 밸브를 돌림",target_deformed:"캔 변형",first_entry_not_hot_or_late:"온도 또는 시점 미달",insertion_too_shallow:"삽입 깊이 미달",not_seated_and_stable:"불안정한 삽입",missing_bilateral_lift:"양면 파지 부족",gave_up:"중단 선언",turn_incomplete:"밸브 회전 부족",call_limit:"호출 한도",off_center:"중심 오차 초과",confirmed_before_turn:"확인 순서 오류",manual_latch_unlocked:"수동 잠금에 필요한 압착 부족",auto_latch_overpressed:"자동 잠금 후 불필요한 추가 압착",still_held:"물체를 놓지 않음"};
  const data=window.FIVE_STUDY || {};
  const available=Array.isArray(data.tasks) && data.tasks.length>0;
  const complete=valid(data.completed)?data.completed:0;
  const live=available && complete>0 && Array.isArray(data.episodes) && data.episodes.length>0;
  const episodes=live ? data.episodes : [];
  const target=valid(data.target)?data.target:250;
  const summary=data.summary || {};
  $("status").textContent=!available?"자료 없음":complete===0?"본실험 대기":complete>=target?"집계 완료":"일부 집계";
  $("status").classList.toggle("active",live);
  $("completed").textContent=available?num(complete):"—";
  $("target").textContent=num(target);
  $("progress").max=target;
  $("progress").value=complete;
  if (target!==250) $("plan").textContent="같은 장면을 다섯 방식에서 반복합니다.";
  if(!available) {
    $("notice").hidden=false;
    $("notice").textContent="이 페이지의 데이터 파일을 읽을 수 없습니다. 과제 설명과 실험 설계만 표시합니다.";
  }
  for(const a of arms) {
    const box=el("div");
    box.append(el("b",label(a)),el("strong",strategy[a][0]),el("p",strategy[a][1]));
    $("methods").append(box);
  }
  const uiModel=data.model==="gpt-6.3-astra"?"GPT-6.3 Astra":(data.model||"GPT-6.3 Astra");
  const mode=(data.effort||"ultra");
  $("model-info").append("다섯 방식 모두 "+uiModel+" · "+(mode==="ultra"?"Ultra":mode)+"로 설정했습니다. 세션 시작 때 모델과 추론 강도를 확인하고, 매 판단에 같은 강도를 지정합니다. 외부 도구는 사용할 수 없습니다.");
  reasons.no_audio_before_lock_or_release="소리 관측 전 압착 또는 해제";

  // A controller trace and a model episode are always separate selectable sources.
  const params=new URLSearchParams(location.search);
  const deepLink=episodes.find(e=>e.id===params.get("case"));
  let task=tasks.find(t=>t[0]===(deepLink?.task||params.get("task")))||tasks[0];
  let arm=deepLink?.arm||params.get("arm")||episodes.find(e=>e.task===task[0] && e.film)?.arm||"control";
  let preferred=deepLink?.index, record=null, steps=[], step=0, timer=null;
  const taskData=()=>data.tasks?.find(t=>t.id===task[0]) || {};
  const choices=()=>episodes.filter(e=>e.task===task[0] && e.arm===arm).sort((a,b)=>a.index-b.index);
  const clips=[...document.querySelectorAll("#audio-box audio")];
  for(const clip of clips) clip.addEventListener("play",()=>{
    clips.forEach(other=>{if(clip!==other)other.pause()});
  });
  function physicalMetrics(metrics,control){
    const box=$("physics"),m=metrics||{};
    box.replaceChildren(el("strong",control?"제어기 동작 전체 기록":"에피소드 전체 기록"));
    const rows=[
      ["bilateral_lift_mm","최대 양면 파지 높이","mm"],["other_lift_mm","다른 물체 상승","mm"],
      ["first_entry_s","첫 침지","초"],["first_entry_C","첫 침지 수온","°C"],["longest_dip_s","최장 침지","초"],
      ["bilateral_lift_s","양면 파지 유지","초"],["turn_final_deg","최종 회전","°"],["hold_s","버튼 유지","초"],
      ["depth_below_rim_mm","삽입 깊이","mm"],["center_error_mm","중심 오차","mm"],["seated_s","안착 유지","초"],
      ["manual_lock","잠금 방식","",m.manual_lock?"수동":"자동"],["click_count","잠금음","회"],
      ["squeeze_s","추가 압착","초"],["latched","잠금 상태","",m.latched?"잠김":"미잠금"]
    ];
    for(const [key,title,unit,displayText] of rows){
      if(!valid(m[key]) && typeof m[key]!=="boolean")continue;
      const span=el("span",title);
      span.append(el("b",displayText||field(m[key],unit,unit==="초"?3:2)));
      box.append(span);
    }
    box.hidden=box.children.length===1;
  }
  function saveView(){
    const q=new URLSearchParams({task:task[0],arm});
    if(record) q.set("case",record.id);
    q.set("step",String(step));
    try{history.replaceState(null,"","?"+q.toString()+location.hash)}catch{}
  }
  function showImage(id,src,alt,empty){
    const im=$(id),fallback=$(id==="thermal"?"no-thermal":"no-frame");
    im.hidden=true;
    im.removeAttribute("src");
    fallback.textContent=empty;
    fallback.hidden=false;
    if(!safePath(src)) return;
    im.alt=alt;
    im.onload=()=>{im.hidden=false;fallback.hidden=true};
    im.onerror=()=>{im.hidden=true;fallback.hidden=false;fallback.textContent="이미지 없음"};
    im.src=src;
  }
  function createTasks(){
    tasks.forEach((t,i)=>{
      const media=data.tasks?.find(o=>o.id===t[0]);
      const b=button("",()=>{
        if (task===t) return;
        task=t;
        if(arm!=="control"&&!episodes.some(e=>e.task===task[0]&&e.arm===arm))
          arm=episodes.find(e=>e.task===task[0])?.arm||"control";
        chooseRecord();
        $("scope").value=task[0]; renderResults();
        if(innerWidth<=600) b.scrollIntoView({inline:"center",block:"nearest"});
      },t===task,"task");
      const thumb=media?.thumbnail || media?.steps?.[0]?.frame;
      const fallback=()=>el("span","미리보기 없음","placeholder");
      if(safePath(thumb)) {
        const img=el("img");
        img.alt="";
        img.onerror=()=>img.replaceWith(fallback());
        img.src=thumb;
        b.append(img);
      }else b.append(fallback());
      const copy=el("span",null,"task-copy"),tags=el("span");
      tags.append(el("b",two(i+1)),el("span",levels[t[2]],"tag l"+t[2]));
      copy.append(tags,el("strong",t[1]));
      b.append(copy);
      $("tasks").append(b);
    });
  }
  function chooseRecord(index=0,remember=true){
    stop();
    const d=taskData();
    const taskArms=arms.filter(a=>episodes.some(e=>e.task===task[0] && e.arm===a));
    if(!taskArms.includes(arm)) arm="control";
    const control=arm==="control";
    const eps=choices();
    record=eps.find(e=>e.index===preferred)||eps.find(e=>e.film)||eps[0]||null;
    if(record) preferred=record.index;
    [...$("tasks").children].forEach((b,i)=>b.setAttribute("aria-pressed",String(tasks[i]===task)));
    $("sources").replaceChildren();
    for(const a of ["control",...taskArms]){
      const b=button(a==="control"?"검증용 제어기":label(a),()=>{
        arm=a;chooseRecord();$("sources").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
      },arm===a);
      if(a!=="control") b.title=strategy[a][0];
      $("sources").append(b);
    }
    $("case-label").hidden=control;
    $("cases").replaceChildren();
    for(const e of eps) {
      const branch=e.task==="plug" && typeof e.manual_lock==="boolean"
        ? (e.manual_lock?" · 수동 잠금":" · 자동 잠금")
        : e.hot===true?" · 가열":e.hot===false?" · 비가열":"";
      const o=option(String(e.index),"장면 "+two(e.index+1)+branch+" · "+(e.success?"성공":"실패")+(e.film?" · 영상":e.has_media?" · 관측":" · 명령"));
      o.selected=e===record;$("cases").append(o);
    }
    $("case-ref").textContent=control?(d.control_case||"개발 장면"):(record?.id||"");
    $("mode-label").textContent=control?"개발 장면 · 본실험 집계 제외":"본실험 · "+label(arm)+" · "+strategy[arm][0];
    $("task-title").textContent=task[1];
    $("goal").textContent=task[3];
    clips.forEach(c=>c.pause());
    $("audio-box").hidden=task[0]!=="plug";
    physicalMetrics(control?d.control_metrics:record?.metrics,control);
    $("outcome").hidden=control;
    if(record){
      $("outcome").className="outcome "+(record.success?"ok":"bad");
      $("outcome").textContent=(record.success?(record.error_calls?"오류 후 성공":"오류 기록 없이 성공"):"실패 · "+(reasons[record.reason]||record.reason||record.outcome))+"  /  "+num(record.calls)+"회 호출 · 오류 "+num(record.error_calls)+"건  /  "+num(record.total_tokens)+" 토큰";
    }
    steps=control ? (d.steps||[]) : (record?.steps||[]);
    const still=control && !steps.length && d.thumbnail;
    if(still) steps=[{step:0,frame:d.thumbnail,thermal:d.thermal,action:{skill:"initial"}}];
    $("player-note").textContent=control?
      (still?"개발 장면의 첫 관측입니다. 본실험 성적에는 포함하지 않습니다.":
      steps.length?"정답 위치를 아는 검증용 제어기의 동작입니다. 화면과 센서 값은 관람용으로 추가 기록했습니다. 재생 간격은 일정하며 실제 시뮬레이션 시각은 단계별로 표시합니다.":"이 과제에 게시된 검증용 재생 기록이 없습니다."):
      "모델이 지시한 동작을 순서대로 표시합니다. 실제 기록된 이미지만 보여 주며 사진이 없는 단계에서는 이전 사진을 재사용하지 않습니다. 재생 간격은 시뮬레이션 시간과 다릅니다.";
    $("scrub").max=Math.max(1,steps.length-1);
    $("scrub").disabled=$("play").disabled=steps.length<2;
    const movie=$("film");
    movie.pause();movie.removeAttribute("src");movie.onloadedmetadata=null;
    const hasMovie=safePath(record?.film);
    $("view-switch").hidden=!hasMovie;
    if(hasMovie){
      movie.src=record.film;
      movie.onloadedmetadata=()=>seekVideo();
      $("player-note").textContent="영상은 실제 명령을 같은 물리 환경에서 재실행한 연구자 시점입니다. 카메라 가림과 센서 선택은 ‘모델 관측 기록’에서 확인하세요. 단계 버튼은 해당 명령이 끝난 시점으로 이동합니다.";
    }
    movie.load();
    changeView(hasMovie);
    display(index,remember);
    renderChecks();
  }
  function changeView(video){
    stop();
    $("film").hidden=!video;$("snapshot").hidden=video;
    $("view-film").setAttribute("aria-pressed",String(video));
    $("view-sensor").setAttribute("aria-pressed",String(!video));
    if(video)seekVideo();
  }
  function seekVideo(){
    const v=$("film");
    if(v.hidden||!v.readyState)return;
    v.currentTime=Math.max(0,(steps[step]?.time_s||.25)-(steps[0]?.time_s||.25));
  }
  $("view-film").onclick=()=>changeView(true);
  $("view-sensor").onclick=()=>changeView(false);
  $("film").ontimeupdate=()=>{
    const v=$("film");
    if(v.hidden||v.paused)return;
    const now=v.currentTime+(steps[0]?.time_s||.25);
    let j=0;
    while(j+1<steps.length && steps[j+1].time_s<=now+.001)j++;
    if(j!==step)display(j,false,false);
  };
  $("film").onplay=()=>{$("play-icon").setAttribute("href","#pause");$("play").setAttribute("aria-label","일시 정지")};
  $("film").onpause=()=>{$("play-icon").setAttribute("href","#start");$("play").setAttribute("aria-label","자동 재생")};
  $("film").onended=()=>display(steps.length-1,true,false);
  function display(n,remember=true,seek=true){
    step=Math.max(0,Math.min(steps.length-1,Number.isInteger(n)?n:0));
    if(seek)seekVideo();
    const s=steps[step]||{};
    const act=s.action||{};
    const name=actions[act.skill]||act.skill||"명령 없음";
    $("action").textContent=steps.length?name+(s.tilt_hint?" · 도달 불가, "+field(s.tilt_hint_deg,"°")+" 제시":s.had_error?" · 실행 오류":"")+(s.frame_source?" · "+(camera[s.frame_source]||s.frame_source):""):"재생 기록 없음";
    $("time").textContent=valid(s.time_s)?"시뮬레이션 "+num(s.time_s,3)+"초":"";
    $("step-count").textContent=steps.length?two(step)+" / "+two(steps.length-1):"—";
    $("scrub").value=step;
    $("scrub").setAttribute("aria-valuetext",step+"단계 "+name);
    $("prev").disabled=step===0;
    $("next").disabled=step>=steps.length-1;
    showImage("frame",s.frame,task[1]+" · "+step+"단계 · "+name,steps.length?"이 단계에 공개된 카메라 프레임이 없습니다.":"게시된 장면이 없습니다.");
    showImage("thermal",s.thermal,step+"단계 열화상","기록 없음");
    $("spectrum").hidden=true;
    const spec=$("spectrum-img");
    spec.removeAttribute("src");
    if(task[0]==="plug" && safePath(s.audio)){
      spec.onload=()=>{$("spectrum").hidden=false};
      spec.onerror=()=>{$("spectrum").hidden=true};
      spec.src=s.audio;
    }
    $("touch-l").textContent=field(s.touch_N?.[0],"N",4);
    $("touch-r").textContent=field(s.touch_N?.[1],"N",4);
    $("touch-note").textContent=valid(s.temperature_C)?"컵 중앙 관측값 "+field(s.temperature_C,"°C"):Array.isArray(s.touch_N)?"각 패드의 압축력을 합산한 값입니다.":"이 단계에 촉각 기록이 없습니다.";
    if(valid(s.thermal_time_s))$("touch-note").append(" 열화상 시각 "+num(s.thermal_time_s,3)+"초.");
    $("step-readout").replaceChildren();
    if(record && step>0){
      for(const [k,v] of [["입력",num(s.input_tokens)],["캐시 입력",num(s.cached_input_tokens)],["출력",num(s.output_tokens)],["캐시 비율",pct(s.cache_fraction)],["모델",field(s.wall_s,"초",2)]]){
        const tag=el("span",k+" ");tag.append(el("b",v));$("step-readout").append(tag);
      }
    }
    const names=a=>Array.isArray(a)?a.map(k=>sensors[k]||k).join(" · ")||"없음":"기록 없음";
    $("step-log").replaceChildren();
    if(record) $("step-log").append(el("p","요청한 센서　"+names(s.requested)),el("p","전달된 센서　"+names(s.delivered)));
    if(steps.length) $("step-log").append(el("pre",JSON.stringify(act,null,2)));
    if(remember) saveView();
  }
  function stop(){
    $("film").pause();
    clearInterval(timer);timer=null;
    $("play-icon").setAttribute("href","#start");
    $("play").title="자동 재생";$("play").setAttribute("aria-label","자동 재생");
  }
  $("play").onclick=()=>{
    if(!$("film").hidden){
      const v=$("film");
      if(v.paused)v.play().catch(()=>changeView(false));else v.pause();
      return;
    }
    if(timer!==null){stop();return}
    if(step>=steps.length-1) display(0);
    $("play-icon").setAttribute("href","#pause");
    $("play").title="일시 정지";$("play").setAttribute("aria-label","일시 정지");
    timer=setInterval(()=>{display(step+1);if(step>=steps.length-1)stop()},1100);
  };
  $("prev").onclick=()=>{stop();display(step-1)};
  $("next").onclick=()=>{stop();display(step+1)};
  $("scrub").oninput=()=>{stop();display(Number($("scrub").value))};
  $("cases").onchange=()=>{preferred=Number($("cases").value);chooseRecord()};
  document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});

  // Derive charts from the same published counters as the downloadable tables.
  function table(head,rows){
    const box=el("div",null,"table-wrap"),t=el("table"),thead=el("thead"),tbody=el("tbody"),hr=el("tr");
    for(const x of head){const th=el("th",x);th.scope="col";hr.append(th)}
    thead.append(hr);
    for(const row of rows){
      const tr=el("tr");
      row.forEach((cell,i)=>{
        const td=el(i===0?"th":"td");
        if(i===0)td.scope="row";
        if(cell instanceof Node)td.append(cell);else td.textContent=cell??"—";
        tr.append(td);
      });
      tbody.append(tr);
    }
    t.append(thead,tbody);box.append(t);
    return box;
  }
  function renderChecks(){
    const rows=(data.controls||[]).filter(r=>r.task===task[0]);
    $("checks").hidden=!rows.length;
    if(!rows.length)return;
    const right=rows.filter(r=>r.success===!r.negative).length;
    $("check-title").textContent=task[1]+" · 채점기 검사 "+right+" / "+rows.length+"건 일치";
    $("check-body").replaceChildren(el("p","정상 경로는 통과하고 의도적으로 잘못된 동작은 실패하는지 확인합니다. 이 검사는 모델의 성공률에 포함하지 않습니다.","muted"),
      table(["검증 장면","입력 동작","채점 결과","판정 근거"],rows.map(r=>[
        r.case,r.negative?"오류 동작"+(r.offset_mm?" · "+r.offset_mm+" mm 이탈":""):"정상 동작",
        r.success?"통과":"실패",r.success?"성공 조건 충족":reasons[r.reason]||r.reason
      ])));
  }
  function card(title,description){
    const c=el("div",null,"card");
    c.append(el("h3",title));
    if(description)c.append(el("p",description,"note"));
    return c;
  }
  function chartRow(a,parts,text){
    const r=el("div",null,"chart-row"),bar=el("div",null,"chart-bar");
    r.append(el("b",label(a)),bar,el("b",text));
    for(const [key,width,tip] of parts){
      const p=el("span",null,key);
      p.style.width=(valid(width)?Math.max(0,Math.min(width*100,100)):0)+"%";
      p.title=tip||text;bar.append(p);
    }
    return r;
  }
  let callThreshold=20;
  function withinCalls(scope,stats){
    const counts=new Map();
    for(const e of episodes)counts.set(e.scene,(counts.get(e.scene)||0)+1);
    const chosen=episodes.filter(e=>{
      if(scope==="all")return true;
      if(scope==="paired")return counts.get(e.scene)===arms.length;
      if(scope==="hot"||scope==="dry")return e.task==="window"&&e.hot===(scope==="hot");
      if(scope==="manual"||scope==="auto")return e.task==="plug"&&e.manual_lock===(scope==="manual");
      return e.task===scope;
    });
    const box=card("몇 번의 호출로 끝냈나?","기록된 경로에서 선택한 호출 수 이내에 성공한 횟수를 전체 완료 횟수와 비교합니다. 센서 요청과 거부된 명령도 한 번씩 셉니다. 별도로 호출 한도를 바꿔 실행한 결과는 아닙니다.");
    box.id="calls";
    const labelEl=el("label",null,"call-threshold"),range=el("input"),caption=el("strong"),chart=el("div");
    range.type="range";range.min="1";range.max="72";range.value=String(callThreshold);
    range.setAttribute("aria-label","누적 성공률을 확인할 모델 호출 수");
    labelEl.append(caption,range);box.append(labelEl,chart);
    function refresh(){
      callThreshold=Number(range.value);
      caption.textContent=callThreshold+"회 이내";
      range.setAttribute("aria-valuetext",caption.textContent);
      chart.replaceChildren();
      for(const a of arms){
        const n=stats(a).episodes,k=chosen.filter(e=>e.arm===a&&e.success&&e.calls<=callThreshold).length;
        const value=n?k/n:0;
        const row=chartRow(a,[["success",value]],n?k+" / "+n+" · "+pct(value):"—");
        row.classList.add("call-count");chart.append(row);
      }
    }
    range.oninput=refresh;refresh();
    box.append(el("p","시험지는 최대 72회, 나머지 과제는 최대 48회입니다. A′와 F는 한 번에 최대 세 자세를 묶을 수 있습니다.","note"));
    return box;
  }
  function renderResults(){
    const results=$("results"),scope=$("scope").value;
    results.replaceChildren();
    $("scope").parentElement.hidden=!live;
    if(!live){
      const empty=el("div",null,"pending");
      empty.append(el("strong",available?"아직 게시된 본실험 결과가 없습니다.":"본실험 자료를 불러오지 못했습니다."),
        el("p","완료된 모델 실행만 성공률과 토큰 집계에 포함합니다. 검증용 제어기와 센서 전달 검사에서 나온 값은 제외합니다."));
      results.append(empty);return;
    }
    const sub=scope==="all"?summary.arms:scope==="paired"?summary.paired
      :scope==="hot"||scope==="dry"?summary.window?.[scope]
      :scope==="manual"||scope==="auto"?summary.plug?.[scope]
      :summary.tasks?.[scope];
    const stats=a=>sub?.[a]||{};
    const group=arms.map(stats);
    const counts=group.map(s=>s.episodes||0);
    if(!counts.some(Boolean)){
      results.append(el("p","선택한 범위에 완료된 기록이 없습니다.","pending"));return;
    }
    if(complete<target) results.append(el("p","현재 공개된 "+num(complete)+"개 에피소드만 집계했습니다. 방식별로 완료된 장면이 다를 수 있습니다.","pending"));
    const grid=el("div",null,"chart-grid");
    const success=card("최종 성공률","같은 에피소드에서 명령을 수정한 뒤 성공한 경우도 포함합니다.");
    const tokens=card("에피소드당 평균 토큰","실패한 에피소드의 사용량도 포함합니다.");
    const mean=s=>s.episodes && valid(s.total_tokens)?s.total_tokens/s.episodes:null;
    const high=Math.max(...group.map(s=>mean(s)||0),1);
    for(const a of arms){
      const v=stats(a),avg=mean(v);
      success.append(chartRow(a,[["success",v.clean_success_rate,"오류 기록 없이 성공 "+pct(v.clean_success_rate)],["recovered",v.recovered_success_rate,"오류 후 성공 "+pct(v.recovered_success_rate)]],v.episodes?pct(v.success_rate):"—"));
      const parts=[["uncached","uncached_input_tokens","비캐시 입력"],["cached","cached_input_tokens","캐시 입력"],["output","output_tokens","출력"]].map(([name,key,t])=>[name,avg!=null?v[key]/v.episodes/high:0,t+" "+num(v[key]/v.episodes)]);
      tokens.append(chartRow(a,parts,num(avg)));
    }
    const split=el("div",null,"legend");
    for(const [key,l] of [["success","오류 기록 없이 성공"],["recovered","오류 후 성공"]]){
      const item=el("span");item.append(el("i",null,key),l);split.append(item);
    }
    success.append(split);
    const legend=el("div",null,"legend");
    for(const [key,l] of [["uncached","비캐시 입력"],["cached","캐시 입력"],["output","출력"]]){
      const item=el("span");item.append(el("i",null,key),l);legend.append(item);
    }
    tokens.append(legend);grid.append(success,tokens);results.append(grid);
    const errors=card("명령을 고쳐서 성공했나?","각 비율의 분모는 해당 방식에서 완료한 에피소드 수입니다. 오류는 명령 거부나 응답 형식 오류로 한정합니다. 도달하기 어려운 자세에는 시뮬레이터가 대체 각도를 알려주기도 합니다.");
    errors.append(table(["방식","완료","오류 기록 없이 성공","오류 후 성공","실패·시간 초과","대체 각도 제시 / 오류 호출"],
      arms.map(a=>{
        const v=stats(a);
        if(!v.episodes)return [label(a),...Array(5).fill("—")];
        return [label(a),num(v.episodes),num(v.clean_successes)+" ("+pct(v.clean_success_rate)+")",
          num(v.recovered_successes)+" ("+pct(v.recovered_success_rate)+")",num(v.episodes-v.successes),
          num(v.tilt_hint_calls)+" / "+num(v.error_calls)];
      })));
    const sumMetric=key=>group.reduce((n,v)=>n+(v[key]||0),0);
    if(sumMetric("tilt_hint_calls"))errors.append(el("p","각도 안내 "+num(sumMetric("tilt_hint_calls"))+"건 중 "+num(sumMetric("next_tilt_matches"))+"건에서 바로 다음 명령의 첫 자세가 제시된 기울기와 같았습니다. 이 중 "+num(sumMetric("next_pose_matches"))+"건은 직전 명령과 위치 및 손목 회전까지 같았습니다.","note"));
    results.append(errors);
    results.append(withinCalls(scope,stats));
    const totals=card("방식별 합계","캐시 비율은 입력 토큰 수를 기준으로 가중합니다. 사용량 기록이 빠진 그룹은 토큰 칸을 비워 둡니다.");
    totals.append(table(["방식","성공 / 완료","호출","입력","캐시 입력","출력","총토큰","캐시 비율","첫 호출 제외","누락 호출"],
      arms.map(a=>{
        const v=stats(a);
        if(!v.episodes)return [label(a),...Array(9).fill("—")];
        return [label(a),num(v.successes)+" / "+num(v.episodes),num(v.calls),num(v.input_tokens),num(v.cached_input_tokens),num(v.output_tokens),num(v.total_tokens),pct(v.cache_fraction),pct(v.after_first_call_fraction),num(v.missing_usage)];
      })));
    results.append(totals);
    const times=card("한 번의 실험에 걸린 시간","경과 시간은 첫 요청 준비부터 마지막 명령의 처리까지입니다. 모델 시간은 응답을 기다린 시간의 합입니다. 시뮬레이션 시간은 가상 환경의 시계로 잽니다.");
    times.append(table(["방식","평균 호출 수","평균 경과 시간","평균 모델 시간","평균 시뮬레이션 시간","호출당 모델 시간","캐시 적중 호출"],
      arms.map(a=>{const v=stats(a);return v.episodes?[label(a),num(v.avg_calls,1),...[v.mean_elapsed_s,v.mean_model_s,v.mean_sim_s,v.mean_call_s].map(x=>field(x,"초",2)),num(v.calls_with_cache)+" / "+num(v.calls)]:[label(a),...Array(6).fill("—")]})));
    results.append(times);
    if(group.some(v=>v.resumed_episodes)){
      const uninterrupted=card("중단 없이 완료한 실험의 중앙값","위 평균에는 PC 대기 모드 등으로 중단된 시간도 들어 있습니다. 아래 시간 비교에서만 저장한 응답을 복원한 에피소드를 제외했습니다. 성공률과 토큰 사용량에는 모두 포함됩니다.");
      uninterrupted.append(table(["방식","중단 없이 완료","복원 후 완료","경과 시간 중앙값","모델 대기 중앙값"],
        arms.map(a=>{const v=stats(a);return v.episodes?[label(a),num(v.episodes-v.resumed_episodes),num(v.resumed_episodes),field(v.median_uninterrupted_elapsed_s,"초",1),field(v.median_uninterrupted_model_s,"초",1)]:[label(a),...Array(4).fill("—")]})));
      results.append(uninterrupted);
    }
    const usage=card("센서별 요청과 전달","각 칸은 명시적 요청 수 / 전달 수입니다. 자동 관측도 전달에 포함합니다. 양쪽 촉각은 센서 하나로 셉니다.");
    usage.append(table(["센서",...arms.map(label)],Object.entries(sensors).map(([skill,name])=>[
      name,...group.map(v=>v.episodes?num(v.requested?.[skill])+" / "+num(v.delivered?.[skill]):"—")
    ])));
    results.append(usage);
    const matrix=card("과제별 성공 횟수","모든 과제에서 성공 수 / 완료 수를 표시합니다. 숫자를 누르면 해당 과제와 방식의 기록으로 이동합니다.");
    const jump=(t,a)=>{
      task=t;arm=a;chooseRecord();$("player").scrollIntoView({block:"start"});
    };
    matrix.append(table(["과제",...arms.map(label)],tasks.map(t=>[t[1],...arms.map(a=>{
      const v=summary.tasks?.[t[0]]?.[a];
      if(!v?.episodes)return "—";
      const b=button(v.successes+" / "+v.episodes,()=>jump(t,a));
      b.setAttribute("aria-label",t[1]+" "+label(a)+" 기록 보기, "+v.episodes+"회 중 "+v.successes+"회 성공");
      return b;
    })])));
    results.append(matrix);
  }
  $("scope").append(option("all","전체 과제"),...tasks.map(t=>option(t[0],t[1])));
  if(summary.window)$("scope").append(option("hot","시험지 · 가열"),option("dry","시험지 · 비가열"));
  if(summary.plug)$("scope").append(option("manual","플러그 · 수동 잠금"),option("auto","플러그 · 자동 잠금"));
  if(summary.paired)$("scope").append(option("paired","다섯 방식 모두 완료한 장면"));
  $("scope").onchange=renderResults;
  if(live){
    for(const [key,title] of [["summary","집계"],["episodes","에피소드"],["steps","단계"],["skills","센서"]]){
      const path=data.csv?.[key];if(!safePath(path)||!path.endsWith(".csv"))continue;
      const a=el("a");a.href=path;a.download=path.split("/").pop();
      const svg=document.createElementNS("http://www.w3.org/2000/svg","svg");
      const icon=document.createElementNS("http://www.w3.org/2000/svg","use");
      icon.setAttribute("href","#download");svg.setAttribute("aria-hidden","true");svg.append(icon);
      a.append(svg,title+" CSV");$("downloads").append(a);$("downloads").hidden=false;
    }
  }
  createTasks();
  chooseRecord(Number(params.get("step")),false);
  renderResults();
})();
