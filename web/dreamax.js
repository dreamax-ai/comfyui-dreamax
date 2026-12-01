import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const THUMBNAIL_VERSION = "1.0.0";

// Secret input exists only in this temporary dialog, never in settings values,
// localStorage, node widgets, workflow serialization, or API response bodies.
async function manageDreamAXCredential() {
  if (document.getElementById("dreamax-credential-dialog")) return;
  const dialog = document.createElement("dialog");
  dialog.id = "dreamax-credential-dialog";
  dialog.style.cssText = "max-width:520px;width:90vw;padding:24px;border-radius:12px;background:var(--comfy-menu-bg,#222);color:var(--input-text,#eee);border:1px solid #555;";
  const title = document.createElement("h3"); title.textContent = "DreamAX API Key";
  const description = document.createElement("p");
  description.textContent = "https://dreamax.ai 전용 · 설정 키 우선, 없으면 DREAMAX_API_KEY 환경변수 사용. OS 자격증명 저장소에 보관하며 워크플로우에는 포함하지 않습니다. 로컬 접속에서만 관리할 수 있습니다.";
  const status = document.createElement("p"); status.setAttribute("role", "status");
  const input = document.createElement("input");
  input.type = "password"; input.autocomplete = "new-password"; input.spellcheck = false;
  input.placeholder = "새 API Key 원문 (Bearer 제외)"; input.setAttribute("aria-label", "새 DreamAX API Key");
  input.style.cssText = "width:100%;box-sizing:border-box;padding:10px;margin:10px 0;background:#111;color:#eee;border:1px solid #777;border-radius:6px;";
  const actions = document.createElement("div"); actions.style.cssText = "display:flex;gap:10px;flex-wrap:wrap;";
  let busy = false;
  const buttons = [];
  const button = (label, action) => {
    const element = document.createElement("button"); element.type = "button"; element.textContent = label;
    element.style.cssText="padding:8px 12px;border:1px solid #666;border-radius:6px;background:#333;color:#eee;cursor:pointer;";
    element.onclick = action; buttons.push(element); actions.append(element); return element;
  };
  const render = data => {
    status.textContent = data.source === "settings" ? "현재 인증: 설정에 저장한 키" : data.source === "environment" ? "현재 인증: 환경변수" : "등록된 키 없음";
    if (data.message) status.textContent += " · " + data.message;
    save.disabled = !data.available; remove.disabled = !data.configured;
  };
  const request = async action => {
    if (busy) return;
    const key = action === "save" ? input.value : undefined;
    if (action === "save" && (!key || /^Bearer\s/i.test(key) || /\s/.test(key))) {
      status.textContent = "공백이나 Bearer 접두사 없이 API Key 원문만 입력하세요."; return;
    }
    if (action === "delete" && !window.confirm("설정에 저장한 DreamAX 키를 삭제할까요? 환경변수가 있으면 해당 키로 전환됩니다.")) return;
    busy = true; buttons.forEach(b => b.disabled = true);
    try {
      const response = await api.fetchApi("/dreamax/api/credential", action ? {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify(action === "save" ? {action, key} : {action})
      } : {cache:"no-store"});
      // Read only fixed status fields; never echo the request/credential on error.
      if (!response.ok) { status.textContent = "키 관리를 처리하지 못했습니다. 로컬 접속 및 requirements.txt 설치, OS 저장소를 확인하세요."; return; }
      render(await response.json());
      if (action) {
        input.value = "";
        status.textContent += " · 변경 완료. 연결·인증 확인 후 모델 목록을 새로고침하세요.";
      }
    } catch { status.textContent = "키 설정 연결에 실패했습니다. 서버와 로컬 접속 상태를 확인하세요."; }
    finally { busy = false; close.disabled = false; refresh.disabled = false; if (action === "save") input.value = ""; }
  };
  const save = button("저장 / 교체", () => request("save"));
  const remove = button("저장 키 삭제", () => request("delete"));
  const refresh = button("상태 새로고침", () => {buttons.forEach(b => b.disabled = false); return request();});
  const close = button("닫기", () => dialog.close());
  dialog.append(title, description, status, input, actions);
  dialog.addEventListener("cancel", event => {if (busy) event.preventDefault();});
  dialog.addEventListener("close", () => {input.value = ""; dialog.remove();});
  document.body.append(dialog); dialog.showModal();
  await request();
}

// Presentation aliases only: the JSON/JPG files and server identifiers stay English.
const TEMPLATE_TITLES = {
  "01_DreamAX_Image_Text_Generation": "01. DreamAX · 이미지 생성",
  "02_DreamAX_Image_Edit": "02. DreamAX · 이미지 편집",
  "03_DreamAX_Image_Multi_Reference_Edit": "03. DreamAX · 여러 이미지 참조·합성",
  "04_DreamAX_Video_Text_to_Video": "04. DreamAX · 텍스트로 영상 생성",
  "05_DreamAX_Video_Image_to_Video": "05. DreamAX · 이미지로 영상 생성",
  "06_DreamAX_Video_Start_End_Frame": "06. DreamAX · 시작·끝 이미지로 영상 생성",
  "07_DreamAX_Video_Reference_Edit": "07. DreamAX · 영상 참조·편집",
  "08_DreamAX_Video_Audio_Reference": "08. DreamAX · 오디오 참조로 영상 생성",
  "09_DreamAX_Resume_Job": "09. DreamAX · 기존 작업 결과 다운로드",
  "10_DreamAX_Draft_Estimate": "10. DreamAX · Draft 최종 생성 비용 확인",
  "11_DreamAX_Draft_Finalize_Video": "11. DreamAX · Draft를 1080p 영상으로 생성",
  "12_DreamAX_Job_Status": "12. DreamAX · 작업 상태 확인",
  "13_DreamAX_Cancel_Job": "13. DreamAX · 작업 취소",
  "14_DreamAX_Resume_Video_Preview": "14. DreamAX · 기존 영상 결과 불러오기",
  "15_DreamAX_Resume_Image_Preview": "15. DreamAX · 기존 이미지 결과 불러오기",
};
const TEMPLATE_FILES = Object.fromEntries(Object.entries(TEMPLATE_TITLES).map(([file, title]) => [title, file]));

function installThumbnailCacheBuster() {
  if (window.__dreamaxThumbnailFetchPatched) return;
  if (typeof api.getWorkflowTemplates === "function") {
    const originalTemplates = api.getWorkflowTemplates.bind(api);
    api.getWorkflowTemplates = async (...args) => {
      const result = await originalTemplates(...args);
      if (!Array.isArray(result?.["ComfyUI-DreamAX"])) return result;
      return {...result, "ComfyUI-DreamAX": result["ComfyUI-DreamAX"].map(name => TEMPLATE_TITLES[name] || name)};
    };
  }
  const originalFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const source = input instanceof Request ? input.url : String(input);
    const url = new URL(source, window.location.href);
    const route = url.pathname.match(/^(.*\/(?:api\/)?workflow_templates\/ComfyUI-DreamAX\/)([^/]+)\.(json|jpe?g)$/i);
    if (url.origin !== new URL(window.location.href).origin || !route) return originalFetch(input, init);
    let title;
    try { title = decodeURIComponent(route[2]); } catch { return originalFetch(input, init); }
    const file = TEMPLATE_FILES[title];
    if (file) url.pathname = route[1] + file + "." + route[3];
    const thumbnail = /jpe?g/i.test(route[3]);
    if (thumbnail) url.searchParams.set("dreamax_thumbnail_version", THUMBNAIL_VERSION);
    else url.searchParams.set("dreamax_template_version", THUMBNAIL_VERSION);
    // ComfyUI also force-caches workflow JSON, not only its thumbnail.
    const options = { ...init, cache: "reload" };
    if (input instanceof Request) {
      return originalFetch(new Request(url.toString(), input), options);
    }
    return originalFetch(url.toString(), options);
  };
  window.__dreamaxThumbnailFetchPatched = true;
}

installThumbnailCacheBuster();

function resizeWithoutNarrowing(node) {
  if (!node.setSize || !node.computeSize) return;
  const measured = node.computeSize();
  // computeSize() defaults to the short internal names, not the Korean labels.
  // Never undo the template/user width during async model refresh or progress.
  node.setSize([Math.max(node.size?.[0] || 0, measured[0], 480),
                Math.max(node.size?.[1] || 0, measured[1])]);
}

