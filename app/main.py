import os
from fastapi import Depends, FastAPI, Request
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from . import admin, auth, donor, requests
from .core import BASE, HOURS, csrf_protect, redirect, render

app = FastAPI(title="BloodConnect", dependencies=[Depends(csrf_protect)])
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
for module in (auth, donor, requests, admin):      # add all the pages
    app.include_router(module.router)

@app.middleware("http")
async def session_cookie(request: Request, call_next):
    response = await call_next(request)
    token = getattr(request.state, "cookie", None)
    if token:
        response.set_cookie("sid", token, max_age=HOURS * 3600, httponly=True, samesite="lax",
                            secure=os.getenv("COOKIE_SECURE", "false") == "true")
    return response

@app.exception_handler(StarletteHTTPException)     # error pages
async def errors(request: Request, exc):
    if exc.status_code == 401:
        return redirect("/login")
    if not getattr(request.state, "session", None):
        return PlainTextResponse(str(exc.detail), exc.status_code)
    return render(request, "error.html", exc.status_code, error=exc.detail)