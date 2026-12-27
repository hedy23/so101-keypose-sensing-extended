"""One isolated, tool-free Codex session per episode, with bounded context."""
import base64, datetime, hashlib, json, os, subprocess, threading, time
from pathlib import Path
from model_profile import MODEL, EFFORT, cli_path

MAX_BLOCK=8
def compact(o):return json.dumps(o,ensure_ascii=False,allow_nan=False,separators=(",",":"))

def incremental(prompt,images):
    latest=json.loads(prompt)["latest_observation"]
    selected=[]
    def visit(x):
        if isinstance(x,list):
            for v in x:visit(v)
        elif isinstance(x,dict):
            for k,v in x.items():
                if k=="attachment":
                    selected.append(images[v-1])
                    x[k]=len(selected)
                else:visit(v)
    visit(latest)
    return compact({"latest_observation":latest}),selected

class Session:
    def __init__(self,work,exe=None):
        self.work=Path(work)
        self.seq=self.count=0
        self.proc=subprocess.Popen([exe or cli_path(),"app-server","--stdio","--forced-login-method","chatgpt",
            "-c",'model_reasoning_effort="ultra"',"-c",'web_search="disabled"',
            "--disable","shell_tool","--disable","multi_agent","--disable","multi_agent_v2",
            "--disable","plugins","--disable","view_image","--disable","sleep_tool"],
            cwd=self.work,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            encoding="utf-8",env={k:v for k,v in os.environ.items() if k not in ("OPENAI_API_KEY","CODEX_API_KEY")},
            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        try:
            self.rpc("initialize",{"clientInfo":{"name":"so101_bench","title":"SO-101 evaluation","version":"2.0"},
                       "capabilities":{"experimentalApi":True}})
            self.send({"method":"initialized","params":{}})
            r=self.rpc("thread/start",{"ephemeral":True,"isolatedDynamicTools":True,"dynamicTools":[],
                    "baseInstructions":"You are a closed-loop MuJoCo robot policy. Only use the supplied observations.",
                    "developerInstructions":"Return one JSON action conforming to the response schema. Never use tools.",
                    "allowProviderModelFallback":False,"model":MODEL,"environments":[]})
            if r["model"]!=MODEL or r["reasoningEffort"]!=EFFORT:raise ValueError((r["model"],r["reasoningEffort"]))
            self.tid=r["thread"]["id"]
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.proc.poll() is None:self.proc.terminate()
        self.proc.wait(timeout=10)
        self.proc.stdin.close()
        self.proc.stdout.close()

    def send(self,obj):
        self.proc.stdin.write(compact(obj)+"\n")
        self.proc.stdin.flush()

    def get(self):
        line=self.proc.stdout.readline()
        if not line:raise ConnectionError("app-server closed")
        msg=json.loads(line)
        if "id" in msg and "method" in msg:raise RuntimeError("Unexpected server tool request")
        return msg

    def rpc(self,method,params):
        self.seq+=1
        self.send({"id":self.seq,"method":method,"params":params})
        while True:
            msg=self.get()
            if msg.get("id")==self.seq:
                if "error" in msg:raise RuntimeError(method+": "+str(msg["error"].get("message",""))[:320])
                return msg["result"]

    def step(self,prompt,images,folder):
        if self.count:
            text,images=incremental(prompt,images)
        else:
            text=(folder/"policy.txt").read_text(encoding="utf-8")+"\nAttachment numbering restarts at 1 with each observation. Respond only with the next action.\n"+prompt
        inputs=[{"type":"text","text":text}]
        for p in images:
            data=base64.b64encode(Path(p).read_bytes()).decode("ascii")
            inputs.append({"type":"image","url":"data:image/png;base64,"+data})
        started=time.monotonic()
        answer=usage=None
        types=set()
        r=self.rpc("turn/start",{"threadId":self.tid,"model":MODEL,"effort":EFFORT,"input":inputs,
            "outputSchema":json.loads((folder/"schema.json").read_bytes())})
        turn=r["turn"]["id"]
        while True:
            event=self.get()
            m=event.get("method")
            p=event.get("params",{})
            if p.get("threadId")!=self.tid:continue
            if m=="model/rerouted":raise RuntimeError("model rerouted")
            if m=="thread/tokenUsage/updated" and p.get("turnId")==turn:usage=p["tokenUsage"]["last"]
            if m=="item/completed" and p.get("turnId")==turn:
                item=p["item"]
                types.add(item["type"])
                if item["type"]=="agentMessage":answer=item["text"]
                if item["type"] not in ("userMessage","agentMessage","reasoning"):raise RuntimeError("tool or context change")
            if m=="turn/completed" and p["turn"]["id"]==turn:
                if p["turn"]["status"]!="completed":
                    err=p["turn"].get("error") or {}
                    raise ConnectionError(str(err.get("message","incomplete turn"))[:250])
                break
        if not usage or not answer:raise RuntimeError("Missing model response or receipt")
        u={name:usage[key] for name,key in (("input_tokens","inputTokens"),("cached_input_tokens","cachedInputTokens"),
           ("output_tokens","outputTokens"),("reasoning_output_tokens","reasoningOutputTokens"),
           ("cache_write_input_tokens","cacheWriteInputTokens"))}
        self.count+=1
        reply={"wall_s":time.monotonic()-started,"usage":u,"receipt":{"type":"turn.completed","usage":u},
            "finished_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),"response":answer,
            "requested":{"model":MODEL,"effort":EFFORT},"event_types":sorted(types),"block_turn":self.count,
            "wire_sha256":hashlib.sha256(text.encode()).hexdigest(),
            "wire_images":[hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in images]}
        try:
            a={k:v for k,v in json.loads(answer).items() if v is not None}
            if isinstance(a.get("keyposes"),list):
                a["keyposes"]=[{k:v for k,v in x.items() if v is not None} for x in a["keyposes"]]
            reply["action"]=a
        except (ValueError,AttributeError,TypeError):reply["failure"]="invalid_action_format"
        return reply

class Policy:
    def __init__(self,agent,folder):
        self.work,self.folder,self.schema_sha256=agent.directory,folder,agent.schema_sha256
        self.exe=agent.command[0]
        self.session=None
    def close(self):
        if self.session:
            self.session.close()
            self.session=None
    def decide(self,prompt,images):
        if self.session is None or self.session.count>=MAX_BLOCK:
            self.close()
            self.session=Session(self.work,self.exe)
        timeout=threading.Timer(1200,self.session.proc.kill)
        timeout.start()
        try:return self.session.step(prompt,images,self.folder)
        finally:timeout.cancel()

if __name__=="__main__":
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        s=Session(d)
        print("Confirmed",MODEL,EFFORT,"without a model request")
        s.close()