function templateLayout(nodes) {
  const allowed=new Set(["Note","LoadImage","LoadVideo","LoadAudio","PreviewImage","SaveVideo",
    "DreamAXConnection","DreamAXModelOptions","DreamAXQuickImage","DreamAXQuickVideo","DreamAXWaitJob",
    "DreamAXDownloadMedia","DreamAXLoadVideo","DreamAXLoadImage","DreamAXDraftEstimate","DreamAXFinalizeDraft",
    "DreamAXJobStatus","DreamAXCancelJob","DreamAXImageReference","DreamAXVideoReference","DreamAXAudioReference",
    "DreamAXImageModelSelect","DreamAXImageEditModelSelect","DreamAXVideoModelSelect","DreamAXVideoFrameModelSelect",
    "DreamAXVideoEditModelSelect","DreamAXVideoAudioModelSelect"]);
  if(nodes.some(node=>!allowed.has(node.type)))return null;
  const columns=new Map(), notes=[];
  for(const node of nodes){
    const type=node.type;
    if(type==="Note"){notes.push(node);continue;}
    const stage=type==="DreamAXConnection" ? 0 : type.endsWith("ModelSelect") || ["LoadImage","LoadVideo","LoadAudio"].includes(type) ? 1
      : type==="DreamAXModelOptions" || type.endsWith("Reference") ? 2
      : ["DreamAXQuickImage","DreamAXQuickVideo","DreamAXFinalizeDraft","DreamAXDraftEstimate","DreamAXJobStatus","DreamAXCancelJob"].includes(type) ? 3
      : type==="DreamAXWaitJob" ? 4 : type==="DreamAXDownloadMedia" ? 5 : type.startsWith("DreamAXLoad") ? 6 : 7;
    if(!columns.has(stage))columns.set(stage,[]);
    columns.get(stage).push(node);
  }
  const titles=["연결 설정","모델 선택 · 원본 파일","생성 옵션 · 레퍼런스 등록","생성 · 작업 요청","완료 대기","결과 다운로드","결과 불러오기","미리보기 · 저장"];
  const positioned=[],groups=[];let x=70,bottom=0;
  for(const [stage,members] of [...columns].sort((a,b)=>a[0]-b[0])){
    const width=Math.max(560,...members.map(node=>node.size?.[0] || 0));let y=140;
    for(const node of members){
      const height=Math.max(280,node.size?.[1] || 0);
      positioned.push({node,x,y,width,height});y+=height+110;
    }
    groups.push({title:`${groups.length+1}. ${titles[stage]}`,x:x-30,y:60,width:width+60,height:y-110+40-60});
    bottom=Math.max(bottom,y-110+40);x+=width+140;
  }
  for(const [i,node] of notes.entries())positioned.push({node,x:70+(i%2)*1150,y:bottom+100+Math.floor(i/2)*410,width:1060,height:Math.max(300,node.size?.[1] || 0)});
  return {positioned,groups,bottom};
}

function arrangeTemplateGraph(graph) {
  const layout=templateLayout(graph?._nodes || []);
  if(!layout)return false;
  graph.dreamaxArranging=true;
  try {
  for(const item of layout.positioned){
    if(item.node.pos?.[0]!==item.x || item.node.pos?.[1]!==item.y)item.node.pos=[item.x,item.y];
    if(Math.abs((item.node.size?.[0] || 0)-item.width)>0.5 || Math.abs((item.node.size?.[1] || 0)-item.height)>0.5){
      if(item.node.setSize)item.node.setSize([item.width,item.height]);else item.node.size=[item.width,item.height];
    }
  }
  const existing=[...(graph._groups || [])];
  for(const [i,group] of existing.entries()){
    if(i>=layout.groups.length && !layout.positioned.some(item=>item.node.type==="Note")){
      // LGraph.remove(group) removes only its container, never its child nodes.
      if(typeof graph.remove==="function")graph.remove(group);
      continue;
    }
    const bounds=layout.groups[i] || {title:"참고 안내",x:40,y:layout.bottom+50,width:1120,height:400};
    group.title=bounds.title;
    if(group.pos && group.size){group.pos[0]=bounds.x;group.pos[1]=bounds.y;group.size[0]=bounds.width;group.size[1]=bounds.height;}
    else if(group._bounding)group._bounding.set([bounds.x,bounds.y,bounds.width,bounds.height]);
    group.recomputeInsideNodes?.();
  }
  } finally {graph.dreamaxArranging=false;}
  graph.dreamaxLayoutManaged=true;
  graph.extra ||= {};
  graph.extra.dreamax_layout=2;
  graph.change?.();app.canvas?.setDirty?.(true,true);
  return true;
}

function showRuntimeStatus(node, text) {
  if (!node.dreamaxResult) {
    node.dreamaxResult = node.addWidget("text", "실행 상태 / 안내", "", () => {}, {multiline:true, serialize:false});
    node.dreamaxResult.serializeValue = () => undefined;
    if (node.dreamaxResult.inputEl) node.dreamaxResult.inputEl.readOnly = true;
  }
  node.dreamaxResult.value = text;
  resizeWithoutNarrowing(node);
  node.setDirtyCanvas?.(true, true);
}

function isPlaceholderJobId(value) {
  return typeof value==="string" && /^(?:REPLACE[_ ]WITH[_ ]JOB[_ ]ID|YOUR[_ ]JOB[_ ]ID|<?JOB[_ ]?ID>?)$/i.test(value.trim());
}

function jobRecord(value, depth=0) {
  if (depth>5 || value==null) return null;
  if (typeof value==="string") {
    try {return jobRecord(JSON.parse(value),depth+1);} catch {
      const match=value.match(/(?:작업 번호|Job ID)\s*[:：]\s*([A-Za-z0-9_-]+)/);
      return match && !isPlaceholderJobId(match[1]) ? {job_id:match[1]} : null;
    }
  }
  if (Array.isArray(value)) {
    for (const item of value.slice(0,20)) {const found=jobRecord(item,depth+1);if(found)return found;}
    return null;
  }
  if (typeof value!=="object") return null;
  const id=value.job_id || (Array.isArray(value.dreamax_job_id) ? value.dreamax_job_id[0] : value.dreamax_job_id);
  if (typeof id==="string" && id.trim() && id.length<=256 && !/\s/.test(id.trim()) && !isPlaceholderJobId(id)) return {job_id:id.trim()};
  for (const key of ["text","output","ui","data"]) {const found=jobRecord(value[key],depth+1);if(found)return found;}
  return null;
}

function rememberJob(node, value) {
  const record=jobRecord(value);
  if (!record) return null;
  node.dreamaxJobId=record.job_id;
  node.properties ||= {};
  // Minimal result metadata only: no API key, prompt, signed URL or provider ID.
  node.properties.dreamax_last_job=record;
  if (node.dreamaxJobDisplay) node.dreamaxJobDisplay.value=record.job_id;
  node.setDirtyCanvas?.(true,true);
  return record.job_id;
}

function resolveJob(node) {
  const typed=node.widgets?.find(w=>w.name==="job_id")?.value;
  const sources=[typeof typed==="string" && typed.trim() ? {job_id:typed.trim()} : null,
    node.dreamaxJobId ? {job_id:node.dreamaxJobId} : null,
    app.nodeOutputs?.[String(node.id)], node.properties?.dreamax_last_job,
    node.dreamaxResult?.value];
  for (const source of sources) {const id=rememberJob(node,source);if(id)return id;}
  return null;
}

async function recoverOutputFromHistory(node, expectedJobId="") {
  const graphId=node.graph?.id || app.graph?.id;
  if (!graphId || node.id==null) return null;
  // Local ComfyUI history only, never a provider call or a guessed latest job.
  const response=await api.fetchApi("/history?max_items=100");
  if(!response.ok)return null;
  const history=await response.json();
  const entries=Object.values(history || {}).filter(item=>item && Array.isArray(item.prompt))
    .sort((a,b)=>(Number(b.prompt[0]) || 0)-(Number(a.prompt[0]) || 0));
  for(const entry of entries){
    const workflow=entry.prompt[3]?.extra_pnginfo?.workflow;
    const source=entry.prompt[2]?.[String(node.id)];
    if(workflow?.id!==graphId || source?.class_type!==node.type)continue;
    const output=entry.outputs?.[String(node.id)];
    const record=jobRecord(output);
    if(!record || (expectedJobId && record.job_id!==expectedJobId))continue;
    rememberJob(node,output);
    return output;
  }
  return null;
}

async function recoverJobFromHistory(node) {
  const output=await recoverOutputFromHistory(node);
  return output ? rememberJob(node,output) : null;
}

