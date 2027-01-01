"""Opt-in live terminal for the local Developer worker. No log files."""
import fcntl,json,os,select,stat,sys,time,unicodedata
import httpx

DIR=f"/tmp/farm-live-{os.getuid()}"
PATH=DIR+"/viewer.pipe"
URL="http://ollama:11434/api/chat"

def private():
    s=os.lstat(DIR)
    return stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o077

def connect():
    try:
        if not private():return None
        info=os.lstat(PATH)
        if not stat.S_ISFIFO(info.st_mode) or info.st_uid!=os.getuid():return None
        fd=os.open(PATH,os.O_WRONLY|os.O_NONBLOCK|os.O_NOFOLLOW)
        return os.fdopen(fd,"wb",buffering=0)
    except OSError:return None

def emit(client,text):
    if client is None:return
    try:
        for i in range(0,len(text),1000):
            raw=text[i:i+1000].encode("utf-8","replace")
            if client.write(raw) is None:
                if select.select([], [client], [], 0.02)[1]:client.write(raw)
    except OSError:pass

def chat(client,b,args,timeout,state,observer=None):
    activity=(state or {}).get("activity") or {}
    role=activity.get("role") or getattr(b,"_think_slot",None) or "Developer"
    label=activity.get("label","")
    emit(client,f"\n\n[{time.strftime('%H:%M:%S')}] {b.model} | {role} | {label}\n")
    start=time.monotonic()
    from response_stats import collect
    counts={}
    chunks=[]
    calls=[]
    try:
        with httpx.stream("POST",URL,json=dict(args,stream=True),timeout=timeout) as response:
            if not response.is_success:
                response.read()
                emit(client,f"\nHTTP {response.status_code}\n")
                return response
            for line in response.iter_lines():
                if time.monotonic()-start>timeout:
                    raise httpx.ReadTimeout("Ollama stream deadline exceeded",request=response.request)
                if not line.strip():continue
                obj=json.loads(line)
                if obj.get("error"):raise ValueError("Ollama: "+str(obj["error"])[:240])
                collect(counts,obj.get("message"))
                message=obj.get("message") or {}
                if isinstance(message.get("tool_calls"),list):
                    calls.extend(message["tool_calls"])
                text=message.get("content") or ""
                if text:
                    chunks.append(text)
                    emit(client,text)
                    if observer is not None:observer.chunk(text)
                elif observer is not None:
                    # Renew status from provider frames without publishing thinking.
                    observer.publish()
                if obj.get("done") is True:
                    obj["message"]=dict(message,content="".join(chunks))
                    if calls:obj["message"]["tool_calls"]=calls
                    count=obj.get("eval_count")
                    duration=obj.get("eval_duration")
                    speed=f"{count*1e9/duration:.1f}" if isinstance(count,int) and isinstance(duration,int) and duration>0 else "?"
                    emit(client,f"\n[in {obj.get('prompt_eval_count','?')} | out {count if count is not None else '?'} | {speed} tok/s | {time.monotonic()-start:.1f}s | {obj.get('done_reason','done')}]\n")
                    return httpx.Response(200,json=obj,request=response.request,extensions={"farm_counts":counts})
        raise ValueError("Incomplete Ollama stream: missing done")
    except Exception as exc:
        emit(client,"\nStream failed: "+type(exc).__name__+"\n")
        raise

def safe(text):
    return "".join(c if c in "\n\t" or unicodedata.category(c) not in ("Cc","Cf","Cs") else "?" for c in text)

def main():
    os.makedirs(DIR,mode=0o700,exist_ok=True)
    if not private():sys.exit("Unsafe viewer directory")
    with open(DIR+"/lock","a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:sys.exit("Viewer already running")
        if os.path.lexists(PATH):os.unlink(PATH)
        os.mkfifo(PATH,0o600)
        try:
            print("Agent Farm | Waiting for the next Developer request. Output may contain private code. Ctrl+C disconnects.",flush=True)
            import codecs
            with open(PATH,"r+b",buffering=0) as pipe:
                decoder=codecs.getincrementaldecoder("utf-8")("replace")
                while True:
                    print(safe(decoder.decode(pipe.read(8192))),end="",flush=True)
        except KeyboardInterrupt:print()
        finally:os.unlink(PATH)

if __name__=="__main__":main()
