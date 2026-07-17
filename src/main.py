from download import exec
from urllib.parse import quote
from urllib.parse import unquote
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import Response
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'], # 開発時は全許可でOK
    allow_methods=['*'],
    allow_headers=['*'],
)

@app.get("/download")
def download_endpoint(url: str):
    filename, binary = exec(url)

    id = f'{quote(filename)}.mp3'

    return Response(
        content=binary.getvalue(),
        media_type="audio/mpeg",
        headers={
            'Content-Disposition': f"attachment; filename={id}; filename*=UTF-8''{id}"
        }
    )