function localPreviewFromOutput(output) {
  if(!output)return null;
  const direct=Array.isArray(output.images) ? output.images.filter(item=>item?.type==="output" && typeof item.filename==="string"
    && !/[\\/:]/.test(item.filename) && ![".",".."].includes(item.filename)
    && !/^(?:[\\/]|[A-Za-z]:)/.test(String(item.subfolder || ""))
    && !String(item.subfolder || "").split(/[\\/]/).includes("..")) : [];
  if(direct?.length)return {...output,images:direct};
  for(const text of Array.isArray(output.text) ? output.text : []){
    try{
      const data=JSON.parse(text);
      // All Kit downloads live in output/dreamax. Never use a provider URL here.
      const path=String(data.local_file_path || "");
      const match=path.match(/(?:^|[\\/])dreamax[\\/]+([A-Za-z0-9_-]+\.(mp4|webm|mov|m4v|mkv|png|jpe?g|webp|gif))$/i);
      if(!match)continue;
      const ui={...output,images:[{filename:match[1],subfolder:"dreamax",type:"output"}]};
      if(/^(mp4|webm|mov|m4v|mkv)$/i.test(match[2]))ui.animated=[true];
      return ui;
    }catch{}
  }
  return null;
}

async function previewExistingResult(node) {
  let cached=app.nodeOutputs?.[String(node.id)];
  const expected=resolveJob(node);
  if(expected && jobRecord(cached)?.job_id!==expected)cached=null;
  let ui=localPreviewFromOutput(cached);
  if(!ui){
    try{ui=localPreviewFromOutput(await recoverOutputFromHistory(node,expected || ""));}catch{}
  }
  if(!ui){showRuntimeStatus(node,"기존 결과의 로컬 미리보기 정보를 찾지 못했습니다. 새 생성하지 말고 작업 번호로 14번(영상)/15번(이미지) 복구 템플릿에서 다시 다운로드하세요.");return false;}
  const item=ui.images[0];
  const query=new URLSearchParams({filename:item.filename,subfolder:item.subfolder || "",type:"output"});
  try{
    const response=await api.fetchApi(`/view?${query}`,{method:"HEAD"});
    if(!response.ok)throw Error();
  }catch{showRuntimeStatus(node,"기존 결과 파일이 없거나 읽을 수 없습니다. 작업 번호로 복구 템플릿에서 다시 다운로드하세요. 생성 요청은 보내지 않았습니다.");return false;}
  // Use ComfyUI's normal output renderer; no /prompt call and no paid generation.
  if(typeof api.dispatchCustomEvent==="function")api.dispatchCustomEvent("executed",{node:String(node.id),display_node:String(node.id),output:ui});
  else node.onExecuted?.(ui);
  rememberJob(node,ui);
  return true;
}

function onDreamAXProgress(event) {
  const data = event.detail;
  if (!data || typeof data.node !== "string") return;
  const node = app.graph?.getNodeById(data.node);
  if (!node?.type?.startsWith("DreamAX")) return;
  if (data.stage === "submitting") node.dreamaxJobId = "";
  node.dreamaxJobId = data.job_id || node.dreamaxJobId || "";
  if (data.job_id) rememberJob(node,{job_id:data.job_id});
  const lines = [String(data.message || "작업 상태 확인 중")];
  if (node.dreamaxJobId) lines.push(`작업 번호: ${node.dreamaxJobId}`);
  if (["accepted", "pending", "processing", "rate_limited"].includes(data.stage)) lines.push("중지해도 서버 작업은 취소되지 않습니다. 작업 번호로 다시 조회할 수 있습니다.");
  showRuntimeStatus(node, lines.join("\n"));
}
api.addEventListener?.("dreamax.progress", onDreamAXProgress);
api.addEventListener?.("executed",event=>{
  const detail=event.detail;
  const node=app.graph?.getNodeById(detail?.display_node || detail?.node);
  if(node?.type?.startsWith("DreamAX"))rememberJob(node,detail?.output);
});
api.addEventListener?.("execution_error", event => {
  const node = app.graph?.getNodeById(event.detail?.node_id);
  if (!node?.type?.startsWith("DreamAX")) return;
  let message = String(event.detail?.exception_message || "작업 중 오류가 발생했습니다.");
  if (node.dreamaxJobId) message += `\n접수된 작업 번호: ${node.dreamaxJobId}\n기존 작업 복구 템플릿에서 먼저 확인하세요. 생성 템플릿 재실행은 새 과금이 될 수 있습니다.`;
  showRuntimeStatus(node, message);
});
api.addEventListener?.("execution_interrupted", event=>{
  const node=app.graph?.getNodeById(event.detail?.node_id);
  if (!node?.type?.startsWith("DreamAX")) return;
  showRuntimeStatus(node,`ComfyUI 실행/조회가 중지되었습니다. 이미 접수된 서버 작업은 취소되지 않습니다.\n${node.dreamaxJobId ? `작업 번호: ${node.dreamaxJobId}\n` : ""}09/14/15번 복구 템플릿이나 DreamAX 생성 기록에서 확인하세요. 서버 작업 취소는 13번 템플릿을 사용하세요.`);
});

const COLORS = {
  DreamAXConnection: ["#16324f", "#0d2238"],
  DreamAXModels: ["#16324f", "#0d2238"],
  DreamAXImageModelSelect: ["#235789", "#12324f"],
  DreamAXImageEditModelSelect: ["#235789", "#12324f"],
  DreamAXVideoModelSelect: ["#235789", "#12324f"],
  DreamAXVideoReferenceModelSelect: ["#235789", "#12324f"],
  DreamAXVideoFrameModelSelect: ["#235789", "#12324f"],
  DreamAXVideoEditModelSelect: ["#235789", "#12324f"],
  DreamAXVideoAudioModelSelect: ["#235789", "#12324f"],
  DreamAXModelOptions: ["#5b4b1f", "#31290f"],
  DreamAXUploadReference: ["#4b3a18", "#2c220e"],
  DreamAXImageReference: ["#4b3a18", "#2c220e"],
  DreamAXVideoReference: ["#4b3a18", "#2c220e"],
  DreamAXAudioReference: ["#4b3a18", "#2c220e"],
  DreamAXSubmitJob: ["#4c234f", "#2c132e"],
  DreamAXWaitJob: ["#21435a", "#132936"],
  DreamAXDownloadMedia: ["#1f4a3b", "#112b22"],
  DreamAXLoadImage: ["#1f4a3b", "#112b22"],
  DreamAXLoadVideo: ["#1f4a3b", "#112b22"],
  DreamAXQuickImage: ["#4c234f", "#2c132e"],
  DreamAXQuickVideo: ["#4c234f", "#2c132e"],
  DreamAXJobStatus: ["#21435a", "#132936"],
  DreamAXCancelJob: ["#713b30", "#3d211b"],
  DreamAXDraftEstimate: ["#21435a", "#132936"],
  DreamAXFinalizeDraft: ["#4c234f", "#2c132e"],
};

function modelArray(value) {
  if (Array.isArray(value)) return value;
  if (!value || typeof value !== "object") return [];
  for (const key of ["models", "items", "data", "results"]) {
    if (Array.isArray(value[key])) return value[key];
  }
  const values = Object.values(value);
  return values.every((item) => item && typeof item === "object") ? values : [];
}

function modelId(model) {
  return String(model?.model_id ?? model?.id ?? model?.code ?? "").trim();
}

function modelName(model) {
  return String(model?.display_name ?? model?.name ?? model?.model_name ?? modelId(model)).trim();
}

const MODEL_SELECTORS = {
  DreamAXImageModelSelect: { media: "image", references: false, excludeRequired: true },
  DreamAXImageEditModelSelect: { media: "image", references: true },
  DreamAXVideoModelSelect: { media: "video", references: false, excludeRequired: true },
  DreamAXVideoReferenceModelSelect: { media: "video", references: true },
  DreamAXVideoFrameModelSelect: { media: "video", references: true, bucket: "frame" },
  DreamAXVideoEditModelSelect: { media: "video", references: true, bucket: "video" },
  DreamAXVideoAudioModelSelect: { media: "video", references: true, bucket: "audio" },
};

function referenceRequired(value) {
  if (Array.isArray(value)) return value.some(referenceRequired);
  if (!value || typeof value !== "object") return false;
  if (["min_count", "minItems", "minimum"].some((key) => Number(value[key]) > 0)) return true;
  return Object.values(value).some(referenceRequired);
}

function supportsMedia(model, wanted) {
  const explicit = [model?.media_type, model?.output_type, model?.output_media_type,
    model?.model_type, model?.type, model?.modality, model?.category]
    .filter(Boolean).join(" ").toLowerCase();
  if (!explicit) return true;
  const hasImage = /image|이미지/.test(explicit);
  const hasVideo = /video|영상/.test(explicit);
  if (!hasImage && !hasVideo) return true;
  return wanted === "image" ? hasImage : hasVideo;
}

