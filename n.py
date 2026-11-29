from fastapi import FastAPI
print("1. файл читается")

app = FastAPI()

class dt:
    tt: str
    ttt: str

@app.post("/s")
def ping():
    print("3. вызвана ping")
    t = dt(tt="tt", ttt="ttt")
    s = t.model_dump
    return {"ok": True}, t, s
    
print("2. файл дочитан")