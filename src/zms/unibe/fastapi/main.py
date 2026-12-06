from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse
from paste.httpexceptions import HTTPNotFound as PasteHTTPNotFound

from . import cache, queue
from .mobileapp import medianews, newsevents, servicelinks, uniaktuell
from .zmscontent import labels, managers, objects, scheduler, system
from ..fastapi.app import api
from ..fastapi.meta import tags
from ..utils.auth import *
from ..utils.dependencies import OAuth2FormDependency

# https://fastapi.tiangolo.com/advanced/sub-applications/
# https://fastapi.tiangolo.com/advanced/behind-a-proxy/#enable-proxy-forwarded-headers
# https://fastapi.tiangolo.com/advanced/behind-a-proxy/#mounting-a-sub-application
# Please note:
# - The proxy_headers and the forwarded_allow_ips must be set for all mounted sub-applications as well.
# - The ignore_trailing_slashes and to not redirect_slashes must be set for all mounted sub-applications as well.

v1 = FastAPI(
    title="zms.unibe.fastapi",
    summary="Python-based REST API to connect unibe.ch and unibe.app with ZMS",
    version="1.0.4",
    openapi_tags=tags,
    redoc_url="/redoc",
    redirect_slashes=False,
    servers=[  # TODO: set urls
        {"url": "https://stag.example.com/v1", "description": "Staging environment"},
        {"url": "https://prod.example.com/v1", "description": "Production environment"},
    ]
)
if pybool(os.getenv("API_V1")):
    print("FastAPI: Mounted /v1/docs for UniBE Content Management")
    v1.main_state = api.state  # to access parent api.state in mounted subapp v1
    api.mount("/v1", v1)

v3 = FastAPI(
    title="zms.unibe.fastapi",
    summary="Python-based REST API to connect unibe.ch and unibe.app with ZMS",
    version="3.4.3",
    openapi_tags=tags,
    redoc_url="/redoc",
    redirect_slashes=False,
    servers=[  # TODO: set urls
        {"url": "https://stag.example.com/v3", "description": "Staging environment"},
        {"url": "https://prod.example.com/v3", "description": "Production environment"},
    ]
)
if pybool(os.getenv("API_V3")):
    print("FastAPI: Mounted /v3/docs for UniBE Mobile App")
    v3.main_state = api.state  # to access parent api.state in mounted subapp v3
    api.mount("/v3", v3)


@v1.exception_handler(PasteHTTPNotFound)
@v3.exception_handler(PasteHTTPNotFound)
def handle_paste_http_not_found(request: Request, exc: PasteHTTPNotFound):
    # get_zmsindex() (used by zmscontent endpoints) raises Paste's HTTPNotFound,
    # which FastAPI does not know how to handle. Translate it into a proper
    # JSON 404 response instead of an unhandled 500.
    return JSONResponse(
        status_code=404,
        content={"detail": exc.detail or "Not Found"},
    )


@v1.get("/healthcheck")
@v3.get("/healthcheck")
def check_health():
    return PlainTextResponse("OK", 200)


# https://fastapi.tiangolo.com/tutorial/bigger-applications/
# https://fastapi.tiangolo.com/reference/apirouter/
v1.include_router(objects.router)
v1.include_router(labels.router)
v1.include_router(managers.router)
v1.include_router(scheduler.router)
v1.include_router(system.router)
v3.include_router(newsevents.router)
v3.include_router(uniaktuell.router)
v3.include_router(medianews.router)
v3.include_router(servicelinks.router)

if pybool(os.getenv("API_RQ")):
    if pybool(os.getenv("API_V1")):
        print("FastAPI: Mounted /v1/queue for Redis Queue (RQ)")
        v1.include_router(queue.router)
    if pybool(os.getenv("API_V3")):
        print("FastAPI: Mounted /v3/queue for Redis Queue (RQ)")
        v3.include_router(queue.router)

if pybool(os.getenv("API_V1")):
    print("FastAPI: Mounted /v1/cache for Redis Cache")
    v1.include_router(cache.router)
if pybool(os.getenv("API_V3")):
    print("FastAPI: Mounted /v3/cache for Redis Cache")
    v3.include_router(cache.router)
    
    
@v1.post("/token")
@v3.post("/token")
def login_for_access_token(
    form_data: OAuth2FormDependency,
) -> Token:
    user = authenticate_user(fake_users_db, form_data.username, form_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user.username}, expires_delta=access_token_expires
    )
    return Token(access_token=access_token, token_type="bearer")