function connectionSettings(node) {
  const input = node.inputs?.find((item) => item.name === "connection");
  const link = input?.link != null ? app.graph.links[input.link] : null;
  const origin = link ? app.graph.getNodeById(link.origin_id) : null;
  if (!origin || origin.type !== "DreamAXConnection") return null;
  return {
    base_url: origin.widgets?.find((widget) => widget.name === "base_url")?.value,
    api_key_env: origin.widgets?.find((widget) => widget.name === "api_key_env")?.value,
  };
}

const OPTION_FIELDS = {
  aspect_ratio: ["ratio", "aspect_ratio"], resolution: ["resolution", "resolution_level"],
  duration_seconds: ["duration", "duration_seconds", "seconds"], fps: ["fps", "frame_rate"],
  seed: ["seed"], batch_count: ["batch_count", "n", "count"],
  audio: ["generate_audio", "with_audio", "audio"], negative_prompt: ["negative_prompt"],
  draft: ["draft"],
  mode: ["mode"], output_format: ["output_format"], quality: ["quality"],
  transparent_background: ["transparent_background"], web_search: ["web_search"],
  thinking_level: ["thinking_level"], width: ["width"], height: ["height"],
};

const OPTION_ORDER = ["aspect_ratio", "resolution", "duration_seconds", "fps", "seed", "batch_count",
  "audio", "negative_prompt", "mode", "output_format", "quality", "transparent_background",
  "web_search", "thinking_level", "width", "height", "extra_options_json", "draft"];
const NUMERIC_OPTIONS = {duration_seconds:[-1,60,0], fps:[0,120,0], seed:[-1,2147483647,-1],
  batch_count:[0,16,0], width:[0,16384,0], height:[0,16384,0]};

function restoreOptionValues(node, data) {
  const values = [...(data?.widgets_values || [])];
  // Legacy ComfyUI inserts a seed control widget that was absent in our JSON.
  if (values.length >= 19 && ["fixed","randomize","increment","decrement"].includes(values[5])) values.splice(5,1);
  const saved = data?.properties?.dreamax_widget_values;
  const named = saved && typeof saved === "object" ? saved
    : values.length >= 18 ? Object.fromEntries(OPTION_ORDER.map((name,i)=>[name,values[i]])) : null;
  const repairs = [];
  for (const widget of node.widgets || []) {
    if (!OPTION_ORDER.includes(widget.name)) continue;
    if (named && Object.hasOwn(named,widget.name)) widget.value=named[widget.name];
    if (typeof widget.value === "string" && widget.value.includes("\ufffd")) {
      widget.value=widget.name === "mode" ? "모델 자동" : "모델 기본값";
      repairs.push(FRIENDLY_WIDGET_LABELS[widget.name] || widget.name);
    }
    if (NUMERIC_OPTIONS[widget.name]) {
      const [low,high,fallback]=NUMERIC_OPTIONS[widget.name];
      if (typeof widget.value !== "number" || !Number.isFinite(widget.value)
          || !Number.isInteger(widget.value) || widget.value < low || widget.value > high) {
        repairs.push(`${FRIENDLY_WIDGET_LABELS[widget.name] || widget.name}: ${String(widget.value)} → ${fallback}`);
        widget.value=fallback;
      }
    }
  }
  if (repairs.length) showRuntimeStatus(node, `저장된 옵션 값에 오류가 있어 기본값으로 복원했습니다.\n${repairs.join("\n")}\n생성 전 옵션을 확인하세요. 이 복원 작업은 API를 호출하지 않습니다.`);
}

function showValidationErrors(response) {
  for (const [id, detail] of Object.entries(response?.node_errors || {})) {
    const node=app.graph?.getNodeById(id);
    if (!node?.type?.startsWith("DreamAX")) continue;
    const lines=["실행 전 입력 검증 실패 · 이 요청은 생성 단계에 진입하지 못했습니다."];
    for (const error of detail.errors || []) {
      const name=error.extra_info?.input_name;
      const label=FRIENDLY_WIDGET_LABELS[name] || name || "노드 입력";
      lines.push(`항목: ${label}${name ? ` (${name})` : ""}`);
      if (NUMERIC_OPTIONS[name]) {
        const [low,high,fallback]=NUMERIC_OPTIONS[name];
        lines.push(`현재 값: ${String(node.widgets?.find(w=>w.name===name)?.value)} · 허용: ${low}~${high} 정수 · 기본값: ${fallback}`);
      }
      lines.push(`원인: ${error.message || error.type || "입력 오류"}${error.details ? ` / ${error.details}` : ""}`);
    }
    lines.push("표시된 항목을 수정하세요. NaN이면 최신 템플릿을 다시 불러오거나 해당 숫자를 직접 입력하세요.");
    showRuntimeStatus(node,lines.join("\n"));
  }
}

const NEW_GENERATION_TYPES = new Set(["DreamAXQuickImage", "DreamAXQuickVideo", "DreamAXSubmitJob"]);
const PAID_TYPES = new Set([...NEW_GENERATION_TYPES, "DreamAXFinalizeDraft"]);
const preparedPrompts = new WeakSet();
let queuedConsent=null;
let queuedCancelConsent=null;

function nodesForExecution(data, options) {
  if (!data?.output) return [];
  const targets=options?.partialExecutionTargets;
  let active=null;
  if (Array.isArray(targets) && targets.length) {
    active=new Set();
    const visit=id=>{
      id=String(id);
      if (active.has(id)) return;
      active.add(id);
      for (const value of Object.values(data.output[id]?.inputs || {})) {
        if (Array.isArray(value) && value.length===2) visit(value[0]);
      }
    };
    targets.forEach(visit);
  }
  return Object.entries(data.output).filter(([id])=>!active || active.has(id));
}

function paidNodesForExecution(data,options) {
  return nodesForExecution(data,options).filter(([,node])=>PAID_TYPES.has(node.class_type));
}

function checkExecutionInputs(data,options) {
  const issues=[];
  const linked=value=>Array.isArray(value) && value.length===2;
  const present=value=>linked(value) || (typeof value==="string" && value.trim().length>0);
  const jobTypes=new Set(["DreamAXWaitJob","DreamAXJobStatus","DreamAXCancelJob","DreamAXDraftEstimate","DreamAXFinalizeDraft"]);
  for (const [id,node] of nodesForExecution(data,options)) {
    const kind=node.class_type;
    if (!kind?.startsWith("DreamAX")) continue;
    const input=node.inputs || {};
    const add=text=>issues.push({id,text});
    const referenceInput={DreamAXImageReference:"image",DreamAXVideoReference:"video",DreamAXAudioReference:"audio"}[kind];
    if ((PAID_TYPES.has(kind) || jobTypes.has(kind) || MODEL_SELECTORS[kind] || referenceInput
         || ["DreamAXModels","DreamAXUploadReference","DreamAXDownloadMedia"].includes(kind)) && !present(input.connection)) add("연결 설정 노드를 연결하세요.");
    if (referenceInput && !present(input[referenceInput])) add(`${referenceInput==="image" ? "이미지" : referenceInput==="video" ? "영상" : "오디오"} 원본 불러오기 노드를 연결하세요.`);
    if (kind==="DreamAXConnection") {
      try {const url=new URL(input.base_url);if(url.protocol!=="https:" || url.username || url.password || url.search || url.hash)throw Error();}
      catch {add("DreamAX API 주소에 올바른 HTTPS 주소를 입력하세요. 기본값은 https://dreamax.ai 입니다.");}
      if (typeof input.api_key_env!=="string" || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(input.api_key_env) || input.api_key_env.startsWith("dmx_")) add("API Key 값이 아닌 환경변수 이름을 입력하세요. 예: DREAMAX_API_KEY");
    }
    if (["DreamAXQuickImage","DreamAXQuickVideo"].includes(kind)) {
      if (!present(input.selected_model)) add("이미지/영상 모델 선택 노드를 연결하세요.");
      if (!present(input.params_json)) add("모델별 생성 옵션 노드를 연결하세요.");
      if (!present(input.prompt) && !linked(input.references)) add("프롬프트를 입력하거나 사용할 레퍼런스를 연결하세요.");
    }
    if (kind==="DreamAXSubmitJob" && !present(input.model_id)) add("고급 생성 노드의 모델 ID를 지정하세요. 기본 작업은 이미지/영상 생성 템플릿을 사용하세요.");
    if (jobTypes.has(kind) && (!present(input.job_id) || isPlaceholderJobId(input.job_id))) add("복구/조회할 실제 작업 번호를 입력하세요. REPLACE_WITH_JOB_ID는 예시 문구입니다. 생성 노드의 ‘작업 번호 복사’ 값을 붙여넣으세요.");
    if (kind==="DreamAXFinalizeDraft" && !linked(input.max_credit) && !(Number.isFinite(input.max_credit) && input.max_credit>0)) add("10번 템플릿에서 비용을 확인한 뒤 허용 최대 Credit을 0보다 크게 입력하세요. 지금은 최종 생성하지 않습니다.");
    if (kind==="DreamAXModelOptions") {
      for (const [name,[low,high]] of Object.entries(NUMERIC_OPTIONS)) {
        if (!Object.hasOwn(input,name) || linked(input[name])) continue;
        if (!Number.isInteger(input[name]) || input[name]<low || input[name]>high) add(`${FRIENDLY_WIDGET_LABELS[name]}: ${low}~${high} 범위의 정수를 입력하세요.`);
      }
    }
    for (const name of ["extra_options_json","params_json","references_json"]) {
      if (!Object.hasOwn(input,name) || linked(input[name])) continue;
      try {
        const value=JSON.parse(input[name]);
        if (name==="references_json" ? !Array.isArray(value) : !value || typeof value!=="object" || Array.isArray(value)) throw Error();
      } catch {add(`${FRIENDLY_WIDGET_LABELS[name] || name}: JSON 형식을 확인하세요. 기본값은 ${name==="references_json" ? "[]" : "{}"}입니다.`);}
    }
    if (MODEL_SELECTORS[kind] && (!present(input.model) || /불러오는 중|모델이 없습니다|다시 선택/.test(String(input.model)))) add("모델 목록을 불러온 뒤 사용할 모델을 선택하세요. 조회 실패라면 연결 설정부터 확인하세요.");
  }
  if (!issues.length) return true;
  for (const issue of issues) {
    const node=app.graph?.getNodeById(issue.id);
    if (node) showRuntimeStatus(node,`입력 확인 필요 · 실행 전\n${issue.text}\n실행 요청을 보내지 않았습니다.`);
  }
  window.alert(`DreamAX 입력 확인\n\n${issues.map(item=>`노드 ${item.id}: ${item.text}`).join("\n")}\n\n입력을 수정한 뒤 다시 실행하세요. 실행 요청은 보내지 않았습니다.`);
  return false;
}

