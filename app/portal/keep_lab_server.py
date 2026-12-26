"""Standalone opt-in LAB API. No default Enterprise or GAMMA mounting."""
import os
from fastapi import FastAPI
from portal.keep_lab_api import build_router

def create_app():
    tenant=os.environ["AIOPS_KEEP_LAB_TENANT"]
    token=os.environ["AIOPS_KEEP_LAB_TOKEN"]
    for name in ("AIOPS_INTERNAL_TOKEN","AIOPS_ADMIN_TOKEN"):
        if token==os.environ.get(name):
            raise ValueError("Keep LAB credential must be dedicated")
    app=FastAPI(title="Keep configuration LAB",docs_url=None,redoc_url=None,openapi_url=None)
    app.include_router(build_router(tenant=tenant,token=token))
    return app

def main():
    import uvicorn
    uvicorn.run(create_app(),host="127.0.0.1",port=1819,access_log=False)

if __name__=="__main__":
    main()
