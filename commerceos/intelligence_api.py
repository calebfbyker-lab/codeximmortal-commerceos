import os
from fastapi import Depends, HTTPException
from .api import app
from .auth import owner
from .intelligence import Store

@app.get('/api/admin/intelligence/report')
def intelligence_report(actor=Depends(owner)):
    path=os.getenv('COMMERCEOS_INTELLIGENCE_DB')
    if not path:raise HTTPException(503,'Research storage not configured')
    try:return Store(path).report()
    except Exception:raise HTTPException(503,'Research reporting unavailable') from None