function confirmServerCancellation(data,options) {
  const nodes=nodesForExecution(data,options).filter(([,node])=>node.class_type==="DreamAXCancelJob");
  const unchecked=nodes.filter(([id,node])=>node.inputs?.confirm_cancel!==true && !queuedCancelConsent?.has(id));
  if (!unchecked.length) return true;
  const jobs=unchecked.map(([,node])=>typeof node.inputs?.job_id==="string" ? node.inputs.job_id : "연결된 작업 번호").join("\n");
  const accepted=window.confirm(`서버 작업 취소 요청\n\n기존 서버 작업 ${unchecked.length}건의 취소를 요청합니다.\n${jobs}\nComfyUI 실행 중지와는 다르며 취소·환불 확정은 작업 상태를 다시 확인해야 합니다.\n\n계속하시겠습니까?`);
  if (!accepted) {
    for (const [id] of unchecked) {
      const node=app.graph?.getNodeById(id);
      if (node) showRuntimeStatus(node,"취소 요청을 철회했습니다. 서버 작업은 변경하지 않았습니다.");
    }
  }
  return accepted;
}

function confirmPaidExecution(paid, executionCount=1) {
  const unchecked=paid.filter(([id,node])=>node.inputs?.confirm_credit_charge !== true && !queuedConsent?.has(id));
  if (unchecked.length) {
    const batch=Number.isInteger(executionCount) && executionCount>1 ? `\n주의: ${executionCount}회 배치 실행입니다. 각 회차의 새 생성에 Credit이 차감됩니다.` : "";
    const accepted=window.confirm(`DreamAX 유료 생성 확인\n\n과금 동의가 꺼져 있는 생성 노드가 ${unchecked.length}개 있습니다.${batch}\n이번 실행에는 실제 Credit이 차감됩니다. 일반 생성의 예상 Credit은 현재 표시되지 않습니다.\n확인하면 이번 실행에만 동의하여 진행하고, 취소하면 실행 요청을 보내지 않습니다.\n\n진행하시겠습니까?`);
    if (!accepted) {
      for (const [id] of paid) {
        const node=app.graph?.getNodeById(id);
        if (node) showRuntimeStatus(node,"실행 전 취소 · 생성 요청을 보내지 않았으며 Credit도 차감되지 않았습니다.");
      }
      return false;
    }
  }
  return true;
}

function prepareGenerationPrompt(data, options) {
  if (!data?.output || preparedPrompts.has(data)) return true;
  if (!checkExecutionInputs(data,options)) return "input_required";
  if (!confirmServerCancellation(data,options)) return false;
  const paid=paidNodesForExecution(data,options);
  if (!confirmPaidExecution(paid)) return false;
  for (const [id,request] of paid) {
    request.inputs ||= {};
    // Popup approval applies to this queue entry, not saved checkbox settings.
    if (request.inputs.confirm_credit_charge !== true) request.inputs.confirm_credit_charge=true;
    if (NEW_GENERATION_TYPES.has(request.class_type)) {
      request.inputs.run_id=`generation-${crypto.randomUUID()}`;
      const node=app.graph?.getNodeById(id);
      if (node) {
        node.dreamaxJobId="";
        showRuntimeStatus(node,"새 생성 요청을 준비했습니다. 실행마다 새 결과가 생성되며 Credit이 차감됩니다.\n이전 작업을 확인하려면 기존 작업 복구 템플릿을 사용하세요.");
      }
    }
  }
  for (const [,request] of nodesForExecution(data,options)) {
    if (request.class_type==="DreamAXCancelJob") request.inputs.confirm_cancel=true;
  }
  preparedPrompts.add(data);
  return true;
}

// Cancel before entering ComfyUI's queue loop: no exception, failed-job UI,
// afterQueued callbacks, queue counters, or promptQueued success notifications.
if (typeof app.queuePrompt === "function" && typeof app.graphToPrompt === "function" && !app.__dreamaxAppQueuePatched) {
  const queue=app.queuePrompt.bind(app);
  let pending=Promise.resolve();
  app.queuePrompt=function(...args){
    const run=async()=>{
      const preview=await app.graphToPrompt(app.rootGraph || app.graph);
      const options={partialExecutionTargets:args[2]};
      if (!checkExecutionInputs(preview,options) || !confirmServerCancellation(preview,options)) return false;
      const paid=paidNodesForExecution(preview,options);
      if (!confirmPaidExecution(paid,args[1])) return false;
      queuedConsent=new Set(paid.map(([id])=>id));
      queuedCancelConsent=new Set(nodesForExecution(preview,options).filter(([,node])=>node.class_type==="DreamAXCancelJob").map(([id])=>id));
      try { return await queue(...args); }
      finally { queuedConsent=null; queuedCancelConsent=null; }
    };
    // ComfyUI also serializes queue building. Keep approval scoped to one action.
    const result=pending.then(run);
    pending=result.catch(()=>{});
    return result;
  };
  app.__dreamaxAppQueuePatched=true;
}

function hideInternalRunId(node) {
  const widget=node.widgets?.find(w=>w.name==="run_id");
  if (!widget) return;
  widget.hidden=true;
  widget.type="converted-widget";
  widget.computeSize=()=>[0,-4];
  if (widget.inputEl) widget.inputEl.style.display="none";
}

// Preserve ComfyUI's normal error panel; add actionable details on DreamAX nodes.
if (typeof api.queuePrompt === "function" && !api.__dreamaxValidationPatched) {
  const queue=api.queuePrompt.bind(api);
  api.queuePrompt=async function(...args){
    try {
      const ready=prepareGenerationPrompt(args[1],args[2]);
      if (ready!==true) return {dreamax_not_queued:true,dreamax_cancelled:ready===false};
      const result=await queue(...args); showValidationErrors(result); return result;
    }
    catch(error){ showValidationErrors(error.response); throw error; }
  };
  api.__dreamaxValidationPatched=true;
}

function inputFieldNames(model) {
  const fields = model?.input_schema?.fields;
  return new Set(Array.isArray(fields) ? fields.map((field) => field?.key).filter(Boolean) : []);
}

function isSeedance25(model) {
  return /seedance[ _-]*2[. _-]*5(?:\D|$)/i.test([model?.name, model?.display_name, model?.model_name, model?.code].filter(Boolean).join(" "));
}

function isVideoEdit(value) {
  return ["edit", "video_edit", "video_editing"].includes(String(value).toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, ""));
}

function selectedModelFromOptions(node) {
  const input = node.inputs?.find((item) => item.name === "selected_model");
  const link = input?.link != null ? app.graph.links[input.link] : null;
  const selector = link ? app.graph.getNodeById(link.origin_id) : null;
  const selectedName = selector?.widgets?.find((item) => item.name === "model")?.value;
  return selector?.dreamaxModels?.find((model) => modelName(model) === selectedName);
}

function updateOptionVisibility(node) {
  const model = selectedModelFromOptions(node);
  if (!model) {
    if (node.dreamaxOptionsStatus) node.dreamaxOptionsStatus.value="먼저 사용할 모델을 선택하세요. 이전 옵션은 보관되지만 선택 모델을 확인하기 전에는 생성하지 않습니다.";
    return;
  }
  const fields = inputFieldNames(model);
  const resets=[];
  for (const widget of node.widgets || []) {
    if (!OPTION_FIELDS[widget.name]) continue;
    const previous=widget.value;
    const definitions = model.input_schema?.fields || [];
    const field = definitions.find(item => OPTION_FIELDS[widget.name].includes(item.key));
    widget.hidden = !field;
    if (widget.type === "combo") {
      const defaults = widget.name === "mode" ? "모델 자동" : "모델 기본값";
      if (!widget.dreamaxOriginalChoices) widget.dreamaxOriginalChoices = [...(widget.options?.values || [])];
      const boolField = ["audio", "transparent_background", "web_search", "draft"].includes(widget.name);
      const options = Array.isArray(field?.options) ? field.options.filter(v => ["string", "number"].includes(typeof v)) : [];
      widget.options.values = !field ? [defaults] : boolField ? [defaults, "사용", "사용 안 함"]
        : options.length ? [defaults, ...options.map(String)] : widget.dreamaxOriginalChoices;
      if (!widget.options.values.includes(widget.value)) widget.value = defaults;
    } else if (!field) {
      widget.value = widget.name === "seed" ? -1 : widget.name === "negative_prompt" ? "" : 0;
    } else if (widget.type === "number" && widget.name !== "seed") {
      // Do not change the serialized input schema. Reset invalid old model values only.
      const sentinel = widget.name === "duration_seconds" && widget.value === -1 && isSeedance25(model);
      if (!sentinel && widget.value !== 0 && ((field.min != null && widget.value < field.min) || (field.max != null && widget.value > field.max))) widget.value = 0;
    }
    if (widget.value!==previous) resets.push(FRIENDLY_WIDGET_LABELS[widget.name] || widget.name);
  }
  const edit = isSeedance25(model) && isVideoEdit(node.widgets?.find(w => w.name === "mode")?.value);
  if (edit) {
    const ratio = node.widgets?.find(w => w.name === "aspect_ratio");
    if (ratio?.options?.values?.includes("adaptive")) ratio.value = "adaptive";
    const duration = node.widgets?.find(w => w.name === "duration_seconds");
    if (duration && fields.has("duration")) duration.value = -1;
  }
  if (node.dreamaxOptionsStatus) {
    node.dreamaxOptionsStatus.value = edit ? "Video Edit: 입력 영상 비율·길이 사용 (adaptive / -1). 편집 원본 4~30초."
      : `${modelName(model)} 지원 옵션: ${Object.entries(OPTION_FIELDS).filter(([,keys])=>keys.some(key=>fields.has(key))).map(([name])=>FRIENDLY_WIDGET_LABELS[name] || name).join(", ") || "기본값만 사용"}\n숫자 0: 모델 기본값 · Seed -1: 미지정`;
    if (resets.length) node.dreamaxOptionsStatus.value+=`\n모델 조건에 맞게 기본값으로 변경한 항목: ${resets.join(", ")}`;
  }
  resizeWithoutNarrowing(node);
  node.setDirtyCanvas(true, true);
}

function refreshLinkedOptions(selector) {
  for (const linkId of selector.outputs?.[0]?.links || []) {
    const link = app.graph.links[linkId];
    const target = link ? app.graph.getNodeById(link.target_id) : null;
    if (target?.type === "DreamAXModelOptions") updateOptionVisibility(target);
  }
}

function updateModelChoices(node) {
  const selector = MODEL_SELECTORS[node.type];
  const media = selector.media;
  const widget = node.widgets?.find((item) => item.name === "model");
  if (!widget || !node.dreamaxModels) return;
  const values = node.dreamaxModels
    .filter((model) => model?.is_active !== false && modelId(model) && supportsMedia(model, media)
      && (!model.category || model.category === "generation")
      && (!selector.references || (model.reference_schema && Object.keys(model.reference_schema).length))
      && (!selector.bucket || model.reference_schema?.[selector.bucket])
      && (!selector.excludeRequired || !referenceRequired(model.reference_schema)))
    .map((model) => modelName(model));
  const previous=node.dreamaxPreferredModel || widget.value;
  const placeholder=!previous || /불러오는 중|모델이 없습니다|다시 선택/.test(String(previous));
  if (!placeholder) node.dreamaxPreferredModel=previous;
  widget.options.values = values.length ? values : ["선택한 유형의 모델이 없습니다"];
  node.dreamaxModelSelectionLost=!!(values.length && !values.includes(previous) && !placeholder);
  if (node.dreamaxModelSelectionLost) {
    widget.options.values=["이전 선택 모델 사용 불가 · 다시 선택",...values];
    widget.value=widget.options.values[0];
  } else if (!widget.options.values.includes(widget.value)) widget.value = values.includes(previous) ? previous : widget.options.values[0];
  if (values.includes(widget.value)) node.dreamaxPreferredModel=widget.value;
  updateModelStatus(node);
  refreshLinkedOptions(node);
  node.setDirtyCanvas(true, true);
}

function updateModelStatus(node) {
  const widget = node.widgets?.find((item) => item.name === "model");
  const selected = node.dreamaxModels?.find((model) => modelName(model) === widget?.value);
  if (!selected || !node.dreamaxModelStatus) return;
  const reference = selected.reference_schema;
  const hasReferences = reference && (Array.isArray(reference) ? reference.length : Object.keys(reference).length);
  node.dreamaxModelStatus.value = hasReferences
    ? "선택한 모델은 레퍼런스 입력을 지원합니다. 편집·I2V Kit에서는 레퍼런스 노드를 연결하세요."
    : "선택한 모델의 생성 옵션은 다음 단계에서 자동 검증됩니다.";
}

async function refreshModels(node) {
  const revision = node.dreamaxRefreshRevision = (node.dreamaxRefreshRevision || 0) + 1;
  const settings = connectionSettings(node);
  if (!settings?.base_url || !settings?.api_key_env) {
    node.dreamaxModelStatus.value = "연결 설정 노드를 먼저 연결하세요.";
    return;
  }
  node.dreamaxModelStatus.value = "모델 목록을 불러오는 중입니다…";
  node.setDirtyCanvas(true, true);
  try {
    settings.media_type = MODEL_SELECTORS[node.type].media;
    settings.project_id = node.widgets?.find(w => w.name === "project_id")?.value || "";
    const response = await api.fetchApi("/dreamax/api/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(settings),
    });
    const payload = await response.json();
    if (revision !== node.dreamaxRefreshRevision) return;
    if (!response.ok) throw new Error(payload.error || `HTTP ${response.status}`);
    node.dreamaxModels = modelArray(payload.models);
    updateModelChoices(node);
    const count = node.dreamaxModels.filter((model) =>
      model?.is_active !== false && modelId(model)
      && (!model.category || model.category === "generation")
      && supportsMedia(model, MODEL_SELECTORS[node.type].media)
      && (!MODEL_SELECTORS[node.type].references || (model.reference_schema && Object.keys(model.reference_schema).length))
      && (!MODEL_SELECTORS[node.type].bucket || model.reference_schema?.[MODEL_SELECTORS[node.type].bucket])
      && (!MODEL_SELECTORS[node.type].excludeRequired || !referenceRequired(model.reference_schema))).length;
    node.dreamaxModelStatus.value = node.dreamaxModelSelectionLost
      ? "이전에 선택한 모델을 사용할 수 없습니다. 비용·옵션이 바뀔 수 있어 자동 변경하지 않았습니다. 모델을 다시 선택하세요."
      : count ? `사용 가능한 ${MODEL_SELECTORS[node.type].media === "image" ? "이미지" : "영상"} 모델 ${count}개를 조회했습니다.`
        : "이 작업 유형/프로젝트에서 사용할 수 있는 모델이 없습니다. 프로젝트·권한·템플릿 종류를 확인하세요.";
  } catch (error) {
    if (revision !== node.dreamaxRefreshRevision) return;
    node.dreamaxModels = [];
    updateModelChoices(node);
    node.dreamaxModelStatus.value = `조회 실패: ${error.message}`;
  }
  node.setDirtyCanvas(true, true);
}

function summarize(value, nodeName) {
  const text = String(value);
  try {
    const data = JSON.parse(text);
    if (typeof data?.estimated_credit === "number") return `1080p 최종 생성 예상: ${data.estimated_credit} Credit\nDraft 비용과 별도이며 차액 결제가 아닙니다.`;
    if (Array.isArray(data)) return `✅ 사용 가능한 모델 ${data.length}개를 조회했습니다.`;
    if (data?.job_id && !data?.status) return `${nodeName==="DreamAXCancelJob" ? "취소 요청을 전달했습니다. 취소·환불 확정은 작업 상태에서 확인하세요." : "✅ 생성 요청이 접수되었습니다."}\n작업 번호: ${data.job_id}${data.comfyui_warning ? `\n안내: ${data.comfyui_warning}` : ""}`;
    if (data?.status) {
      if (data.status === "uploaded") {
        return `✅ ${{video:"영상",image:"이미지",audio:"오디오"}[data.media_type] || "미디어"} 레퍼런스 등록 완료\n역할: ${data.role}\n현재 레퍼런스: ${data.reference_count}개`;
      }
      const icons = { completed: "✅", partial: "⚠️", failed: "❌", cancelled: "⏹️", processing: "⏳", pending: "⏳" };
      const mediaCount = Array.isArray(data.media) ? data.media.filter(Boolean).length : 0;
      const credit = data.credit_charged ?? data.credits_charged;
      const states={completed:"완료",partial:"일부 완료",failed:"생성 실패",cancelled:"취소됨",pending:"대기 중",processing:"처리 중"};
      const lines = [`${icons[data.status] || "ℹ️"} 작업 상태: ${states[data.status] || data.status}`];
      if (nodeName==="DreamAXCancelJob") lines.push(data.comfyui_cancel_sent===false
        ? "이미 종료된 작업입니다. 서버 취소 요청은 보내지 않았습니다."
        : "서버에 취소 요청을 전달했습니다. 취소·환불이 확정됐는지는 작업 상태 조회에서 확인하세요.");
      if (data.job_id) lines.push(`작업 번호: ${data.job_id}`);
      if (data.request_reused === true || data.comfyui_reused === true) lines.push("기존 작업 결과를 다시 확인했습니다. 이번 실행에서 새 생성 POST는 보내지 않았습니다.");
      const resultCount = data.result_count ?? mediaCount;
      if (resultCount) lines.push(`완료 결과: ${resultCount}개`);
      if (resultCount > (data.preview_count || resultCount)) lines.push(`기본 미리보기 ${data.preview_count}개. 다른 결과는 복구 템플릿의 결과 순서(media_index)로 확인하세요.`);
      if (credit != null) lines.push(`차감 Credit: ${credit}`);
      if (data.credit_refunded) lines.push(`환불 Credit: ${data.credit_refunded}`);
      if (data.refund_pending) lines.push("환불 확정 대기 중입니다. 나중에 작업 상태를 다시 확인하세요.");
      if (Array.isArray(data.failure_reasons) && data.failure_reasons.length) lines.push(`실패 사유: ${data.failure_reasons.map(item=>typeof item==="object" ? item.message || item.detail || item.code || JSON.stringify(item) : item).join(", ")}`);
      if (data.comfyui_warning) lines.push(`안내: ${data.comfyui_warning}`);
      if (data.local_file_path) lines.push(`저장 위치: ${data.local_file_path}`);
      return lines.join("\n");
    }
    if (data?.applied_options) {
      const keys = Object.keys(data.applied_options);
      return `✅ 모델별 옵션 확인 완료\n적용 옵션: ${keys.length ? keys.join(", ") : "모델 기본값"}`;
    }
    if (data?.reference_id) return `✅ 레퍼런스 업로드가 완료되었습니다.\nReference ID: ${data.reference_id}\n\n${text}`;
  } catch (_) {
    if (nodeName === "DreamAXDownloadMedia") return `✅ 결과 파일을 저장했습니다.\n${text}`;
  }
  return text;
}

const FRIENDLY_WIDGET_LABELS = {
  base_url: "DreamAX API 주소",
  api_key_env: "API Key 환경변수",
  model: "사용할 모델",
  prompt: "프롬프트",
  params_json: "고급 옵션 (선택 · JSON)",
  references_json: "레퍼런스 설정 (선택 · JSON)",
  run_id: "내부 실행 번호 (자동)",
  confirm_credit_charge: "Credit 차감 후 생성",
  job_id: "작업 번호",
  timeout_seconds: "최대 대기 시간(초)",
  poll_seconds: "상태 확인 간격(초)",
  aspect_ratio: "화면 비율",
  resolution: "해상도",
  duration_seconds: "영상 길이(초)",
  fps: "프레임 속도",
  seed: "Seed (-1: 미지정)",
  batch_count: "생성 개수 (0: 기본값)",
  audio: "오디오 생성",
  negative_prompt: "제외 프롬프트",
  mode: "작업 모드",
  output_format: "출력 형식",
  quality: "품질",
  transparent_background: "투명 배경",
  web_search: "웹 검색",
  thinking_level: "추론 수준",
  draft: "Draft 초안 모드 (최종 생성 별도 과금)",
  width: "사용자 지정 너비",
  height: "사용자 지정 높이",
  extra_options_json: "모델 전용 추가 옵션 (고급)",
  target_media_type: "사용할 작업 유형",
  role: "레퍼런스 역할",
  project_id: "프로젝트 ID (선택)",
  max_credit: "1080p 허용 최대 Credit (0: 실행 안 함)",
  confirm_cancel: "이 작업 취소에 동의",
  media_index: "결과 순서 (0: 첫 번째)",
  local_file_path: "로컬 파일 경로",
};

function applyFriendlyLabels(node) {
  for (const widget of node.widgets || []) {
    if (FRIENDLY_WIDGET_LABELS[widget.name]) widget.label = FRIENDLY_WIDGET_LABELS[widget.name];
  }
}

app.registerExtension({
  name: "DreamAX.CustomerUX",
  setup() {
    app.ui?.settings?.addSetting({
      id:"DreamAX.Authentication.Manage", name:"DreamAX API Key 등록 / 삭제", defaultValue:null,
      category:["DreamAX","API Key","키 관리"],
      type: () => {
        const button=document.createElement("button");
        button.textContent="등록 / 변경 / 삭제";button.type="button";
        button.style.cssText="padding:8px 12px;border:1px solid #666;border-radius:6px;background:#333;color:#eee;cursor:pointer;";
        button.onclick=()=>manageDreamAXCredential();return button;
      }
    });
  },
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (!nodeData.name.startsWith("DreamAX")) return;
    const originalCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      originalCreated?.apply(this, arguments);
      applyFriendlyLabels(this);
      const colors = COLORS[nodeData.name];
      if (colors) [this.color, this.bgcolor] = colors;
      if (nodeData.name === "DreamAXConnection") {
        const keyManager=this.addWidget("button","API Key 등록 / 변경",null,()=>manageDreamAXCredential());
        if(keyManager?.options)keyManager.options.serialize=false;
        const arrange=this.addWidget("button","배치 정리 (입력 유지)",null,()=>{
          const ok=arrangeTemplateGraph(this.graph || app.graph);
          showRuntimeStatus(this,ok ? "노드와 그룹을 현재 크기에 맞춰 정렬했습니다. 프롬프트·레퍼런스·옵션은 변경하지 않았고 생성은 실행하지 않았습니다."
            : "이 버튼은 기본 DreamAX 템플릿의 배치만 정리합니다. 다른 사용자 정의 노드가 있는 워크플로우는 자동 변경하지 않았습니다.");
        });
        arrange.serializeValue=()=>undefined;
        const button = this.addWidget("button", "연결·인증 확인 (생성 안 함)", null, async () => {
          showRuntimeStatus(this, "연결 확인 중입니다. 생성 요청은 보내지 않습니다.");
          try {
            const response = await api.fetchApi("/dreamax/api/check", {method:"POST", headers:{"Content-Type":"application/json"},
              body:JSON.stringify({base_url:this.widgets?.find(w=>w.name==="base_url")?.value,
                                   api_key_env:this.widgets?.find(w=>w.name==="api_key_env")?.value})});
            const result = await response.json();
            if (!response.ok) throw new Error(result.error || `HTTP ${response.status}`);
            showRuntimeStatus(this, result.message);
          } catch(error) { showRuntimeStatus(this, `연결 확인 실패: ${error.message}`); }
        });
        button.serializeValue = () => undefined;
        for (const widget of this.widgets || []) {
          if (!["base_url", "api_key_env"].includes(widget.name)) continue;
          const previous = widget.callback;
          widget.callback = value => {
            previous?.call(widget, value);
            showRuntimeStatus(this, "연결 설정이 바뀌었습니다. 연결 확인 후 모델을 다시 선택하세요.");
            for (const id of this.outputs?.[0]?.links || []) {
              const link = app.graph.links[id]; const selector = link && app.graph.getNodeById(link.target_id);
              if (selector && MODEL_SELECTORS[selector.type]) refreshModels(selector);
            }
          };
        }
      }
      if (NEW_GENERATION_TYPES.has(nodeData.name)) hideInternalRunId(this);
      if (PAID_TYPES.has(nodeData.name) || ["DreamAXWaitJob","DreamAXJobStatus","DreamAXCancelJob","DreamAXDraftEstimate"].includes(nodeData.name)) {
        this.dreamaxJobDisplay=this.addWidget("text","최근 접수 작업 번호","생성 접수 후 표시됩니다.",()=>{}, {serialize:false});
        this.dreamaxJobDisplay.serializeValue=()=>undefined;
        if(this.dreamaxJobDisplay.inputEl)this.dreamaxJobDisplay.inputEl.readOnly=true;
        const copy=this.addWidget("button","작업 번호 복사",null,async()=>{
          let id=resolveJob(this);
          if(!id){
            showRuntimeStatus(this,"현재 워크플로우의 로컬 실행 기록에서 작업 번호를 확인하고 있습니다. 새 생성은 실행하지 않습니다.");
            try{id=await recoverJobFromHistory(this);}catch{}
          }
          if (!id) {showRuntimeStatus(this,"이 노드에서 확인할 수 있는 작업 번호가 없습니다. 새 생성으로 확인하지 마세요.\n이미 완료된 작업은 DreamAX 생성 기록이나 ComfyUI output/dreamax/receipts 폴더의 영수증에서 job_id를 확인해 복구 템플릿에 입력하세요.");return;}
          try {
            await navigator.clipboard.writeText(id);
            showRuntimeStatus(this,`작업 번호를 복사했습니다: ${id}\n조회/복구 템플릿에 붙여넣으세요. 새 생성은 실행하지 않았습니다.`);
          } catch {showRuntimeStatus(this,`클립보드 접근이 허용되지 않습니다. 아래 작업 번호를 직접 복사하세요.\n${id}`);}
        });
        copy.serializeValue=()=>undefined;
        const preview=this.addWidget("button","최근 결과 미리보기 (재생성 없음)",null,async()=>{
          await previewExistingResult(this);
        });
        preview.serializeValue=()=>undefined;
      }
      if (MODEL_SELECTORS[nodeData.name]) {
        const project = this.widgets?.find(w => w.name === "project_id");
        if (project) { const callback = project.callback; project.callback = value => { callback?.call(project, value); refreshModels(this); }; }
        const refresh = this.addWidget("button", "모델 목록 새로고침", null, () => refreshModels(this));
        refresh.serializeValue = () => undefined;
        this.dreamaxModelStatus = this.addWidget("text", "조회 상태", "새로고침 버튼을 눌러 주세요.", () => {},
          { multiline: false, serialize: false });
        this.dreamaxModelStatus.serializeValue = () => undefined;
        if (this.dreamaxModelStatus.inputEl) this.dreamaxModelStatus.inputEl.readOnly = true;
        const modelWidget = this.widgets?.find((item) => item.name === "model");
        const originalCallback = modelWidget?.callback;
        if (modelWidget) modelWidget.callback = (value) => {
          originalCallback?.call(modelWidget, value);
          if (this.dreamaxModels?.some(model=>modelName(model)===value)) {
            this.dreamaxPreferredModel=value;
            this.dreamaxModelSelectionLost=false;
          }
          updateModelStatus(this);
          refreshLinkedOptions(this);
        };
      }
      if (nodeData.name === "DreamAXModelOptions") {
        for (const widget of this.widgets || []) {
          if (!NUMERIC_OPTIONS[widget.name]) continue;
          const previous=widget.callback;
          widget.callback=value=>{
            previous?.call(widget,value);
            const [low,high,fallback]=NUMERIC_OPTIONS[widget.name];
            if (typeof value !== "number" || !Number.isFinite(value) || !Number.isInteger(value) || value<low || value>high) {
              widget.value=fallback;
              showRuntimeStatus(this, `입력 오류: ${FRIENDLY_WIDGET_LABELS[widget.name] || widget.name} (${widget.name})\n입력값: ${String(value)}\n${low}~${high} 범위의 정수를 입력하세요. 기본값 ${fallback}로 복원했습니다.\n생성 요청 전 값을 다시 확인하세요.`);
            }
          };
        }
        const mode = this.widgets?.find(w => w.name === "mode");
        if (mode) { const callback = mode.callback; mode.callback = value => { callback?.call(mode, value); updateOptionVisibility(this); }; }
        this.dreamaxOptionsStatus = this.addWidget("text", "선택 모델 지원 옵션", "모델 선택 후 자동 정리됩니다.", () => {},
          { multiline: true, serialize: false });
        this.dreamaxOptionsStatus.serializeValue = () => undefined;
        if (this.dreamaxOptionsStatus.inputEl) this.dreamaxOptionsStatus.inputEl.readOnly = true;
      }
    };
    if (nodeData.name === "DreamAXModelOptions") {
      const configured=nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure=function(data){
        configured?.apply(this,arguments);
        restoreOptionValues(this,data);
      };
      const serialized=nodeType.prototype.onSerialize;
      nodeType.prototype.onSerialize=function(data){
        serialized?.apply(this,arguments);
        data.properties ||= {};
        data.properties.dreamax_widget_values=Object.fromEntries((this.widgets || [])
          .filter(w=>OPTION_ORDER.includes(w.name)).map(w=>[w.name,w.value]));
      };
    }
    if (NEW_GENERATION_TYPES.has(nodeData.name)) {
      const configured=nodeType.prototype.onConfigure;
      nodeType.prototype.onConfigure=function(data){
        configured?.apply(this,arguments);
        const named=data?.properties?.dreamax_generation_inputs || data?.widgets_values_named || {};
        for (const widget of this.widgets || []) {
          if (widget.name==="prompt" && typeof named.prompt==="string") widget.value=named.prompt;
          if (widget.name==="run_id") widget.value="auto";
          if (widget.name==="confirm_credit_charge") widget.value=(Object.hasOwn(named,"confirm_credit_charge") ? named.confirm_credit_charge : widget.value) === true;
        }
        hideInternalRunId(this);
      };
      const serialized=nodeType.prototype.onSerialize;
      nodeType.prototype.onSerialize=function(data){
        serialized?.apply(this,arguments);
        data.properties ||= {};
        data.properties.dreamax_generation_inputs=Object.fromEntries((this.widgets || [])
          .filter(w=>["prompt","confirm_credit_charge"].includes(w.name)).map(w=>[w.name,w.value]));
      };
    }
    const restore=nodeType.prototype.onConfigure;
    nodeType.prototype.onConfigure=function(data){
      restore?.apply(this,arguments);
      if(!rememberJob(this,data?.properties?.dreamax_last_job)) rememberJob(this,data?.widgets_values_named?.["실행 상태 / 안내"]);
    };
    const serialize=nodeType.prototype.onSerialize;
    nodeType.prototype.onSerialize=function(data){
      serialize?.apply(this,arguments);
      const record=jobRecord(this.properties?.dreamax_last_job);
      if(record){data.properties ||= {};data.properties.dreamax_last_job=record;}
    };
    const original = nodeType.prototype.onExecuted;
    nodeType.prototype.onExecuted = function (message) {
      original?.apply(this, arguments);
      rememberJob(this,message);
      if (!message?.text) return;
      showRuntimeStatus(this, message.text.map((value) => summarize(value, nodeData.name)).join("\n"));
    };
  },
  async nodeCreated(node) {
    const resized=node.onResize;
    node.onResize=function(){
      resized?.apply(this,arguments);
      const graph=this.graph;
      if(!graph?.dreamaxLayoutManaged || graph.dreamaxArranging)return;
      clearTimeout(graph.dreamaxLayoutTimer);
      graph.dreamaxLayoutTimer=setTimeout(()=>arrangeTemplateGraph(graph),100);
    };
    if (!MODEL_SELECTORS[node.type]) return;
    const previous = node.onConnectionsChange;
    node.onConnectionsChange = function () {
      previous?.apply(this, arguments);
      clearTimeout(this.dreamaxRefreshTimer);
      this.dreamaxRefreshTimer = setTimeout(() => refreshModels(this), 150);
    };
  },
  async afterConfigureGraph() {
    const graph=app.graph;
    const selectors = graph?._nodes?.filter((node) => MODEL_SELECTORS[node.type]) || [];
    for (const node of selectors) await refreshModels(node);
    for (const node of graph?._nodes?.filter((item) => item.type === "DreamAXModelOptions") || []) {
      updateOptionVisibility(node);
    }
    if(app.graph===graph && graph?.extra?.dreamax_layout===2)arrangeTemplateGraph(graph);
  },
});
